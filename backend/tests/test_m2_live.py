"""Tests for M2 Live contour (Quick Swap, TOCTOU signup, drop, availability, walk-in, notifications)."""

from __future__ import annotations

import ast
import concurrent.futures
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from fastapi.testclient import TestClient

from app.domain.models import (
    AvailabilitySlot,
    AvailabilityStatus,
    DayCode,
    Role,
    Shift,
    UserContext,
    Volunteer,
)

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


def test_open_shifts_signup_toctou_race_and_drop_guards(tmp_path: Path) -> None:
    # 1. File-backed SQLite TOCTOU race: 8 threads competing for 1 remaining seat.
    race_db = tmp_path / "toctou_race.db"
    with _wired_client(race_db, seed_fixtures_if_empty=False) as (client, repo, live_store):
        one_seat_shift = Shift(
            id="RACE1",
            day=DayCode.SAT,
            start_time="09:00",
            end_time="13:00",
            duration_hours=4.0,
            post_key="info",
            post_name="Info",
            min_volunteers=1,
            max_volunteers=1,
        )
        repo.replace_shifts([one_seat_shift])
        vols = [
            Volunteer(
                id=f"v_{i:03d}",
                full_name=f"Racer {i}",
                availability_raw="sambata",
                availability_status=AvailabilityStatus.PARSED,
                availability_slots=[AvailabilitySlot(DayCode.SAT, "08:00", "20:00")],
            )
            for i in range(1, 9)
        ]
        repo.replace_volunteers(vols)

        tokens: list[str] = []
        for i in range(1, 9):
            tok = f"race-tok-{i}"
            repo.save_session(
                tok,
                UserContext(
                    id=f"volunteer:v_{i:03d}",
                    display_name=f"Racer {i}",
                    role=Role.VOLUNTEER,
                    volunteer_id=f"v_{i:03d}",
                ),
            )
            tokens.append(tok)

        def _try_signup(tok: str) -> tuple[int, str]:
            r = client.post(
                "/api/v1/volunteer/shifts/RACE1/signup",
                headers=_auth(tok),
            )
            code = ""
            if r.status_code >= 400:
                code = r.json()["error"]["code"]
            return (r.status_code, code)

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(_try_signup, tokens))

        statuses = [s for s, _ in results]
        codes = [c for s, c in results if s == 409]
        assert statuses.count(201) == 1, f"Expected 1x201, got {results}"
        assert statuses.count(409) == 7, f"Expected 7x409, got {results}"
        assert codes == ["SHIFT_FULL"] * 7
        assert len(repo.list_assignments(shift_id="RACE1")) == 1

    # 2. Open shifts ordering, signup, drop happy path, and CHECKIN_LOCKED guard.
    db_file = tmp_path / "self_service.db"
    with _wired_client(db_file) as (client, repo, live_store):
        coord_token = _login(client, "coordinator", "coordinator123")
        vol_token = _login(client, "volunteer", "volunteer123")  # v_001

        open_res = client.get("/api/v1/volunteer/open-shifts", headers=_auth(vol_token))
        assert open_res.status_code == 200, open_res.text
        items = open_res.json()["items"]
        assert items
        _assert_zero_pii(open_res.text)
        # Uncovered shifts sorted first
        flags = [not i["is_uncovered"] for i in items]
        assert flags == sorted(flags)
        assert all(i["id"] not in {"T05", "T08"} for i in items)

        # Sign up for T14 (Sun 17-20, uncovered, no overlap with T05/T08)
        su = client.post("/api/v1/volunteer/shifts/T14/signup", headers=_auth(vol_token))
        assert su.status_code == 201, su.text
        assert su.json()["assignment"]["shift_id"] == "T14"
        assert repo.get_assignment("T14", "v_001") is not None

        # Drop pending T14 succeeds and writes uncovered alert
        dr = client.post(
            "/api/v1/volunteer/shifts/T14/drop",
            headers=_auth(vol_token),
            json={"reason": "family event"},
        )
        assert dr.status_code == 200, dr.text
        assert dr.json()["shift_coverage"]["is_uncovered"] is True
        assert repo.get_assignment("T14", "v_001") is None

        # Drop checked-in shift T05 (present) -> 409 CHECKIN_LOCKED
        locked_present = client.post(
            "/api/v1/volunteer/shifts/T05/drop",
            headers=_auth(vol_token),
        )
        assert locked_present.status_code == 409
        assert locked_present.json()["error"]["code"] == "CHECKIN_LOCKED"

        # Mark T05 as late / absent and confirm both return CHECKIN_LOCKED
        for status in ("late", "absent"):
            assert (
                client.put(
                    "/api/v1/shifts/T05/assignments/v_001/checkin",
                    headers=_auth(coord_token),
                    json={"checkin_status": status},
                ).status_code
                == 200
            )
            locked = client.post(
                "/api/v1/volunteer/shifts/T05/drop",
                headers=_auth(vol_token),
            )
            assert locked.status_code == 409
            assert locked.json()["error"]["code"] == "CHECKIN_LOCKED"


