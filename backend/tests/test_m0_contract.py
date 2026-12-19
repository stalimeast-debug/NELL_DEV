"""Contract, security (PII stripping), business-rule, and smoke tests for M0."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.store.mock_state import covers, overlaps, store


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def reset_state(client: TestClient) -> None:
    res = client.post("/api/v1/dev/reset")
    assert res.status_code == 200
    assert res.json() == {"reset": True}


def _login(client: TestClient, username: str, password: str) -> str:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert "token" in body
    assert body["user"]["username"] == username
    return body["token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_fixture_sanity_initial_summary(client: TestClient) -> None:
    res = client.get("/api/v1/public/schedule")
    assert res.status_code == 200
    summary = res.json()["summary"]
    assert summary["total_shifts"] == 14
    assert summary["covered_shifts"] == 4
    assert summary["uncovered_shifts"] == 10
    assert summary["unique_assigned_volunteers"] == 16
    assert summary["total_planned_hours"] == 102.0
    assert summary["total_worked_hours"] == 15.75

    vol_token = _login(client, "volunteer", "volunteer123")
    my_res = client.get("/api/v1/volunteer/my-schedule", headers=_auth(vol_token))
    assert my_res.status_code == 200
    my_body = my_res.json()
    assert my_body["volunteer_id"] == "v_001"
    assert len(my_body["shifts"]) == 2
    assert my_body["total_planned_hours"] == 8.0
    assert my_body["total_worked_hours"] == 4.0


def test_auth_login_me_logout_and_401_cases(client: TestClient) -> None:
    for user, pwd, role in (
        ("organizer", "organizer123", "organizer"),
        ("coordinator", "coordinator123", "coordinator"),
        ("volunteer", "volunteer123", "volunteer"),
    ):
        token = _login(client, user, pwd)
        me_res = client.get("/api/v1/auth/me", headers=_auth(token))
        assert me_res.status_code == 200
        assert me_res.json()["role"] == role

    bad_pwd = client.post(
        "/api/v1/auth/login",
        json={"username": "organizer", "password": "wrong-password"},
    )
    assert bad_pwd.status_code == 401
    assert bad_pwd.json()["error"]["code"] == "INVALID_CREDENTIALS"

    no_tok = client.get("/api/v1/auth/me")
    assert no_tok.status_code == 401
    assert no_tok.json()["error"]["code"] == "UNAUTHORIZED"

    garbage = client.get("/api/v1/auth/me", headers=_auth("garbage-token"))
    assert garbage.status_code == 401
    assert garbage.json()["error"]["code"] == "UNAUTHORIZED"

    temp_token = _login(client, "coordinator", "coordinator123")
    logout_res = client.post("/api/v1/auth/logout", headers=_auth(temp_token))
    assert logout_res.status_code == 204

    after_logout = client.get("/api/v1/auth/me", headers=_auth(temp_token))
    assert after_logout.status_code == 401
    assert after_logout.json()["error"]["code"] == "UNAUTHORIZED"


def test_pii_stripping_strict_server_side(client: TestClient) -> None:
    org_token = _login(client, "organizer", "organizer123")
    coord_token = _login(client, "coordinator", "coordinator123")
    vol_token = _login(client, "volunteer", "volunteer123")

    org_res = client.get("/api/v1/volunteers", headers=_auth(org_token))
    assert org_res.status_code == 200
    org_items = org_res.json()["items"]
    assert len(org_items) == 20
    assert all("pii" in item for item in org_items)
    v001 = next(item for item in org_items if item["id"] == "v_001")
    assert v001["pii"]["email"] == "gheorghe.railean@gmail.com"
    assert v001["pii"]["phone"].startswith("+373")
    assert isinstance(v001["pii"]["age"], int)

    coord_res = client.get("/api/v1/volunteers", headers=_auth(coord_token))
    assert coord_res.status_code == 200
    assert all("pii" not in item for item in coord_res.json()["items"])
    for forbidden in ("+373", "@gmail.com", '"age"', '"pii"'):
        assert forbidden not in coord_res.text

    pub_res = client.get("/api/v1/public/schedule")
    assert pub_res.status_code == 200
    for forbidden in ("+373", "@gmail.com", '"age"', '"pii"'):
        assert forbidden not in pub_res.text

    my_res = client.get("/api/v1/volunteer/my-schedule", headers=_auth(vol_token))
    assert my_res.status_code == 200
    for forbidden in ("+373", "@gmail.com", '"age"', '"pii"'):
        assert forbidden not in my_res.text


def test_rbac_403_and_volunteer_self_access(client: TestClient) -> None:
    coord_token = _login(client, "coordinator", "coordinator123")
    vol_token = _login(client, "volunteer", "volunteer123")

    valid_csv = b"Name,Email,Availability\nTest User,test@example.com,sambata\n"
    for token in (coord_token, vol_token):
        r_import = client.post(
            "/api/v1/import/volunteers",
            headers=_auth(token),
            files={"file": ("volunteers.csv", valid_csv, "text/csv")},
        )
        assert r_import.status_code == 403
        assert r_import.json()["error"]["code"] == "FORBIDDEN"

        r_auto = client.post(
            "/api/v1/shifts/auto-assign",
            headers=_auth(token),
            json={"reset_existing": False},
        )
        assert r_auto.status_code == 403
        assert r_auto.json()["error"]["code"] == "FORBIDDEN"

        r_assign = client.post(
            "/api/v1/shifts/T01/assignments",
            headers=_auth(token),
            json={"volunteer_id": "v_008"},
        )
        assert r_assign.status_code == 403
        assert r_assign.json()["error"]["code"] == "FORBIDDEN"

    other_vol = client.get("/api/v1/volunteers/v_002", headers=_auth(vol_token))
    assert other_vol.status_code == 403
    assert other_vol.json()["error"]["code"] == "FORBIDDEN"

    own_vol = client.get("/api/v1/volunteers/v_001", headers=_auth(vol_token))
    assert own_vol.status_code == 200
    assert "pii" not in own_vol.json()
    for forbidden in ("+373", "@gmail.com", '"age"', '"pii"'):
        assert forbidden not in own_vol.text


def test_search_and_candidates(client: TestClient) -> None:
    org_token = _login(client, "organizer", "organizer123")
    coord_token = _login(client, "coordinator", "coordinator123")

    coord_search = client.get(
        "/api/v1/volunteers",
        params={"search": "gmail"},
        headers=_auth(coord_token),
    )
    assert coord_search.status_code == 200
    assert coord_search.json()["total"] == 0

    org_search = client.get(
        "/api/v1/volunteers",
        params={"search": "eugen.cucu"},
        headers=_auth(org_token),
    )
    assert org_search.status_code == 200
    ids = [item["id"] for item in org_search.json()["items"]]
    assert "v_002" in ids

    cand_res = client.get("/api/v1/shifts/T12/candidates", headers=_auth(org_token))
    assert cand_res.status_code == 200
    cand_ids = [item["id"] for item in cand_res.json()["items"]]
    assert "v_019" in cand_ids
    assert "v_009" not in cand_ids
    assert "v_003" not in cand_ids


def test_assignment_rules_and_lifecycle(client: TestClient) -> None:
    org_token = _login(client, "organizer", "organizer123")

    assign_res = client.post(
        "/api/v1/shifts/T01/assignments",
        headers=_auth(org_token),
        json={"volunteer_id": "v_008"},
    )
    assert assign_res.status_code == 201
    assert assign_res.json()["shift_coverage"]["assigned_count"] == 3

    del_res = client.delete(
        "/api/v1/shifts/T01/assignments/v_008",
        headers=_auth(org_token),
    )
    assert del_res.status_code == 200
    assert del_res.json()["shift_coverage"]["assigned_count"] == 2

    full_res = client.post(
        "/api/v1/shifts/T05/assignments",
        headers=_auth(org_token),
        json={"volunteer_id": "v_006"},
    )
    assert full_res.status_code == 409
    assert full_res.json()["error"]["code"] == "SHIFT_FULL"

    overlap_res = client.post(
        "/api/v1/shifts/T04/assignments",
        headers=_auth(org_token),
        json={"volunteer_id": "v_006"},
    )
    assert overlap_res.status_code == 409
    assert overlap_res.json()["error"]["code"] == "SHIFT_OVERLAP"

    not_avail_res = client.post(
        "/api/v1/shifts/T04/assignments",
        headers=_auth(org_token),
        json={"volunteer_id": "v_009"},
    )
    assert not_avail_res.status_code == 422
    assert not_avail_res.json()["error"]["code"] == "NOT_AVAILABLE"

    already_res = client.post(
        "/api/v1/shifts/T03/assignments",
        headers=_auth(org_token),
        json={"volunteer_id": "v_006"},
    )
    assert already_res.status_code == 409
    assert already_res.json()["error"]["code"] == "ALREADY_ASSIGNED"


def test_checkin_worked_hours_and_public_schedule_sync(client: TestClient) -> None:
    coord_token = _login(client, "coordinator", "coordinator123")

    r_present = client.put(
        "/api/v1/shifts/T03/assignments/v_006/checkin",
        headers=_auth(coord_token),
        json={"checkin_status": "present"},
    )
    assert r_present.status_code == 200
    assert r_present.json()["assignment"]["worked_hours"] == 4.0

    pub_after_present = client.get("/api/v1/public/schedule")
    assert pub_after_present.status_code == 200
    assert pub_after_present.json()["summary"]["total_worked_hours"] == 19.75

    r_late_15 = client.put(
        "/api/v1/shifts/T03/assignments/v_006/checkin",
        headers=_auth(coord_token),
        json={"checkin_status": "late", "late_minutes": 15},
    )
    assert r_late_15.status_code == 200
    assert r_late_15.json()["assignment"]["worked_hours"] == 3.75

    r_late_default = client.put(
        "/api/v1/shifts/T03/assignments/v_006/checkin",
        headers=_auth(coord_token),
        json={"checkin_status": "late"},
    )
    assert r_late_default.status_code == 200
    assert r_late_default.json()["assignment"]["late_minutes"] == 15
    assert r_late_default.json()["assignment"]["worked_hours"] == 3.75

    r_absent = client.put(
        "/api/v1/shifts/T03/assignments/v_006/checkin",
        headers=_auth(coord_token),
        json={"checkin_status": "absent"},
    )
    assert r_absent.status_code == 200
    assert r_absent.json()["assignment"]["worked_hours"] == 0.0


@pytest.mark.parametrize("reset_existing", [False, True])
def test_auto_assign_invariants(client: TestClient, reset_existing: bool) -> None:
    org_token = _login(client, "organizer", "organizer123")
    res = client.post(
        "/api/v1/shifts/auto-assign",
        headers=_auth(org_token),
        json={"reset_existing": reset_existing},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["assigned_total"] > 0

    shifts_by_id = {s.id: s for s in store.shifts}
    vols_by_id = {v.id: v for v in store.volunteers}

    # No shift exceeds max_volunteers
    for shift in store.shifts:
        assigned = store.assignments_for_shift(shift.id)
        assert len(assigned) <= shift.max_volunteers

    # Every assignment is covered by availability and no volunteer has overlapping shifts
    by_vol: dict[str, list[str]] = {}
    for a in store.assignments:
        shift = shifts_by_id[a.shift_id]
        vol = vols_by_id[a.volunteer_id]
        assert covers(vol, shift)
        by_vol.setdefault(vol.id, []).append(shift.id)

    for shift_ids in by_vol.values():
        for i in range(len(shift_ids)):
            for j in range(i + 1, len(shift_ids)):
                assert not overlaps(shifts_by_id[shift_ids[i]], shifts_by_id[shift_ids[j]])


def test_import_validation_and_valid_reports(client: TestClient) -> None:
    org_token = _login(client, "organizer", "organizer123")

    bad_files = [
        ("empty.csv", b"", "text/csv"),
        ("x.csv", b"\x00\x01", "text/csv"),
        ("photo.png", b"not-a-csv,col2\n1,2\n", "image/png"),
    ]
    for filename, content, mime in bad_files:
        res = client.post(
            "/api/v1/import/volunteers",
            headers=_auth(org_token),
            files={"file": (filename, content, mime)},
        )
        assert res.status_code == 400
        err = res.json()["error"]
        assert err["code"] == "INVALID_CSV"
        assert isinstance(err["message"], str) and err["message"]

    vols_csv = (
        "Nume,Email,Disponibilitate\n"
        "Alice One,alice@example.com,sâmbătă\n"
        "Alice Dup,ALICE@example.com,ambele zile\n"
        "Bob Two,bob@example.com,depinde\n"
    ).encode("utf-8")
    vol_res = client.post(
        "/api/v1/import/volunteers",
        headers=_auth(org_token),
        files={"file": ("volunteers.csv", vols_csv, "text/csv")},
    )
    assert vol_res.status_code == 200
    v_body = vol_res.json()
    assert v_body["raw_volunteer_rows"] == 3
    assert v_body["unique_volunteers"] == 2
    assert v_body["merged_duplicate_groups"] == 1
    assert v_body["duplicate_rows_removed"] == 1
    assert v_body["availability_breakdown"]["valid"] == 2
    assert v_body["availability_breakdown"]["unknown"] == 1

    shifts_csv = (
        "ID,Zi,Interval,Post\n"
        "T01,Sâmbătă,09:00-13:00,Înregistrare\n"
        "T02,Duminică,09:00-13:00,Logistică\n"
    ).encode("utf-8")
    shift_res = client.post(
        "/api/v1/import/shifts",
        headers=_auth(org_token),
        files={"file": ("shifts.csv", shifts_csv, "text/csv")},
    )
    assert shift_res.status_code == 200
    s_body = shift_res.json()
    assert s_body["shifts_count"] == 2
    assert s_body["event_days"] == ["Sâmbătă", "Duminică"]


def test_dev_reset_restores_initial_state(client: TestClient) -> None:
    org_token = _login(client, "organizer", "organizer123")
    client.post(
        "/api/v1/shifts/T01/assignments",
        headers=_auth(org_token),
        json={"volunteer_id": "v_008"},
    )
    client.put(
        "/api/v1/shifts/T03/assignments/v_006/checkin",
        headers=_auth(org_token),
        json={"checkin_status": "present"},
    )

    reset_res = client.post("/api/v1/dev/reset")
    assert reset_res.status_code == 200
    assert reset_res.json() == {"reset": True}

    summary = client.get("/api/v1/public/schedule").json()["summary"]
    assert summary["covered_shifts"] == 4
    assert summary["uncovered_shifts"] == 10
    assert summary["total_planned_hours"] == 102.0
    assert summary["total_worked_hours"] == 15.75
