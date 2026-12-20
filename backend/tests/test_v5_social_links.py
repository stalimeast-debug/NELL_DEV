"""Tests for Contract 20 (Stretch): validated https:// social links for events,
staff/admins, platform accounts, and private volunteer social links.

Uses isolated tmp_path SQLite databases (never touches backend/data/event.db or
backend/data/uploads/).
"""

from __future__ import annotations

import ast
from contextlib import contextmanager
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
    get_v3_maps_profiles_service,
    get_v3_trainings_service,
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
from app.v3_maps_profiles.service import V3MapsProfilesService
from app.v3_maps_profiles.store import V3MapsProfilesStore
from app.v3_trainings.service import V3TrainingsService
from app.v3_trainings.store import V3TrainingsStore

_APP_DIR = Path(__file__).resolve().parents[1] / "app"


@contextmanager
def _wired_social_client(db_path: Path) -> Iterator[tuple[TestClient, SQLiteRepository]]:
    repo = SQLiteRepository(db_path=db_path, seed_fixtures_if_empty=True)
    acc_store = V3AccountsStore(repo, seed_demo_accounts=True)
    acc_svc = V3AccountsService(acc_store)
    security = SecurityService(repo, account_lookup=acc_store, allow_demo_accounts=True)
    events_store = V3EventsStore(repo, seed_demo_staff=True)
    events_svc = V3EventsService(events_store)
    trainings_store = V3TrainingsStore(repo)
    live_store = M2LiveStore(repo)
    scheduler = SchedulerService(
        repo,
        confirmation_store=trainings_store,
        live_store=live_store,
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
    governance_svc = V3GovernanceService(governance_store)
    maps_store = V3MapsProfilesStore(repo)
    maps_svc = V3MapsProfilesService(maps_store)
    trainings_svc = V3TrainingsService(
        trainings_store,
        live_store,
        events_store=events_store,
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
    app.dependency_overrides[get_v3_maps_profiles_service] = lambda: maps_svc
    app.dependency_overrides[get_v3_trainings_service] = lambda: trainings_svc

    try:
        yield TestClient(app), repo
    finally:
        app.dependency_overrides.clear()
        repo.close()


def _login(
    client: TestClient,
    username: str,
    password: str,
    volunteer_id: str | None = None,
) -> dict[str, str]:
    body: dict[str, Any] = {"username": username, "password": password}
    if volunteer_id is not None:
        body["volunteer_id"] = volunteer_id
    res = client.post("/api/v1/auth/login", json=body)
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


def test_event_social_links_persist_clear_and_reopen(tmp_path: Path) -> None:
    db_file = tmp_path / "events_social.db"
    links = {
        "website": "https://winter.example.org",
        "instagram": "https://instagram.com/winter_almanac",
        "telegram": "https://t.me/winter_almanac",
    }

    with _wired_social_client(db_file) as (client, _):
        admin_h = _login(client, "admin", "admin123")
        created = client.post(
            "/api/v1/events",
            headers=admin_h,
            json={
                "id": "evt_social",
                "title": "Social Gala",
                "status": "published",
                "social_links": links,
            },
        )
        assert created.status_code == 201, created.text
        assert created.json()["social_links"] == links
        assert "social_links" not in created.json()["missing_fields"]

        # Clear single key with empty string
        updated = client.patch(
            "/api/v1/events/evt_social",
            headers=admin_h,
            json={
                "social_links": {
                    "website": "https://winter.example.org",
                    "instagram": "",
                    "telegram": "https://t.me/winter_almanac",
                }
            },
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["social_links"] == {
            "telegram": "https://t.me/winter_almanac",
            "website": "https://winter.example.org",
        }

    # Reopen SQLite file and confirm persistence + explicit null clear
    with _wired_social_client(db_file) as (client, _):
        pub = client.get("/api/v1/events/evt_social")
        assert pub.status_code == 200, pub.text
        assert pub.json()["social_links"] == {
            "telegram": "https://t.me/winter_almanac",
            "website": "https://winter.example.org",
        }

        admin_h = _login(client, "admin", "admin123")
        cleared = client.patch(
            "/api/v1/events/evt_social",
            headers=admin_h,
            json={"social_links": None},
        )
        assert cleared.status_code == 200, cleared.text
        assert cleared.json()["social_links"] == {}


def test_account_crud_social_links_all_roles(tmp_path: Path) -> None:
    db_file = tmp_path / "accounts_social.db"
    with _wired_social_client(db_file) as (client, _):
        admin_h = _login(client, "admin", "admin123")
        for role in ("admin", "organizer", "coordinator", "volunteer"):
            init_links = {"linkedin": f"https://linkedin.com/in/{role}-user"}
            created = client.post(
                "/api/v1/admin/accounts",
                headers=admin_h,
                json={
                    "username": f"soc_{role}",
                    "password": "password123",
                    "role": role,
                    "display_name": f"Social {role.title()}",
                    "social_links": init_links,
                },
            )
            assert created.status_code == 201, created.text
            assert created.json()["social_links"] == init_links
            acc_id = created.json()["id"]

            next_links = {
                "linkedin": f"https://linkedin.com/in/{role}-user",
                "website": f"https://{role}.example.org",
            }
            patched = client.patch(
                f"/api/v1/admin/accounts/{acc_id}",
                headers=admin_h,
                json={"social_links": next_links},
            )
            assert patched.status_code == 200, patched.text
            assert patched.json()["social_links"] == next_links


def test_staff_and_admin_profile_social_links_public_and_rbac(tmp_path: Path) -> None:
    db_file = tmp_path / "staff_social.db"
    with _wired_social_client(db_file) as (client, _):
        for username, password, expected_id in (
            ("admin", "admin123", "acc_demo_admin"),
            ("organizer", "organizer123", "acc_demo_organizer"),
            ("coordinator", "coordinator123", "acc_demo_coordinator"),
        ):
            headers = _login(client, username, password)
            links = {"facebook": f"https://facebook.com/{username}.page"}
            upd = client.patch(
                "/api/v1/staff/me/profile",
                headers=headers,
                json={"social_links": links},
            )
            assert upd.status_code == 200, upd.text
            assert upd.json()["account_id"] == expected_id
            assert upd.json()["social_links"] == links

            pub = client.get(f"/api/v1/staff/{expected_id}/profile")
            assert pub.status_code == 200, pub.text
            assert pub.json()["social_links"] == links
            assert "@" not in pub.text
            assert "+373" not in pub.text

        # Volunteer forbidden on PATCH /staff/me/profile and hidden on GET /staff/{id}/profile
        vol_h = _login(client, "volunteer", "volunteer123")
        assert (
            client.patch(
                "/api/v1/staff/me/profile",
                headers=vol_h,
                json={"social_links": {"website": "https://vol.example.org"}},
            ).status_code
            == 403
        )
        assert client.get("/api/v1/staff/acc_demo_volunteer/profile").status_code == 404


def test_volunteer_social_links_persistence_dossier_scoping_and_zero_leaks(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "vol_social.db"
    secret_links = {
        "instagram": "https://instagram.com/private_vol_001",
        "telegram": "https://t.me/private_vol_001",
    }

    with _wired_social_client(db_file) as (client, _):
        vol1_h = _login(client, "volunteer", "volunteer123")
        org_h = _login(client, "organizer", "organizer123")
        coord_h = _login(client, "coordinator", "coordinator123")
        admin_h = _login(client, "admin", "admin123")
        vol2_h = _login(client, "volunteer", "volunteer123", volunteer_id="v_002")

        # Non-volunteer forbidden on PUT /volunteer/me/social-links
        assert (
            client.put(
                "/api/v1/volunteer/me/social-links",
                headers=org_h,
                json={"social_links": secret_links},
            ).status_code
            == 403
        )

        saved = client.put(
            "/api/v1/volunteer/me/social-links",
            headers=vol1_h,
            json={"social_links": secret_links},
        )
        assert saved.status_code == 200, saved.text
        assert saved.json() == {"volunteer_id": "v_001", "social_links": secret_links}

    # Reopen SQLite file and verify persistence + strict scoping
    with _wired_social_client(db_file) as (client, _):
        vol1_h = _login(client, "volunteer", "volunteer123")
        org_h = _login(client, "organizer", "organizer123")
        coord_h = _login(client, "coordinator", "coordinator123")
        admin_h = _login(client, "admin", "admin123")
        vol2_h = _login(client, "volunteer", "volunteer123", volunteer_id="v_002")

        # self, organizer, and admin see social_links
        for path, hdrs in (
            ("/api/v1/volunteers/me/dossier", vol1_h),
            ("/api/v1/volunteers/v_001/dossier", vol1_h),
            ("/api/v1/volunteers/v_001/dossier", org_h),
            ("/api/v1/volunteers/v_001/dossier", admin_h),
        ):
            res = client.get(path, headers=hdrs)
            assert res.status_code == 200, res.text
            assert res.json()["social_links"] == secret_links

        # peer volunteer and coordinator MUST NOT receive the "social_links" key at all
        for hdrs in (vol2_h, coord_h):
            peer = client.get("/api/v1/volunteers/v_001/dossier", headers=hdrs)
            assert peer.status_code == 200, peer.text
            assert "social_links" not in peer.json()
            assert "private_vol_001" not in peer.text

        # Zero leaks on public schedule (anon & auth), coordinator volunteers, shifts, and staff profile
        for path, hdrs in (
            ("/api/v1/public/schedule", {}),
            ("/api/v1/public/schedule", vol2_h),
            ("/api/v1/volunteers", coord_h),
            ("/api/v1/shifts", coord_h),
        ):
            resp = client.get(path, headers=hdrs)
            assert resp.status_code == 200, resp.text
            assert "private_vol_001" not in resp.text
            assert "social_links" not in resp.text

        staff_leak = client.get("/api/v1/staff/acc_demo_volunteer/profile")
        assert staff_leak.status_code == 404
        assert "private_vol_001" not in staff_leak.text


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"website": "javascript:alert(1)"},
        {"website": "http://example.com"},
        {"website": "data:text/html,hi"},
        {"website": "https://"},
        {"website": "https://example.com/a b"},
        {"website": "https://example.com/" + "a" * 285},
        {"tiktok": "https://tiktok.com/@user"},
    ],
)
def test_unsafe_social_links_rejected_with_422(
    tmp_path: Path,
    bad_payload: dict[str, Any],
) -> None:
    db_file = tmp_path / "validation.db"
    with _wired_social_client(db_file) as (client, _):
        admin_h = _login(client, "admin", "admin123")
        vol_h = _login(client, "volunteer", "volunteer123")

        ev_res = client.patch(
            "/api/v1/events/evt_default",
            headers=admin_h,
            json={"social_links": bad_payload},
        )
        assert ev_res.status_code == 422, ev_res.text
        assert ev_res.json()["error"]["code"] == "VALIDATION_ERROR"

        acc_res = client.patch(
            "/api/v1/admin/accounts/acc_demo_coordinator",
            headers=admin_h,
            json={"social_links": bad_payload},
        )
        assert acc_res.status_code == 422, acc_res.text
        assert acc_res.json()["error"]["code"] == "VALIDATION_ERROR"

        staff_res = client.patch(
            "/api/v1/staff/me/profile",
            headers=admin_h,
            json={"social_links": bad_payload},
        )
        assert staff_res.status_code == 422, staff_res.text
        assert staff_res.json()["error"]["code"] == "VALIDATION_ERROR"

        vol_res = client.put(
            "/api/v1/volunteer/me/social-links",
            headers=vol_h,
            json={"social_links": bad_payload},
        )
        assert vol_res.status_code == 422, vol_res.text
        assert vol_res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_social_links_module_ast_purity() -> None:
    target = _APP_DIR / "v3_maps_profiles" / "social_links.py"
    tree = ast.parse(target.read_text(encoding="utf-8"), filename=str(target))
    forbidden = {"fastapi", "starlette", "pydantic", "sqlite3"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".", 1)[0] not in forbidden
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".", 1)[0] not in forbidden
