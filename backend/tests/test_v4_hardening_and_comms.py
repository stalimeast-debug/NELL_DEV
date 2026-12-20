"""Comprehensive V4 test suite: public privacy, fixture chronology, demo switcher,
opt-in invited shifts, removal safeguards, event post filter & covers, email outbox & SMTP.

All tests run offline against isolated tmp_path SQLite databases (never touching
backend/data/event.db or backend/data/uploads/). smtplib.SMTP and smtplib.SMTP_SSL
are patched by an autouse fixture so any unintended live network call fails loudly.
"""

from __future__ import annotations

import smtplib
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient

from app.dependencies import (
    get_checkin_service,
    get_import_service,
    get_m2_live_service,
    get_repository,
    get_schedule_view_service,
    get_scheduler_service,
    get_security_service,
    get_v3_accounts_service,
    get_v3_events_service,
    get_v3_events_store,
    get_v3_governance_service,
    get_v3_trainings_service,
    get_v4_email_service,
)
from app.m2_live.service import M2LiveService
from app.m2_live.store import M2LiveStore
from app.main import app
from app.repositories.sqlite_repo import SQLiteRepository
from app.services.checkin import CheckinService
from app.services.import_service import ImportService
from app.services.parser.csv_parser import CsvParser
from app.services.schedule_view import ScheduleViewService
from app.services.scheduler import SchedulerService
from app.services.security import SecurityService
from app.v3_accounts.service import V3AccountsService
from app.v3_accounts.store import V3AccountsStore
from app.v3_events.service import V3EventsService
from app.v3_events.store import V3EventsStore
from app.v3_governance.service import V3GovernanceService
from app.v3_governance.store import V3GovernanceStore
from app.v3_trainings.service import V3TrainingsService
from app.v3_trainings.store import V3TrainingsStore
from app.v4_email.service import EmailService
from app.v4_email.store import V4EmailStore

_VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
_VALID_JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
_VALID_WEBP = b"RIFF\x24\x00\x00\x00WEBP" + b"\x00" * 32


