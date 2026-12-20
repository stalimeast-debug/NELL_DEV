"""Tests for V5 Stretch: Volunteer Professional Skills & Organizer Skill Search."""

from __future__ import annotations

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
from app.v3_governance.service import SKILLS_CATALOG, V3GovernanceService
from app.v3_governance.store import V3GovernanceStore


@contextmanager
def _wired_skills_client(
    db_path: Path | str,
) -> Iterator[tuple[TestClient, SQLiteRepository, V3GovernanceStore]]:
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
    schedule_view = ScheduleViewService(repo, scheduler, security)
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

    overrides = {
        get_security_service: lambda: security,
        get_scheduler_service: lambda: scheduler,
        get_checkin_service: lambda: checkin,
        get_import_service: lambda: import_svc,
        get_schedule_view_service: lambda: schedule_view,
        get_m2_organizer_service: lambda: org_svc,
        get_m2_export_stats_service: lambda: export_stats,
        get_m2_import_merge_service: lambda: import_merge,
        get_m2_live_service: lambda: live_svc,
        get_v3_events_store: lambda: events_store,
        get_v3_events_service: lambda: events_svc,
        get_v3_accounts_service: lambda: acc_svc,
        get_v3_governance_service: lambda: gov_svc,
    }
    previous = dict(app.dependency_overrides)
    app.dependency_overrides.update(overrides)
    try:
        with TestClient(app) as client:
            yield client, repo, gov_store
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
        repo.close()


