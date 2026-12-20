"""Comprehensive tests for V3 Wave 3 Community:
P2P Shift Swap Board, atomic concurrent accept race, multi-event isolation,
deterministic 5x5 daily route puzzle, idempotent MIN score upsert, RBAC,
zero-PII guarantees, and AST architectural purity.
"""

from __future__ import annotations

import ast
import concurrent.futures
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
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
    get_v3_accounts_service,
    get_v3_community_service,
    get_v3_events_service,
    get_v3_events_store,
)
from app.domain.models import (
    Assignment,
    AvailabilitySlot,
    AvailabilityStatus,
    CheckinStatus,
    DayCode,
    Role,
    Shift,
    UserContext,
    Volunteer,
)
from app.m2_live.service import M2LiveService
from app.m2_live.store import M2LiveStore
from app.main import app
from app.repositories.event_scope import use_event_id
from app.repositories.sqlite_repo import SQLiteRepository
from app.services.checkin import CheckinService
from app.services.import_service import ImportService
from app.services.parser.csv_parser import CsvParser
from app.services.schedule_view import ScheduleViewService
from app.services.scheduler import SchedulerService
from app.services.security import SecurityService
from app.v3_accounts.service import V3AccountsService
from app.v3_accounts.store import V3AccountsStore
from app.v3_community.service import (
    PUZZLE_SIZE,
    WAYPOINT_LABELS,
    V3CommunityService,
    generate_daily_hamiltonian_path,
)
from app.v3_community.store import V3CommunityStore
from app.v3_events.service import V3EventsService
from app.v3_events.store import V3EventsStore

BACKEND_ROOT = Path(__file__).resolve().parent.parent
APP_DIR = BACKEND_ROOT / "app"


@contextmanager
def _wired_community_client(
    db_path: Path | str,
    *,
    seed_fixtures_if_empty: bool = True,
) -> Iterator[
    tuple[
        TestClient,
        SQLiteRepository,
        V3AccountsStore,
        V3EventsStore,
        M2LiveStore,
        V3CommunityStore,
    ]
]:
    repo = SQLiteRepository(db_path=db_path, seed_fixtures_if_empty=seed_fixtures_if_empty)
    acc_store = V3AccountsStore(repo)
    acc_svc = V3AccountsService(acc_store)
    security = SecurityService(repo, account_lookup=acc_store)
    import_svc = ImportService(repo, CsvParser())
    scheduler = SchedulerService(repo)
    checkin = CheckinService(repo)
    schedule_view = ScheduleViewService(repo, scheduler, security)
    events_store = V3EventsStore(repo)
    events_svc = V3EventsService(events_store)
    live_store = M2LiveStore(repo)
    live_svc = M2LiveService(live_store, scheduler)
    community_store = V3CommunityStore(repo)
    community_svc = V3CommunityService(community_store, live_store, live_svc)

    app.dependency_overrides[get_security_service] = lambda: security
    app.dependency_overrides[get_import_service] = lambda: import_svc
    app.dependency_overrides[get_scheduler_service] = lambda: scheduler
    app.dependency_overrides[get_checkin_service] = lambda: checkin
    app.dependency_overrides[get_schedule_view_service] = lambda: schedule_view
    app.dependency_overrides[get_m2_live_service] = lambda: live_svc
    app.dependency_overrides[get_v3_accounts_service] = lambda: acc_svc
    app.dependency_overrides[get_v3_events_store] = lambda: events_store
    app.dependency_overrides[get_v3_events_service] = lambda: events_svc
    app.dependency_overrides[get_v3_community_service] = lambda: community_svc

    try:
        yield TestClient(app), repo, acc_store, events_store, live_store, community_store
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


def _make_volunteer_token(
    repo: SQLiteRepository,
    volunteer_id: str,
    *,
    display_name: str | None = None,
    token: str | None = None,
    account_id: str | None = None,
) -> str:
    tok = token or f"tok-{volunteer_id}"
    user = UserContext(
        id=account_id or f"volunteer:{volunteer_id}",
        display_name=display_name or volunteer_id,
        role=Role.VOLUNTEER,
        volunteer_id=volunteer_id,
        account_id=account_id,
    )
    repo.save_session(tok, user)
    return tok


