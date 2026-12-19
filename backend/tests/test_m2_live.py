"""Tests for M2 Live contour (Quick Swap, TOCTOU signup, drop, availability, walk-in, notifications)."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from fastapi.testclient import TestClient

from app.dependencies import (
    get_checkin_service,
    get_import_service,
    get_m2_live_service,
    get_schedule_view_service,
    get_scheduler_service,
    get_security_service,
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


@contextmanager
def _wired_client(
    db_path: Path | str = ":memory:",
    *,
    seed_fixtures_if_empty: bool = True,
) -> Iterator[tuple[TestClient, SQLiteRepository, M2LiveStore]]:
    repo = SQLiteRepository(db_path=db_path, seed_fixtures_if_empty=seed_fixtures_if_empty)
    security = SecurityService(repo)
    import_svc = ImportService(repo, CsvParser())
    scheduler = SchedulerService(repo)
    checkin = CheckinService(repo)
    schedule_view = ScheduleViewService(repo, scheduler, security)
    live_store = M2LiveStore(repo)
    live_svc = M2LiveService(live_store, scheduler)

    app.dependency_overrides[get_security_service] = lambda: security
    app.dependency_overrides[get_import_service] = lambda: import_svc
    app.dependency_overrides[get_scheduler_service] = lambda: scheduler
    app.dependency_overrides[get_checkin_service] = lambda: checkin
    app.dependency_overrides[get_schedule_view_service] = lambda: schedule_view
    app.dependency_overrides[get_m2_live_service] = lambda: live_svc

    try:
        yield TestClient(app), repo, live_store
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


def _assert_zero_pii(text: str) -> None:
    for forbidden in ('"pii"', "@", "+373", '"age"', '"is_minor"', '"email"', '"phone"'):
        assert forbidden not in text, f"PII leak token {forbidden!r} found in response: {text}"


def test_swap_candidates_pii_free_and_atomic_swap_with_rollback(tmp_path: Path) -> None:
    db_file = tmp_path / "swap.db"
    with _wired_client(db_file) as (client, repo, live_store):
        org_token = _login(client, "organizer", "organizer123")
        coord_token = _login(client, "coordinator", "coordinator123")
        vol_token = _login(client, "volunteer", "volunteer123")

        # Volunteer forbidden on swap endpoints
        assert (
            client.get("/api/v1/shifts/T05/swap-candidates", headers=_auth(vol_token)).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/shifts/T05/swap",
                headers=_auth(vol_token),
                json={"out_volunteer_id": "v_004", "in_volunteer_id": "v_008"},
            ).status_code
            == 403
        )

        # Both coordinator and organizer receive strictly PII-free swap-candidates
        for tok in (coord_token, org_token):
            res = client.get("/api/v1/shifts/T05/swap-candidates", headers=_auth(tok))
            assert res.status_code == 200, res.text
            _assert_zero_pii(res.text)
            body = res.json()
            assert body["shift_id"] == "T05"
            assert body["items"]
            for item in body["items"]:
                assert set(item.keys()) == {
                    "id",
                    "full_name",
                    "preferred_post",
                    "matches_preferred_post",
                    "current_shifts_count",
                }
            # Verify sort order: (not matches_preferred_post, current_shifts_count, id)
            keys = [
                (not i["matches_preferred_post"], i["current_shifts_count"], i["id"])
                for i in body["items"]
            ]
            assert keys == sorted(keys)

        # Rollback test 1: 422 NOT_AVAILABLE (v_009 is Sunday only) leaves v_004 assigned
        bad_avail = client.post(
            "/api/v1/shifts/T05/swap",
            headers=_auth(coord_token),
            json={"out_volunteer_id": "v_004", "in_volunteer_id": "v_009"},
        )
        assert bad_avail.status_code == 422
        assert bad_avail.json()["error"]["code"] == "NOT_AVAILABLE"
        assert repo.get_assignment("T05", "v_004") is not None

        # Rollback test 2: 409 SHIFT_OVERLAP (v_006 on T03 Sat 13-17, try swapping into T04 Sat 13-17)
        # First assign v_008 to T04 so we can test swapping v_008 out for overlapping v_006
        bad_overlap = client.post(
            "/api/v1/shifts/T03/swap",
            headers=_auth(coord_token),
            json={"out_volunteer_id": "v_006", "in_volunteer_id": "v_012"},
        )
        assert bad_overlap.status_code == 409
        assert bad_overlap.json()["error"]["code"] == "ALREADY_ASSIGNED"
        assert repo.get_assignment("T03", "v_006") is not None

        # Assign v_002 (Sat afternoon only) to T04, then try swapping v_002 out for v_006 (on overlapping T03)
        assert (
            client.post(
                "/api/v1/shifts/T04/assignments",
                headers=_auth(org_token),
                json={"volunteer_id": "v_002"},
            ).status_code
            == 201
        )
        overlap = client.post(
            "/api/v1/shifts/T04/swap",
            headers=_auth(coord_token),
            json={"out_volunteer_id": "v_002", "in_volunteer_id": "v_006"},
        )
        assert overlap.status_code == 409
        assert overlap.json()["error"]["code"] == "SHIFT_OVERLAP"
        assert repo.get_assignment("T04", "v_002") is not None
        assert repo.get_assignment("T04", "v_006") is None

        # Successful atomic quick swap on T05: replace absent v_004 with eligible v_008
        swap_res = client.post(
            "/api/v1/shifts/T05/swap",
            headers=_auth(coord_token),
            json={
                "out_volunteer_id": "v_004",
                "in_volunteer_id": "v_008",
                "reason": "no show",
            },
        )
        assert swap_res.status_code == 200, swap_res.text
        _assert_zero_pii(swap_res.text)
        sb = swap_res.json()
        assert sb["removed_volunteer_id"] == "v_004"
        assert sb["assigned_volunteer_id"] == "v_008"
        assert sb["shift_coverage"]["assigned_count"] == 6
        assert repo.get_assignment("T05", "v_004") is None
        new_asgn = repo.get_assignment("T05", "v_008")
        assert new_asgn is not None and new_asgn.checkin_status.value == "pending"

        # event_log records outgoing absent status & reason with zero PII
        logs = live_store.list_event_log(event_type="quick_swap", shift_id="T05", limit=10)
        assert len(logs) == 1
        assert logs[0]["id"] == sb["event_log_id"]
        assert logs[0]["metadata"]["prior_checkin_status"] == "absent"
        assert logs[0]["metadata"]["reason"] == "no show"
        _assert_zero_pii(str(logs[0]))

        # 3 notifications created: organizer, out volunteer (v_004), in volunteer (v_008)
        org_notifs = live_store.list_notifications(
            actor_role="organizer", volunteer_id=None, unread_only=False, limit=10
        )[1]
        v4_notifs = live_store.list_notifications(
            actor_role="volunteer", volunteer_id="v_004", unread_only=False, limit=10
        )[1]
        v8_notifs = live_store.list_notifications(
            actor_role="volunteer", volunteer_id="v_008", unread_only=False, limit=10
        )[1]
        assert len(org_notifs) == 1
        assert len(v4_notifs) == 1
        assert len(v8_notifs) == 1
