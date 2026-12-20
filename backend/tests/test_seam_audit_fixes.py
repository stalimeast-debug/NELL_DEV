"""Regression tests for cross-module seam audit fixes.

Uses isolated tmp_path SQLite databases (never backend/data/event.db) and closes
all connections cleanly on teardown for Windows file-lock safety.
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from fastapi.testclient import TestClient

from app.dependencies import (
    get_checkin_service,
    get_import_service,
    get_m2_export_stats_service,
    get_m2_import_merge_service,
    get_m2_live_service,
    get_m2_organizer_service,
    get_schedule_view_service,
    get_scheduler_service,
    get_security_service,
    get_v3_accounts_service,
    get_v3_events_service,
    get_v3_events_store,
    get_v3_governance_service,
    get_v3_trainings_service,
)
from app.m2_live.service import M2LiveService
from app.m2_live.store import M2LiveStore
from app.m2_organizer.export_stats import ExportStatsService
from app.m2_organizer.import_merge import ImportMergeService
from app.m2_organizer.service import M2OrganizerService
from app.m2_organizer.store import M2OrganizerStore
from app.main import app
from app.repositories.sqlite_repo import SQLiteRepository
from app.services.checkin import CheckinService
from app.services.import_service import ImportService
from app.services.parser.csv_parser import CsvParser
from app.services.schedule_view import ScheduleViewService
from app.services.scheduler import SchedulerService
from app.services.security import SecurityService
from app.v3_accounts.errors import (
    AccountSuspendedError as AccountsAccountSuspendedError,
    EventNotFoundError as AccountsEventNotFoundError,
)
from app.v3_accounts.service import V3AccountsService
from app.v3_accounts.store import V3AccountsStore
from app.v3_events.auth_compat import AccountSuspendedError as EventsAccountSuspendedError
from app.v3_events.errors import EventNotFoundError as EventsEventNotFoundError
from app.v3_events.service import V3EventsService
from app.v3_events.store import V3EventsStore
from app.v3_governance.service import V3GovernanceService
from app.v3_governance.store import V3GovernanceStore
from app.v3_trainings.service import V3TrainingsService
from app.v3_trainings.store import V3TrainingsStore

ORG_AUTH = {"Authorization": "Bearer demo-organizer-token"}
COORD_AUTH = {"Authorization": "Bearer demo-coordinator-token"}
VOL_AUTH = {"Authorization": "Bearer demo-volunteer-token"}
ADM_AUTH = {"Authorization": "Bearer demo-admin-token"}


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@contextmanager
def _wired_client(db_path: Path) -> Iterator[tuple[TestClient, SQLiteRepository]]:
    repo = SQLiteRepository(db_path=db_path, seed_fixtures_if_empty=True)
    acc_store = V3AccountsStore(repo)
    acc_svc = V3AccountsService(acc_store)
    security = SecurityService(repo, account_lookup=acc_store)
    scheduler = SchedulerService(repo)
    checkin = CheckinService(repo)
    import_svc = ImportService(
        repo,
        CsvParser(),
        on_volunteers_imported=acc_svc.reconcile_imported_volunteers,
    )
    trainings_store = V3TrainingsStore(repo)
    schedule_view = ScheduleViewService(
        repo,
        scheduler,
        security,
        confirmation_lookup=trainings_store,
    )
    org_store = M2OrganizerStore(repo)
    org_svc = M2OrganizerService(
        org_store,
        security,
        scheduler,
        checkin,
        on_volunteers_changed=acc_svc.reconcile_active_event_volunteers,
    )
    export_stats = ExportStatsService(org_store, scheduler)
    import_merge = ImportMergeService(
        org_store,
        CsvParser(),
        on_volunteers_changed=acc_svc.reconcile_active_event_volunteers,
    )
    live_store = M2LiveStore(repo)
    live_svc = M2LiveService(
        live_store,
        scheduler,
        on_volunteers_changed=acc_svc.reconcile_active_event_volunteers,
    )
    events_store = V3EventsStore(repo)
    events_svc = V3EventsService(events_store)
    gov_store = V3GovernanceStore(repo)
    gov_svc = V3GovernanceService(gov_store)
    trainings_svc = V3TrainingsService(trainings_store, live_store)

    overrides = {
        get_security_service: lambda: security,
        get_import_service: lambda: import_svc,
        get_scheduler_service: lambda: scheduler,
        get_checkin_service: lambda: checkin,
        get_schedule_view_service: lambda: schedule_view,
        get_m2_organizer_service: lambda: org_svc,
        get_m2_export_stats_service: lambda: export_stats,
        get_m2_import_merge_service: lambda: import_merge,
        get_m2_live_service: lambda: live_svc,
        get_v3_accounts_service: lambda: acc_svc,
        get_v3_events_store: lambda: events_store,
        get_v3_events_service: lambda: events_svc,
        get_v3_governance_service: lambda: gov_svc,
        get_v3_trainings_service: lambda: trainings_svc,
    }
    previous = dict(app.dependency_overrides)
    app.dependency_overrides.update(overrides)
    try:
        with TestClient(app) as client:
            yield client, repo
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
        repo.close()


def _create_ev2_with_shift(client: TestClient) -> str:
    ev2 = client.post(
        "/api/v1/events",
        headers=ADM_AUTH,
        json={"title": "Event Two", "status": "published"},
    )
    assert ev2.status_code == 201, ev2.text
    ev2_id = ev2.json()["id"]

    staff = client.put(
        f"/api/v1/events/{ev2_id}/staff",
        headers=ADM_AUTH,
        json={
            "staff": [
                {"account_id": "acc_demo_organizer", "staff_role": "organizer"},
                {"account_id": "acc_demo_coordinator", "staff_role": "coordinator"},
            ]
        },
    )
    assert staff.status_code == 200, staff.text

    shift = client.post(
        f"/api/v1/shifts?event_id={ev2_id}",
        headers=ORG_AUTH,
        json={
            "id": "S1",
            "day": "sat",
            "start_time": "09:00",
            "end_time": "12:00",
            "post_name": "Gate",
            "min_volunteers": 1,
            "max_volunteers": 3,
        },
    )
    assert shift.status_code == 201, shift.text
    return ev2_id


def test_new_volunteer_and_demo_volunteer_multievent_isolation(tmp_path: Path) -> None:
    with _wired_client(tmp_path / "multievent.db") as (client, _repo):
        ev2_id = _create_ev2_with_shift(client)

        acc = client.post(
            "/api/v1/admin/accounts",
            headers=ADM_AUTH,
            json={
                "username": "new_vol_1",
                "password": "password123",
                "role": "volunteer",
                "display_name": "New Volunteer One",
                "email": "newvol1@example.com",
                "phone": "+37360000111",
            },
        )
        assert acc.status_code == 201, acc.text

        login = client.post(
            "/api/v1/auth/login",
            json={"username": "new_vol_1", "password": "password123"},
        )
        assert login.status_code == 200, login.text
        new_vol_auth = _auth(login.json()["token"])

        enr = client.post(f"/api/v1/events/{ev2_id}/enroll", headers=new_vol_auth)
        assert enr.status_code == 201, enr.text
        new_vol_id = enr.json()["volunteer_id"]

        # Unenrolled demo volunteer MUST NOT hijack new_vol_1 in ev2.
        for path in (
            f"/api/v1/volunteer/my-schedule?event_id={ev2_id}",
            f"/api/v1/volunteer/open-shifts?event_id={ev2_id}",
        ):
            demo_denied = client.get(path, headers=VOL_AUTH)
            assert demo_denied.status_code == 404, demo_denied.text
            assert demo_denied.json()["error"]["code"] == "VOLUNTEER_NOT_FOUND"

        demo_avail = client.put(
            f"/api/v1/volunteer/me/availability?event_id={ev2_id}",
            headers=VOL_AUTH,
            json={"availability_slots": [{"day": "sat", "start_time": "08:00", "end_time": "14:00"}]},
        )
        assert demo_avail.status_code == 404, demo_avail.text
        assert demo_avail.json()["error"]["code"] == "VOLUNTEER_NOT_FOUND"

        # New volunteer resolves to their enrolled row in ev2 seamlessly.
        my_sched = client.get(
            f"/api/v1/volunteer/my-schedule?event_id={ev2_id}",
            headers=new_vol_auth,
        )
        assert my_sched.status_code == 200, my_sched.text
        assert my_sched.json()["volunteer_id"] == new_vol_id

        open_shifts = client.get(
            f"/api/v1/volunteer/open-shifts?event_id={ev2_id}",
            headers=new_vol_auth,
        )
        assert open_shifts.status_code == 200, open_shifts.text
        assert open_shifts.json()["volunteer_id"] == new_vol_id

        set_avail = client.put(
            f"/api/v1/volunteer/me/availability?event_id={ev2_id}",
            headers=new_vol_auth,
            json={"availability_slots": [{"day": "sat", "start_time": "08:00", "end_time": "14:00"}]},
        )
        assert set_avail.status_code == 200, set_avail.text
        assert set_avail.json()["volunteer_id"] == new_vol_id

        signup = client.post(
            f"/api/v1/volunteer/shifts/S1/signup?event_id={ev2_id}",
            headers=new_vol_auth,
        )
        assert signup.status_code == 201, signup.text
        assert signup.json()["assignment"]["volunteer_id"] == new_vol_id

        rem = client.post(
            f"/api/v1/shifts/S1/reminders?event_id={ev2_id}",
            headers=ORG_AUTH,
            json={"kind": "confirmation_72h"},
        )
        assert rem.status_code == 200, rem.text
        assert rem.json()["sent_count"] == 1

        new_notifs = client.get(
            f"/api/v1/notifications?event_id={ev2_id}",
            headers=new_vol_auth,
        )
        assert new_notifs.status_code == 200, new_notifs.text
        assert new_notifs.json()["unread_count"] == 1

        # Enrolling demo volunteer in ev2 scopes them strictly to their own row.
        demo_enr = client.post(f"/api/v1/events/{ev2_id}/enroll", headers=VOL_AUTH)
        assert demo_enr.status_code == 201, demo_enr.text
        demo_ev2_vid = demo_enr.json()["volunteer_id"]
        assert demo_ev2_vid != new_vol_id

        demo_sched = client.get(
            f"/api/v1/volunteer/my-schedule?event_id={ev2_id}",
            headers=VOL_AUTH,
        )
        assert demo_sched.status_code == 200, demo_sched.text
        assert demo_sched.json()["volunteer_id"] == demo_ev2_vid
        assert demo_sched.json()["shifts"] == []

        demo_notifs = client.get(
            f"/api/v1/notifications?event_id={ev2_id}",
            headers=VOL_AUTH,
        )
        assert demo_notifs.status_code == 200, demo_notifs.text
        assert demo_notifs.json()["unread_count"] == 0


def test_variant_a_autolink_all_entrypoints_and_cross_event_preserve(
    tmp_path: Path,
) -> None:
    with _wired_client(tmp_path / "autolink.db") as (client, _repo):
        ev2_id = _create_ev2_with_shift(client)

        emails = {
            "csv_direct": "direct@example.com",
            "csv_merge": "merge@example.com",
            "manual": "manual@example.com",
            "walkin": "walkin@example.com",
            "ev2_keep": "ev2keep@example.com",
        }
        acc_ids: dict[str, str] = {}
        for key, email in emails.items():
            res = client.post(
                "/api/v1/admin/accounts",
                headers=ADM_AUTH,
                json={
                    "username": f"acc_{key}",
                    "password": "password123",
                    "role": "volunteer",
                    "display_name": f"User {key}",
                    "email": email,
                },
            )
            assert res.status_code == 201, res.text
            acc_ids[key] = res.json()["id"]

        # Enroll ev2_keep into ev2 first; CSV import into evt_default must NOT wipe it.
        keep_login = client.post(
            "/api/v1/auth/login",
            json={"username": "acc_ev2_keep", "password": "password123"},
        )
        keep_auth = _auth(keep_login.json()["token"])
        keep_enr = client.post(f"/api/v1/events/{ev2_id}/enroll", headers=keep_auth)
        assert keep_enr.status_code == 201, keep_enr.text
        keep_vid = keep_enr.json()["volunteer_id"]

        # 1. Direct POST /import/volunteers on evt_default
        direct_csv = (
            "Nume,Email,Telefon,Disponibilitate\n"
            f"User csv_direct,{emails['csv_direct']},+37360000001,Sambata 08:00-14:00\n"
        ).encode("utf-8")
        r_direct = client.post(
            "/api/v1/import/volunteers",
            headers=ORG_AUTH,
            files={"file": ("direct.csv", direct_csv, "text/csv")},
        )
        assert r_direct.status_code == 200, r_direct.text

        # Confirm ev2_keep remained linked in ev2 after evt_default CSV import.
        keep_detail = client.get(
            f"/api/v1/volunteers/{keep_vid}?event_id={ev2_id}",
            headers=ORG_AUTH,
        )
        assert keep_detail.status_code == 200, keep_detail.text
        assert keep_detail.json()["account_id"] == acc_ids["ev2_keep"]
        assert keep_detail.json()["account_link_status"] == "linked"

        # 2. Preview -> Apply POST /import/volunteers/apply on evt_default
        merge_csv = (
            "Nume,Email,Telefon,Disponibilitate\n"
            f"User csv_merge,{emails['csv_merge']},+37360000002,Sambata 08:00-14:00\n"
        ).encode("utf-8")
        prev = client.post(
            "/api/v1/import/volunteers/preview",
            headers=ORG_AUTH,
            files={"file": ("merge.csv", merge_csv, "text/csv")},
            data={"mode": "merge"},
        )
        assert prev.status_code == 200, prev.text
        applied = client.post(
            "/api/v1/import/volunteers/apply",
            headers=ORG_AUTH,
            json={"preview_id": prev.json()["preview_id"], "resolutions": {}},
        )
        assert applied.status_code == 200, applied.text

        # 3. Manual POST /volunteers (+ verify VolunteerDetail shape with assignments/link fields)
        r_manual = client.post(
            "/api/v1/volunteers",
            headers=ORG_AUTH,
            json={
                "full_name": "User manual",
                "pii": {"email": emails["manual"], "phone": "+37360000003"},
                "availability_slots": [{"day": "sat", "start_time": "08:00", "end_time": "14:00"}],
            },
        )
        assert r_manual.status_code == 201, r_manual.text
        manual_body = r_manual.json()
        assert manual_body["assignments"] == []
        assert manual_body["account_id"] == acc_ids["manual"]
        assert manual_body["account_link_status"] == "linked"

        # PATCH /volunteers/{id} also exposes account_id and account_link_status.
        r_patch = client.patch(
            f"/api/v1/volunteers/{manual_body['id']}",
            headers=ORG_AUTH,
            json={"preferred_post": "Gate"},
        )
        assert r_patch.status_code == 200, r_patch.text
        assert r_patch.json()["account_id"] == acc_ids["manual"]
        assert r_patch.json()["account_link_status"] == "linked"

        # 4. Walk-in POST /volunteers/apply
        r_walkin = client.post(
            "/api/v1/volunteers/apply",
            json={
                "full_name": "User walkin",
                "email": emails["walkin"],
                "phone": "+37360000004",
            },
        )
        assert r_walkin.status_code == 201, r_walkin.text

        # All 4 entry points linked properly on evt_default.
        vols = client.get("/api/v1/volunteers", headers=ORG_AUTH).json()["items"]
        by_name = {v["full_name"]: v for v in vols}
        for key in ("csv_direct", "csv_merge", "manual", "walkin"):
            row = by_name[f"User {key}"]
            assert row["account_id"] == acc_ids[key], (key, row)
            assert row["account_link_status"] == "linked", (key, row)


def test_notifications_all_events_and_staff_isolation(tmp_path: Path) -> None:
    with _wired_client(tmp_path / "notifs.db") as (client, _repo):
        ev2_id = _create_ev2_with_shift(client)

        # Create a second organizer assigned ONLY to ev2.
        org2 = client.post(
            "/api/v1/admin/accounts",
            headers=ADM_AUTH,
            json={
                "username": "org_ev2",
                "password": "password123",
                "role": "organizer",
                "display_name": "Organizer Event 2",
            },
        )
        assert org2.status_code == 201, org2.text
        org2_id = org2.json()["id"]
        client.put(
            f"/api/v1/events/{ev2_id}/staff",
            headers=ADM_AUTH,
            json={
                "staff": [
                    {"account_id": "acc_demo_organizer", "staff_role": "organizer"},
                    {"account_id": org2_id, "staff_role": "organizer"},
                ]
            },
        )
        org2_tok = client.post(
            "/api/v1/auth/login",
            json={"username": "org_ev2", "password": "password123"},
        ).json()["token"]
        org2_auth = _auth(org2_tok)

        # Emit one organizer notification on evt_default and one on ev2.
        r1 = client.post(
            "/api/v1/volunteers/apply",
            json={"full_name": "Walkin Ev1", "email": "w1@example.com"},
        )
        assert r1.status_code == 201, r1.text
        r2 = client.post(
            f"/api/v1/volunteers/apply?event_id={ev2_id}",
            json={"full_name": "Walkin Ev2", "email": "w2@example.com"},
        )
        assert r2.status_code == 201, r2.text

        # Default scope stays active-event only.
        def_only = client.get("/api/v1/notifications", headers=ORG_AUTH).json()
        assert {item["event_id"] for item in def_only["items"]} == {"evt_default"}

        # all_events=true returns both events for demo organizer.
        all_org = client.get("/api/v1/notifications?all_events=true", headers=ORG_AUTH)
        assert all_org.status_code == 200, all_org.text
        assert {item["event_id"] for item in all_org.json()["items"]} == {
            "evt_default",
            ev2_id,
        }

        # org2 with ?event_id=ev2&all_events=true sees ONLY ev2 (never evt_default).
        all_org2 = client.get(
            f"/api/v1/notifications?event_id={ev2_id}&all_events=true",
            headers=org2_auth,
        )
        assert all_org2.status_code == 200, all_org2.text
        assert {item["event_id"] for item in all_org2.json()["items"]} == {ev2_id}

        # Marking an ev2 notification read while passing ?event_id=ev2 works cleanly.
        ev2_notif_id = next(
            item["id"] for item in all_org.json()["items"] if item["event_id"] == ev2_id
        )
        marked = client.post(
            f"/api/v1/notifications/{ev2_notif_id}/read?event_id={ev2_id}",
            headers=ORG_AUTH,
        )
        assert marked.status_code == 200, marked.text
        assert marked.json()["is_read"] is True


def test_admin_blocked_from_volunteer_detail_and_contract_cleanup(
    tmp_path: Path,
) -> None:
    # Deduplicated error classes share exact class identity.
    assert EventsAccountSuspendedError is AccountsAccountSuspendedError
    assert AccountsEventNotFoundError is EventsEventNotFoundError

    with _wired_client(tmp_path / "cleanup.db") as (client, _repo):
        # GET /volunteers/{id}: admin -> 403, organizer/coordinator/self -> 200
        assert client.get("/api/v1/volunteers/v_001", headers=ADM_AUTH).status_code == 403
        assert client.get("/api/v1/volunteers/v_001", headers=ORG_AUTH).status_code == 200
        assert client.get("/api/v1/volunteers/v_001", headers=COORD_AUTH).status_code == 200
        assert client.get("/api/v1/volunteers/v_001", headers=VOL_AUTH).status_code == 200

        # EventStatusLiteral excludes "pending_approval"
        bad_create = client.post(
            "/api/v1/events",
            headers=ADM_AUTH,
            json={"title": "Bad Status Event", "status": "pending_approval"},
        )
        assert bad_create.status_code == 422, bad_create.text
        assert bad_create.json()["error"]["code"] == "VALIDATION_ERROR"

        bad_patch = client.patch(
            "/api/v1/events/evt_default",
            headers=ADM_AUTH,
            json={"status": "pending_approval"},
        )
        assert bad_patch.status_code == 422, bad_patch.text
        assert bad_patch.json()["error"]["code"] == "VALIDATION_ERROR"