def _assert_zero_pii(text: str) -> None:
    for forbidden in ('"pii"', "@", "+373", '"age"', '"is_minor"', '"email"', '"phone"'):
        assert forbidden not in text, f"PII leak token {forbidden!r} found in response: {text}"


def _iter_imports(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                found.append(node.module)
    return found


def test_swap_board_happy_path_notifications_and_zero_pii(tmp_path: Path) -> None:
    db_file = tmp_path / "swap_happy.db"
    with _wired_community_client(db_file) as (client, repo, _acc, _events, _live, _comm):
        org_tok = _login(client, "organizer", "organizer123")
        coord_tok = _login(client, "coordinator", "coordinator123")
        vol_a_tok = _login(client, "volunteer", "volunteer123")  # v_001 on T08 (PENDING)
        vol_b_tok = _make_volunteer_token(repo, "v_011", display_name="Dumitru Sârbu")

        # 1. Empty body create -> 201, then cancel -> 200
        res_empty = client.post(
            "/api/v1/volunteer/shifts/T08/swap-request",
            headers=_auth(vol_a_tok),
        )
        assert res_empty.status_code == 201, res_empty.text
        body_empty = res_empty.json()
        assert body_empty["event_id"] == "evt_default"
        assert body_empty["shift_id"] == "T08"
        assert body_empty["out_volunteer_id"] == "v_001"
        assert body_empty["reason"] is None
        assert body_empty["status"] == "open"
        _assert_zero_pii(res_empty.text)

        cancel_1 = client.delete(
            f"/api/v1/volunteer/swap-requests/{body_empty['id']}",
            headers=_auth(vol_a_tok),
        )
        assert cancel_1.status_code == 200, cancel_1.text
        assert cancel_1.json()["status"] == "cancelled"
        assert cancel_1.json()["resolved_at"]

        # 2. Explicit null reason -> 201, then cancel -> 200
        res_null = client.post(
            "/api/v1/volunteer/shifts/T08/swap-request",
            headers=_auth(vol_a_tok),
            json={"reason": None},
        )
        assert res_null.status_code == 201, res_null.text
        assert res_null.json()["reason"] is None
        assert (
            client.delete(
                f"/api/v1/volunteer/swap-requests/{res_null.json()['id']}",
                headers=_auth(vol_a_tok),
            ).status_code
            == 200
        )

        # 3. Real request with reason -> 201
        res_create = client.post(
            "/api/v1/volunteer/shifts/T08/swap-request",
            headers=_auth(vol_a_tok),
            json={"reason": "  Doctor visit  "},
        )
        assert res_create.status_code == 201, res_create.text
        req_data = res_create.json()
        req_id = req_data["id"]
        assert req_data["reason"] == "Doctor visit"
        _assert_zero_pii(res_create.text)

        # Organizer & coordinator notified on swap request creation (PII-free, category=swap)
        for staff_tok in (org_tok, coord_tok):
            notif_res = client.get(
                "/api/v1/notifications",
                params={"category": "swap"},
                headers=_auth(staff_tok),
            )
            assert notif_res.status_code == 200, notif_res.text
            _assert_zero_pii(notif_res.text)
            assert any(
                item["shift_id"] == "T08" and item["category"] == "swap"
                for item in notif_res.json()["items"]
            )

        # GET /volunteer/swap-requests shows is_mine=True for A and False for B with zero PII
        list_a = client.get("/api/v1/volunteer/swap-requests", headers=_auth(vol_a_tok))
        assert list_a.status_code == 200, list_a.text
        _assert_zero_pii(list_a.text)
        assert list_a.json()["total"] == 1
        item_a = list_a.json()["items"][0]
        assert set(item_a.keys()) == {
            "id",
            "event_id",
            "shift_id",
            "shift_day",
            "start_time",
            "end_time",
            "post_name",
            "out_volunteer_id",
            "out_volunteer_name",
            "reason",
            "status",
            "is_mine",
            "created_at",
        }
        assert item_a["is_mine"] is True
        assert item_a["out_volunteer_id"] == "v_001"
        assert item_a["shift_day"] == "sun"

        list_b = client.get("/api/v1/volunteer/swap-requests", headers=_auth(vol_b_tok))
        assert list_b.status_code == 200, list_b.text
        _assert_zero_pii(list_b.text)
        assert list_b.json()["items"][0]["is_mine"] is False

        # Volunteer B accepts swap request
        accept_res = client.post(
            f"/api/v1/volunteer/swap-requests/{req_id}/accept",
            headers=_auth(vol_b_tok),
        )
        assert accept_res.status_code == 200, accept_res.text
        _assert_zero_pii(accept_res.text)
        accepted = accept_res.json()
        assert set(accepted.keys()) == {
            "request_id",
            "status",
            "shift_id",
            "removed_volunteer_id",
            "assigned_volunteer_id",
            "assigned_volunteer_name",
            "shift_coverage",
            "event_log_id",
        }
        assert accepted["request_id"] == req_id
        assert accepted["status"] == "accepted"
        assert accepted["shift_id"] == "T08"
        assert accepted["removed_volunteer_id"] == "v_001"
        assert accepted["assigned_volunteer_id"] == "v_011"
        assert set(accepted["shift_coverage"].keys()) == {
            "assigned_count",
            "coverage_status",
            "is_uncovered",
            "coverage_percent",
        }
        assert accepted["event_log_id"] > 0

        # Assignment transferred atomically from A to B
        assert repo.get_assignment("T08", "v_001") is None
        assert repo.get_assignment("T08", "v_011") is not None

        # Open board is now empty
        assert client.get("/api/v1/volunteer/swap-requests", headers=_auth(vol_b_tok)).json() == {
            "total": 0,
            "items": [],
        }

        # Organizer, coordinator, A, and B all received PII-free category="swap" notifications
        for tok, expected_title_sub in (
            (org_tok, "Quick swap on T08"),
            (coord_tok, "Peer swap accepted on T08"),
            (vol_a_tok, "Removed from shift T08"),
            (vol_b_tok, "Assigned to shift T08"),
        ):
            n_res = client.get(
                "/api/v1/notifications",
                params={"category": "swap"},
                headers=_auth(tok),
            )
            assert n_res.status_code == 200, n_res.text
            _assert_zero_pii(n_res.text)
            assert any(
                expected_title_sub in n["title"] and n["shift_id"] == "T08"
                for n in n_res.json()["items"]
            ), f"Expected notification containing {expected_title_sub!r}, got {n_res.json()}"


def test_swap_board_negative_paths_and_rbac(tmp_path: Path) -> None:
    db_file = tmp_path / "swap_neg.db"
    with _wired_community_client(db_file) as (client, repo, _acc, _events, _live, _comm):
        org_tok = _login(client, "organizer", "organizer123")
        coord_tok = _login(client, "coordinator", "coordinator123")
        admin_tok = _login(client, "admin", "admin123")
        vol_a_tok = _login(client, "volunteer", "volunteer123")  # v_001: T05(PRESENT), T08(PENDING)
        vol_unavail_tok = _make_volunteer_token(repo, "v_003")  # Saturday only
        vol_overlap_tok = _make_volunteer_token(repo, "v_009")  # Assigned to T09 (Sun 09-13)
        vol_other_tok = _make_volunteer_token(repo, "v_011")

        # Non-volunteer roles get 403 on all swap board endpoints
        for staff_tok in (org_tok, coord_tok, admin_tok):
            assert (
                client.get("/api/v1/volunteer/swap-requests", headers=_auth(staff_tok)).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/v1/volunteer/shifts/T08/swap-request",
                    headers=_auth(staff_tok),
                ).status_code
                == 403
            )
            assert (
                client.delete(
                    "/api/v1/volunteer/swap-requests/1",
                    headers=_auth(staff_tok),
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/v1/volunteer/swap-requests/1/accept",
                    headers=_auth(staff_tok),
                ).status_code
                == 403
            )

        # Missing shift -> 404 SHIFT_NOT_FOUND
        r_missing_shift = client.post(
            "/api/v1/volunteer/shifts/NO_SUCH_SHIFT/swap-request",
            headers=_auth(vol_a_tok),
        )
        assert r_missing_shift.status_code == 404
        assert r_missing_shift.json()["error"]["code"] == "SHIFT_NOT_FOUND"

        # Unassigned shift -> 404 ASSIGNMENT_NOT_FOUND
        r_unassigned = client.post(
            "/api/v1/volunteer/shifts/T01/swap-request",
            headers=_auth(vol_a_tok),
        )
        assert r_unassigned.status_code == 404
        assert r_unassigned.json()["error"]["code"] == "ASSIGNMENT_NOT_FOUND"

        # Checked-in shift (T05 is PRESENT for v_001) -> 409 CHECKIN_LOCKED
        r_locked = client.post(
            "/api/v1/volunteer/shifts/T05/swap-request",
            headers=_auth(vol_a_tok),
        )
        assert r_locked.status_code == 409
        assert r_locked.json()["error"]["code"] == "CHECKIN_LOCKED"

        # Reason > 300 chars -> 422 VALIDATION_ERROR
        r_long = client.post(
            "/api/v1/volunteer/shifts/T08/swap-request",
            headers=_auth(vol_a_tok),
            json={"reason": "x" * 301},
        )
        assert r_long.status_code == 422
        assert r_long.json()["error"]["code"] == "VALIDATION_ERROR"

        # Missing request ID -> 404 SWAP_REQUEST_NOT_FOUND
        for res in (
            client.delete("/api/v1/volunteer/swap-requests/9999", headers=_auth(vol_a_tok)),
            client.post("/api/v1/volunteer/swap-requests/9999/accept", headers=_auth(vol_other_tok)),
        ):
            assert res.status_code == 404
            assert res.json()["error"]["code"] == "SWAP_REQUEST_NOT_FOUND"

        # Create valid open request on T08 for v_001
        r_ok = client.post(
            "/api/v1/volunteer/shifts/T08/swap-request",
            headers=_auth(vol_a_tok),
            json={"reason": "Family event"},
        )
        assert r_ok.status_code == 201, r_ok.text
        req_id = r_ok.json()["id"]

        # Duplicate open request -> 409 SWAP_REQUEST_EXISTS
        r_dup = client.post(
            "/api/v1/volunteer/shifts/T08/swap-request",
            headers=_auth(vol_a_tok),
        )
        assert r_dup.status_code == 409
        assert r_dup.json()["error"]["code"] == "SWAP_REQUEST_EXISTS"

        # Foreign cancel -> 403 FORBIDDEN
        r_foreign = client.delete(
            f"/api/v1/volunteer/swap-requests/{req_id}",
            headers=_auth(vol_other_tok),
        )
        assert r_foreign.status_code == 403
        assert r_foreign.json()["error"]["code"] == "FORBIDDEN"

        # Self-accept -> 409 ALREADY_ASSIGNED
        r_self = client.post(
            f"/api/v1/volunteer/swap-requests/{req_id}/accept",
            headers=_auth(vol_a_tok),
        )
        assert r_self.status_code == 409
        assert r_self.json()["error"]["code"] == "ALREADY_ASSIGNED"

        # Unavailable volunteer B -> 422 NOT_AVAILABLE (request stays open, v_001 still assigned)
        r_unavail = client.post(
            f"/api/v1/volunteer/swap-requests/{req_id}/accept",
            headers=_auth(vol_unavail_tok),
        )
        assert r_unavail.status_code == 422
        assert r_unavail.json()["error"]["code"] == "NOT_AVAILABLE"
        assert repo.get_assignment("T08", "v_001") is not None

        # Overlapping shift for B -> 409 SHIFT_OVERLAP (request stays open, v_001 still assigned)
        r_overlap = client.post(
            f"/api/v1/volunteer/swap-requests/{req_id}/accept",
            headers=_auth(vol_overlap_tok),
        )
        assert r_overlap.status_code == 409
        assert r_overlap.json()["error"]["code"] == "SHIFT_OVERLAP"
        assert repo.get_assignment("T08", "v_001") is not None

        # Cancel own open request, then double-cancel and accept-after-cancel -> 409 SWAP_REQUEST_CLOSED
        assert (
            client.delete(
                f"/api/v1/volunteer/swap-requests/{req_id}",
                headers=_auth(vol_a_tok),
            ).status_code
            == 200
        )
        r_re_cancel = client.delete(
            f"/api/v1/volunteer/swap-requests/{req_id}",
            headers=_auth(vol_a_tok),
        )
        assert r_re_cancel.status_code == 409
        assert r_re_cancel.json()["error"]["code"] == "SWAP_REQUEST_CLOSED"

        r_accept_closed = client.post(
            f"/api/v1/volunteer/swap-requests/{req_id}/accept",
            headers=_auth(vol_other_tok),
        )
        assert r_accept_closed.status_code == 409
        assert r_accept_closed.json()["error"]["code"] == "SWAP_REQUEST_CLOSED"

        # Accept succeeds -> subsequent cancel fails with 409 SWAP_REQUEST_CLOSED
        r_new = client.post(
            "/api/v1/volunteer/shifts/T08/swap-request",
            headers=_auth(vol_a_tok),
        )
        assert r_new.status_code == 201
        req_id_2 = r_new.json()["id"]
        assert (
            client.post(
                f"/api/v1/volunteer/swap-requests/{req_id_2}/accept",
                headers=_auth(vol_other_tok),
            ).status_code
            == 200
        )
        r_cancel_accepted = client.delete(
            f"/api/v1/volunteer/swap-requests/{req_id_2}",
            headers=_auth(vol_a_tok),
        )
        assert r_cancel_accepted.status_code == 409
        assert r_cancel_accepted.json()["error"]["code"] == "SWAP_REQUEST_CLOSED"