def _login(
    client: TestClient,
    username: str,
    password: str,
    volunteer_id: str | None = None,
) -> str:
    body: dict[str, str] = {"username": username, "password": password}
    if volunteer_id is not None:
        body["volunteer_id"] = volunteer_id
    res = client.post("/api/v1/auth/login", json=body)
    assert res.status_code == 200, res.text
    return res.json()["token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_skills_catalog_public_returns_canonical_ten(tmp_path: Path) -> None:
    db_file = tmp_path / "skills_catalog.db"
    with _wired_skills_client(db_file) as (client, _, _):
        res = client.get("/api/v1/skills/catalog")
        assert res.status_code == 200
        items = res.json()["items"]
        assert len(items) == 10
        assert len(SKILLS_CATALOG) == 10
        expected_keys = {
            "first_aid",
            "translation",
            "it_support",
            "photography",
            "logistics",
            "hospitality",
            "driving",
            "accessibility_support",
            "crowd_guidance",
            "sound_stage",
        }
        assert {it["key"] for it in items} == expected_keys
        for it in items:
            assert set(it.keys()) == {"key", "label", "group"}
            assert all(isinstance(it[k], str) and it[k] for k in it)


def test_skills_save_normalize_dedupe_and_persist_across_reopen(tmp_path: Path) -> None:
    db_file = tmp_path / "skills_persist.db"
    with _wired_skills_client(db_file) as (client, _, _):
        vol_token = _login(client, "volunteer", "volunteer123", volunteer_id="v_001")
        save_res = client.put(
            "/api/v1/volunteer/me/skills",
            headers=_auth(vol_token),
            json={
                "skills": [
                    "first_aid",
                    "First Aid",
                    "Asistență Medicală",
                    "asistenta medicala",
                    "Traducere ș/ț",
                ]
            },
        )
        assert save_res.status_code == 200, save_res.text
        data = save_res.json()
        assert data["volunteer_id"] == "v_001"
        assert data["skills"] == [
            "Asistență Medicală",
            "First Aid",
            "Traducere ș/ț",
        ]

    # Reopen repository and verify persistence in SQLite
    with _wired_skills_client(db_file) as (client, _, gov_store):
        assert gov_store.get_volunteer_skills("v_001") == [
            "Asistență Medicală",
            "First Aid",
            "Traducere ș/ț",
        ]
        vol_token = _login(client, "volunteer", "volunteer123", volunteer_id="v_001")
        detail_res = client.get("/api/v1/volunteers/v_001", headers=_auth(vol_token))
        assert detail_res.status_code == 200
        assert detail_res.json()["skills"] == [
            "Asistență Medicală",
            "First Aid",
            "Traducere ș/ț",
        ]


def test_volunteers_skill_filter_and_dossier_scopes_without_pii_leak(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "skills_filter.db"
    with _wired_skills_client(db_file) as (client, _, _):
        vol_token = _login(client, "volunteer", "volunteer123", volunteer_id="v_001")
        put_res = client.put(
            "/api/v1/volunteer/me/skills",
            headers=_auth(vol_token),
            json={"skills": ["First Aid", "IT Support"]},
        )
        assert put_res.status_code == 200

        org_token = _login(client, "organizer", "organizer123")
        coord_token = _login(client, "coordinator", "coordinator123")
        admin_token = _login(client, "admin", "admin123")
        peer_token = _login(client, "volunteer", "volunteer123", volunteer_id="v_002")

        all_res = client.get("/api/v1/volunteers", headers=_auth(org_token))
        assert all_res.status_code == 200
        full_total = all_res.json()["total"]
        assert full_total >= 2

        by_key = client.get(
            "/api/v1/volunteers?skill=first_aid", headers=_auth(org_token)
        )
        assert by_key.status_code == 200
        assert by_key.json()["total"] == 1
        assert by_key.json()["items"][0]["id"] == "v_001"
        assert by_key.json()["items"][0]["skills"] == ["First Aid", "IT Support"]

        by_label = client.get(
            "/api/v1/volunteers?skill=First%20Aid", headers=_auth(org_token)
        )
        assert by_label.status_code == 200
        assert by_label.json()["total"] == 1
        assert by_label.json()["items"][0]["id"] == "v_001"

        # Coordinator sees skills without ANY PII fields
        coord_res = client.get(
            "/api/v1/volunteers?skill=first_aid", headers=_auth(coord_token)
        )
        assert coord_res.status_code == 200
        assert coord_res.json()["total"] == 1
        coord_item = coord_res.json()["items"][0]
        assert coord_item["skills"] == ["First Aid", "IT Support"]
        assert "pii" not in coord_item
        assert "email" not in coord_item
        assert "phone" not in coord_item
        assert "age" not in coord_item

        # Dossier exposes skills across volunteer self, peer, organizer, and admin
        for tok, expected_scope in [
            (vol_token, "peer"),
            (peer_token, "peer"),
            (admin_token, "peer"),
            (org_token, "organizer"),
        ]:
            dos = client.get("/api/v1/volunteers/v_001/dossier", headers=_auth(tok))
            assert dos.status_code == 200, dos.text
            payload = dos.json()
            assert payload["scope"] == expected_scope
            assert payload["skills"] == ["First Aid", "IT Support"]
            if expected_scope == "peer":
                assert "organizer_event_context" not in payload
                assert "pii" not in payload


def test_skills_auth_validation_and_wildcard_security(tmp_path: Path) -> None:
    db_file = tmp_path / "skills_security.db"
    with _wired_skills_client(db_file) as (client, _, _):
        # 401 unauthenticated
        unauth = client.put("/api/v1/volunteer/me/skills", json={"skills": ["First Aid"]})
        assert unauth.status_code == 401

        # 403 non-volunteer roles
        for user, pw in [
            ("organizer", "organizer123"),
            ("coordinator", "coordinator123"),
            ("admin", "admin123"),
        ]:
            tok = _login(client, user, pw)
            res = client.put(
                "/api/v1/volunteer/me/skills",
                headers=_auth(tok),
                json={"skills": ["First Aid"]},
            )
            assert res.status_code == 403, f"Expected 403 for {user}, got {res.status_code}"

        vol_token = _login(client, "volunteer", "volunteer123", volunteer_id="v_001")

        # 422 validation errors
        bad_payloads = [
            [f"Skill {i}" for i in range(11)],  # > 10 skills
            [""],  # empty
            ["a"],  # < 2 chars
            ["x" * 41],  # > 40 chars
            ["bad\nlabel"],  # control char
            ["!!!"],  # punctuation only -> empty normalized key
        ]
        for skills in bad_payloads:
            res = client.put(
                "/api/v1/volunteer/me/skills",
                headers=_auth(vol_token),
                json={"skills": skills},
            )
            assert res.status_code == 422, f"Expected 422 for {skills!r}, got {res.status_code}"
            assert res.json()["error"]["code"] == "VALIDATION_ERROR"

        # Seed one valid skill and test wildcard resistance
        ok_res = client.put(
            "/api/v1/volunteer/me/skills",
            headers=_auth(vol_token),
            json={"skills": ["First Aid"]},
        )
        assert ok_res.status_code == 200

        org_token = _login(client, "organizer", "organizer123")
        for bad_query in ["%", "_", "%%%"]:
            res = client.get(
                "/api/v1/volunteers",
                params={"skill": bad_query},
                headers=_auth(org_token),
            )
            assert res.status_code == 200
            assert res.json()["total"] == 0
            assert res.json()["items"] == []

        # Volunteer without a profile row in another event gets 404
        admin_token = _login(client, "admin", "admin123")
        ev_res = client.post(
            "/api/v1/events",
            headers=_auth(admin_token),
            json={"title": "Other Event", "status": "published"},
        )
        assert ev_res.status_code == 201
        other_event_id = ev_res.json()["id"]
        missing_res = client.put(
            "/api/v1/volunteer/me/skills",
            headers={**_auth(vol_token), "X-Event-Id": other_event_id},
            json={"skills": ["First Aid"]},
        )
        assert missing_res.status_code == 404
