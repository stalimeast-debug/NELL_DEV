"""Tests for M2 Organizer contour (CRUD, merge, reset, live coverage, auth, stats/export, merge import)."""

from __future__ import annotations

import ast
import csv
import io
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient

from app.dependencies import (
    get_checkin_service,
    get_import_service,
    get_m2_export_stats_service,
    get_m2_import_merge_service,
    get_m2_organizer_service,
    get_schedule_view_service,
    get_scheduler_service,
    get_security_service,
)
from app.m2_organizer.export_stats import ExportStatsService, sanitize_csv_cell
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


@contextmanager
def _wired_client(
    db_path: Path | str = ":memory:",
    *,
    seed_fixtures_if_empty: bool = True,
) -> Iterator[tuple[TestClient, SQLiteRepository, M2OrganizerStore]]:
    repo = SQLiteRepository(db_path=db_path, seed_fixtures_if_empty=seed_fixtures_if_empty)
    security = SecurityService(repo)
    import_svc = ImportService(repo, CsvParser())
    scheduler = SchedulerService(repo)
    checkin = CheckinService(repo)
    schedule_view = ScheduleViewService(repo, scheduler, security)
    org_store = M2OrganizerStore(repo)
    org_svc = M2OrganizerService(org_store, security, scheduler, checkin)
    export_stats = ExportStatsService(org_store, scheduler)
    import_merge = ImportMergeService(org_store, CsvParser())

    app.dependency_overrides[get_security_service] = lambda: security
    app.dependency_overrides[get_import_service] = lambda: import_svc
    app.dependency_overrides[get_scheduler_service] = lambda: scheduler
    app.dependency_overrides[get_checkin_service] = lambda: checkin
    app.dependency_overrides[get_schedule_view_service] = lambda: schedule_view
    app.dependency_overrides[get_m2_organizer_service] = lambda: org_svc
    app.dependency_overrides[get_m2_export_stats_service] = lambda: export_stats
    app.dependency_overrides[get_m2_import_merge_service] = lambda: import_merge

    try:
        yield TestClient(app), repo, org_store
    finally:
        app.dependency_overrides.clear()
        repo.close()