def test_swap_board_concurrent_accept_race(tmp_path: Path) -> None:
    db_file = tmp_path / "swap_race.db"
    with _wired_community_client(db_file, seed_fixtures_if_empty=False) as (
        client,
        repo,
        _acc,
        _events,
        _live,
        comm_store,
    ):
        race_shift = Shift(
            id="SWAP_RACE",
            day=DayCode.SUN,
            start_time="14:00",
            end_time="16:00",
            duration_hours=2.0,
            post_key="info_point",
            post_name="Info-point",
            min_volunteers=1,
            max_volunteers=1,
        )
        race_vols = [
            Volunteer(
                id="v_001",
                full_name="Out Volunteer",
                availability_raw="duminică",
                availability_status=AvailabilityStatus.PARSED,
                availability_slots=[AvailabilitySlot(DayCode.SUN, "08:00", "20:00")],
            ),
            Volunteer(
                id="v_011",
                full_name="Contender One",
                availability_raw="duminică",
                availability_status=AvailabilityStatus.PARSED,
                availability_slots=[AvailabilitySlot(DayCode.SUN, "08:00", "20:00")],
            ),
            Volunteer(
                id="v_020",
                full_name="Contender Two",
                availability_raw="duminică",
                availability_status=AvailabilityStatus.PARSED,
                availability_slots=[AvailabilitySlot(DayCode.SUN, "08:00", "20:00")],
            ),
        ]
        repo.replace_shifts([race_shift])
        repo.replace_volunteers(race_vols)
        repo.upsert_assignment(Assignment("SWAP_RACE", "v_001", CheckinStatus.PENDING))

        tok_a = _make_volunteer_token(repo, "v_001", token="race-a", display_name="Out Volunteer")
        tok_b1 = _make_volunteer_token(repo, "v_011", token="race-b1", display_name="Contender One")
        tok_b2 = _make_volunteer_token(repo, "v_020", token="race-b2", display_name="Contender Two")

        create_res = client.post(
            "/api/v1/volunteer/shifts/SWAP_RACE/swap-request",
            headers=_auth(tok_a),
            json={"reason": "Race test"},
        )
        assert create_res.status_code == 201, create_res.text
        req_id = create_res.json()["id"]

        barrier = threading.Barrier(2)

        def _accept(tok: str) -> tuple[int, str]:
            barrier.wait(timeout=5.0)
            r = client.post(
                f"/api/v1/volunteer/swap-requests/{req_id}/accept",
                headers=_auth(tok),
            )
            code = r.json()["error"]["code"] if r.status_code >= 400 else "OK"
            return (r.status_code, code)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(_accept, (tok_b1, tok_b2)))

        statuses = sorted(s for s, _ in results)
        codes = [c for s, c in results if s == 409]
        assert statuses == [200, 409], f"Expected 1x200 and 1x409, got {results}"
        assert codes == ["SWAP_REQUEST_CLOSED"], f"Unexpected error codes: {results}"

        final_assignments = repo.list_assignments(shift_id="SWAP_RACE")
        assert len(final_assignments) == 1
        assert final_assignments[0].volunteer_id in {"v_011", "v_020"}
        final_req = comm_store.get_swap_request(req_id)
        assert final_req is not None
        assert final_req["status"] == "accepted"
        assert final_req["accepted_by_volunteer_id"] == final_assignments[0].volunteer_id


