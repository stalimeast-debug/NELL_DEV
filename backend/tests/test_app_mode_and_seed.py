"""Tests for APP_MODE=demo|clean separation, /system/mode, offline seed CLI, and AST purity."""

from __future__ import annotations

import ast
import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest
from fastapi.testclient import TestClient

from app.domain.errors import InvalidCredentialsError, UnauthorizedError
from app.domain.models import Role
from app.main import app
from app.repositories.sqlite_repo import SQLiteRepository
from app.services.security import SecurityService
from app.v3_accounts.store import V3AccountsStore
from app.v3_events.store import V3EventsStore

BACKEND_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_ROOT.parent


def _load_module(name: str, file_path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, file_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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


def test_system_mode_endpoint_reflects_app_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(app)

    monkeypatch.delenv("APP_MODE", raising=False)
    res_default = client.get("/api/v1/system/mode")
    assert res_default.status_code == 200
    assert res_default.json() == {
        "mode": "demo",
        "demo_enabled": True,
        "db_kind": "sqlite_memory",
    }

    for raw_mode, expected_mode, expected_demo in (
        ("demo", "demo", True),
        ("clean", "clean", False),
        ("  CLEAN  ", "clean", False),
        ("prod", "demo", True),
    ):
        monkeypatch.setenv("APP_MODE", raw_mode)
        res = client.get("/api/v1/system/mode")
        assert res.status_code == 200
        assert res.json() == {
            "mode": expected_mode,
            "demo_enabled": expected_demo,
            "db_kind": "sqlite_memory",
        }


def test_clean_mode_forbids_dev_reset_and_demo_volunteers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = TestClient(app)

    monkeypatch.setenv("APP_MODE", "clean")
    reset_res = client.post("/api/v1/dev/reset")
    assert reset_res.status_code == 403
    assert reset_res.json()["error"]["code"] == "FORBIDDEN"

    demo_vols_res = client.get("/api/v1/auth/demo-volunteers")
    assert demo_vols_res.status_code == 403
    assert demo_vols_res.json()["error"]["code"] == "FORBIDDEN"

    monkeypatch.setenv("APP_MODE", "demo")
    ok_res = client.get("/api/v1/auth/demo-volunteers")
    assert ok_res.status_code == 200
    assert "items" in ok_res.json()


def test_clean_bootstrap_admin_and_no_demo_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_pw = "bootstrap-strong-pass-42"
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", secret_pw)

    with SQLiteRepository(":memory:", seed_fixtures_if_empty=False) as repo:
        accounts_store = V3AccountsStore(repo, seed_demo_accounts=False)
        events_store = V3EventsStore(repo, seed_demo_staff=False)
        security = SecurityService(
            repo,
            account_lookup=accounts_store,
            allow_demo_accounts=False,
        )

        assert events_store.event_exists("evt_default") is True
        assert events_store.get_event_staff("evt_default") == []
        assert repo.list_shifts() == []
        assert repo.list_volunteers() == []

        token, admin_user = security.login("admin", secret_pw)
        assert token
        assert admin_user.role == Role.ADMIN
        assert admin_user.account_id == "acc_bootstrap_admin"
        assert security.resolve_user(token).account_id == "acc_bootstrap_admin"

        for username, password in (
            ("organizer", "organizer123"),
            ("coordinator", "coordinator123"),
            ("volunteer", "volunteer123"),
        ):
            with pytest.raises(InvalidCredentialsError):
                security.login(username, password)

        for static_tok in (
            "demo-admin-token",
            "demo-organizer-token",
            "demo-coordinator-token",
            "demo-volunteer-token",
        ):
            with pytest.raises(UnauthorizedError):
                security.resolve_user(static_tok)


def test_seed_demo_cli_idempotent_persistence_and_reset(tmp_path: Path) -> None:
    seed_demo = _load_module("seed_demo_mod", BACKEND_ROOT / "scripts" / "seed_demo.py")
    db_path = tmp_path / "seeded_demo.db"

    first = seed_demo.seed_database(db_path, auto_assign=True)
    assert first["status"] == "seeded"
    assert first["source"] == "fixtures"
    assert first["auto_assigned"] is True
    assert first["shifts_count"] > 0
    assert first["volunteers_count"] > 0
    assert first["assignments_count"] > 0
    raw_summary = json.dumps(first)
    for forbidden in ("pii", "email", "phone", "age", "password"):
        assert forbidden not in raw_summary.lower()

    original_count = first["volunteers_count"]
    with SQLiteRepository(db_path=db_path, seed_fixtures_if_empty=False) as repo:
        vols = repo.list_volunteers()
        edited = vols[:1]
        edited[0].full_name = "Persisted Custom Volunteer"
        repo.replace_volunteers(edited)

    with SQLiteRepository(db_path=db_path, seed_fixtures_if_empty=False) as repo:
        reopened = repo.list_volunteers()
        assert len(reopened) == 1
        assert reopened[0].full_name == "Persisted Custom Volunteer"

    second = seed_demo.seed_database(db_path, auto_assign=True, reset=False)
    assert second["status"] == "skipped_non_empty"
    assert second["auto_assigned"] is False
    assert second["volunteers_count"] == 1

    with SQLiteRepository(db_path=db_path, seed_fixtures_if_empty=False) as repo:
        assert len(repo.list_volunteers()) == 1
        assert repo.list_volunteers()[0].full_name == "Persisted Custom Volunteer"

    restored = seed_demo.seed_database(db_path, auto_assign=True, reset=True)
    assert restored["status"] == "seeded"
    assert restored["volunteers_count"] == original_count
    assert restored["assignments_count"] > 0


def test_seed_demo_partial_csv_raises_and_cli_main_runs(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    seed_demo = _load_module("seed_demo_cli_mod", BACKEND_ROOT / "scripts" / "seed_demo.py")
    db_path = tmp_path / "cli_seed.db"

    with pytest.raises(ValueError):
        seed_demo.seed_database(db_path, shifts_csv=tmp_path / "shifts.csv")

    with pytest.raises(ValueError):
        seed_demo.seed_database(db_path, volunteers_csv=tmp_path / "volunteers.csv")

    exit_code = seed_demo.main(["--db", str(db_path)])
    assert exit_code == 0
    stdout = capsys.readouterr().out
    payload = json.loads(stdout)
    assert payload["status"] == "seeded"
    assert payload["shifts_count"] > 0
    assert payload["volunteers_count"] > 0
    for forbidden in ("pii", "email", "phone", "age", "password"):
        assert forbidden not in stdout.lower()


def test_start_py_mode_arg_normalization(monkeypatch: pytest.MonkeyPatch) -> None:
    start_mod = _load_module("start_launcher_mod", REPO_ROOT / "start.py")

    monkeypatch.setenv("APP_MODE", "prod")
    assert start_mod.build_arg_parser().parse_args([]).mode == "demo"

    monkeypatch.setenv("APP_MODE", "CLEAN")
    assert start_mod.build_arg_parser().parse_args([]).mode == "clean"

    monkeypatch.delenv("APP_MODE", raising=False)
    assert start_mod.build_arg_parser().parse_args(["--mode", "clean"]).mode == "clean"


def test_ast_purity_for_system_router_and_modified_stores() -> None:
    system_router = BACKEND_ROOT / "app" / "routers" / "system.py"
    for mod in _iter_imports(system_router):
        assert not mod.startswith("app.repositories"), f"system.py imports {mod}"
        assert mod.split(".", 1)[0] != "sqlite3", f"system.py imports {mod}"

    for rel_path in (
        "app/services/security.py",
        "app/v3_accounts/store.py",
        "app/v3_events/store.py",
    ):
        target = BACKEND_ROOT / rel_path
        for mod in _iter_imports(target):
            root = mod.split(".", 1)[0]
            assert root not in {"fastapi", "starlette"}, f"{rel_path} imports {mod}"
