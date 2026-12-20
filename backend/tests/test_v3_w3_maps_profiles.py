"""Comprehensive tests for V3 Wave 3 Venue & Post Maps and Public Staff Profiles."""

from __future__ import annotations

import ast
import json
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from fastapi.testclient import TestClient

from app.dependencies import (
    get_checkin_service,
    get_import_service,
    get_m2_export_stats_service,
    get_m2_import_merge_service,
    get_m2_live_service,
    get_m2_organizer_service,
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
from app.m2_organizer.export_stats import ExportStatsService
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

BACKEND_ROOT = Path(__file__).resolve().parent.parent
APP_DIR = BACKEND_ROOT / "app"


@contextmanager
def _wired_client(db_path: Path) -> Iterator[TestClient]:
    repo = SQLiteRepository(db_path=db_path, seed_fixtures_if_empty=True)
    acc_store = V3AccountsStore(repo)
    acc_svc = V3AccountsService(acc_store)
    security = SecurityService(repo, account_lookup=acc_store)
    scheduler = SchedulerService(repo)
    checkin = CheckinService(repo)
    import_svc = ImportService(
        repo,
        CsvParser(),
        on_volunteers_imported=acc_svc.reconcile_imported_volunteers,
    )
    trainings_store = V3TrainingsStore(repo)
    schedule_view = ScheduleViewService(
        repo,
        scheduler,
        security,
        confirmation_lookup=trainings_store,
    )
    org_store = M2OrganizerStore(repo)
    org_svc = M2OrganizerService(org_store, security, scheduler, checkin)
    export_stats = ExportStatsService(org_store, scheduler)
    import_merge = ImportMergeService(org_store, CsvParser())
    live_store = M2LiveStore(repo)
    live_svc = M2LiveService(live_store, scheduler)
    events_store = V3EventsStore(repo)
    events_svc = V3EventsService(events_store)
    gov_store = V3GovernanceStore(repo)
    gov_svc = V3GovernanceService(gov_store)
    trainings_svc = V3TrainingsService(trainings_store, live_store)
    maps_store = V3MapsProfilesStore(repo)
    maps_svc = V3MapsProfilesService(maps_store)

    app.dependency_overrides[get_security_service] = lambda: security
    app.dependency_overrides[get_import_service] = lambda: import_svc
    app.dependency_overrides[get_scheduler_service] = lambda: scheduler
    app.dependency_overrides[get_checkin_service] = lambda: checkin
    app.dependency_overrides[get_schedule_view_service] = lambda: schedule_view
    app.dependency_overrides[get_m2_organizer_service] = lambda: org_svc
    app.dependency_overrides[get_m2_export_stats_service] = lambda: export_stats
    app.dependency_overrides[get_m2_import_merge_service] = lambda: import_merge
    app.dependency_overrides[get_m2_live_service] = lambda: live_svc
    app.dependency_overrides[get_v3_accounts_service] = lambda: acc_svc
    app.dependency_overrides[get_v3_events_store] = lambda: events_store
    app.dependency_overrides[get_v3_events_service] = lambda: events_svc
    app.dependency_overrides[get_v3_governance_service] = lambda: gov_svc
    app.dependency_overrides[get_v3_trainings_service] = lambda: trainings_svc
    app.dependency_overrides[get_v3_maps_profiles_service] = lambda: maps_svc

    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        repo.close()


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    token = res.json()["token"]
    return {"Authorization": f"Bearer {token}"}


def _assert_zero_pii(payload: object) -> None:
    raw = json.dumps(payload)
    for forbidden in ("@", "+373", '"pii"', '"password_hash"', '"email_norm"', '"phone_norm"'):
        assert forbidden not in raw, f"Unexpected sensitive token {forbidden} in {raw}"


def test_event_map_public_read_and_shift_discovery(tmp_path: Path) -> None:
    with _wired_client(tmp_path / "maps_read.db") as client:
        res = client.get("/api/v1/events/evt_default/map")
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["event_id"] == "evt_default"
        assert set(data["venue"].keys()) == {
            "location_name",
            "address",
            "assembly_point",
            "lat",
            "lng",
            "maps_query",
            "embed_url",
            "open_url",
        }
        assert len(data["posts"]) > 0
        post_keys = [p["post_key"] for p in data["posts"]]
        assert post_keys == sorted(post_keys)
        for post in data["posts"]:
            assert post["embed_url"] is None
            assert post["open_url"] is None
            assert post["coordinator_account_id"] is None
            assert post["coordinator_display_name"] is None
        _assert_zero_pii(data)

        missing = client.get("/api/v1/events/evt_does_not_exist/map")
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "EVENT_NOT_FOUND"


def test_post_location_upsert_urls_null_clearing_and_rbac(tmp_path: Path) -> None:
    with _wired_client(tmp_path / "maps_upsert.db") as client:
        admin_h = _login(client, "admin", "admin123")
        org_h = _login(client, "organizer", "organizer123")
        coord_h = _login(client, "coordinator", "coordinator123")
        vol_h = _login(client, "volunteer", "volunteer123")

        # Create a second organizer NOT assigned to evt_default
        unassigned_org_acc = client.post(
            "/api/v1/admin/accounts",
            headers=admin_h,
            json={
                "username": "org_other",
                "password": "password123",
                "role": "organizer",
                "display_name": "Other Organizer",
                "email": "org.other@example.org",
                "phone": "+37360000111",
            },
        )
        assert unassigned_org_acc.status_code == 201, unassigned_org_acc.text
        unassigned_org_h = _login(client, "org_other", "password123")

        # Create a coordinator with email/phone (must not leak on map or profile)
        coord_acc = client.post(
            "/api/v1/admin/accounts",
            headers=admin_h,
            json={
                "username": "coord_info",
                "password": "password123",
                "role": "coordinator",
                "display_name": "Anna Coordinator",
                "email": "anna.coord@example.org",
                "phone": "+37360000222",
            },
        )
        assert coord_acc.status_code == 201, coord_acc.text
        coord_acc_id = coord_acc.json()["id"]

        # RBAC denials
        assert (
            client.put(
                "/api/v1/events/evt_default/posts/info_point/location",
                headers=coord_h,
                json={"assembly_point": "Gate A"},
            ).status_code
            == 403
        )
        assert (
            client.put(
                "/api/v1/events/evt_default/posts/info_point/location",
                headers=vol_h,
                json={"assembly_point": "Gate A"},
            ).status_code
            == 403
        )
        denied_org = client.put(
            "/api/v1/events/evt_default/posts/info_point/location",
            headers=unassigned_org_h,
            json={"assembly_point": "Gate A"},
        )
        assert denied_org.status_code == 403
        assert denied_org.json()["error"]["code"] == "EVENT_ACCESS_DENIED"

        # Validation failures: out-of-range and half-specified coords
        for bad_payload in (
            {"lat": 999.0, "lng": 28.8},
            {"lat": 47.0, "lng": -200.0},
            {"lat": 47.0},
            {"lng": 28.8},
        ):
            bad = client.put(
                "/api/v1/events/evt_default/posts/info_point/location",
                headers=org_h,
                json=bad_payload,
            )
            assert bad.status_code == 422, bad.text
            assert bad.json()["error"]["code"] == "VALIDATION_ERROR"

        # Invalid coordinator_account_id: volunteer role -> 422, missing -> 404
        bad_role = client.put(
            "/api/v1/events/evt_default/posts/info_point/location",
            headers=org_h,
            json={"coordinator_account_id": "acc_demo_volunteer"},
        )
        assert bad_role.status_code == 422
        assert bad_role.json()["error"]["code"] == "VALIDATION_ERROR"

        missing_acc = client.put(
            "/api/v1/events/evt_default/posts/info_point/location",
            headers=admin_h,
            json={"coordinator_account_id": "acc_missing_999"},
        )
        assert missing_acc.status_code == 404
        assert missing_acc.json()["error"]["code"] == "ACCOUNT_NOT_FOUND"

        # Assigned organizer upserts location with coordinates + query + coordinator
        put_res = client.put(
            "/api/v1/events/evt_default/posts/info_point/location",
            headers=org_h,
            json={
                "post_name": "Info Point",
                "description": "Main welcome desk",
                "assembly_point": "North Entrance",
                "lat": 47.0245,
                "lng": 28.8322,
                "maps_query": "Stefan cel Mare 1, Chisinau",
                "coordinator_account_id": coord_acc_id,
            },
        )
        assert put_res.status_code == 200, put_res.text
        saved = put_res.json()
        assert saved["event_id"] == "evt_default"
        assert saved["post_key"] == "info_point"
        assert saved["post_name"] == "Info Point"
        assert saved["embed_url"].startswith("https://maps.google.com/maps?q=")
        assert "output=embed" in saved["embed_url"]
        assert "key=" not in saved["embed_url"]
        assert saved["open_url"].startswith("https://maps.google.com/maps?q=")
        assert saved["coordinator_account_id"] == coord_acc_id
        _assert_zero_pii(saved)

        # Persisted on subsequent GET /map with coordinator_display_name
        get_res = client.get("/api/v1/events/evt_default/map")
        assert get_res.status_code == 200
        posts_by_key = {p["post_key"]: p for p in get_res.json()["posts"]}
        assert posts_by_key["info_point"]["coordinator_display_name"] == "Anna Coordinator"
        assert posts_by_key["info_point"]["embed_url"] == saved["embed_url"]
        _assert_zero_pii(get_res.json())

        # Admin clears all nullable fields with explicit null; post_name preserved
        clear_res = client.put(
            "/api/v1/events/evt_default/posts/info_point/location",
            headers=admin_h,
            json={
                "description": None,
                "assembly_point": None,
                "lat": None,
                "lng": None,
                "maps_query": None,
                "coordinator_account_id": None,
            },
        )
        assert clear_res.status_code == 200, clear_res.text
        cleared = clear_res.json()
        assert cleared["post_name"] == "Info Point"
        assert cleared["description"] is None
        assert cleared["assembly_point"] is None
        assert cleared["lat"] is None
        assert cleared["lng"] is None
        assert cleared["maps_query"] is None
        assert cleared["embed_url"] is None
        assert cleared["open_url"] is None
        assert cleared["coordinator_account_id"] is None


def test_staff_profiles_public_read_and_self_edit(tmp_path: Path) -> None:
    with _wired_client(tmp_path / "staff_profiles.db") as client:
        admin_h = _login(client, "admin", "admin123")
        coord_h = _login(client, "coordinator", "coordinator123")
        vol_h = _login(client, "volunteer", "volunteer123")

        # Create organizer NOT assigned to evt_default (verifies global /staff/ route)
        org_acc = client.post(
            "/api/v1/admin/accounts",
            headers=admin_h,
            json={
                "username": "org_global",
                "password": "password123",
                "role": "organizer",
                "display_name": "Global Organizer",
                "email": "global.org@example.org",
                "phone": "+37360000333",
            },
        )
        assert org_acc.status_code == 201, org_acc.text
        org_acc_id = org_acc.json()["id"]
        org_h = _login(client, "org_global", "password123")

        # Assign demo coordinator to a post on evt_default
        put_res = client.put(
            "/api/v1/events/evt_default/posts/checkin_desk/location",
            headers=admin_h,
            json={
                "post_name": "Check-in Desk",
                "coordinator_account_id": "acc_demo_coordinator",
            },
        )
        assert put_res.status_code == 200, put_res.text

        # Public GET profile includes curated_events and curated_posts, zero PII
        pub = client.get("/api/v1/staff/acc_demo_coordinator/profile")
        assert pub.status_code == 200, pub.text
        profile = pub.json()
        assert set(profile.keys()) == {
            "account_id",
            "display_name",
            "role",
            "avatar_url",
            "bio",
            "social_links",
            "curated_events",
            "curated_posts",
        }
        assert profile["account_id"] == "acc_demo_coordinator"
        assert profile["role"] == "coordinator"
        assert any(e["event_id"] == "evt_default" for e in profile["curated_events"])
        assert "checkin_desk" in profile["curated_posts"]
        _assert_zero_pii(profile)

        # Volunteer and unknown IDs return 404 ACCOUNT_NOT_FOUND
        for non_staff_id in ("acc_demo_volunteer", "acc_unknown"):
            missing = client.get(f"/api/v1/staff/{non_staff_id}/profile")
            assert missing.status_code == 404, missing.text
            assert missing.json()["error"]["code"] == "ACCOUNT_NOT_FOUND"

        # Admin profile is publicly readable (social links supported in V5)
        admin_prof = client.get("/api/v1/staff/acc_demo_admin/profile")
        assert admin_prof.status_code == 200, admin_prof.text
        assert admin_prof.json()["role"] == "admin"
        assert admin_prof.json()["social_links"] == {}
        _assert_zero_pii(admin_prof.json())

        # Volunteer forbidden from PATCH /staff/me/profile
        assert (
            client.patch(
                "/api/v1/staff/me/profile",
                headers=vol_h,
                json={"bio": "Should fail"},
            ).status_code
            == 403
        )
        # Admin can update own staff profile (social links / bio)
        admin_upd = client.patch(
            "/api/v1/staff/me/profile",
            headers=admin_h,
            json={"bio": "Platform steward."},
        )
        assert admin_upd.status_code == 200, admin_upd.text
        assert admin_upd.json()["bio"] == "Platform steward."

        # Unsafe avatar_url schemes rejected with 422 VALIDATION_ERROR
        for bad_url in (
            "javascript:alert(1)",
            "data:text/html,hi",
            "vbscript:msgbox(1)",
            "//evil.example/a.png",
        ):
            bad = client.patch(
                "/api/v1/staff/me/profile",
                headers=coord_h,
                json={"avatar_url": bad_url},
            )
            assert bad.status_code == 422, bad.text
            assert bad.json()["error"]["code"] == "VALIDATION_ERROR"

        # display_name: null rejected
        null_name = client.patch(
            "/api/v1/staff/me/profile",
            headers=coord_h,
            json={"display_name": None},
        )
        assert null_name.status_code == 422
        assert null_name.json()["error"]["code"] == "VALIDATION_ERROR"

        # Unassigned organizer updates own profile (proves no false EVENT_ACCESS_DENIED)
        upd_org = client.patch(
            "/api/v1/staff/me/profile",
            headers=org_h,
            json={
                "display_name": "Global Lead",
                "avatar_url": "https://example.org/avatar.png",
                "bio": "Coordinates city events.",
            },
        )
        assert upd_org.status_code == 200, upd_org.text
        org_prof = upd_org.json()
        assert org_prof["account_id"] == org_acc_id
        assert org_prof["display_name"] == "Global Lead"
        assert org_prof["avatar_url"] == "https://example.org/avatar.png"
        assert org_prof["bio"] == "Coordinates city events."
        _assert_zero_pii(org_prof)

        # Omitted fields stay untouched
        patch_bio = client.patch(
            "/api/v1/staff/me/profile",
            headers=org_h,
            json={"bio": "Updated bio only."},
        )
        assert patch_bio.status_code == 200, patch_bio.text
        assert patch_bio.json()["display_name"] == "Global Lead"
        assert patch_bio.json()["avatar_url"] == "https://example.org/avatar.png"
        assert patch_bio.json()["bio"] == "Updated bio only."

        # Explicit null clears avatar_url and bio
        clear_prof = client.patch(
            "/api/v1/staff/me/profile",
            headers=org_h,
            json={"avatar_url": None, "bio": None},
        )
        assert clear_prof.status_code == 200, clear_prof.text
        assert clear_prof.json()["avatar_url"] is None
        assert clear_prof.json()["bio"] is None
        assert clear_prof.json()["display_name"] == "Global Lead"

        # Relative single-slash avatar_url allowed for coordinator
        rel_avatar = client.patch(
            "/api/v1/staff/me/profile",
            headers=coord_h,
            json={"avatar_url": "/avatars/coord.png"},
        )
        assert rel_avatar.status_code == 200, rel_avatar.text
        assert rel_avatar.json()["avatar_url"] == "/avatars/coord.png"


def test_v3_maps_profiles_ast_boundaries() -> None:
    forbidden_roots = {"fastapi", "starlette"}
    pkg_files = list((APP_DIR / "v3_maps_profiles").rglob("*.py"))
    assert pkg_files
    for path in pkg_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".", 1)[0] not in forbidden_roots, path
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".", 1)[0] not in forbidden_roots, path

    router_path = APP_DIR / "routers" / "v3_maps_profiles.py"
    router_tree = ast.parse(router_path.read_text(encoding="utf-8"), filename=str(router_path))
    for node in ast.walk(router_tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("app.repositories"), router_path
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert not node.module.startswith("app.repositories"), router_path