def test_availability_update_walk_in_claim_and_withdraw(tmp_path: Path) -> None:
    db_file = tmp_path / "walkin.db"
    with _wired_client(db_file) as (client, repo, live_store):
        vol_token = _login(client, "volunteer", "volunteer123")  # v_001 (on T05 Sat 17-21 & T08 Sun 09-13)

        # Removing slot covering active shift T05 -> 409 ACTIVE_SHIFT_CONFLICT
        conflict = client.put(
            "/api/v1/volunteer/me/availability",
            headers=_auth(vol_token),
            json={
                "availability_slots": [
                    {"day": "sun", "start_time": "08:00", "end_time": "22:00"}
                ]
            },
        )
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "ACTIVE_SHIFT_CONFLICT"
        assert "T05" in conflict.json()["error"]["details"]["conflicting_shift_ids"]

        # Updating while keeping both T05 and T08 covered succeeds
        ok_avail = client.put(
            "/api/v1/volunteer/me/availability",
            headers=_auth(vol_token),
            json={
                "availability_slots": [
                    {"day": "sat", "start_time": "16:00", "end_time": "22:00"},
                    {"day": "sun", "start_time": "08:00", "end_time": "14:00"},
                ]
            },
        )
        assert ok_avail.status_code == 200, ok_avail.text
        assert ok_avail.json()["availability_status"] == "valid"

        # Checked-in volunteer v_001 cannot withdraw -> 409 HAS_CHECKINS
        deny_withdraw = client.delete(
            "/api/v1/volunteer/me/application",
            headers=_auth(vol_token),
        )
        assert deny_withdraw.status_code == 409
        assert deny_withdraw.json()["error"]["code"] == "HAS_CHECKINS"

        # Blank full_name -> 422 VALIDATION_ERROR
        bad_apply = client.post("/api/v1/volunteers/apply", json={"full_name": "   "})
        assert bad_apply.status_code == 422
        assert bad_apply.json()["error"]["code"] == "VALIDATION_ERROR"

        # Walk-in registration with availability_raw
        apply_new = client.post(
            "/api/v1/volunteers/apply",
            json={
                "full_name": "Walk In Tester",
                "email": "walkin.tester@example.md",
                "phone": "069777666",
                "age": 21,
                "preferred_post": "Info-point",
                "availability_raw": "sâmbătă",
                "notes": "arrived at gate",
            },
        )
        assert apply_new.status_code == 201, apply_new.text
        ab = apply_new.json()
        assert ab["claimed_existing"] is False
        walk_id = ab["volunteer_id"]
        walk_token = ab["token"]
        assert repo.get_volunteer(walk_id) is not None

        # Organizer notification & event_log contain ZERO email/phone/age
        logs = live_store.list_event_log(event_type="walk_in_applied", shift_id=None, limit=5)
        assert len(logs) == 1
        _assert_zero_pii(str(logs[0]))
        org_notifs = live_store.list_notifications(
            actor_role="organizer", volunteer_id=None, unread_only=False, limit=10
        )[1]
        assert any(walk_id in n["message"] for n in org_notifs)
        for n in org_notifs:
            _assert_zero_pii(str(n))

        # Re-apply with matching normalized email claims existing profile (no duplicate)
        claim = client.post(
            "/api/v1/volunteers/apply",
            json={
                "full_name": "Walk In Tester",
                "email": "WALKIN.TESTER@example.md",
                "notes": "second note",
            },
        )
        assert claim.status_code == 201, claim.text
        assert claim.json()["claimed_existing"] is True
        assert claim.json()["volunteer_id"] == walk_id
        assert "second note" in repo.get_volunteer(walk_id).notes  # type: ignore[union-attr]

        # Ambiguous contact (> 1 existing profile sharing phone) -> 409 AMBIGUOUS_CONTACT (zero PII)
        repo.replace_volunteers(
            [
                *repo.list_volunteers(),
                Volunteer(
                    id="v_990",
                    full_name="Family A",
                    availability_raw=None,
                    availability_status=AvailabilityStatus.EMPTY,
                    pii=repo.get_volunteer(walk_id).pii,  # type: ignore[union-attr]
                ),
            ]
        )
        ambig = client.post(
            "/api/v1/volunteers/apply",
            json={"full_name": "Family C", "phone": "+37369777666"},
        )
        assert ambig.status_code == 409
        assert ambig.json()["error"]["code"] == "AMBIGUOUS_CONTACT"
        _assert_zero_pii(ambig.text)

        # Withdraw walk-in application (no check-ins) succeeds and invalidates session
        wd = client.delete(
            "/api/v1/volunteer/me/application",
            headers=_auth(walk_token),
        )
        assert wd.status_code == 200, wd.text
        assert wd.json()["withdrawn"] is True
        assert repo.get_volunteer(walk_id) is None
        assert client.get("/api/v1/auth/me", headers=_auth(walk_token)).status_code == 401