def _login(client: TestClient, username: str, password: str) -> str:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return res.json()["token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_shift_crud_validation_conflicts_and_archive(tmp_path: Path) -> None:
    db_file = tmp_path / "shifts_crud.db"
    with _wired_client(db_file) as (client, repo, org_store):
        org_token = _login(client, "organizer", "organizer123")

        # Create shift (201)
        res = client.post(
            "/api/v1/shifts",
            headers=_auth(org_token),
            json={
                "id": "M01",
                "day": "sat",
                "start_time": "10:00",
                "end_time": "14:00",
                "post_key": "stage",
                "post_name": "Stage Support",
                "min_volunteers": 2,
                "max_volunteers": 4,
            },
        )
        assert res.status_code == 201, res.text
        body = res.json()
        assert body["id"] == "M01"
        assert body["duration_hours"] == 4.0
        assert body["source"] == "manual"
        assert body["is_understaffed_live"] is True

        # Duplicate shift ID -> 409 SHIFT_EXISTS
        dup = client.post(
            "/api/v1/shifts",
            headers=_auth(org_token),
            json={
                "id": "M01",
                "day": "sat",
                "start_time": "10:00",
                "end_time": "14:00",
                "post_name": "Stage",
                "min_volunteers": 1,
                "max_volunteers": 2,
            },
        )
        assert dup.status_code == 409
        assert dup.json()["error"]["code"] == "SHIFT_EXISTS"

        # Validation errors: min > max, start >= end
        bad_cap = client.post(
            "/api/v1/shifts",
            headers=_auth(org_token),
            json={
                "id": "M02",
                "day": "sat",
                "start_time": "10:00",
                "end_time": "12:00",
                "post_name": "Info",
                "min_volunteers": 5,
                "max_volunteers": 2,
            },
        )
        assert bad_cap.status_code == 422
        assert bad_cap.json()["error"]["code"] == "VALIDATION_ERROR"

        bad_time = client.post(
            "/api/v1/shifts",
            headers=_auth(org_token),
            json={
                "id": "M03",
                "day": "sat",
                "start_time": "14:00",
                "end_time": "14:00",
                "post_name": "Info",
                "min_volunteers": 1,
                "max_volunteers": 2,
            },
        )
        assert bad_time.status_code == 422
        assert bad_time.json()["error"]["code"] == "VALIDATION_ERROR"

        # PATCH conflict on pending assignment (T03 has v_006, v_008 pending, Sat 09-13)
        # Moving T03 to Friday makes assigned volunteers lose availability.
        conflict = client.patch(
            "/api/v1/shifts/T03",
            headers=_auth(org_token),
            json={"day": "fri"},
        )
        assert conflict.status_code == 409, conflict.text
        assert conflict.json()["error"]["code"] == "SHIFT_UPDATE_CONFLICT"
        conflicting_ids = conflict.json()["error"]["details"]["conflicting_volunteer_ids"]
        assert "v_006" in conflicting_ids

        # Force unassign cleans pending conflicting rows atomically
        forced = client.patch(
            "/api/v1/shifts/T03",
            headers=_auth(org_token),
            json={"day": "fri", "force_unassign_conflicting": True},
        )
        assert forced.status_code == 200, forced.text
        assert set(conflicting_ids).issubset(set(forced.json()["unassigned_volunteer_ids"]))
        assert forced.json()["assignments"] == []

        # Delete shift without check-ins -> deleted=True
        del_m01 = client.delete("/api/v1/shifts/M01", headers=_auth(org_token))
        assert del_m01.status_code == 200
        assert del_m01.json()["deleted"] is True
        assert repo.get_shift("M01") is None

        # T05 has checked-in volunteers (v_001 present 4.0h, etc.)
        worked_before = sum(a.worked_hours for a in repo.list_assignments(volunteer_id="v_001"))
        assert worked_before == 4.0

        # PATCH time on checked-in shift without recalculate_hours -> 409 HAS_CHECKINS
        patch_checked = client.patch(
            "/api/v1/shifts/T05",
            headers=_auth(org_token),
            json={"end_time": "19:00"},
        )
        assert patch_checked.status_code == 409
        assert patch_checked.json()["error"]["code"] == "HAS_CHECKINS"

        # PATCH duration with recalculate_hours=true recomputes worked_hours (4.0 -> 2.0 for 17-19)
        patch_recalc = client.patch(
            "/api/v1/shifts/T05",
            headers=_auth(org_token),
            json={"end_time": "19:00", "recalculate_hours": True},
        )
        assert patch_recalc.status_code == 200, patch_recalc.text
        v001_asgn = next(
            a for a in patch_recalc.json()["assignments"] if a["volunteer_id"] == "v_001"
        )
        assert v001_asgn["worked_hours"] == 2.0

        # DELETE checked-in shift without archive_if_checked_in -> 409 HAS_CHECKINS
        del_checked = client.delete("/api/v1/shifts/T05", headers=_auth(org_token))
        assert del_checked.status_code == 409
        assert del_checked.json()["error"]["code"] == "HAS_CHECKINS"

        # DELETE with archive_if_checked_in=true archives without losing worked_hours
        arch_res = client.delete(
            "/api/v1/shifts/T05",
            params={"archive_if_checked_in": True},
            headers=_auth(org_token),
        )
        assert arch_res.status_code == 200
        assert arch_res.json()["archived"] is True
        assert arch_res.json()["deleted"] is False
        assert repo.get_shift("T05") is None
        assert org_store.get_shift_record("T05")[1] == 1  # type: ignore[index]
        # Historical worked_hours still intact!
        v001_after = repo.get_assignment("T05", "v_001")
        assert v001_after is not None and v001_after.worked_hours == 2.0


def test_volunteer_crud_minor_flag_merge_and_reset(tmp_path: Path) -> None:
    db_file = tmp_path / "vols_crud.db"
    with _wired_client(db_file) as (client, repo, org_store):
        org_token = _login(client, "organizer", "organizer123")
        coord_token = _login(client, "coordinator", "coordinator123")
        vol_token = _login(client, "volunteer", "volunteer123")

        # Create minor volunteer (age 16)
        create_res = client.post(
            "/api/v1/volunteers",
            headers=_auth(org_token),
            json={
                "full_name": "Elena Minor",
                "preferred_post": "Info-point",
                "notes": ["parent consent"],
                "availability_slots": [
                    {"day": "sat", "start_time": "08:00", "end_time": "18:00"}
                ],
                "pii": {
                    "email": "elena.minor@example.md",
                    "phone": "069888777",
                    "age": 16,
                },
            },
        )
        assert create_res.status_code == 201, create_res.text
        created = create_res.json()
        new_id = created["id"]
        assert created["source"] == "manual"
        assert created["availability_source"] == "manual"
        assert created["availability_status"] == "valid"
        assert created["is_minor"] is True
        assert created["pii"]["phone"] == "+37369888777"

        # is_minor strictly organizer-only (physically omitted for coordinator & volunteer)
        org_list = client.get("/api/v1/volunteers", headers=_auth(org_token)).json()["items"]
        org_elena = next(v for v in org_list if v["id"] == new_id)
        assert org_elena["is_minor"] is True

        coord_res = client.get("/api/v1/volunteers", headers=_auth(coord_token))
        assert coord_res.status_code == 200
        for forbidden in ('"pii"', '"is_minor"', "elena.minor@example.md", "+37369888777"):
            assert forbidden not in coord_res.text

        vol_own = client.get("/api/v1/volunteers/v_001", headers=_auth(vol_token))
        assert vol_own.status_code == 200
        assert "is_minor" not in vol_own.json()
        assert "pii" not in vol_own.json()

        # Duplicate contact check -> 409 DUPLICATE_CONTACT
        dup_res = client.post(
            "/api/v1/volunteers",
            headers=_auth(org_token),
            json={
                "full_name": "Elena Dup",
                "pii": {"email": "ELENA.MINOR@example.md"},
            },
        )
        assert dup_res.status_code == 409
        assert dup_res.json()["error"]["code"] == "DUPLICATE_CONTACT"
        assert dup_res.json()["error"]["details"]["existing_volunteer_id"] == new_id

        # allow_duplicate=true permits family shared phone/email
        allow_res = client.post(
            "/api/v1/volunteers",
            headers=_auth(org_token),
            json={
                "full_name": "Elena Brother",
                "availability_slots": [
                    {"day": "sun", "start_time": "08:00", "end_time": "18:00"}
                ],
                "pii": {"phone": "+37369888777", "age": 20},
                "allow_duplicate": True,
            },
        )
        assert allow_res.status_code == 201
        brother_id = allow_res.json()["id"]
        assert allow_res.json()["is_minor"] is False

        # Assign Elena to T03 (Sat 09-13), then try narrowing availability -> 409 ACTIVE_SHIFT_CONFLICT
        assign_res = client.post(
            "/api/v1/shifts/T03/assignments",
            headers=_auth(org_token),
            json={"volunteer_id": new_id},
        )
        assert assign_res.status_code == 201

        narrow_res = client.patch(
            f"/api/v1/volunteers/{new_id}",
            headers=_auth(org_token),
            json={
                "availability_slots": [
                    {"day": "sun", "start_time": "09:00", "end_time": "12:00"}
                ]
            },
        )
        assert narrow_res.status_code == 409
        assert narrow_res.json()["error"]["code"] == "ACTIVE_SHIFT_CONFLICT"
        assert narrow_res.json()["error"]["details"]["shift_ids"] == ["T03"]

        # Force unassign removes pending T03 and updates slots + availability_source='manual'
        force_narrow = client.patch(
            f"/api/v1/volunteers/{new_id}",
            headers=_auth(org_token),
            json={
                "availability_slots": [
                    {"day": "sun", "start_time": "09:00", "end_time": "18:00"}
                ],
                "force_unassign_conflicting": True,
            },
        )
        assert force_narrow.status_code == 200
        assert force_narrow.json()["assigned_shift_ids"] == []
        assert force_narrow.json()["availability_status"] == "valid"

        # Manual merge: assign Elena to T11 (Sun 13-17), Brother to T13 (Sun 13-17) -> overlap conflict
        assert (
            client.post(
                "/api/v1/shifts/T11/assignments",
                headers=_auth(org_token),
                json={"volunteer_id": new_id},
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/v1/shifts/T13/assignments",
                headers=_auth(org_token),
                json={"volunteer_id": brother_id},
            ).status_code
            == 201
        )
        overlap_merge = client.post(
            "/api/v1/volunteers/merge",
            headers=_auth(org_token),
            json={"primary_id": new_id, "secondary_id": brother_id},
        )
        assert overlap_merge.status_code == 409
        assert overlap_merge.json()["error"]["code"] == "MERGE_OVERLAP_CONFLICT"

        # Move Brother to non-overlapping shift T09 (Sun 09-13) and merge cleanly
        assert (
            client.delete(
                f"/api/v1/shifts/T13/assignments/{brother_id}",
                headers=_auth(org_token),
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/shifts/T09/assignments",
                headers=_auth(org_token),
                json={"volunteer_id": brother_id},
            ).status_code
            == 201
        )
        merged = client.post(
            "/api/v1/volunteers/merge",
            headers=_auth(org_token),
            json={"primary_id": new_id, "secondary_id": brother_id},
        )
        assert merged.status_code == 200, merged.text
        assert merged.json()["merged_secondary_id"] == brother_id
        assert merged.json()["transferred_assignments"] == 1
        assert set(merged.json()["primary"]["assigned_shift_ids"]) == {"T09", "T11"}
        assert repo.get_volunteer(brother_id) is None

        # Delete volunteer with check-in (v_001) -> 409 HAS_CHECKINS, then archive_if_checked_in=true
        del_v1 = client.delete("/api/v1/volunteers/v_001", headers=_auth(org_token))
        assert del_v1.status_code == 409
        assert del_v1.json()["error"]["code"] == "HAS_CHECKINS"

        arch_v1 = client.delete(
            "/api/v1/volunteers/v_001",
            params={"archive_if_checked_in": True},
            headers=_auth(org_token),
        )
        assert arch_v1.status_code == 200
        assert arch_v1.json()["archived"] is True
        assert repo.get_volunteer("v_001") is None
        assert org_store.get_volunteer("v_001", include_archived=True) is not None
        assert sum(a.worked_hours for a in repo.list_assignments(volunteer_id="v_001")) == 4.0

        # Event reset: confirm=false -> 422 CONFIRMATION_REQUIRED
        bad_reset = client.post(
            "/api/v1/event/reset",
            headers=_auth(org_token),
            json={"confirm": False},
        )
        assert bad_reset.status_code == 422
        assert bad_reset.json()["error"]["code"] == "CONFIRMATION_REQUIRED"

        # Event reset: confirm=true clears data and preserves active organizer session token
        ok_reset = client.post(
            "/api/v1/event/reset",
            headers=_auth(org_token),
            json={"confirm": True, "mode": "empty"},
        )
        assert ok_reset.status_code == 200
        assert ok_reset.json() == {
            "reset": True,
            "mode": "empty",
            "shifts_count": 0,
            "volunteers_count": 0,
        }
        me_after = client.get("/api/v1/auth/me", headers=_auth(org_token))
        assert me_after.status_code == 200
        assert me_after.json()["role"] == "organizer"


def test_live_coverage_checkin_freeze_and_action_required(tmp_path: Path) -> None:
    db_file = tmp_path / "live_freeze.db"
    with _wired_client(db_file) as (client, repo, org_store):
        org_token = _login(client, "organizer", "organizer123")
        coord_token = _login(client, "coordinator", "coordinator123")

        # T05 has min=4, max=6, assigned=6 with v_004 already absent (active=5).
        # Mark v_001 and v_002 absent too -> absent_count=3, active_count=3 < min=4 -> is_understaffed_live=True
        # while M1 coverage_status stays "full".
        for vid in ("v_001", "v_002"):
            r = client.put(
                f"/api/v1/shifts/T05/assignments/{vid}/checkin",
                headers=_auth(coord_token),
                json={"checkin_status": "absent"},
            )
            assert r.status_code == 200, r.text

        shifts_res = client.get("/api/v1/shifts", headers=_auth(org_token)).json()["items"]
        t05_shift = next(s for s in shifts_res if s["id"] == "T05")
        assert t05_shift["coverage_status"] == "full"
        assert t05_shift["assigned_count"] == 6
        assert t05_shift["absent_count"] == 3
        assert t05_shift["active_count"] == 3
        assert t05_shift["is_understaffed_live"] is True

        pub_shifts = client.get("/api/v1/public/schedule").json()["shifts"]
        t05_pub = next(s for s in pub_shifts if s["id"] == "T05")
        assert t05_pub["absent_count"] == 3
        assert t05_pub["active_count"] == 3
        assert t05_pub["is_understaffed_live"] is True

        # Check-in freeze on auto_assign(reset_existing=True):
        # All 5 non-pending check-ins on T05 (v_001, v_002, v_003, v_004, v_005) stay preserved,
        # while pending assignments elsewhere are replaced.
        auto_res = client.post(
            "/api/v1/shifts/auto-assign",
            headers=_auth(org_token),
            json={"reset_existing": True},
        )
        assert auto_res.status_code == 200, auto_res.text

        t05_after = repo.list_assignments(shift_id="T05")
        assert len(t05_after) <= 6
        frozen_map = {a.volunteer_id: a.checkin_status.value for a in t05_after}
        assert frozen_map["v_001"] == "absent"
        assert frozen_map["v_002"] == "absent"
        assert frozen_map["v_003"] == "present"
        assert frozen_map["v_004"] == "absent"
        assert frozen_map["v_005"] == "present"

        # No overlap introduced with frozen T05 (Sat 17-21) vs T07 (Sat 17-21)
        t07_vols = {a.volunteer_id for a in repo.list_assignments(shift_id="T07")}
        assert t07_vols.isdisjoint({"v_001", "v_002", "v_003", "v_004", "v_005"})

        # Action Required flow: list unknown -> PATCH slots -> promoted to valid & availability_source='manual'
        unk = client.get(
            "/api/v1/volunteers",
            params={"availability_status": "unknown"},
            headers=_auth(org_token),
        ).json()["items"]
        assert any(v["id"] == "v_013" for v in unk)

        promoted = client.patch(
            "/api/v1/volunteers/v_013",
            headers=_auth(org_token),
            json={
                "availability_slots": [
                    {"day": "sun", "start_time": "16:00", "end_time": "21:00"}
                ]
            },
        )
        assert promoted.status_code == 200
        assert promoted.json()["availability_status"] == "valid"
        rec = next(
            r for r in org_store.list_volunteer_records(include_archived=False) if r[0].id == "v_013"
        )
        assert rec[3] == "manual"


def test_claimable_profile_volunteer_login_demo_fallback_and_zero_pii(tmp_path: Path) -> None:
    db_file = tmp_path / "claimable.db"
    with _wired_client(db_file) as (client, repo, _org_store):
        org_token = _login(client, "organizer", "organizer123")

        # Unique login via primary email, secondary all_emails, and phone variants
        r_email = client.post(
            "/api/v1/auth/volunteer-login",
            json={"identifier": "  EUGEN.CUCU@gmail.com  "},
        )
        assert r_email.status_code == 200, r_email.text
        assert r_email.json()["user"]["role"] == "volunteer"
        assert r_email.json()["user"]["volunteer_id"] == "v_002"

        r_alt = client.post(
            "/api/v1/auth/volunteer-login",
            json={"identifier": "eugen.cucu2008@mail.md"},
        )
        assert r_alt.status_code == 200
        assert r_alt.json()["user"]["volunteer_id"] == "v_002"

        r_phone = client.post(
            "/api/v1/auth/volunteer-login",
            json={"identifier": "069 100 002"},
        )
        assert r_phone.status_code == 200
        assert r_phone.json()["user"]["volunteer_id"] == "v_002"

        # Token works against /api/v1/volunteer/my-schedule
        my_sched = client.get(
            "/api/v1/volunteer/my-schedule",
            headers=_auth(r_email.json()["token"]),
        )
        assert my_sched.status_code == 200
        assert my_sched.json()["volunteer_id"] == "v_002"

        # Add a second volunteer sharing the same phone (ambiguous family phone)
        dup_phone = client.post(
            "/api/v1/volunteers",
            headers=_auth(org_token),
            json={
                "full_name": "Shared Phone Family",
                "pii": {"phone": "+37369100002", "age": 22},
                "allow_duplicate": True,
            },
        )
        assert dup_phone.status_code == 201

        # Uniform 401 INVALID_CREDENTIALS for unknown email and ambiguous shared phone
        err_unknown = client.post(
            "/api/v1/auth/volunteer-login",
            json={"identifier": "nobody@example.md"},
        )
        err_ambig = client.post(
            "/api/v1/auth/volunteer-login",
            json={"identifier": "+37369100002"},
        )
        assert err_unknown.status_code == 401
        assert err_ambig.status_code == 401
        assert err_unknown.json() == err_ambig.json()
        assert err_unknown.json()["error"]["code"] == "INVALID_CREDENTIALS"

        # demo-volunteers capped at 25 and zero PII keys
        for i in range(10):
            client.post(
                "/api/v1/volunteers",
                headers=_auth(org_token),
                json={
                    "full_name": f"Extra Volunteer {i}",
                    "pii": {"email": f"extra{i}@example.md", "phone": f"+3736950000{i}", "age": 20},
                },
            )
        demo_res = client.get("/api/v1/auth/demo-volunteers")
        assert demo_res.status_code == 200
        demo_items = demo_res.json()["items"]
        assert len(demo_items) == 25
        for item in demo_items:
            assert set(item.keys()) == {"id", "full_name"}
        for forbidden in ('"pii"', '"email"', '"phone"', '"age"', '"is_minor"', "@", "+373"):
            assert forbidden not in demo_res.text

        # Demo volunteer fallback when v_001 is absent (e.g. archived or replaced by import)
        arch = client.delete(
            "/api/v1/volunteers/v_001",
            params={"archive_if_checked_in": True},
            headers=_auth(org_token),
        )
        assert arch.status_code == 200
        fallback_login = client.post(
            "/api/v1/auth/login",
            json={"username": "volunteer", "password": "volunteer123"},
        )
        assert fallback_login.status_code == 200
        fb_user = fallback_login.json()["user"]
        assert fb_user["volunteer_id"] == "v_002"
        fb_sched = client.get(
            "/api/v1/volunteer/my-schedule",
            headers=_auth(fallback_login.json()["token"]),
        )
        assert fb_sched.status_code == 200
        assert fb_sched.json()["volunteer_id"] == "v_002"


def test_stats_overview_and_safe_csv_exports(tmp_path: Path) -> None:
    db_file = tmp_path / "stats_export.db"
    with _wired_client(db_file) as (client, _repo, _org_store):
        org_token = _login(client, "organizer", "organizer123")
        coord_token = _login(client, "coordinator", "coordinator123")
        vol_token = _login(client, "volunteer", "volunteer123")

        # Create formula-injection test volunteer and assign to T01 (Sat 09-13)
        inj = client.post(
            "/api/v1/volunteers",
            headers=_auth(org_token),
            json={
                "full_name": "=HYPERLINK(\"http://evil\")",
                "availability_slots": [
                    {"day": "sat", "start_time": "08:00", "end_time": "22:00"},
                    {"day": "sun", "start_time": "08:00", "end_time": "22:00"},
                ],
                "pii": {"email": "safe@example.md", "phone": "+37369123456", "age": 25},
            },
        )
        assert inj.status_code == 201
        inj_id = inj.json()["id"]
        assert (
            client.post(
                "/api/v1/shifts/T01/assignments",
                headers=_auth(org_token),
                json={"volunteer_id": inj_id},
            ).status_code
            == 201
        )
        # Assign to 2 more non-overlapping shifts so overloaded_volunteers >= 1 (3 shifts)
        assert (
            client.post(
                "/api/v1/shifts/T03/assignments",
                headers=_auth(org_token),
                json={"volunteer_id": inj_id},
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/v1/shifts/T08/assignments",
                headers=_auth(org_token),
                json={"volunteer_id": inj_id},
            ).status_code
            == 201
        )

        # Stats overview (organizer only)
        stats_res = client.get("/api/v1/stats/overview", headers=_auth(org_token))
        assert stats_res.status_code == 200, stats_res.text
        stats = stats_res.json()
        assert stats["total_shifts"] == 14
        assert stats["covered_shifts"] == 4
        assert stats["uncovered_shifts"] == 10
        assert stats["total_volunteers"] == 21
        assert stats["action_required_volunteers"] == 3  # v_013, v_014, v_015
        assert stats["overloaded_volunteers"] >= 1
        assert stats["attendance_breakdown"]["present"] == 3
        assert stats["attendance_breakdown"]["late"] == 1
        assert stats["attendance_breakdown"]["absent"] == 1
        assert stats["total_worked_hours"] == 15.75
        assert len(stats["coverage_by_post"]) == 4

        # Formula injection unit checks
        assert sanitize_csv_cell("+37369123456") == "+37369123456"
        assert sanitize_csv_cell("=SUM(A1:A2)") == "'=SUM(A1:A2)"
        assert sanitize_csv_cell("+cmd|'/c calc'!A0") == "'+cmd|'/c calc'!A0"
        assert sanitize_csv_cell("-1+1") == "'-1+1"
        assert sanitize_csv_cell("@SUM(1,2)") == "'@SUM(1,2)"

        # timesheet.csv: organizer gets UTF-8 BOM + exact columns + safe phone + neutralized formula
        ts_res = client.get("/api/v1/export/timesheet.csv", headers=_auth(org_token))
        assert ts_res.status_code == 200
        assert ts_res.headers["content-type"].startswith("text/csv")
        assert 'filename="timesheet.csv"' in ts_res.headers["content-disposition"]
        assert ts_res.content.startswith(b"\xef\xbb\xbf")
        ts_rows = list(csv.reader(io.StringIO(ts_res.content.decode("utf-8-sig"))))
        assert ts_rows[0] == [
            "volunteer_id",
            "full_name",
            "email",
            "phone",
            "age",
            "shift_id",
            "day",
            "start_time",
            "end_time",
            "post_name",
            "checkin_status",
            "late_minutes",
            "worked_hours",
        ]
        inj_row = next(r for r in ts_rows[1:] if r[0] == inj_id)
        assert inj_row[1].startswith("'=HYPERLINK")
        assert inj_row[3] == "+37369123456"

        # timesheet.csv and stats/overview forbidden for coordinator & volunteer
        for tok in (coord_token, vol_token):
            assert client.get("/api/v1/stats/overview", headers=_auth(tok)).status_code == 403
            assert client.get("/api/v1/export/timesheet.csv", headers=_auth(tok)).status_code == 403

        # schedule.csv: public, UTF-8 BOM, zero PII
        sc_res = client.get("/api/v1/export/schedule.csv")
        assert sc_res.status_code == 200
        assert sc_res.headers["content-type"].startswith("text/csv")
        assert 'filename="schedule.csv"' in sc_res.headers["content-disposition"]
        assert sc_res.content.startswith(b"\xef\xbb\xbf")
        sc_text = sc_res.content.decode("utf-8-sig")
        sc_rows = list(csv.reader(io.StringIO(sc_text)))
        assert sc_rows[0] == [
            "shift_id",
            "day",
            "day_label",
            "start_time",
            "end_time",
            "post_name",
            "assigned_count",
            "min_volunteers",
            "max_volunteers",
            "active_count",
            "coverage_status",
            "volunteers",
        ]
        assert len(sc_rows) == 15  # header + 14 shifts
        for forbidden in ("@", "+373", "is_minor", "pii"):
            assert forbidden not in sc_text
        assert "age" not in sc_rows[0]


def test_import_merge_shifts_preview_resolve_apply_and_stale(tmp_path: Path) -> None:
    db_file = tmp_path / "merge_shifts.db"
    with _wired_client(db_file) as (client, repo, org_store):
        org_token = _login(client, "organizer", "organizer123")

        # Malformed CSV -> 400 INVALID_CSV
        bad = client.post(
            "/api/v1/import/shifts/preview",
            headers=_auth(org_token),
            data={"mode": "merge"},
            files={"file": ("bad.csv", b"", "text/csv")},
        )
        assert bad.status_code == 400
        assert bad.json()["error"]["code"] == "INVALID_CSV"

        # Preview with 1 addition (T99), 1 conflict (T01 max changed), 1 conflict (T02 min changed)
        shifts_csv = (
            "ID,Zi,Start,End,Post,Minim,Maxim\n"
            "T01,Sâmbătă,09:00,13:00,Înregistrare,6,12\n"
            "T02,Sâmbătă,09:00,13:00,Logistică,5,9\n"
            "T99,Duminică,10:00,14:00,Info-point,2,4\n"
        ).encode("utf-8")
        prev_res = client.post(
            "/api/v1/import/shifts/preview",
            headers=_auth(org_token),
            data={"mode": "merge"},
            files={"file": ("shifts.csv", shifts_csv, "text/csv")},
        )
        assert prev_res.status_code == 200, prev_res.text
        prev = prev_res.json()
        assert prev["summary"]["additions_count"] == 1
        assert prev["summary"]["conflicts_count"] == 2
        assert prev["conflicts_truncated"] is False
        assert repo.get_shift("T99") is None  # preview must NOT mutate DB

        # Unknown preview_id -> 404 PREVIEW_NOT_FOUND
        missing = client.post(
            "/api/v1/import/shifts/apply",
            headers=_auth(org_token),
            json={"preview_id": "prev_s_doesnotexist", "resolutions": {}},
        )
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "PREVIEW_NOT_FOUND"

        # Mutate DB after preview -> 409 STALE_PREVIEW without partial write
        assert (
            client.post(
                "/api/v1/shifts",
                headers=_auth(org_token),
                json={
                    "id": "M99",
                    "day": "fri",
                    "start_time": "18:00",
                    "end_time": "20:00",
                    "post_name": "Setup",
                    "min_volunteers": 1,
                    "max_volunteers": 2,
                },
            ).status_code
            == 201
        )
        stale = client.post(
            "/api/v1/import/shifts/apply",
            headers=_auth(org_token),
            json={"preview_id": prev["preview_id"], "resolutions": {"T01": "overwrite"}},
        )
        assert stale.status_code == 409
        assert stale.json()["error"]["code"] == "STALE_PREVIEW"
        assert "refreshed_summary" in stale.json()["error"]["details"]
        assert repo.get_shift("T99") is None  # no partial write!
        assert repo.get_shift("T01").max_volunteers == 10  # type: ignore[union-attr]

        # Fresh preview -> apply with T01=overwrite, T02=skip
        prev2 = client.post(
            "/api/v1/import/shifts/preview",
            headers=_auth(org_token),
            data={"mode": "merge"},
            files={"file": ("shifts.csv", shifts_csv, "text/csv")},
        ).json()
        applied = client.post(
            "/api/v1/import/shifts/apply",
            headers=_auth(org_token),
            json={
                "preview_id": prev2["preview_id"],
                "resolutions": {"T01": "overwrite", "T02": "skip"},
            },
        )
        assert applied.status_code == 200, applied.text
        assert applied.json()["applied"] == 2  # T99 + T01
        assert applied.json()["skipped"] == 1  # T02
        assert repo.get_shift("T99") is not None
        assert repo.get_shift("T01").max_volunteers == 12  # type: ignore[union-attr]
        assert repo.get_shift("T02").min_volunteers == 4  # type: ignore[union-attr]

        # Re-applying consumed preview -> 404
        reused = client.post(
            "/api/v1/import/shifts/apply",
            headers=_auth(org_token),
            json={"preview_id": prev2["preview_id"], "resolutions": {}},
        )
        assert reused.status_code == 404

        # Expired preview -> 410 PREVIEW_EXPIRED
        past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        with org_store.transaction():
            org_store.save_preview(
                preview_id="prev_s_expired",
                kind="shifts",
                db_version=org_store.compute_db_version(),
                payload={"mode": "merge", "shifts": [], "warnings": []},
                created_at=past,
                expires_at=past,
            )
        # Re-insert directly so opportunistic purge on save doesn't drop it
        with org_store.transaction():
            org_store._conn.execute(
                "INSERT INTO import_previews (preview_id, kind, db_version, payload_json, created_at, expires_at) "
                "VALUES (?, 'shifts', ?, '{}', ?, ?)",
                ("prev_s_expired2", org_store.compute_db_version(), past, past),
            )
        expired = client.post(
            "/api/v1/import/shifts/apply",
            headers=_auth(org_token),
            json={"preview_id": "prev_s_expired2", "resolutions": {}},
        )
        assert expired.status_code == 410
        assert expired.json()["error"]["code"] == "PREVIEW_EXPIRED"


def test_import_merge_volunteers_all_resolutions_manual_preserve_and_split(tmp_path: Path) -> None:
    db_file = tmp_path / "merge_vols.db"
    with _wired_client(db_file) as (client, repo, org_store):
        org_token = _login(client, "organizer", "organizer123")

        # Promote v_013 to manual availability (must stay protected under merge_fields & skip)
        p_res = client.patch(
            "/api/v1/volunteers/v_013",
            headers=_auth(org_token),
            json={
                "availability_slots": [
                    {"day": "sat", "start_time": "08:00", "end_time": "14:00"}
                ],
                "notes": ["manual note"],
            },
        )
        assert p_res.status_code == 200

        # Ensure v_001 check-in on T05 stays intact across merge
        assert repo.get_assignment("T05", "v_001").worked_hours == 4.0  # type: ignore[union-attr]

        # Build CSV covering:
        # - v_001 (merge_fields): new note + different post
        # - v_002 (skip): should remain untouched
        # - v_003 (overwrite): replaces availability
        # - v_004 (create_new): creates duplicate row leaving v_004 untouched
        # - v_013 (merge_fields): manual availability MUST be preserved, note merged
        # - Family pair sharing phone +37369999000 -> merged_groups -> split_group_ids
        vols_csv = (
            "Nume complet,Email,Telefon,Vârsta,Disponibilitate,Post preferat,Observații\n"
            "Gheorghe Railean,gheorghe.railean@gmail.com,+37369100001,28,ambele zile,Logistică,new note v1\n"
            "Eugen Cucu,eugen.cucu@gmail.com,+37369100002,16,sâmbătă,Logistică,should skip\n"
            "Ana Popescu,ana.popescu@gmail.com,+37369100003,22,duminică,Info-point,overwritten\n"
            "Maria Ciobanu,maria.ciobanu@gmail.com,+37369100004,25,sâmbătă,Info-point,clone row\n"
            "Sergiu Melnic,sergiu.melnic@gmail.com,+37369100013,33,duminică,Logistică,csv note v13\n"
            "Ion Family,ion.fam@example.md,+37369999000,24,sâmbătă,Info-point,brother\n"
            "Ana Family,ana.fam@example.md,+37369999000,22,duminică,Logistică,sister\n"
        ).encode("utf-8")

        prev_res = client.post(
            "/api/v1/import/volunteers/preview",
            headers=_auth(org_token),
            data={"mode": "merge"},
            files={"file": ("volunteers.csv", vols_csv, "text/csv")},
        )
        assert prev_res.status_code == 200, prev_res.text
        prev = prev_res.json()
        assert len(prev["merged_groups"]) == 1
        fam_group_id = prev["merged_groups"][0]["group_id"]
        assert prev["merged_groups"][0]["row_count"] == 2
        assert len(repo.list_volunteers()) == 20  # preview must NOT mutate DB

        apply_res = client.post(
            "/api/v1/import/volunteers/apply",
            headers=_auth(org_token),
            json={
                "preview_id": prev["preview_id"],
                "resolutions": {
                    "v_001": "merge_fields",
                    "v_002": "skip",
                    "v_003": "overwrite",
                    "v_004": "create_new",
                    "v_013": "merge_fields",
                },
                "split_group_ids": [fam_group_id],
            },
        )
        assert apply_res.status_code == 200, apply_res.text
        # Started with 20 + 1 (create_new for v_004) + 2 (split family pair) = 23
        assert apply_res.json()["volunteers_count"] == 23

        # v_001 keeps ID, check-in, and merges new note
        v1 = repo.get_volunteer("v_001")
        assert v1 is not None and "new note v1" in v1.notes
        assert repo.get_assignment("T05", "v_001").worked_hours == 4.0  # type: ignore[union-attr]

        # v_002 skipped -> keeps original notes
        v2 = repo.get_volunteer("v_002")
        assert v2 is not None and "should skip" not in v2.notes

        # v_003 overwritten -> availability switched to duminică while keeping v_003 assignment on T05
        v3 = repo.get_volunteer("v_003")
        assert v3 is not None and v3.availability_raw == "duminică"
        assert repo.get_assignment("T05", "v_003") is not None

        # v_013 merge_fields preserves manual availability slots & source='manual' while merging note!
        v13 = repo.get_volunteer("v_013")
        assert v13 is not None
        assert "manual note" in v13.notes and "csv note v13" in v13.notes
        assert len(v13.availability_slots) == 1
        assert v13.availability_slots[0].day.value == "sat"
        v13_rec = next(
            r for r in org_store.list_volunteer_records(include_archived=False) if r[0].id == "v_013"
        )
        assert v13_rec[3] == "manual"

        # Split family rows exist as two distinct volunteers sharing phone +37369999000
        fam_vols = [
            v for v in repo.list_volunteers() if v.pii and v.pii.phone == "+37369999000"
        ]
        assert {v.full_name for v in fam_vols} == {"Ion Family", "Ana Family"}


def test_preview_conflict_truncation_rbac_ast_and_performance(tmp_path: Path) -> None:
    db_file = tmp_path / "perf_rbac.db"
    with _wired_client(db_file) as (client, _repo, _org_store):
        org_token = _login(client, "organizer", "organizer123")
        coord_token = _login(client, "coordinator", "coordinator123")
        vol_token = _login(client, "volunteer", "volunteer123")

        # RBAC: coordinator and volunteer get 403 on every organizer-only M2 endpoint
        org_only_calls = [
            ("POST", "/api/v1/shifts", {"json": {"id": "X1", "day": "sat", "start_time": "09:00", "end_time": "11:00", "post_name": "Info", "min_volunteers": 1, "max_volunteers": 2}}),
            ("PATCH", "/api/v1/shifts/T01", {"json": {"min_volunteers": 1}}),
            ("DELETE", "/api/v1/shifts/T01", {}),
            ("POST", "/api/v1/volunteers", {"json": {"full_name": "No Access"}}),
            ("PATCH", "/api/v1/volunteers/v_001", {"json": {"full_name": "Nope"}}),
            ("DELETE", "/api/v1/volunteers/v_001", {}),
            ("POST", "/api/v1/volunteers/merge", {"json": {"primary_id": "v_001", "secondary_id": "v_002"}}),
            ("POST", "/api/v1/event/reset", {"json": {"confirm": True}}),
            ("GET", "/api/v1/stats/overview", {}),
            ("GET", "/api/v1/export/timesheet.csv", {}),
            ("POST", "/api/v1/import/shifts/preview", {"files": {"file": ("s.csv", b"ID,Zi,Start,End,Post\n", "text/csv")}}),
            ("POST", "/api/v1/import/shifts/apply", {"json": {"preview_id": "x"}}),
            ("POST", "/api/v1/import/volunteers/preview", {"files": {"file": ("v.csv", b"Nume,Email,Disponibilitate\n", "text/csv")}}),
            ("POST", "/api/v1/import/volunteers/apply", {"json": {"preview_id": "x"}}),
        ]
        for tok in (coord_token, vol_token):
            for method, path, kwargs in org_only_calls:
                res = client.request(method, path, headers=_auth(tok), **kwargs)
                assert res.status_code == 403, f"{method} {path} returned {res.status_code}"
                assert res.json()["error"]["code"] == "FORBIDDEN"

        # Conflict truncation > 200 on shifts preview
        existing_lines = ["ID,Zi,Start,End,Post,Minim,Maxim"]
        incoming_lines = ["ID,Zi,Start,End,Post,Minim,Maxim"]
        for i in range(205):
            existing_lines.append(f"C{i:03d},Sâmbătă,09:00,13:00,Info,1,2")
            incoming_lines.append(f"C{i:03d},Sâmbătă,09:00,13:00,Info,1,5")
        assert (
            client.post(
                "/api/v1/import/shifts",
                headers=_auth(org_token),
                files={"file": ("e.csv", "\n".join(existing_lines).encode("utf-8"), "text/csv")},
            ).status_code
            == 200
        )
        trunc_prev = client.post(
            "/api/v1/import/shifts/preview",
            headers=_auth(org_token),
            data={"mode": "merge"},
            files={"file": ("i.csv", "\n".join(incoming_lines).encode("utf-8"), "text/csv")},
        )
        assert trunc_prev.status_code == 200
        tb = trunc_prev.json()
        assert tb["conflicts_total"] == 205
        assert tb["conflicts_truncated"] is True
        assert len(tb["conflicts"]) == 200

        # Performance target (< 1.0 s) on 14-shift / 120-volunteer dataset
        perf_shifts = ["ID,Zi,Start,End,Post,Minim,Maxim"] + [
            f"P{i:02d},{'Sâmbătă' if i < 7 else 'Duminică'},09:00,13:00,Info,2,6"
            for i in range(14)
        ]
        perf_vols = ["Nume complet,Email,Telefon,Vârsta,Disponibilitate,Post preferat"] + [
            f"Volunteer {i},vol{i}@example.md,+3736900{i:04d},25,ambele zile,Info"
            for i in range(120)
        ]
        assert (
            client.post(
                "/api/v1/import/shifts",
                headers=_auth(org_token),
                files={"file": ("ps.csv", "\n".join(perf_shifts).encode("utf-8"), "text/csv")},
            ).status_code
            == 200
        )
        vols_csv_bytes = "\n".join(perf_vols).encode("utf-8")
        assert (
            client.post(
                "/api/v1/import/volunteers",
                headers=_auth(org_token),
                files={"file": ("pv.csv", vols_csv_bytes, "text/csv")},
            ).status_code
            == 200
        )

        t0 = time.perf_counter()
        pv = client.post(
            "/api/v1/import/volunteers/preview",
            headers=_auth(org_token),
            data={"mode": "merge"},
            files={"file": ("pv.csv", vols_csv_bytes, "text/csv")},
        )
        elapsed_preview = time.perf_counter() - t0
        assert pv.status_code == 200
        assert elapsed_preview < 1.0, f"preview took {elapsed_preview:.3f}s"

        t1 = time.perf_counter()
        st = client.get("/api/v1/stats/overview", headers=_auth(org_token))
        elapsed_stats = time.perf_counter() - t1
        assert st.status_code == 200
        assert elapsed_stats < 1.0, f"stats/overview took {elapsed_stats:.3f}s"

    # AST boundary checks on m2_organizer package & router
    app_dir = Path(__file__).resolve().parent.parent / "app"
    for py_file in (app_dir / "m2_organizer").rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".", 1)[0] not in {"fastapi", "starlette"}
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".", 1)[0] not in {"fastapi", "starlette"}

    router_file = app_dir / "routers" / "m2_organizer.py"
    rtree = ast.parse(router_file.read_text(encoding="utf-8"), filename=str(router_file))
    for node in ast.walk(rtree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("app.repositories")
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert not node.module.startswith("app.repositories")




