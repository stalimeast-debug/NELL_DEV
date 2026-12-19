"""M1 backend end-to-end integration tests:
Real HTTP (FastAPI TestClient) + Parser (BE-1) + Scheduler (BE-2) + SQLite (BE-3).
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

import pytest
from fastapi.testclient import TestClient

from app.dependencies import (
    _resolve_db_path,
    get_checkin_service,
    get_import_service,
    get_schedule_view_service,
    get_scheduler_service,
    get_security_service,
)
from app.main import app
from app.repositories.sqlite_repo import SQLiteRepository
from app.services.checkin import CheckinService
from app.services.import_service import ImportService
from app.services.parser.csv_parser import CsvParser
from app.services.schedule_view import ScheduleViewService
from app.services.scheduler import SchedulerService
from app.services.security import SecurityService

REPO_ROOT = Path(__file__).resolve().parents[2]


def _find_csv(filename: str) -> Optional[Path]:
    for candidate in (REPO_ROOT / "data" / filename, REPO_ROOT.parent / filename):
        if candidate.is_file():
            return candidate
    return None


TURE_CSV = _find_csv("ture.csv")
VOLUNTARI_CSV = _find_csv("voluntari.csv")


@contextmanager
def _wired_sqlite_client(
    db_path: Path,
    *,
    seed_fixtures_if_empty: bool = True,
) -> Iterator[tuple[TestClient, SQLiteRepository]]:
    """Wire FastAPI app to a file-backed SQLiteRepository and guarantee clean close."""
    repo = SQLiteRepository(db_path=db_path, seed_fixtures_if_empty=seed_fixtures_if_empty)
    security = SecurityService(repo)
    import_svc = ImportService(repo, CsvParser())
    scheduler = SchedulerService(repo)
    checkin = CheckinService(repo)
    schedule_view = ScheduleViewService(repo, scheduler, security)

    app.dependency_overrides[get_security_service] = lambda: security
    app.dependency_overrides[get_import_service] = lambda: import_svc
    app.dependency_overrides[get_scheduler_service] = lambda: scheduler
    app.dependency_overrides[get_checkin_service] = lambda: checkin
    app.dependency_overrides[get_schedule_view_service] = lambda: schedule_view

    try:
        yield TestClient(app), repo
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


def _slot_covers_shift(slot: dict[str, Any], shift: dict[str, Any]) -> bool:
    return (
        slot["day"] == shift["day"]
        and slot["start_time"] <= shift["start_time"]
        and slot["end_time"] >= shift["end_time"]
    )


def _shifts_overlap(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return (
        a["day"] == b["day"]
        and a["start_time"] < b["end_time"]
        and b["start_time"] < a["end_time"]
    )


# ---------------------------------------------------------------------------
# 1. Default DB path configuration check
# ---------------------------------------------------------------------------


def test_resolve_db_path_env_and_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VOLUNTEER_DB_PATH", raising=False)
    default_path = _resolve_db_path()
    assert isinstance(default_path, Path)
    assert default_path == REPO_ROOT / "backend" / "data" / "event.db"

    monkeypatch.setenv("VOLUNTEER_DB_PATH", ":memory:")
    assert _resolve_db_path() == ":memory:"


# ---------------------------------------------------------------------------
# 2. Full lifecycle on real CSVs + SQLite persistence across restart + re-import
# ---------------------------------------------------------------------------


@pytest.mark.skipif(
    TURE_CSV is None or VOLUNTARI_CSV is None,
    reason="Real ture.csv / voluntari.csv not found in <repo>/data/ or <repo>/../",
)
def test_real_csv_full_lifecycle_and_restart_persistence(tmp_path: Path) -> None:
    assert TURE_CSV is not None and VOLUNTARI_CSV is not None
    db_file = tmp_path / "e2e.db"

    ture_bytes = TURE_CSV.read_bytes()
    voluntari_bytes = VOLUNTARI_CSV.read_bytes()

    with _wired_sqlite_client(db_file, seed_fixtures_if_empty=True) as (client, _repo):
        # 1. Organizer logs in and imports real shifts + volunteers CSVs.
        org_token = _login(client, "organizer", "organizer123")

        imp_shifts = client.post(
            "/api/v1/import/shifts",
            headers=_auth(org_token),
            files={"file": ("ture.csv", ture_bytes, "text/csv")},
        )
        assert imp_shifts.status_code == 200, imp_shifts.text
        imp_shifts_body = imp_shifts.json()
        assert imp_shifts_body["shifts_count"] == 14
        assert imp_shifts_body["event_days"] == ["Sâmbătă", "Duminică"]

        imp_vols = client.post(
            "/api/v1/import/volunteers",
            headers=_auth(org_token),
            files={"file": ("voluntari.csv", voluntari_bytes, "text/csv")},
        )
        assert imp_vols.status_code == 200, imp_vols.text
        imp_vols_body = imp_vols.json()
        assert imp_vols_body["shifts_count"] == 14
        assert imp_vols_body["unique_volunteers"] == 120

        # 2. Verify GET /shifts (14) and GET /volunteers (120 with organizer PII).
        shifts_res = client.get("/api/v1/shifts", headers=_auth(org_token))
        assert shifts_res.status_code == 200
        shifts_before = shifts_res.json()["items"]
        assert len(shifts_before) == 14

        vols_res = client.get("/api/v1/volunteers", headers=_auth(org_token))
        assert vols_res.status_code == 200
        vols_body = vols_res.json()
        assert vols_body["total"] == 120
        assert len(vols_body["items"]) == 120
        assert all("pii" in item for item in vols_body["items"])
        vols_by_id = {item["id"]: item for item in vols_body["items"]}

        # 3. Run MRV auto-assign and verify performance (< 1.0s) and all hard invariants.
        started = time.perf_counter()
        auto_res = client.post(
            "/api/v1/shifts/auto-assign",
            headers=_auth(org_token),
            json={"reset_existing": True},
        )
        elapsed = time.perf_counter() - started
        assert auto_res.status_code == 200, auto_res.text
        assert elapsed < 1.0, f"auto-assign exceeded 1.0s budget: {elapsed:.3f}s"
        auto_body = auto_res.json()
        assert auto_body["assigned_total"] > 0

        assigned_shifts = client.get("/api/v1/shifts", headers=_auth(org_token)).json()["items"]
        shifts_by_id = {s["id"]: s for s in assigned_shifts}
        vol_shift_map: dict[str, list[dict[str, Any]]] = {}
        expected_uncovered: list[str] = []

        for shift in assigned_shifts:
            assignments = shift["assignments"]
            # No max_volunteers breach.
            assert len(assignments) <= shift["max_volunteers"]
            if len(assignments) < shift["min_volunteers"]:
                expected_uncovered.append(shift["id"])
            for asgn in assignments:
                vol = vols_by_id[asgn["volunteer_id"]]
                # No availability violation.
                assert any(
                    _slot_covers_shift(slot, shift) for slot in vol["availability_slots"]
                ), f"{vol['id']} is not available for {shift['id']}"
                vol_shift_map.setdefault(vol["id"], []).append(shift)

        # No overlapping shifts per volunteer.
        for vid, v_shifts in vol_shift_map.items():
            for i in range(len(v_shifts)):
                for j in range(i + 1, len(v_shifts)):
                    assert not _shifts_overlap(v_shifts[i], v_shifts[j]), (
                        f"Volunteer {vid} has overlapping shifts "
                        f"{v_shifts[i]['id']} and {v_shifts[j]['id']}"
                    )

        # Accurate uncovered_shift_ids.
        assert set(auto_body["uncovered_shift_ids"]) == set(expected_uncovered)
        assert auto_body["uncovered_shifts_count"] == len(expected_uncovered)

        # 4. Login as coordinator and perform present, late(15), absent check-ins.
        coord_token = _login(client, "coordinator", "coordinator123")
        flat_assignments: list[tuple[dict[str, Any], dict[str, Any]]] = [
            (s, a) for s in assigned_shifts for a in s["assignments"]
        ]
        assert len(flat_assignments) >= 3
        (s_present, a_present), (s_late, a_late), (s_absent, a_absent) = flat_assignments[:3]

        r_present = client.put(
            f"/api/v1/shifts/{s_present['id']}/assignments/{a_present['volunteer_id']}/checkin",
            headers=_auth(coord_token),
            json={"checkin_status": "present"},
        )
        assert r_present.status_code == 200, r_present.text
        exp_present_hours = round(float(s_present["duration_hours"]), 2)
        assert r_present.json()["assignment"]["checkin_status"] == "present"
        assert r_present.json()["assignment"]["late_minutes"] == 0
        assert r_present.json()["assignment"]["worked_hours"] == exp_present_hours

        r_late = client.put(
            f"/api/v1/shifts/{s_late['id']}/assignments/{a_late['volunteer_id']}/checkin",
            headers=_auth(coord_token),
            json={"checkin_status": "late", "late_minutes": 15},
        )
        assert r_late.status_code == 200, r_late.text
        exp_late_hours = round(float(s_late["duration_hours"]) - 0.25, 2)
        assert r_late.json()["assignment"]["checkin_status"] == "late"
        assert r_late.json()["assignment"]["late_minutes"] == 15
        assert r_late.json()["assignment"]["worked_hours"] == exp_late_hours

        r_absent = client.put(
            f"/api/v1/shifts/{s_absent['id']}/assignments/{a_absent['volunteer_id']}/checkin",
            headers=_auth(coord_token),
            json={"checkin_status": "absent"},
        )
        assert r_absent.status_code == 200, r_absent.text
        assert r_absent.json()["assignment"]["checkin_status"] == "absent"
        assert r_absent.json()["assignment"]["late_minutes"] == 0
        assert r_absent.json()["assignment"]["worked_hours"] == 0.0

        expected_total_worked = round(exp_present_hours + exp_late_hours, 2)

        # 5. Public schedule (unauthenticated) reflects updated hours and coverage with 0 PII.
        pub_before = client.get("/api/v1/public/schedule")
        assert pub_before.status_code == 200
        pub_before_json = pub_before.json()
        assert pub_before_json["summary"]["total_shifts"] == 14
        assert pub_before_json["summary"]["total_worked_hours"] == expected_total_worked
        assert '"pii"' not in pub_before.text
        assert "+373" not in pub_before.text
        assert "@gmail.com" not in pub_before.text

        shifts_snapshot = client.get("/api/v1/shifts", headers=_auth(org_token)).json()["items"]
        vols_snapshot = client.get("/api/v1/volunteers", headers=_auth(org_token)).json()["items"]

    # 6. Restart simulation: fresh SQLiteRepository on the same e2e.db file.
    with _wired_sqlite_client(db_file, seed_fixtures_if_empty=True) as (client2, _repo2):
        # Persisted sessions survive restart.
        me_org = client2.get("/api/v1/auth/me", headers=_auth(org_token))
        assert me_org.status_code == 200 and me_org.json()["role"] == "organizer"
        me_coord = client2.get("/api/v1/auth/me", headers=_auth(coord_token))
        assert me_coord.status_code == 200 and me_coord.json()["role"] == "coordinator"

        # All 14 shifts, 120 volunteers, assignments, check-ins, and worked hours match 1-to-1
        # and were NOT overwritten by the 20 M0 demo fixtures.
        shifts_after = client2.get("/api/v1/shifts", headers=_auth(org_token)).json()["items"]
        vols_after = client2.get("/api/v1/volunteers", headers=_auth(org_token)).json()["items"]
        assert len(shifts_after) == 14
        assert len(vols_after) == 120
        assert shifts_after == shifts_snapshot
        assert vols_after == vols_snapshot

        pub_after = client2.get("/api/v1/public/schedule")
        assert pub_after.status_code == 200
        assert pub_after.json()["summary"] == pub_before_json["summary"]
        assert pub_after.json()["shifts"] == pub_before_json["shifts"]
        assert pub_after.json()["summary"]["total_worked_hours"] == expected_total_worked

        # Check persisted check-in details explicitly.
        reloaded_by_id = {s["id"]: s for s in shifts_after}
        asgn_p = next(
            a
            for a in reloaded_by_id[s_present["id"]]["assignments"]
            if a["volunteer_id"] == a_present["volunteer_id"]
        )
        asgn_l = next(
            a
            for a in reloaded_by_id[s_late["id"]]["assignments"]
            if a["volunteer_id"] == a_late["volunteer_id"]
        )
        asgn_a = next(
            a
            for a in reloaded_by_id[s_absent["id"]]["assignments"]
            if a["volunteer_id"] == a_absent["volunteer_id"]
        )
        assert asgn_p["checkin_status"] == "present" and asgn_p["worked_hours"] == exp_present_hours
        assert (
            asgn_l["checkin_status"] == "late"
            and asgn_l["late_minutes"] == 15
            and asgn_l["worked_hours"] == exp_late_hours
        )
        assert asgn_a["checkin_status"] == "absent" and asgn_a["worked_hours"] == 0.0

        # 7. Re-import clears stale assignments cleanly without FK or KeyError issues.
        reimp = client2.post(
            "/api/v1/import/shifts",
            headers=_auth(org_token),
            files={"file": ("ture.csv", ture_bytes, "text/csv")},
        )
        assert reimp.status_code == 200
        pub_cleared = client2.get("/api/v1/public/schedule")
        assert pub_cleared.status_code == 200
        assert pub_cleared.json()["summary"]["total_worked_hours"] == 0.0
        assert pub_cleared.json()["summary"]["unique_assigned_volunteers"] == 0


# ---------------------------------------------------------------------------
# 3. Negative, security (PII stripping & search isolation), and dirty-data E2E
# ---------------------------------------------------------------------------


def test_negative_security_and_dirty_data_e2e(tmp_path: Path) -> None:
    db_file = tmp_path / "security_e2e.db"

    with _wired_sqlite_client(db_file, seed_fixtures_if_empty=True) as (client, _repo):
        org_token = _login(client, "organizer", "organizer123")
        coord_token = _login(client, "coordinator", "coordinator123")
        vol_token = _login(client, "volunteer", "volunteer123")

        # If real CSVs exist, load them so we test security on real 120-volunteer data too.
        if TURE_CSV is not None and VOLUNTARI_CSV is not None:
            assert (
                client.post(
                    "/api/v1/import/shifts",
                    headers=_auth(org_token),
                    files={"file": ("ture.csv", TURE_CSV.read_bytes(), "text/csv")},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/v1/import/volunteers",
                    headers=_auth(org_token),
                    files={"file": ("voluntari.csv", VOLUNTARI_CSV.read_bytes(), "text/csv")},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    "/api/v1/shifts/auto-assign",
                    headers=_auth(org_token),
                    json={"reset_existing": True},
                ).status_code
                == 200
            )

        # 3a. Strict server-side PII omission across coordinator, volunteer, and public endpoints.
        non_organizer_checks = [
            ("coordinator /volunteers", "/api/v1/volunteers", _auth(coord_token)),
            ("coordinator /volunteers/v_001", "/api/v1/volunteers/v_001", _auth(coord_token)),
            ("coordinator /shifts", "/api/v1/shifts", _auth(coord_token)),
            ("volunteer /volunteers/v_001", "/api/v1/volunteers/v_001", _auth(vol_token)),
            ("volunteer /shifts", "/api/v1/shifts", _auth(vol_token)),
            ("volunteer /volunteer/my-schedule", "/api/v1/volunteer/my-schedule", _auth(vol_token)),
            ("public /public/schedule", "/api/v1/public/schedule", {}),
        ]
        for label, path, headers in non_organizer_checks:
            res = client.get(path, headers=headers)
            assert res.status_code == 200, f"{label} failed: {res.status_code} {res.text}"
            body = res.json()
            if isinstance(body, dict) and "items" in body:
                assert all("pii" not in item for item in body["items"]), f"pii key in {label}"
            elif isinstance(body, dict):
                assert "pii" not in body, f"pii key in {label}"
            for forbidden in ('"pii"', "+373", "@gmail.com"):
                assert forbidden not in res.text, f"PII leak ({forbidden}) in {label}"

        # 3b. Coordinator search MUST NOT match phone, email, or SQL LIKE wildcards.
        for blocked_q in ("+373", "@gmail.com", "%"):
            c_res = client.get(
                "/api/v1/volunteers",
                params={"search": blocked_q},
                headers=_auth(coord_token),
            )
            assert c_res.status_code == 200
            assert c_res.json() == {"total": 0, "items": []}, (
                f"Coordinator search {blocked_q!r} leaked results"
            )

        # Organizer CAN search by phone/email, while % remains safely escaped.
        for allowed_q in ("+373", "@gmail.com"):
            o_res = client.get(
                "/api/v1/volunteers",
                params={"search": allowed_q},
                headers=_auth(org_token),
            )
            assert o_res.status_code == 200
            assert o_res.json()["total"] > 0
            assert all("pii" in item for item in o_res.json()["items"])

        o_wildcard = client.get(
            "/api/v1/volunteers",
            params={"search": "%"},
            headers=_auth(org_token),
        )
        assert o_wildcard.status_code == 200
        assert o_wildcard.json() == {"total": 0, "items": []}

        # 3c. Dirty / malformed CSV uploads return 400 INVALID_CSV in standard error envelope.
        before_vols_total = client.get("/api/v1/volunteers", headers=_auth(org_token)).json()[
            "total"
        ]
        bad_payloads = [
            ("empty.csv", b"", "text/csv"),
            ("binary.csv", b"\x00\xff\xfe\x00\x01", "text/csv"),
            ("missing_cols.csv", b"col_a,col_b\nval_1,val_2\n", "text/csv"),
        ]
        for filename, content, mime in bad_payloads:
            for endpoint in ("/api/v1/import/volunteers", "/api/v1/import/shifts"):
                res = client.post(
                    endpoint,
                    headers=_auth(org_token),
                    files={"file": (filename, content, mime)},
                )
                assert res.status_code == 400, f"{endpoint} {filename}: {res.status_code} {res.text}"
                err_body = res.json()
                assert set(err_body.keys()) == {"error"}
                assert err_body["error"]["code"] == "INVALID_CSV"
                assert isinstance(err_body["error"]["message"], str) and err_body["error"]["message"]
                assert isinstance(err_body["error"]["details"], dict)

        # Failed imports must not corrupt existing SQLite data.
        assert (
            client.get("/api/v1/volunteers", headers=_auth(org_token)).json()["total"]
            == before_vols_total
        )

        # 3d. Negative late_minutes on check-in returns 422 VALIDATION_ERROR.
        shifts = client.get("/api/v1/shifts", headers=_auth(org_token)).json()["items"]
        target_shift = next(s for s in shifts if s["assignments"])
        target_vol_id = target_shift["assignments"][0]["volunteer_id"]

        bad_checkin = client.put(
            f"/api/v1/shifts/{target_shift['id']}/assignments/{target_vol_id}/checkin",
            headers=_auth(coord_token),
            json={"checkin_status": "late", "late_minutes": -5},
        )
        assert bad_checkin.status_code == 422, bad_checkin.text
        err = bad_checkin.json()
        assert set(err.keys()) == {"error"}
        assert err["error"]["code"] == "VALIDATION_ERROR"
        assert isinstance(err["error"]["message"], str)
        assert isinstance(err["error"]["details"], dict)


# ---------------------------------------------------------------------------
# 4. Regression tests for QA findings (all-event-days phrases & MRV feasibility)
# ---------------------------------------------------------------------------


def test_all_event_days_phrases_multi_day_e2e(tmp_path: Path) -> None:
    db_file = tmp_path / "all_days_e2e.db"
    shifts_csv = (
        "ID,Day,Start,End,Post,Min,Max\n"
        "W01,Mon,09:00,12:00,Info,1,3\n"
        "W02,Tue,09:00,12:00,Info,1,3\n"
        "W03,Wed,09:00,12:00,Info,1,3\n"
        "W04,Thu,09:00,12:00,Info,1,3\n"
        "W05,Fri,09:00,12:00,Info,1,3\n"
    ).encode("utf-8")
    volunteers_csv = (
        "Nume,Email,Telefon,Disponibilitate\n"
        "Radu Ionescu,radu@test.md,+37369100001,toate zilele\n"
        "Dorian Vrabie,dorian@test.md,+37369100002,every day\n"
        "Elena Orlova,elena@test.md,+37369100003,все дни\n"
        "Mădălina Chiriac,madalina@test.md,+37369100004,\"nu pot luni; toate zilele\"\n"
    ).encode("utf-8")

    with _wired_sqlite_client(db_file, seed_fixtures_if_empty=True) as (client, _repo):
        org_token = _login(client, "organizer", "organizer123")

        r_shifts = client.post(
            "/api/v1/import/shifts",
            headers=_auth(org_token),
            files={"file": ("shifts.csv", shifts_csv, "text/csv")},
        )
        assert r_shifts.status_code == 200, r_shifts.text

        r_vols = client.post(
            "/api/v1/import/volunteers",
            headers=_auth(org_token),
            files={"file": ("volunteers.csv", volunteers_csv, "text/csv")},
        )
        assert r_vols.status_code == 200, r_vols.text
        breakdown = r_vols.json()["availability_breakdown"]
        assert breakdown["valid"] == 4
        assert breakdown["unknown"] == 0

        items = client.get("/api/v1/volunteers", headers=_auth(org_token)).json()["items"]
        by_name = {v["full_name"]: v for v in items}
        for name in ("Radu Ionescu", "Dorian Vrabie", "Elena Orlova"):
            assert [s["day"] for s in by_name[name]["availability_slots"]] == [
                "mon",
                "tue",
                "wed",
                "thu",
                "fri",
            ]
        assert [s["day"] for s in by_name["Mădălina Chiriac"]["availability_slots"]] == [
            "tue",
            "wed",
            "thu",
            "fri",
        ]


def test_infeasible_shift_does_not_starve_feasible_competitor_e2e(tmp_path: Path) -> None:
    db_file = tmp_path / "shortage_e2e.db"
    shifts_csv = (
        "ID,Day,Start,End,Post,Min,Max\n"
        "CR1,Mon,09:00,13:00,Security,4,6\n"
        "CR2,Mon,10:00,14:00,Entry,1,1\n"
        "CR3,Tue,09:00,13:00,Info,1,2\n"
    ).encode("utf-8")
    volunteers_csv = (
        "Nume,Email,Telefon,Disponibilitate\n"
        "Boris Leca,boris@crisis.md,+37369202001,luni 08:00-16:00\n"
        "Tamara Cucu,tamara@crisis.md,+37369202002,luni 08:00-16:00\n"
        "Nicu Răileanu,nicu@crisis.md,+37369202003,marți 08:00-16:00\n"
    ).encode("utf-8")

    with _wired_sqlite_client(db_file, seed_fixtures_if_empty=True) as (client, _repo):
        org_token = _login(client, "organizer", "organizer123")

        assert (
            client.post(
                "/api/v1/import/shifts",
                headers=_auth(org_token),
                files={"file": ("shifts.csv", shifts_csv, "text/csv")},
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/import/volunteers",
                headers=_auth(org_token),
                files={"file": ("volunteers.csv", volunteers_csv, "text/csv")},
            ).status_code
            == 200
        )

        auto_res = client.post(
            "/api/v1/shifts/auto-assign",
            headers=_auth(org_token),
            json={"reset_existing": True},
        )
        assert auto_res.status_code == 200, auto_res.text
        auto_body = auto_res.json()
        assert auto_body["uncovered_shift_ids"] == ["CR1"]
        assert auto_body["uncovered_shifts_count"] == 1

        shifts_by_id = {
            s["id"]: s
            for s in client.get("/api/v1/shifts", headers=_auth(org_token)).json()["items"]
        }
        assert len(shifts_by_id["CR2"]["assignments"]) == 1
        assert len(shifts_by_id["CR3"]["assignments"]) == 1
        assert len(shifts_by_id["CR1"]["assignments"]) == 1