def test_notifications_idor_event_log_rbac_and_ast(tmp_path: Path) -> None:
    db_file = tmp_path / "notifs.db"
    with _wired_client(db_file) as (client, repo, live_store):
        org_token = _login(client, "organizer", "organizer123")
        coord_token = _login(client, "coordinator", "coordinator123")
        vol1_token = _login(client, "volunteer", "volunteer123")  # v_001

        # Create a session for volunteer v_008
        vol8_token = "tok-v008-test"
        repo.save_session(
            vol8_token,
            UserContext(
                id="volunteer:v_008",
                display_name="Cristina Moraru",
                role=Role.VOLUNTEER,
                volunteer_id="v_008",
            ),
        )

        # Trigger swap on T05 (v_004 out, v_008 in) -> notifies organizer, v_004, v_008
        sw = client.post(
            "/api/v1/shifts/T05/swap",
            headers=_auth(coord_token),
            json={"out_volunteer_id": "v_004", "in_volunteer_id": "v_008", "reason": "sick"},
        )
        assert sw.status_code == 200

        # v_008 sees 1 unread notification
        n8_res = client.get("/api/v1/notifications", headers=_auth(vol8_token))
        assert n8_res.status_code == 200
        _assert_zero_pii(n8_res.text)
        assert n8_res.json()["unread_count"] == 1
        n8_id = n8_res.json()["items"][0]["id"]

        # IDOR: v_001 cannot mark v_008's notification read -> 404 NOT_FOUND
        idor = client.post(f"/api/v1/notifications/{n8_id}/read", headers=_auth(vol1_token))
        assert idor.status_code == 404
        assert idor.json()["error"]["code"] == "NOT_FOUND"

        # v_008 marks own notification read -> 200, unread_count drops to 0
        own_read = client.post(f"/api/v1/notifications/{n8_id}/read", headers=_auth(vol8_token))
        assert own_read.status_code == 200
        assert own_read.json()["is_read"] is True
        assert (
            client.get("/api/v1/notifications", headers=_auth(vol8_token)).json()["unread_count"]
            == 0
        )

        # Organizer read-all marks organizer notifications read without touching volunteer scope
        org_n_before = client.get("/api/v1/notifications", headers=_auth(org_token))
        assert org_n_before.status_code == 200
        _assert_zero_pii(org_n_before.text)
        assert org_n_before.json()["unread_count"] >= 1
        read_all = client.post("/api/v1/notifications/read-all", headers=_auth(org_token))
        assert read_all.status_code == 200
        assert read_all.json()["updated_count"] >= 1
        assert (
            client.get("/api/v1/notifications", headers=_auth(org_token)).json()["unread_count"]
            == 0
        )

        # events/log: organizer allowed (zero PII), coordinator & volunteer forbidden (403)
        for tok in (coord_token, vol1_token):
            assert client.get("/api/v1/events/log", headers=_auth(tok)).status_code == 403

        el_res = client.get(
            "/api/v1/events/log",
            params={"event_type": "quick_swap", "shift_id": "T05"},
            headers=_auth(org_token),
        )
        assert el_res.status_code == 200
        _assert_zero_pii(el_res.text)
        assert el_res.json()["total"] == 1
        assert el_res.json()["items"][0]["shift_id"] == "T05"

    # AST boundary checks for m2_live package & router
    app_dir = Path(__file__).resolve().parent.parent / "app"
    for py_file in (app_dir / "m2_live").rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".", 1)[0] not in {"fastapi", "starlette"}
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".", 1)[0] not in {"fastapi", "starlette"}

    router_file = app_dir / "routers" / "m2_live.py"
    rtree = ast.parse(router_file.read_text(encoding="utf-8"), filename=str(router_file))
    for node in ast.walk(rtree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("app.repositories")
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert not node.module.startswith("app.repositories")


def test_defensive_compatibility_with_organizer_optional_columns(tmp_path: Path) -> None:
    """Verify M2 Live works identically when m2_organizer optional columns exist."""
    db_file = tmp_path / "compat_cols.db"
    repo = SQLiteRepository(db_path=db_file, seed_fixtures_if_empty=True)
    with repo._transaction():
        for table, column, ddl in (
            ("shifts", "archived", "INTEGER NOT NULL DEFAULT 0"),
            ("shifts", "source", "TEXT NOT NULL DEFAULT 'csv'"),
            ("volunteers", "archived", "INTEGER NOT NULL DEFAULT 0"),
            ("volunteers", "source", "TEXT NOT NULL DEFAULT 'csv'"),
            ("volunteers", "availability_source", "TEXT NOT NULL DEFAULT 'csv'"),
        ):
            existing = {
                row["name"]
                for row in repo._conn.execute(f"PRAGMA table_info({table})").fetchall()
            }
            if column not in existing:
                repo._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
        # Mark T01 and v_009 archived so M2 Live filters them out
        repo._conn.execute("UPDATE shifts SET archived = 1 WHERE id = 'T01'")
        repo._conn.execute("UPDATE volunteers SET archived = 1 WHERE id = 'v_009'")

    scheduler = SchedulerService(repo)
    live_store = M2LiveStore(repo)
    live_svc = M2LiveService(live_store, scheduler)
    security = SecurityService(repo)

    app.dependency_overrides[get_security_service] = lambda: security
    app.dependency_overrides[get_scheduler_service] = lambda: scheduler
    app.dependency_overrides[get_m2_live_service] = lambda: live_svc

    try:
        assert live_store.has_shifts_archived is True
        assert live_store.has_volunteers_archived is True
        assert live_store.has_volunteers_source is True
        assert live_store.has_volunteers_availability_source is True
        assert live_store.get_shift("T01") is None
        assert live_store.get_volunteer("v_009") is None

        client = TestClient(app)
        apply_res = client.post(
            "/api/v1/volunteers/apply",
            json={
                "full_name": "Compat Walkin",
                "email": "compat.walkin@example.md",
                "availability_slots": [
                    {"day": "sat", "start_time": "08:00", "end_time": "16:00"}
                ],
            },
        )
        assert apply_res.status_code == 201, apply_res.text
        vid = apply_res.json()["volunteer_id"]
        tok = apply_res.json()["token"]

        row = repo._conn.execute(
            "SELECT source, availability_source, archived FROM volunteers WHERE id = ?",
            (vid,),
        ).fetchone()
        assert (row["source"], row["availability_source"], row["archived"]) == (
            "walk_in",
            "manual",
            0,
        )

        # Updating availability keeps availability_source='manual'
        up = client.put(
            "/api/v1/volunteer/me/availability",
            headers=_auth(tok),
            json={
                "availability_slots": [
                    {"day": "sun", "start_time": "09:00", "end_time": "17:00"}
                ]
            },
        )
        assert up.status_code == 200

        # Withdraw archives row instead of hard-deleting when archived column exists
        wd = client.delete("/api/v1/volunteer/me/application", headers=_auth(tok))
        assert wd.status_code == 200
        assert wd.json()["archived"] is True
        row_after = repo._conn.execute(
            "SELECT archived FROM volunteers WHERE id = ?",
            (vid,),
        ).fetchone()
        assert row_after is not None and row_after["archived"] == 1
        assert live_store.get_volunteer(vid) is None
    finally:
        app.dependency_overrides.clear()
        repo.close()