def test_swap_board_multi_event_isolation(tmp_path: Path) -> None:
    db_file = tmp_path / "swap_multi_event.db"
    with _wired_community_client(db_file) as (client, repo, acc_store, events_store, _live, _comm):
        admin_tok = _login(client, "admin", "admin123")
        create_evt = client.post(
            "/api/v1/events",
            headers=_auth(admin_tok),
            json={"title": "Autumn Park Cleanup", "status": "published"},
        )
        assert create_evt.status_code == 201, create_evt.text
        evt_id = create_evt.json()["id"]

        acc_a_res = client.post(
            "/api/v1/admin/accounts",
            headers=_auth(admin_tok),
            json={
                "username": "vol_evt_a",
                "password": "password123",
                "role": "volunteer",
                "display_name": "Vol Alpha",
            },
        )
        assert acc_a_res.status_code == 201, acc_a_res.text
        acc_a = acc_a_res.json()

        acc_b_res = client.post(
            "/api/v1/admin/accounts",
            headers=_auth(admin_tok),
            json={
                "username": "vol_evt_b",
                "password": "password123",
                "role": "volunteer",
                "display_name": "Vol Beta",
            },
        )
        assert acc_b_res.status_code == 201, acc_b_res.text
        acc_b = acc_b_res.json()
        assert events_store.get_event(evt_id) is not None

        with use_event_id(evt_id):
            shift = Shift(
                id="E1",
                day=DayCode.SAT,
                start_time="10:00",
                end_time="12:00",
                duration_hours=2.0,
                post_key="info",
                post_name="Info",
                min_volunteers=1,
                max_volunteers=2,
            )
            vol_a = Volunteer(
                id="va",
                full_name="Vol Alpha",
                availability_raw="sâmbătă",
                availability_status=AvailabilityStatus.PARSED,
                availability_slots=[AvailabilitySlot(DayCode.SAT, "08:00", "20:00")],
            )
            vol_b = Volunteer(
                id="vb",
                full_name="Vol Beta",
                availability_raw="sâmbătă",
                availability_status=AvailabilityStatus.PARSED,
                availability_slots=[AvailabilitySlot(DayCode.SAT, "08:00", "20:00")],
            )
            repo.replace_shifts([shift])
            repo.replace_volunteers([vol_a, vol_b])
            repo.upsert_assignment(Assignment("E1", "va", CheckinStatus.PENDING))
            with repo._transaction():
                repo._conn.execute(
                    "UPDATE volunteers SET account_id = ?, account_link_status = 'linked' "
                    "WHERE event_id = ? AND id = ?",
                    (acc_a["id"], evt_id, f"{evt_id}:va"),
                )
                repo._conn.execute(
                    "UPDATE volunteers SET account_id = ?, account_link_status = 'linked' "
                    "WHERE event_id = ? AND id = ?",
                    (acc_b["id"], evt_id, f"{evt_id}:vb"),
                )

        tok_a = _login(client, "vol_evt_a", "password123")
        tok_b = _login(client, "vol_evt_b", "password123")

        created = client.post(
            "/api/v1/volunteer/shifts/E1/swap-request",
            params={"event_id": evt_id},
            headers=_auth(tok_a),
            json={"reason": "Second event swap"},
        )
        assert created.status_code == 201, created.text
        req_id = created.json()["id"]
        assert created.json()["event_id"] == evt_id

        # Not visible in evt_default
        assert (
            client.get("/api/v1/volunteer/swap-requests", headers=_auth(tok_b)).json()["total"]
            == 0
        )
        # Visible in evt_id
        evt_list = client.get(
            "/api/v1/volunteer/swap-requests",
            params={"event_id": evt_id},
            headers=_auth(tok_b),
        )
        assert evt_list.status_code == 200, evt_list.text
        assert evt_list.json()["total"] == 1
        assert evt_list.json()["items"][0]["is_mine"] is False

        # Accept works across event scope (even without ?event_id= because it reads req.event_id)
        acc_res = client.post(
            f"/api/v1/volunteer/swap-requests/{req_id}/accept",
            headers=_auth(tok_b),
        )
        assert acc_res.status_code == 200, acc_res.text
        assert acc_res.json()["assigned_volunteer_id"] == f"{evt_id}:vb"

        with use_event_id(evt_id):
            assert repo.get_assignment("E1", "va") is None
            assert repo.get_assignment("E1", "vb") is not None


