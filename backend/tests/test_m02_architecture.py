"""M0.2 architectural boundary, security search-leak, and isolated service unit tests."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.domain.errors import (
    AlreadyAssignedError,
    NotAvailableError,
    NotFoundError,
    ShiftFullError,
    ShiftOverlapError,
    ValidationDomainError,
)
from app.domain.models import (
    Assignment,
    CheckinStatus,
    CoverageStatus,
    DayCode,
    Role,
    Shift,
)
from app.main import app
from app.repositories.in_memory_repo import InMemoryRepository
from app.services.checkin import CheckinService
from app.services.scheduler import SchedulerService
from app.services.security import SecurityService

BACKEND_ROOT = Path(__file__).resolve().parent.parent
APP_DIR = BACKEND_ROOT / "app"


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


def test_domain_layer_is_pure_stdlib() -> None:
    forbidden_roots = {"fastapi", "starlette", "pydantic", "sqlite3"}
    domain_files = list((APP_DIR / "domain").rglob("*.py"))
    assert domain_files
    for path in domain_files:
        for mod in _iter_imports(path):
            root = mod.split(".", 1)[0]
            assert root not in forbidden_roots, f"{path} imports forbidden module '{mod}'"
            if mod.startswith("app."):
                assert mod.startswith("app.domain"), f"{path} imports non-domain module '{mod}'"


def test_routers_do_not_import_repositories_or_legacy_store() -> None:
    router_files = list((APP_DIR / "routers").rglob("*.py"))
    assert router_files
    for path in router_files:
        source = path.read_text(encoding="utf-8")
        assert "mock_state" not in source, f"{path} references mock_state"
        assert "app.store" not in source, f"{path} references app.store"
        for mod in _iter_imports(path):
            assert not mod.startswith("app.repositories"), (
                f"{path} directly imports repository module '{mod}'"
            )


def test_services_and_repositories_do_not_import_web_framework() -> None:
    forbidden_roots = {"fastapi", "starlette"}
    files = list((APP_DIR / "services").rglob("*.py")) + list(
        (APP_DIR / "repositories").rglob("*.py")
    )
    assert files
    for path in files:
        for mod in _iter_imports(path):
            root = mod.split(".", 1)[0]
            assert root not in forbidden_roots, f"{path} imports web framework '{mod}'"


def test_legacy_store_and_mock_state_removed_from_app() -> None:
    assert not (APP_DIR / "store").exists()
    assert not (APP_DIR / "security.py").exists()
    for path in APP_DIR.rglob("*.py"):
        assert "mock_state" not in path.read_text(encoding="utf-8"), (
            f"{path} still references mock_state"
        )


def test_pii_search_leak_closed_for_coordinator() -> None:
    client = TestClient(app)
    client.post("/api/v1/dev/reset")

    org_token = client.post(
        "/api/v1/auth/login",
        json={"username": "organizer", "password": "organizer123"},
    ).json()["token"]
    coord_token = client.post(
        "/api/v1/auth/login",
        json={"username": "coordinator", "password": "coordinator123"},
    ).json()["token"]

    for query in ("+373", "gheorghe.railean@gmail"):
        org_res = client.get(
            "/api/v1/volunteers",
            params={"search": query},
            headers={"Authorization": f"Bearer {org_token}"},
        )
        assert org_res.status_code == 200
        assert org_res.json()["total"] > 0

        coord_res = client.get(
            "/api/v1/volunteers",
            params={"search": query},
            headers={"Authorization": f"Bearer {coord_token}"},
        )
        assert coord_res.status_code == 200
        assert coord_res.json()["total"] == 0
        assert coord_res.json()["items"] == []


def test_repo_search_toggle_and_diacritic_insensitive_name_match() -> None:
    repo = InMemoryRepository()
    assert len(repo.list_volunteers(search="+373", include_pii_in_search=False)) == 0
    assert len(repo.list_volunteers(search="+373", include_pii_in_search=True)) > 0

    for variant in ("sarbu", "Sârbu"):
        found = repo.list_volunteers(search=variant, include_pii_in_search=False)
        assert [v.id for v in found] == ["v_011"]


def test_checkin_service_calculate_hours_isolated() -> None:
    svc = CheckinService(InMemoryRepository())
    assert svc.calculate_hours(4.0, CheckinStatus.PRESENT, None) == (0, 4.0)
    assert svc.calculate_hours(4.0, CheckinStatus.LATE, 15) == (15, 3.75)
    assert svc.calculate_hours(4.0, CheckinStatus.LATE, None) == (15, 3.75)
    assert svc.calculate_hours(4.0, CheckinStatus.ABSENT, None) == (0, 0.0)
    assert svc.calculate_hours(4.0, CheckinStatus.PENDING, 30) == (0, 0.0)
    assert svc.calculate_hours(3.0, CheckinStatus.LATE, 500) == (500, 0.0)

    with pytest.raises(ValidationDomainError):
        svc.calculate_hours(4.0, CheckinStatus.LATE, -5)


def test_scheduler_compute_coverage_isolated() -> None:
    svc = SchedulerService(InMemoryRepository())
    shift = Shift("X1", DayCode.SAT, "09:00", "13:00", 4.0, "info", "Info", 4, 6)

    c0 = svc.compute_coverage(shift, 0)
    assert c0.coverage_status == CoverageStatus.UNCOVERED
    assert c0.is_uncovered is True
    assert c0.coverage_percent == 0

    c4 = svc.compute_coverage(shift, 4)
    assert c4.coverage_status == CoverageStatus.COVERED
    assert c4.is_uncovered is False
    assert c4.coverage_percent == 100

    c6 = svc.compute_coverage(shift, 6)
    assert c6.coverage_status == CoverageStatus.FULL
    assert c6.is_uncovered is False

    shift_min6 = Shift("X2", DayCode.SAT, "09:00", "13:00", 4.0, "info", "Info", 6, 10)
    assert svc.compute_coverage(shift_min6, 5).coverage_percent == 83

    shift_min0 = Shift("X3", DayCode.SAT, "09:00", "13:00", 4.0, "info", "Info", 0, 5)
    assert svc.compute_coverage(shift_min0, 0).coverage_percent == 100


def test_scheduler_assign_error_order_isolated() -> None:
    repo = InMemoryRepository()
    svc = SchedulerService(repo)

    with pytest.raises(NotFoundError):
        svc.assign("T99", "v_001")
    with pytest.raises(NotFoundError):
        svc.assign("T01", "v_999")
    with pytest.raises(AlreadyAssignedError):
        svc.assign("T03", "v_006")
    # T05 is full (6/6) and v_009 is not available on Saturday: full beats unavailable.
    with pytest.raises(ShiftFullError):
        svc.assign("T05", "v_009")

    # v_019 is Sunday morning only; force-assign to T13 (Sun 13-17), then try T11 (Sun 13-17):
    # NotAvailable beats ShiftOverlap.
    repo.upsert_assignment(Assignment("T13", "v_019", CheckinStatus.PENDING))
    with pytest.raises(NotAvailableError):
        svc.assign("T11", "v_019")

    with pytest.raises(ShiftOverlapError):
        svc.assign("T04", "v_006")

    result = svc.assign("T01", "v_008")
    assert result.assignment.shift_id == "T01"
    assert result.assignment.volunteer_id == "v_008"
    assert result.shift_coverage.assigned_count == 3


def test_security_serialize_volunteer_isolated() -> None:
    repo = InMemoryRepository()
    svc = SecurityService(repo)
    vol = repo.get_volunteer("v_001")
    assert vol is not None

    org_data = svc.serialize_volunteer(vol, Role.ORGANIZER, ["T05"], 4.0)
    assert "pii" in org_data
    assert org_data["pii"]["email"] == "gheorghe.railean@gmail.com"
    assert org_data["total_worked_hours"] == 4.0

    for role in (Role.COORDINATOR, Role.VOLUNTEER):
        stripped = svc.serialize_volunteer(vol, role, ["T05"], 4.0)
        assert "pii" not in stripped
        raw = json.dumps(stripped)
        assert "@" not in raw
        assert "+373" not in raw


def test_in_memory_repository_returns_defensive_copies() -> None:
    repo = InMemoryRepository()

    vol = repo.get_volunteer("v_001")
    assert vol is not None
    original_name = vol.full_name
    vol.full_name = "MUTATED"
    assert repo.get_volunteer("v_001").full_name == original_name  # type: ignore[union-attr]

    all_vols = repo.list_volunteers()
    first_id = all_vols[0].id
    first_name = all_vols[0].full_name
    all_vols[0].full_name = "MUTATED_LIST"
    assert repo.get_volunteer(first_id).full_name == first_name  # type: ignore[union-attr]

    t05_assignments = repo.list_assignments(shift_id="T05")
    original_hours = t05_assignments[0].worked_hours
    t05_assignments[0].worked_hours = 999.0
    assert repo.list_assignments(shift_id="T05")[0].worked_hours == original_hours