@pytest.fixture(autouse=True)
def _block_live_smtp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail immediately if any test attempts an unmocked SMTP network call."""

    def _forbid(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Unexpected live SMTP call in test")

    monkeypatch.setattr(smtplib, "SMTP", _forbid)
    monkeypatch.setattr(smtplib, "SMTP_SSL", _forbid)


@contextmanager
def _wired_v4_client(
    db_path: Path | str,
    *,
    allow_demo_accounts: bool = True,
    seed_fixtures_if_empty: bool = True,
) -> Iterator[
    tuple[
        TestClient,
        SQLiteRepository,
        V3EventsStore,
        V3TrainingsStore,
        M2LiveStore,
        EmailService,
    ]
]:
    repo = SQLiteRepository(
        db_path=db_path,
        seed_fixtures_if_empty=seed_fixtures_if_empty,
    )
    email_store = V4EmailStore(repo)
    email_svc = EmailService(email_store)
    acc_store = V3AccountsStore(repo, seed_demo_accounts=allow_demo_accounts)
    acc_svc = V3AccountsService(acc_store, email_service=email_svc)
    security = SecurityService(
        repo,
        account_lookup=acc_store,
        allow_demo_accounts=allow_demo_accounts,
    )
    events_store = V3EventsStore(repo, seed_demo_staff=allow_demo_accounts)
    events_svc = V3EventsService(events_store)
    trainings_store = V3TrainingsStore(repo)
    live_store = M2LiveStore(repo)
    scheduler = SchedulerService(
        repo,
        confirmation_store=trainings_store,
        live_store=live_store,
        email_service=email_svc,
    )
    checkin = CheckinService(repo)
    import_svc = ImportService(repo, CsvParser())
    schedule_view = ScheduleViewService(
        repo,
        scheduler,
        security,
        confirmation_lookup=trainings_store,
        event_lookup=events_store,
    )
    live_svc = M2LiveService(
        live_store,
        scheduler,
        confirmation_store=trainings_store,
        events_store=events_store,
    )
    governance_store = V3GovernanceStore(repo)
    governance_svc = V3GovernanceService(governance_store, email_service=email_svc)
    trainings_svc = V3TrainingsService(
        trainings_store,
        live_store,
        events_store=events_store,
        email_service=email_svc,
    )

    app.dependency_overrides[get_repository] = lambda: repo
    app.dependency_overrides[get_security_service] = lambda: security
    app.dependency_overrides[get_import_service] = lambda: import_svc
    app.dependency_overrides[get_scheduler_service] = lambda: scheduler
    app.dependency_overrides[get_checkin_service] = lambda: checkin
    app.dependency_overrides[get_schedule_view_service] = lambda: schedule_view
    app.dependency_overrides[get_m2_live_service] = lambda: live_svc
    app.dependency_overrides[get_v3_accounts_service] = lambda: acc_svc
    app.dependency_overrides[get_v3_events_store] = lambda: events_store
    app.dependency_overrides[get_v3_events_service] = lambda: events_svc
    app.dependency_overrides[get_v3_governance_service] = lambda: governance_svc
    app.dependency_overrides[get_v3_trainings_service] = lambda: trainings_svc
    app.dependency_overrides[get_v4_email_service] = lambda: email_svc

    try:
        yield TestClient(app), repo, events_store, trainings_store, live_store, email_svc
    finally:
        email_svc.wait_for_pending(timeout=2.0)
        app.dependency_overrides.clear()
        repo.close()


def _login(
    client: TestClient,
    username: str,
    password: str,
    volunteer_id: str | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {"username": username, "password": password}
    if volunteer_id is not None:
        body["volunteer_id"] = volunteer_id
    res = client.post("/api/v1/auth/login", json=body)
    assert res.status_code == 200, res.text
    return res.json()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# 1. Public Schedule Redaction, Cross-Event Queries & Dossier Auth
# ---------------------------------------------------------------------------


def test_public_schedule_redaction_and_cross_event_queries(tmp_path: Path) -> None:
    with _wired_v4_client(tmp_path / "public.db") as (client, repo, *_):
        # Anonymous visitor: zero names, zero initials, zero assignments, zero PII
        anon = client.get("/api/v1/public/schedule")
        assert anon.status_code == 200, anon.text
        anon_body = anon.json()
        assert anon_body["roster_redacted"] is True
        assert anon_body["summary"]["total_shifts"] == 14
        assert anon_body["summary"]["total_worked_hours"] == 15.75
        assert anon_body["shifts"]
        for shift in anon_body["shifts"]:
            assert shift["assignments"] == []
            assert shift["event_id"] == "evt_default"
            assert shift["event_title"] == "Default Event"
        for forbidden in ("Gheorghe Railean", "v_001", "checkin_status", "@gmail.com", "+373"):
            assert forbidden not in anon.text

        # Authenticated volunteer: teammate names visible, zero PII
        vol_tok = _login(client, "volunteer", "volunteer123")["token"]
        authed = client.get("/api/v1/public/schedule", headers=_auth(vol_tok))
        assert authed.status_code == 200, authed.text
        authed_body = authed.json()
        assert authed_body["roster_redacted"] is False
        t05 = next(s for s in authed_body["shifts"] if s["id"] == "T05")
        assert any(a["volunteer_name"] == "Gheorghe Railean" for a in t05["assignments"])
        for forbidden in ("@gmail.com", "+373", '"pii"', '"age"'):
            assert forbidden not in authed.text

        # Unknown event_id -> 404 EVENT_NOT_FOUND
        missing = client.get("/api/v1/public/schedule?event_id=evt_nonexistent")
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "EVENT_NOT_FOUND"

        # Create a second published event with a shift to verify all_events aggregation
        admin_tok = _login(client, "admin", "admin123")["token"]
        created = client.post(
            "/api/v1/events",
            headers=_auth(admin_tok),
            json={"id": "evt_winter", "title": "Winter Gala", "status": "published"},
        )
        assert created.status_code == 201, created.text
        client.put(
            "/api/v1/events/evt_winter/staff",
            headers=_auth(admin_tok),
            json={"staff": [{"account_id": "organizer", "staff_role": "organizer"}]},
        )
        org_tok = _login(client, "organizer", "organizer123")["token"]
        csv_bytes = (
            b"id,day,start_time,end_time,post,min_volunteers,max_volunteers\n"
            b"W01,sat,10:00,12:00,Logistica,1,3\n"
        )
        imp = client.post(
            "/api/v1/import/shifts?event_id=evt_winter",
            headers=_auth(org_tok),
            files={"file": ("shifts.csv", csv_bytes, "text/csv")},
        )
        assert imp.status_code == 200, imp.text

        # Draft event must NOT appear in all_events=true
        draft = client.post(
            "/api/v1/events",
            headers=_auth(admin_tok),
            json={"id": "evt_draft", "title": "Hidden Draft", "status": "draft"},
        )
        assert draft.status_code == 201, draft.text

        all_res = client.get("/api/v1/public/schedule?all_events=true")
        assert all_res.status_code == 200, all_res.text
        all_body = all_res.json()
        assert all_body["roster_redacted"] is True
        event_ids = {s["event_id"] for s in all_body["shifts"]}
        assert event_ids == {"evt_default", "evt_winter"}
        assert all_body["summary"]["total_shifts"] == 15
        assert all(s["assignments"] == [] for s in all_body["shifts"])

        # Dossier remains strictly authenticated
        dossier = client.get("/api/v1/volunteers/v_001/dossier")
        assert dossier.status_code == 401
        assert dossier.json()["error"]["code"] == "UNAUTHORIZED"


# ---------------------------------------------------------------------------
# 2. Fixture Chronology & Dev Reset
# ---------------------------------------------------------------------------


def test_fixture_chronology_and_reset_confirmation_defaults(tmp_path: Path) -> None:
    with _wired_v4_client(tmp_path / "chronology.db") as (client, repo, *_):
        vol_tok = _login(client, "volunteer", "volunteer123")["token"]
        my_sched = client.get("/api/v1/volunteer/my-schedule", headers=_auth(vol_tok))
        assert my_sched.status_code == 200, my_sched.text
        shifts = {s["id"]: s for s in my_sched.json()["shifts"]}
        assert shifts["T05"]["checkin_status"] == "present"
        assert shifts["T05"]["confirmation_status"] == "confirmed"
        assert shifts["T05"]["confirmed_at"] is not None
        assert shifts["T08"]["checkin_status"] == "pending"
        assert shifts["T08"]["confirmation_status"] == "invited"

        # Reset restores the same invariants cleanly
        reset_res = client.post("/api/v1/dev/reset")
        assert reset_res.status_code == 200, reset_res.text
        my_after = client.get("/api/v1/volunteer/my-schedule", headers=_auth(vol_tok))
        shifts_after = {s["id"]: s for s in my_after.json()["shifts"]}
        assert shifts_after["T05"]["confirmation_status"] == "confirmed"
        assert shifts_after["T05"]["confirmed_at"] is not None
        assert shifts_after["T08"]["confirmation_status"] == "invited"


# ---------------------------------------------------------------------------
# 3. Demo Volunteer Picker & Account Contact Sync
# ---------------------------------------------------------------------------


def test_demo_volunteer_switching_and_clean_mode_rejection(tmp_path: Path) -> None:
    with _wired_v4_client(tmp_path / "demo_switch.db", allow_demo_accounts=True) as (client, *_):
        switched = _login(client, "volunteer", "volunteer123", volunteer_id="v_002")
        assert switched["user"]["volunteer_id"] == "v_002"
        assert switched["user"]["role"] == "volunteer"
        tok = switched["token"]

        me = client.get("/api/v1/auth/me", headers=_auth(tok))
        assert me.status_code == 200, me.text
        assert me.json()["volunteer_id"] == "v_002"

        my_sched = client.get("/api/v1/volunteer/my-schedule", headers=_auth(tok))
        assert my_sched.status_code == 200, my_sched.text
        assert my_sched.json()["volunteer_id"] == "v_002"

        missing = client.post(
            "/api/v1/auth/login",
            json={"username": "volunteer", "password": "volunteer123", "volunteer_id": "v_999"},
        )
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "VOLUNTEER_NOT_FOUND"

    with _wired_v4_client(
        tmp_path / "clean_mode.db",
        allow_demo_accounts=False,
        seed_fixtures_if_empty=False,
    ) as (clean_client, *_):
        denied = clean_client.post(
            "/api/v1/auth/login",
            json={"username": "volunteer", "password": "volunteer123", "volunteer_id": "v_002"},
        )
        assert denied.status_code == 401
        assert denied.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_update_account_syncs_contact_to_linked_volunteer(tmp_path: Path) -> None:
    with _wired_v4_client(tmp_path / "contact_sync.db") as (client, repo, *_):
        admin_tok = _login(client, "admin", "admin123")["token"]
        created = client.post(
            "/api/v1/admin/accounts",
            headers=_auth(admin_tok),
            json={
                "username": "sync_vol",
                "password": "password123",
                "role": "volunteer",
                "display_name": "Sync Volunteer",
                "email": "old.sync@example.com",
                "phone": "+37360000111",
            },
        )
        assert created.status_code == 201, created.text
        acc_id = created.json()["id"]

        repo._conn.execute(
            "UPDATE volunteers SET account_id = ?, account_link_status = 'linked' WHERE id = 'v_002'",
            (acc_id,),
        )
        repo._conn.commit()

        patched = client.patch(
            f"/api/v1/admin/accounts/{acc_id}",
            headers=_auth(admin_tok),
            json={"email": "new.sync@example.com", "phone": "+37369999888"},
        )
        assert patched.status_code == 200, patched.text

        row = repo._conn.execute(
            "SELECT pii_email, pii_phone FROM volunteers WHERE id = 'v_002'"
        ).fetchone()
        assert row is not None
        assert row["pii_email"] == "new.sync@example.com"
        assert row["pii_phone"] == "+37369999888"


# ---------------------------------------------------------------------------
# 4. Opt-In Shifts, Atomic Decline Slot Release & Past-Event Locks
# ---------------------------------------------------------------------------


def test_opt_in_invited_signup_confirm_release_and_past_locks(tmp_path: Path) -> None:
    with _wired_v4_client(tmp_path / "optin.db") as (client, repo, events_store, *_):
        org_tok = _login(client, "organizer", "organizer123")["token"]
        admin_tok = _login(client, "admin", "admin123")["token"]

        # Manual assign sets confirmation_status='invited', emits notification & outbox email
        assign_res = client.post(
            "/api/v1/shifts/T01/assignments",
            headers=_auth(org_tok),
            json={"volunteer_id": "v_008"},
        )
        assert assign_res.status_code == 201, assign_res.text

        v8_tok = _login(client, "volunteer", "volunteer123", volunteer_id="v_008")["token"]
        v8_sched = client.get("/api/v1/volunteer/my-schedule", headers=_auth(v8_tok)).json()
        t01_entry = next(s for s in v8_sched["shifts"] if s["id"] == "T01")
        assert t01_entry["confirmation_status"] == "invited"

        v8_notifs = client.get(
            "/api/v1/notifications?category=shift_invitation",
            headers=_auth(v8_tok),
        )
        assert v8_notifs.status_code == 200, v8_notifs.text
        assert any(n["shift_id"] == "T01" for n in v8_notifs.json()["items"])

        outbox = client.get(
            "/api/v1/admin/email-outbox?category=shift_invitation",
            headers=_auth(admin_tok),
        )
        assert outbox.status_code == 200, outbox.text
        assert outbox.json()["total"] >= 1
        assert all(i["status"] == "outbox" for i in outbox.json()["items"])

        # Decline with release_slot=True deletes row atomically & emits staffing_alert
        decl = client.post(
            "/api/v1/volunteer/shifts/T01/confirm",
            headers=_auth(v8_tok),
            json={"status": "declined", "reason": "Family obligation", "release_slot": True},
        )
        assert decl.status_code == 200, decl.text
        assert decl.json()["slot_released"] is True
        assert decl.json()["alert_emitted"] is True
        assert repo.get_assignment("T01", "v_008") is None

        # Volunteer self-signup sets confirmation_status='confirmed'
        signup = client.post(
            "/api/v1/volunteer/shifts/T01/signup",
            headers=_auth(v8_tok),
        )
        assert signup.status_code == 201, signup.text
        v8_after = client.get("/api/v1/volunteer/my-schedule", headers=_auth(v8_tok)).json()
        t01_after = next(s for s in v8_after["shifts"] if s["id"] == "T01")
        assert t01_after["confirmation_status"] == "confirmed"
        assert t01_after["confirmed_at"] is not None

        # auto_assign(reset_existing=True) keeps checked-in rows 'confirmed' and sets new rows 'invited'
        auto = client.post(
            "/api/v1/shifts/auto-assign",
            headers=_auth(org_tok),
            json={"reset_existing": True},
        )
        assert auto.status_code == 200, auto.text
        conf_row = repo._conn.execute(
            "SELECT confirmation_status FROM assignments WHERE shift_id = 'T05' AND volunteer_id = 'v_001'"
        ).fetchone()
        assert conf_row is not None and conf_row["confirmation_status"] == "confirmed"

        # Past event locks both confirm and drop with 409
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        with events_store.transaction():
            events_store.update_event("evt_default", {"end_date": yesterday})

        vol_tok = _login(client, "volunteer", "volunteer123")["token"]
        confirm_past = client.post(
            "/api/v1/volunteer/shifts/T08/confirm",
            headers=_auth(vol_tok),
            json={"status": "confirmed"},
        )
        assert confirm_past.status_code == 409
        assert confirm_past.json()["error"]["code"] == "CONFIRMATION_LOCKED"

        drop_past = client.post(
            "/api/v1/volunteer/shifts/T08/drop",
            headers=_auth(vol_tok),
            json={"reason": "Trying to drop past event"},
        )
        assert drop_past.status_code == 409
        assert drop_past.json()["error"]["code"] == "CHECKIN_LOCKED"


# ---------------------------------------------------------------------------
# 5. Organizer Removal Safeguards
# ---------------------------------------------------------------------------


def test_organizer_unassign_safeguards(tmp_path: Path) -> None:
    with _wired_v4_client(tmp_path / "unassign.db") as (client, repo, *_):
        org_tok = _login(client, "organizer", "organizer123")["token"]
        admin_tok = _login(client, "admin", "admin123")["token"]

        # present (v_001 on T05) and late (v_002 on T05) -> 409 CHECKIN_LOCKED
        for vid in ("v_001", "v_002"):
            locked = client.delete(
                f"/api/v1/shifts/T05/assignments/{vid}?reason=Schedule+change",
                headers=_auth(org_tok),
            )
            assert locked.status_code == 409, locked.text
            assert locked.json()["error"]["code"] == "CHECKIN_LOCKED"

        # Short reason -> 422 VALIDATION_ERROR
        short_reason = client.delete(
            "/api/v1/shifts/T08/assignments/v_001?reason=no",
            headers=_auth(org_tok),
        )
        assert short_reason.status_code == 422
        assert short_reason.json()["error"]["code"] == "VALIDATION_ERROR"

        # Valid removal records event_log, shift_removed notification, and outbox email
        removed = client.delete(
            "/api/v1/shifts/T08/assignments/v_001?reason=Shift+rebalanced+by+lead",
            headers=_auth(org_tok),
        )
        assert removed.status_code == 200, removed.text
        body = removed.json()
        assert body["shift_id"] == "T08"
        assert body["volunteer_id"] == "v_001"
        assert body["reason"] == "Shift rebalanced by lead"
        assert repo.get_assignment("T08", "v_001") is None

        log_res = client.get("/api/v1/events/log", headers=_auth(org_tok))
        assert log_res.status_code == 200, log_res.text
        assert any(
            entry["event_type"] == "shift_unassign" and "Shift rebalanced by lead" in entry["summary"]
            for entry in log_res.json()["items"]
        )

        vol_tok = _login(client, "volunteer", "volunteer123")["token"]
        notifs = client.get(
            "/api/v1/notifications?category=shift_removed",
            headers=_auth(vol_tok),
        )
        assert notifs.status_code == 200, notifs.text
        assert any("Shift rebalanced by lead" in n["message"] for n in notifs.json()["items"])

        outbox = client.get(
            "/api/v1/admin/email-outbox?category=shift_removed",
            headers=_auth(admin_tok),
        )
        assert outbox.status_code == 200, outbox.text
        assert outbox.json()["total"] >= 1
        assert "Shift rebalanced by lead" in outbox.json()["items"][0]["body"]


# ---------------------------------------------------------------------------
# 6. Event Post Filter & Optional Event Covers
# ---------------------------------------------------------------------------


def test_event_post_filter_and_cover_uploads(tmp_path: Path) -> None:
    with _wired_v4_client(tmp_path / "covers.db") as (client, repo, events_store, *_):
        admin_tok = _login(client, "admin", "admin123")["token"]
        org_tok = _login(client, "organizer", "organizer123")["token"]
        vol_tok = _login(client, "volunteer", "volunteer123")["token"]

        # Create a second event with NO logistic shifts and unassigned organizer
        ev2 = client.post(
            "/api/v1/events",
            headers=_auth(admin_tok),
            json={"id": "evt_other", "title": "Other Event", "status": "published"},
        )
        assert ev2.status_code == 201, ev2.text
        assert "cover_image_url" not in ev2.json()["missing_fields"]

        # Post filter (case & diacritic insensitive)
        logistica = client.get("/api/v1/events?post=logistica")
        assert logistica.status_code == 200, logistica.text
        assert [e["id"] for e in logistica.json()["items"]] == ["evt_default"]

        inreg = client.get("/api/v1/events?post=Înregistrare")
        assert inreg.status_code == 200, inreg.text
        assert [e["id"] for e in inreg.json()["items"]] == ["evt_default"]

        # URL validation rejects javascript:, data:, http://, and ..
        for bad_url in (
            "javascript:alert(1)",
            "data:image/png;base64,AAAA",
            "http://example.com/cover.png",
            "/events/covers/../secret.svg",
        ):
            bad = client.patch(
                "/api/v1/events/evt_default",
                headers=_auth(admin_tok),
                json={"cover_image_url": bad_url},
            )
            assert bad.status_code == 422, f"Expected 422 for {bad_url}: {bad.text}"

        # Safe SVG and https URLs accepted
        ok_svg = client.patch(
            "/api/v1/events/evt_default",
            headers=_auth(admin_tok),
            json={"cover_image_url": "/events/covers/winter-1.svg"},
        )
        assert ok_svg.status_code == 200, ok_svg.text
        assert ok_svg.json()["cover_image_url"] == "/events/covers/winter-1.svg"

        # Upload RBAC: volunteer -> 403, unassigned organizer -> 403
        vol_up = client.post(
            "/api/v1/events/evt_other/cover",
            headers=_auth(vol_tok),
            files={"file": ("cover.png", _VALID_PNG, "image/png")},
        )
        assert vol_up.status_code == 403

        unassigned_up = client.post(
            "/api/v1/events/evt_other/cover",
            headers=_auth(org_tok),
            files={"file": ("cover.png", _VALID_PNG, "image/png")},
        )
        assert unassigned_up.status_code == 403
        assert unassigned_up.json()["error"]["code"] == "EVENT_ACCESS_DENIED"

        # Reject spoofed SVG/text bytes and oversized > 2MB files (400 INVALID_INPUT)
        bad_magic = client.post(
            "/api/v1/events/evt_default/cover",
            headers=_auth(org_tok),
            files={"file": ("evil.png", b"<svg onload=alert(1)></svg>", "image/png")},
        )
        assert bad_magic.status_code == 400
        assert bad_magic.json()["error"]["code"] == "INVALID_INPUT"

        too_big = client.post(
            "/api/v1/events/evt_default/cover",
            headers=_auth(org_tok),
            files={"file": ("big.png", _VALID_PNG + b"\x00" * (2 * 1024 * 1024), "image/png")},
        )
        assert too_big.status_code == 400
        assert too_big.json()["error"]["code"] == "INVALID_INPUT"

        # Accept valid PNG, JPEG, WebP and serve via GET with exact Content-Type
        for fname, payload, mime in (
            ("c.jpg", _VALID_JPEG, "image/jpeg"),
            ("c.webp", _VALID_WEBP, "image/webp"),
            ("c.png", _VALID_PNG, "image/png"),
        ):
            up = client.post(
                "/api/v1/events/evt_default/cover",
                headers=_auth(org_tok),
                files={"file": (fname, payload, mime)},
            )
            assert up.status_code == 200, up.text
            assert up.json()["cover_image_url"].startswith("/api/v1/events/evt_default/cover?v=")
            got = client.get("/api/v1/events/evt_default/cover")
            assert got.status_code == 200
            assert got.headers["content-type"] == mime
            assert "max-age=300" in got.headers.get("cache-control", "")
            assert got.content == payload

        # Delete cleans up file and clears cover_image_url
        deleted = client.delete("/api/v1/events/evt_default/cover", headers=_auth(org_tok))
        assert deleted.status_code == 200, deleted.text
        assert deleted.json()["cover_image_url"] == ""
        assert client.get("/api/v1/events/evt_default/cover").status_code == 404


# ---------------------------------------------------------------------------
# 7. Email Outbox Hooks, Privacy, RBAC & Mocked SMTP
# ---------------------------------------------------------------------------


def test_email_outbox_hooks_rbac_and_mocked_smtp(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("EMAIL_MODE", "outbox")
    with _wired_v4_client(tmp_path / "email.db") as (client, repo, _, _, _, email_svc):
        admin_tok = _login(client, "admin", "admin123")["token"]
        org_tok = _login(client, "organizer", "organizer123")["token"]
        coord_tok = _login(client, "coordinator", "coordinator123")["token"]
        vol_tok = _login(client, "volunteer", "volunteer123")["token"]

        # Non-admin roles strictly blocked (403)
        for tok in (org_tok, coord_tok, vol_tok):
            assert client.get("/api/v1/admin/email-outbox", headers=_auth(tok)).status_code == 403
            assert (
                client.post("/api/v1/admin/email-outbox/1/resend", headers=_auth(tok)).status_code
                == 403
            )
        assert (
            client.post("/api/v1/admin/email-outbox/9999/resend", headers=_auth(admin_tok)).status_code
            == 404
        )

        # Hook 3: send_shift_reminders queues reminder_72h and reminder_24h (response stays PII-free)
        rem72 = client.post(
            "/api/v1/shifts/T08/reminders",
            headers=_auth(org_tok),
            json={"kind": "confirmation_72h"},
        )
        assert rem72.status_code == 200, rem72.text
        assert "@" not in rem72.text
        rem24 = client.post(
            "/api/v1/shifts/T08/reminders",
            headers=_auth(org_tok),
            json={"kind": "reminder_24h"},
        )
        assert rem24.status_code == 200, rem24.text

        # Hook 5: create_account & promote_volunteer_to_account (no plaintext password in email!)
        acc_res = client.post(
            "/api/v1/admin/accounts",
            headers=_auth(admin_tok),
            json={
                "username": "mail_target",
                "password": "SuperSecretPassword99",
                "role": "coordinator",
                "display_name": "Mail Target",
                "email": "target.coord@example.com",
            },
        )
        assert acc_res.status_code == 201, acc_res.text
        target_acc_id = acc_res.json()["id"]

        promo = client.post(
            "/api/v1/admin/events/evt_default/volunteers/v_003/promote-account",
            headers=_auth(admin_tok),
        )
        assert promo.status_code == 201, promo.text

        # Hook 4: complaint status update email strictly NEVER leaks reporter_hash or reporter identity
        comp = client.post(
            "/api/v1/complaints",
            headers=_auth(vol_tok),
            json={
                "event_id": "evt_default",
                "target_role": "coordinator",
                "target_account_id": target_acc_id,
                "category": "conduct",
                "body": "Reporting an issue with shift communication timeline.",
            },
        )
        assert comp.status_code == 201, comp.text
        comp_id = comp.json()["id"]
        hash_row = repo._conn.execute(
            "SELECT reporter_hash FROM complaints WHERE id = ?",
            (comp_id,),
        ).fetchone()
        reporter_hash = str(hash_row["reporter_hash"])

        upd = client.patch(
            f"/api/v1/admin/complaints/{comp_id}",
            headers=_auth(admin_tok),
            json={"status": "reviewing", "resolution_note": "Investigating promptly."},
        )
        assert upd.status_code == 200, upd.text

        outbox = client.get("/api/v1/admin/email-outbox?limit=200", headers=_auth(admin_tok))
        assert outbox.status_code == 200, outbox.text
        items = outbox.json()["items"]
        cats = {item["category"] for item in items}
        assert {"reminder_72h", "reminder_24h", "account_created", "complaint_status"} <= cats
        assert all(i["status"] == "outbox" for i in items)

        # Ensure zero plaintext password and zero reporter identity leakage
        full_dump = outbox.text
        assert "SuperSecretPassword99" not in full_dump
        assert reporter_hash not in full_dump
        assert "acc_demo_volunteer" not in full_dump
        assert "Gheorghe Railean" not in "".join(
            i["body"] for i in items if i["category"] == "complaint_status"
        )

        # Mocked SMTP: success -> 'sent', failure -> 'failed' + error_message (never 500)
        sent_messages: list[Any] = []

        class FakeSmtpOk:
            def __init__(self, host: str, port: int, timeout: int = 10) -> None:
                self.host = host
                self.port = port

            def __enter__(self) -> FakeSmtpOk:
                return self

            def __exit__(self, *args: Any) -> None:
                return None

            def starttls(self) -> None:
                return None

            def login(self, user: str, password: str) -> None:
                return None

            def send_message(self, msg: Any) -> None:
                sent_messages.append(msg)

        monkeypatch.setenv("EMAIL_MODE", "smtp")
        monkeypatch.setenv("SMTP_HOST", "smtp.mock.local")
        monkeypatch.setenv("SMTP_PORT", "587")
        monkeypatch.setattr(smtplib, "SMTP", FakeSmtpOk)

        target_email_id = items[0]["id"]
        resend_ok = client.post(
            f"/api/v1/admin/email-outbox/{target_email_id}/resend",
            headers=_auth(admin_tok),
        )
        assert resend_ok.status_code == 200, resend_ok.text
        assert resend_ok.json()["status"] == "sent"
        assert resend_ok.json()["sent_at"] is not None
        assert len(sent_messages) == 1

        class FakeSmtpFail(FakeSmtpOk):
            def send_message(self, msg: Any) -> None:
                raise RuntimeError("SMTP connection refused")

        monkeypatch.setattr(smtplib, "SMTP", FakeSmtpFail)
        resend_fail = client.post(
            f"/api/v1/admin/email-outbox/{target_email_id}/resend",
            headers=_auth(admin_tok),
        )
        assert resend_fail.status_code == 200, resend_fail.text
        assert resend_fail.json()["status"] == "failed"
        assert "SMTP connection refused" in (resend_fail.json()["error_message"] or "")
        email_svc.wait_for_pending(timeout=2.0)