def test_daily_puzzle_deterministic_idempotent_min_and_validation(tmp_path: Path) -> None:
    # Pure generator checks across 20 dates
    for day in range(1, 21):
        d = f"2026-12-{day:02d}"
        p1 = generate_daily_hamiltonian_path(d)
        p2 = generate_daily_hamiltonian_path(d)
        assert p1 == p2
        assert len(p1) == PUZZLE_SIZE * PUZZLE_SIZE
        assert len(set(p1)) == PUZZLE_SIZE * PUZZLE_SIZE
        for r, c in p1:
            assert 0 <= r < PUZZLE_SIZE and 0 <= c < PUZZLE_SIZE
        for (r1, c1), (r2, c2) in zip(p1, p1[1:]):
            assert abs(r1 - r2) + abs(c1 - c2) == 1

    db_file = tmp_path / "puzzle.db"
    with _wired_community_client(db_file) as (client, _repo, _acc, _events, _live, _comm):
        org_tok = _login(client, "organizer", "organizer123")
        coord_tok = _login(client, "coordinator", "coordinator123")
        admin_tok = _login(client, "admin", "admin123")
        vol_tok = _login(client, "volunteer", "volunteer123")

        today_utc = datetime.now(timezone.utc).date().isoformat()

        # Staff roles forbidden
        for staff_tok in (org_tok, coord_tok, admin_tok):
            assert (
                client.get("/api/v1/community/daily-puzzle", headers=_auth(staff_tok)).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/v1/community/daily-puzzle/complete",
                    headers=_auth(staff_tok),
                    json={"puzzle_date": today_utc, "moves_count": 24, "duration_sec": 30},
                ).status_code
                == 403
            )

        # Deterministic GET
        g1 = client.get("/api/v1/community/daily-puzzle", headers=_auth(vol_tok))
        g2 = client.get("/api/v1/community/daily-puzzle", headers=_auth(vol_tok))
        assert g1.status_code == 200, g1.text
        assert g2.status_code == 200, g2.text
        _assert_zero_pii(g1.text)
        p = g1.json()
        assert p == g2.json()
        assert p["puzzle_date"] == today_utc
        assert p["size"] == 5
        assert p["completed"] is False
        assert p["best_moves"] is None
        assert p["best_duration_sec"] is None
        waypoints = p["waypoints"]
        assert len(waypoints) == 6
        assert [w["order"] for w in waypoints] == [1, 2, 3, 4, 5, 6]
        assert [w["label"] for w in waypoints] == list(WAYPOINT_LABELS)
        coords = [(w["row"], w["col"]) for w in waypoints]
        assert len(set(coords)) == 6
        assert all(0 <= r < 5 and 0 <= c < 5 for r, c in coords)

        # First completion
        c1 = client.post(
            "/api/v1/community/daily-puzzle/complete",
            headers=_auth(vol_tok),
            json={"puzzle_date": today_utc, "moves_count": 30, "duration_sec": 45},
        )
        assert c1.status_code == 200, c1.text
        _assert_zero_pii(c1.text)
        b1 = c1.json()
        assert b1["puzzle_date"] == today_utc
        assert b1["completed"] is True
        assert b1["moves_count"] == 30
        assert b1["duration_sec"] == 45
        assert b1["completed_at"]

        # Worse repeat keeps MIN values
        c2 = client.post(
            "/api/v1/community/daily-puzzle/complete",
            headers=_auth(vol_tok),
            json={"puzzle_date": today_utc, "moves_count": 50, "duration_sec": 90},
        )
        assert c2.status_code == 200, c2.text
        assert c2.json()["moves_count"] == 30
        assert c2.json()["duration_sec"] == 45

        # Partial improvement keeps MIN per metric
        c3 = client.post(
            "/api/v1/community/daily-puzzle/complete",
            headers=_auth(vol_tok),
            json={"puzzle_date": today_utc, "moves_count": 24, "duration_sec": 60},
        )
        assert c3.status_code == 200, c3.text
        assert c3.json()["moves_count"] == 24
        assert c3.json()["duration_sec"] == 45

        # GET reflects persisted completion and best scores
        g3 = client.get("/api/v1/community/daily-puzzle", headers=_auth(vol_tok))
        assert g3.status_code == 200
        assert g3.json()["completed"] is True
        assert g3.json()["best_moves"] == 24
        assert g3.json()["best_duration_sec"] == 45

        # Validation errors -> 422 VALIDATION_ERROR
        for bad_payload in (
            {"puzzle_date": "not-a-date", "moves_count": 24, "duration_sec": 10},
            {"puzzle_date": "20260101", "moves_count": 24, "duration_sec": 10},
            {"puzzle_date": today_utc, "moves_count": 0, "duration_sec": 10},
            {"puzzle_date": today_utc, "moves_count": -3, "duration_sec": 10},
            {"puzzle_date": today_utc, "moves_count": 24, "duration_sec": -1},
        ):
            bad_res = client.post(
                "/api/v1/community/daily-puzzle/complete",
                headers=_auth(vol_tok),
                json=bad_payload,
            )
            assert bad_res.status_code == 422, f"{bad_payload} -> {bad_res.text}"
            assert bad_res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_v3_community_ast_purity() -> None:
    forbidden_roots = {"fastapi", "starlette"}
    community_files = list((APP_DIR / "v3_community").rglob("*.py"))
    assert community_files
    for path in community_files:
        for mod in _iter_imports(path):
            root = mod.split(".", 1)[0]
            assert root not in forbidden_roots, f"{path} imports forbidden '{mod}'"

    router_file = APP_DIR / "routers" / "v3_community.py"
    assert router_file.exists()
    for mod in _iter_imports(router_file):
        assert not mod.startswith("app.repositories"), (
            f"{router_file} directly imports repository module '{mod}'"
        )
