"""Comprehensive tests for V3 Wave 2 Governance:
charter, anonymous complaints & anti-self-moderation, cross-event dossier,
printable hours certificate, volunteer account-link enrichment, global middleware
exemptions, and AST boundary purity.
"""

from __future__ import annotations

import ast
import json
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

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
from app.v3_governance.service import V3GovernanceService
from app.v3_governance.store import V3GovernanceStore


@contextmanager
def _wired_governance_client(
    db_path: Path | str,
    *,
    seed_fixtures_if_empty: bool = True,
) -> Iterator[
    tuple[
        TestClient,
        SQLiteRepository,
        V3AccountsStore,
        V3EventsStore,
        V3GovernanceStore,
    ]
]:
    repo = SQLiteRepository(db_path=db_path, seed_fixtures_if_empty=seed_fixtures_if_empty)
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

    try:
        yield TestClient(app), repo, acc_store, events_store, gov_store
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


def _create_account(
    client: TestClient,
    admin_tok: str,
    *,
    username: str,
    password: str = "StrongPass!1",
    role: str,
    display_name: str,
    email: str,
    phone: str = "",
) -> dict[str, Any]:
    res = client.post(
        "/api/v1/admin/accounts",
        headers=_auth(admin_tok),
        json={
            "username": username,
            "password": password,
            "role": role,
            "display_name": display_name,
            "email": email,
            "phone": phone or None,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_charter_public_read_admin_update_and_validation(tmp_path: Path) -> None:
    with _wired_governance_client(tmp_path / "charter.db") as (client, *_):
        admin_tok = _login(client, "admin", "admin123")
        org_tok = _login(client, "organizer", "organizer123")
        coord_tok = _login(client, "coordinator", "coordinator123")
        vol_tok = _login(client, "volunteer", "volunteer123")

        # Public GET returns seeded version 1
        pub = client.get("/api/v1/charter")
        assert pub.status_code == 200, pub.text
        body = pub.json()
        assert body["id"] == "default"
        assert body["version"] == 1
        assert body["title"]
        assert body["content_md"]

        # Non-admins forbidden
        for tok in (org_tok, coord_tok, vol_tok):
            denied = client.put(
                "/api/v1/admin/charter",
                headers=_auth(tok),
                json={"title": "Updated", "content_md": "New rules."},
            )
            assert denied.status_code == 403
            assert denied.json()["error"]["code"] == "FORBIDDEN"

        # Blank title or content -> 422 VALIDATION_ERROR
        bad_title = client.put(
            "/api/v1/admin/charter",
            headers=_auth(admin_tok),
            json={"title": "   ", "content_md": "Valid markdown."},
        )
        assert bad_title.status_code == 422
        assert bad_title.json()["error"]["code"] == "VALIDATION_ERROR"

        bad_content = client.put(
            "/api/v1/admin/charter",
            headers=_auth(admin_tok),
            json={"title": "Valid Title", "content_md": "  \n "},
        )
        assert bad_content.status_code == 422
        assert bad_content.json()["error"]["code"] == "VALIDATION_ERROR"

        # Admin update increments version to 2
        updated = client.put(
            "/api/v1/admin/charter",
            headers=_auth(admin_tok),
            json={
                "title": "Community Charter v2",
                "content_md": "## Updated\n\nRespect everyone on every shift.",
            },
        )
        assert updated.status_code == 200, updated.text
        ub = updated.json()
        assert ub["version"] == 2
        assert ub["title"] == "Community Charter v2"
        assert ub["updated_by_account_id"] == "acc_demo_admin"

        # Public GET sees version 2
        pub2 = client.get("/api/v1/charter")
        assert pub2.status_code == 200
        assert pub2.json()["version"] == 2
        assert pub2.json()["title"] == "Community Charter v2"


def test_complaints_targets_rbac_and_zero_pii(tmp_path: Path) -> None:
    with _wired_governance_client(tmp_path / "targets.db") as (client, *_):
        admin_tok = _login(client, "admin", "admin123")
        _create_account(
            client,
            admin_tok,
            username="admin.two",
            role="admin",
            display_name="Second Admin",
            email="admin2.secret@example.org",
            phone="+37360999888",
        )
        org_tok = _login(client, "organizer", "organizer123")
        coord_tok = _login(client, "coordinator", "coordinator123")
        vol_tok = _login(client, "volunteer", "volunteer123")

        # Volunteer & coordinator see event staff and ZERO admin targets
        for tok in (vol_tok, coord_tok):
            res = client.get("/api/v1/complaints/targets", headers=_auth(tok))
            assert res.status_code == 200, res.text
            items = res.json()["items"]
            assert len(items) >= 1
            assert all(item["role"] != "admin" for item in items)
            assert "email" not in res.text.lower()
            assert "phone" not in res.text.lower()
            assert "password_hash" not in res.text.lower()
            assert "admin2.secret" not in res.text

        # Organizer sees BOTH staff and admin targets (excluding self)
        org_res = client.get("/api/v1/complaints/targets", headers=_auth(org_tok))
        assert org_res.status_code == 200, org_res.text
        org_items = org_res.json()["items"]
        assert any(item["role"] == "admin" for item in org_items)
        assert all(item["account_id"] != "acc_demo_organizer" for item in org_items)
        assert "email" not in org_res.text.lower()
        assert "phone" not in org_res.text.lower()
        assert "password_hash" not in org_res.text.lower()
        assert "admin2.secret" not in org_res.text

        # Unknown event_id -> 404 EVENT_NOT_FOUND
        missing = client.get(
            "/api/v1/complaints/targets?event_id=evt_nonexistent",
            headers=_auth(vol_tok),
        )
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "EVENT_NOT_FOUND"


def test_complaints_anonymity_append_only_and_anti_self_moderation(tmp_path: Path) -> None:
    with _wired_governance_client(tmp_path / "complaints.db") as (client, repo, *_):
        admin1_tok = _login(client, "admin", "admin123")
        admin2 = _create_account(
            client,
            admin1_tok,
            username="admin.two",
            role="admin",
            display_name="Admin Two",
            email="admin2@example.org",
        )
        org = _create_account(
            client,
            admin1_tok,
            username="org.whistle",
            role="organizer",
            display_name="Whistleblower Org",
            email="org.secret.reporter@example.org",
        )
        admin2_tok = _login(client, "admin.two", "StrongPass!1")
        org_tok = _login(client, "org.whistle", "StrongPass!1")
        coord_tok = _login(client, "coordinator", "coordinator123")
        vol_tok = _login(client, "volunteer", "volunteer123")

        # Volunteer files complaint against organizer (non-append-only)
        c_vol = client.post(
            "/api/v1/complaints",
            headers=_auth(vol_tok),
            json={
                "target_role": "organizer",
                "target_account_id": "acc_demo_organizer",
                "event_id": "evt_default",
                "category": "fairness",
                "body": "Shift assignments changed right before start without notice.",
            },
        )
        assert c_vol.status_code == 201, c_vol.text
        cv = c_vol.json()
        assert cv["id"] == cv["complaint_id"]
        assert cv["status"] == "open"
        assert cv["is_append_only"] is False

        # Volunteer and coordinator CANNOT file against admin -> 403 FORBIDDEN
        for tok in (vol_tok, coord_tok):
            forbidden = client.post(
                "/api/v1/complaints",
                headers=_auth(tok),
                json={
                    "target_role": "admin",
                    "target_account_id": "acc_demo_admin",
                    "category": "abuse_of_power",
                    "body": "Trying to escalate directly to admin target.",
                },
            )
            assert forbidden.status_code == 403
            assert forbidden.json()["error"]["code"] == "FORBIDDEN"

        # Validation edge cases: short body, unknown account, mismatched role
        short_body = client.post(
            "/api/v1/complaints",
            headers=_auth(vol_tok),
            json={
                "target_role": "coordinator",
                "target_account_id": "acc_demo_coordinator",
                "category": "other",
                "body": "Too short",
            },
        )
        assert short_body.status_code == 422
        assert short_body.json()["error"]["code"] == "VALIDATION_ERROR"

        unknown_acc = client.post(
            "/api/v1/complaints",
            headers=_auth(vol_tok),
            json={
                "target_role": "coordinator",
                "target_account_id": "acc_does_not_exist",
                "category": "safety",
                "body": "Valid complaint body for missing account test.",
            },
        )
        assert unknown_acc.status_code == 404
        assert unknown_acc.json()["error"]["code"] == "ACCOUNT_NOT_FOUND"

        role_mismatch = client.post(
            "/api/v1/complaints",
            headers=_auth(vol_tok),
            json={
                "target_role": "coordinator",
                "target_account_id": "acc_demo_organizer",
                "category": "conduct",
                "body": "Role mismatch between payload and target account.",
            },
        )
        assert role_mismatch.status_code == 422
        assert role_mismatch.json()["error"]["code"] == "VALIDATION_ERROR"

        # Organizer files complaint against admin_1 -> append-only
        original_body = "Administrator approved draft event without safety briefing."
        c_admin = client.post(
            "/api/v1/complaints",
            headers=_auth(org_tok),
            json={
                "target_role": "admin",
                "target_account_id": "acc_demo_admin",
                "event_id": None,
                "category": "abuse_of_power",
                "body": original_body,
            },
        )
        assert c_admin.status_code == 201, c_admin.text
        ca = c_admin.json()
        assert ca["id"] == ca["complaint_id"]
        assert ca["is_append_only"] is True
        admin_complaint_id = ca["id"]

        # Verify reporter_hash is stored as SHA-256 hex (not raw account id)
        raw_row = repo._conn.execute(
            "SELECT reporter_hash FROM complaints WHERE id = ?",
            (admin_complaint_id,),
        ).fetchone()
        assert raw_row is not None
        assert len(raw_row["reporter_hash"]) == 64
        assert org["id"] not in raw_row["reporter_hash"]

        # admin_1 CANNOT see complaint targeting admin_1
        list_a1 = client.get("/api/v1/admin/complaints", headers=_auth(admin1_tok))
        assert list_a1.status_code == 200, list_a1.text
        a1_ids = [item["id"] for item in list_a1.json()["items"]]
        assert admin_complaint_id not in a1_ids
        assert cv["id"] in a1_ids

        # admin_1 CANNOT moderate complaint targeting admin_1 -> 403 SELF_MODERATION_FORBIDDEN
        self_mod = client.patch(
            f"/api/v1/admin/complaints/{admin_complaint_id}",
            headers=_auth(admin1_tok),
            json={"status": "resolved", "resolution_note": "Self-dismissed"},
        )
        assert self_mod.status_code == 403
        assert self_mod.json()["error"]["code"] == "SELF_MODERATION_FORBIDDEN"

        # admin_2 sees complaint with ZERO reporter identity / reporter_hash
        list_a2 = client.get(
            "/api/v1/admin/complaints?target_role=admin",
            headers=_auth(admin2_tok),
        )
        assert list_a2.status_code == 200, list_a2.text
        assert list_a2.json()["total"] == 1
        assert "reporter_hash" not in list_a2.text
        assert "org.whistle" not in list_a2.text
        assert "org.secret.reporter@example.org" not in list_a2.text
        assert "Whistleblower Org" not in list_a2.text
        assert raw_row["reporter_hash"] not in list_a2.text

        # admin_2 transitions open -> reviewing -> resolved, then clears note with explicit null
        p1 = client.patch(
            f"/api/v1/admin/complaints/{admin_complaint_id}",
            headers=_auth(admin2_tok),
            json={"status": "reviewing", "resolution_note": "Review started"},
        )
        assert p1.status_code == 200, p1.text
        assert p1.json()["status"] == "reviewing"
        assert p1.json()["resolution_note"] == "Review started"
        assert p1.json()["reviewed_by_account_id"] == admin2["id"]
        assert p1.json()["body"] == original_body
        assert p1.json()["is_append_only"] is True
        assert "reporter_hash" not in p1.text

        p2 = client.patch(
            f"/api/v1/admin/complaints/{admin_complaint_id}",
            headers=_auth(admin2_tok),
            json={"status": "resolved", "resolution_note": None},
        )
        assert p2.status_code == 200, p2.text
        assert p2.json()["status"] == "resolved"
        assert p2.json()["resolution_note"] is None
        assert p2.json()["body"] == original_body
        assert p2.json()["is_append_only"] is True

        # Missing complaint -> 404 COMPLAINT_NOT_FOUND
        missing = client.patch(
            "/api/v1/admin/complaints/999999",
            headers=_auth(admin2_tok),
            json={"status": "resolved"},
        )
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "COMPLAINT_NOT_FOUND"


def test_cross_event_dossier_certificate_and_defensive_trainings(tmp_path: Path) -> None:
    with _wired_governance_client(tmp_path / "dossier.db") as (client, repo, *_):
        admin_tok = _login(client, "admin", "admin123")

        # Create organizer assigned ONLY to evt_2, and a volunteer linked across evt_default + evt_2
        org2 = _create_account(
            client,
            admin_tok,
            username="org.two",
            role="organizer",
            display_name="Event Two Org",
            email="org2@example.org",
        )
        org2_tok = _login(client, "org.two", "StrongPass!1")
        org1_tok = _login(client, "organizer", "organizer123")
        coord_tok = _login(client, "coordinator", "coordinator123")

        vol_acc = _create_account(
            client,
            admin_tok,
            username="maria.multi",
            role="volunteer",
            display_name="Maria Multi",
            email="maria.multi@example.org",
            phone="+37360123456",
        )
        vol_tok = _login(client, "maria.multi", "StrongPass!1")

        # Create published evt_2 and assign ONLY org2 as organizer
        evt2_res = client.post(
            "/api/v1/events",
            headers=_auth(admin_tok),
            json={
                "title": "Winter Summit",
                "status": "published",
                "start_date": "2027-01-10",
                "end_date": "2027-01-12",
            },
        )
        assert evt2_res.status_code == 201, evt2_res.text
        evt2_id = evt2_res.json()["id"]

        staff_res = client.put(
            f"/api/v1/events/{evt2_id}/staff",
            headers=_auth(admin_tok),
            json={"staff": [{"account_id": org2["id"], "staff_role": "organizer"}]},
        )
        assert staff_res.status_code == 200, staff_res.text

        # Enroll Maria in evt_default and evt_2
        enr1 = client.post("/api/v1/events/evt_default/enroll", headers=_auth(vol_tok))
        assert enr1.status_code == 201, enr1.text
        vid_e1 = enr1.json()["volunteer_id"]

        enr2 = client.post(f"/api/v1/events/{evt2_id}/enroll", headers=_auth(vol_tok))
        assert enr2.status_code == 201, enr2.text
        vid_e2 = enr2.json()["volunteer_id"]

        # Seed distinct PII & notes in evt_default vs evt_2, plus verified & non-verified shifts
        repo._conn.execute(
            "UPDATE volunteers SET notes_json = ?, pii_present = 1, pii_email = ?, pii_phone = ?, pii_age = 24 WHERE id = ?",
            (json.dumps(["Note from EVT_DEFAULT"]), "evt1.only@example.org", "+37360000001", vid_e1),
        )
        repo._conn.execute(
            "UPDATE volunteers SET notes_json = ?, pii_present = 1, pii_email = ?, pii_phone = ?, pii_age = 24 WHERE id = ?",
            (json.dumps(["SECRET_EVT2_NOTE"]), "evt2.only@example.org", "+37360000002", vid_e2),
        )
        repo._conn.execute(
            """
            INSERT INTO shifts (id, day, day_order, start_time, end_time, duration_hours,
                                post_key, post_name, min_volunteers, max_volunteers, sort_order, event_id)
            VALUES (?, 'sat', 5, '09:00', '14:00', 5.0, 'info', 'Info', 1, 2, 1, ?)
            """,
            (f"{evt2_id}:S1", evt2_id),
        )
        # evt_default: present (4.0h) + absent (0.0h) -> only present counts!
        repo._conn.execute(
            """
            INSERT INTO assignments (shift_id, volunteer_id, checkin_status, late_minutes, worked_hours, event_id)
            VALUES ('T01', ?, 'present', 0, 4.0, 'evt_default'),
                   ('T02', ?, 'absent', 0, 0.0, 'evt_default')
            """,
            (vid_e1, vid_e1),
        )
        # evt_2: late (3.5h) -> counts!
        repo._conn.execute(
            """
            INSERT INTO assignments (shift_id, volunteer_id, checkin_status, late_minutes, worked_hours, event_id)
            VALUES (?, ?, 'late', 30, 3.5, ?)
            """,
            (f"{evt2_id}:S1", vid_e2, evt2_id),
        )
        repo._conn.commit()

        # 1. Peer views (volunteer, coordinator, admin) -> zero PII, zero notes, zero organizer_event_context
        for tok in (vol_tok, coord_tok, admin_tok):
            peer = client.get(
                f"/api/v1/volunteers/{vid_e1}/dossier",
                headers=_auth(tok),
            )
            assert peer.status_code == 200, peer.text
            pb = peer.json()
            assert pb["scope"] == "peer"
            assert pb["account_id"] == vol_acc["id"]
            assert pb["events_count"] == 2
            assert pb["completed_shifts_count"] == 2
            assert pb["total_verified_hours"] == 7.5
            assert pb["experience_tier"] == "active"
            assert pb["opted_in_trainings"] == []  # tables do not exist yet -> defensive []
            assert "pii" not in pb
            assert "notes" not in pb
            assert "organizer_event_context" not in pb
            assert "evt1.only@example.org" not in peer.text
            assert "SECRET_EVT2_NOTE" not in peer.text

        # 2. volunteer_id == "me" works for volunteer, returns 404 VOLUNTEER_NOT_FOUND for non-volunteer
        me_res = client.get("/api/v1/volunteers/me/dossier", headers=_auth(vol_tok))
        assert me_res.status_code == 200, me_res.text
        assert me_res.json()["volunteer_id"] == vid_e1
        assert me_res.json()["total_verified_hours"] == 7.5

        for tok in (coord_tok, admin_tok, org1_tok):
            bad_me = client.get("/api/v1/volunteers/me/dossier", headers=_auth(tok))
            assert bad_me.status_code == 404
            assert bad_me.json()["error"]["code"] == "VOLUNTEER_NOT_FOUND"

        # 3. Assigned organizer on evt_default gets organizer scope strictly for evt_default
        org1_dossier = client.get(
            f"/api/v1/volunteers/{vid_e1}/dossier",
            headers=_auth(org1_tok),
        )
        assert org1_dossier.status_code == 200, org1_dossier.text
        ob = org1_dossier.json()
        assert ob["scope"] == "organizer"
        assert ob["total_verified_hours"] == 7.5  # cross-event verified sum
        ctx = ob["organizer_event_context"]
        assert ctx["event_id"] == "evt_default"
        assert ctx["notes"] == ["Note from EVT_DEFAULT"]
        assert "SECRET_EVT2_NOTE" not in org1_dossier.text
        assert ctx["pii"]["email"] == "evt1.only@example.org"
        assert "evt2.only@example.org" not in org1_dossier.text
        assert len(ctx["shifts_in_event"]) == 2  # T01 + T02 in evt_default only

        # 4. Unassigned organizer (org2) trying to read evt_default dossier -> 403 EVENT_ACCESS_DENIED
        denied_org2 = client.get(
            f"/api/v1/volunteers/{vid_e1}/dossier",
            headers=_auth(org2_tok),
        )
        assert denied_org2.status_code == 403
        assert denied_org2.json()["error"]["code"] == "EVENT_ACCESS_DENIED"

        # Assigned organizer (org2) on evt_2 gets ONLY evt_2 notes/PII
        org2_dossier = client.get(
            f"/api/v1/volunteers/{vid_e2}/dossier?event_id={evt2_id}",
            headers=_auth(org2_tok),
        )
        assert org2_dossier.status_code == 200, org2_dossier.text
        assert org2_dossier.json()["organizer_event_context"]["notes"] == ["SECRET_EVT2_NOTE"]
        assert org2_dossier.json()["organizer_event_context"]["pii"]["email"] == "evt2.only@example.org"
        assert "Note from EVT_DEFAULT" not in org2_dossier.text

        # 5. Defensive trainings opt-in when trainings + training_completions tables exist
        repo._conn.execute(
            """
            CREATE TABLE trainings (
                id TEXT PRIMARY KEY NOT NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL
            )
            """
        )
        repo._conn.execute(
            """
            CREATE TABLE training_completions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                training_id TEXT NOT NULL,
                account_id TEXT,
                show_badge INTEGER NOT NULL DEFAULT 0,
                completed_at TEXT NOT NULL
            )
            """
        )
        repo._conn.executemany(
            "INSERT INTO trainings (id, title, category) VALUES (?, ?, ?)",
            [
                ("tr_1", "First Aid Basics", "safety"),
                ("tr_2", "Conflict Resolution", "communication"),
            ],
        )
        repo._conn.executemany(
            "INSERT INTO training_completions (training_id, account_id, show_badge, completed_at) VALUES (?, ?, ?, ?)",
            [
                ("tr_1", vol_acc["id"], 1, "2026-12-01T10:00:00+00:00"),
                ("tr_2", vol_acc["id"], 0, "2026-12-02T10:00:00+00:00"),
            ],
        )
        repo._conn.commit()

        peer_tr = client.get(f"/api/v1/volunteers/{vid_e1}/dossier", headers=_auth(coord_tok))
        assert peer_tr.status_code == 200
        assert [t["training_id"] for t in peer_tr.json()["opted_in_trainings"]] == ["tr_1"]

        # 6. Printable Hours Certificate for volunteer; non-volunteers get 403 FORBIDDEN
        cert = client.get("/api/v1/volunteer/me/certificate", headers=_auth(vol_tok))
        assert cert.status_code == 200, cert.text
        cb = cert.json()
        assert cb["certificate_id"].startswith("CERT-")
        assert cb["account_id"] == vol_acc["id"]
        assert cb["volunteer_name"] == "Maria Multi"
        assert cb["total_verified_hours"] == 7.5
        assert cb["events_count"] == 2
        assert cb["completed_shifts_count"] == 2
        assert len(cb["events"]) == 2
        assert [t["training_id"] for t in cb["opted_in_trainings"]] == ["tr_1"]
        assert "evt1.only@example.org" not in cert.text
        assert "evt2.only@example.org" not in cert.text

        for tok in (org1_tok, coord_tok, admin_tok):
            c_denied = client.get("/api/v1/volunteer/me/certificate", headers=_auth(tok))
            assert c_denied.status_code == 403
            assert c_denied.json()["error"]["code"] == "FORBIDDEN"


def test_wave1_carryovers_volunteer_links_and_global_middleware_exemptions(
    tmp_path: Path,
) -> None:
    with _wired_governance_client(tmp_path / "carryover.db") as (client, repo, *_):
        admin_tok = _login(client, "admin", "admin123")
        org_tok = _login(client, "organizer", "organizer123")
        coord_tok = _login(client, "coordinator", "coordinator123")

        # Link v_001 to demo volunteer account; keep v_002 unlinked
        repo._conn.execute(
            "UPDATE volunteers SET account_id = 'acc_demo_volunteer', account_link_status = 'linked' WHERE id = 'v_001'"
        )
        repo._conn.commit()

        # GET /api/v1/volunteers exposes account_id and account_link_status while keeping PII barrier
        org_list = client.get("/api/v1/volunteers", headers=_auth(org_tok))
        assert org_list.status_code == 200
        org_by_id = {v["id"]: v for v in org_list.json()["items"]}
        assert org_by_id["v_001"]["account_id"] == "acc_demo_volunteer"
        assert org_by_id["v_001"]["account_link_status"] == "linked"
        assert "pii" in org_by_id["v_001"]
        assert org_by_id["v_002"]["account_id"] is None
        assert org_by_id["v_002"]["account_link_status"] == "unlinked"

        coord_list = client.get("/api/v1/volunteers", headers=_auth(coord_tok))
        assert coord_list.status_code == 200
        coord_by_id = {v["id"]: v for v in coord_list.json()["items"]}
        assert coord_by_id["v_001"]["account_link_status"] == "linked"
        assert "pii" not in coord_by_id["v_001"]

        coord_detail = client.get("/api/v1/volunteers/v_001", headers=_auth(coord_tok))
        assert coord_detail.status_code == 200
        assert coord_detail.json()["account_id"] == "acc_demo_volunteer"
        assert coord_detail.json()["account_link_status"] == "linked"
        assert "pii" not in coord_detail.json()

        # Newly created organizer NOT assigned to evt_default succeeds on global Wave 2 routes
        _create_account(
            client,
            admin_tok,
            username="org.unassigned",
            role="organizer",
            display_name="Unassigned Organizer",
            email="unassigned.org@example.org",
        )
        unassigned_tok = _login(client, "org.unassigned", "StrongPass!1")

        assert client.get("/api/v1/charter", headers=_auth(unassigned_tok)).status_code == 200
        targets_res = client.get(
            "/api/v1/complaints/targets", headers=_auth(unassigned_tok)
        )
        assert targets_res.status_code == 200, targets_res.text
        post_res = client.post(
            "/api/v1/complaints",
            headers=_auth(unassigned_tok),
            json={
                "target_role": "admin",
                "target_account_id": "acc_demo_admin",
                "category": "conduct",
                "body": "Global complaint from organizer not assigned to evt_default.",
            },
        )
        assert post_res.status_code == 201, post_res.text


def test_governance_ast_purity() -> None:
    app_dir = Path(__file__).resolve().parent.parent / "app"

    for py_file in (app_dir / "v3_governance").rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".", 1)[0] not in {"fastapi", "starlette"}, (
                        f"{py_file} imports forbidden framework module {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".", 1)[0] not in {"fastapi", "starlette"}, (
                    f"{py_file} imports forbidden framework module {node.module}"
                )

    for router_name in ("v3_governance.py", "volunteers.py"):
        router_file = app_dir / "routers" / router_name
        rtree = ast.parse(router_file.read_text(encoding="utf-8"), filename=str(router_file))
        for node in ast.walk(rtree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("app.repositories"), (
                        f"{router_file} imports repository module {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("app.repositories"), (
                    f"{router_file} imports repository module {node.module}"
                )


def test_demo_volunteer_me_dossier_matches_certificate_badges(tmp_path: Path) -> None:
    db_file = tmp_path / "demo_dossier_me.db"
    with _wired_governance_client(db_file) as (client, repo, _acc_store, _events_store, _gov_store):
        # Simulate fixture volunteer row v_001 without a persisted account_id link
        with repo._transaction():
            repo._conn.execute(
                "UPDATE volunteers SET account_id = NULL, account_link_status = 'unlinked' WHERE id = 'v_001'"
            )
            repo._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS trainings (
                    id TEXT PRIMARY KEY NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT,
                    category TEXT NOT NULL,
                    duration_minutes INTEGER NOT NULL,
                    content_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    author_account_id TEXT NOT NULL,
                    author_role TEXT NOT NULL,
                    review_note TEXT,
                    reviewed_by_account_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            repo._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS training_completions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    training_id TEXT NOT NULL REFERENCES trainings(id) ON DELETE CASCADE,
                    completion_hash TEXT NOT NULL,
                    account_id TEXT,
                    show_badge INTEGER NOT NULL DEFAULT 0,
                    completed_at TEXT NOT NULL,
                    UNIQUE (training_id, completion_hash)
                )
                """
            )
            repo._conn.execute(
                """
                INSERT INTO trainings (
                    id, title, description, category, duration_minutes, content_json,
                    status, author_account_id, author_role, created_at, updated_at
                ) VALUES (
                    'trn_demo_me', 'Demo Orientation', NULL, 'orientation', 5, '{}',
                    'published', 'acc_demo_admin', 'admin',
                    '2026-12-20T00:00:00+00:00', '2026-12-20T00:00:00+00:00'
                )
                """
            )
            repo._conn.execute(
                """
                INSERT INTO training_completions (
                    training_id, completion_hash, account_id, show_badge, completed_at
                ) VALUES (
                    'trn_demo_me', 'hash-demo-me', 'acc_demo_volunteer', 1,
                    '2026-12-20T00:01:00+00:00'
                )
                """
            )

        vol_tok = _login(client, "volunteer", "volunteer123")
        coord_tok = _login(client, "coordinator", "coordinator123")

        dossier_me = client.get("/api/v1/volunteers/me/dossier", headers=_auth(vol_tok))
        assert dossier_me.status_code == 200, dossier_me.text
        cert = client.get("/api/v1/volunteer/me/certificate", headers=_auth(vol_tok))
        assert cert.status_code == 200, cert.text

        assert dossier_me.json()["account_id"] == "acc_demo_volunteer"
        assert [t["training_id"] for t in dossier_me.json()["opted_in_trainings"]] == ["trn_demo_me"]
        assert [t["training_id"] for t in cert.json()["opted_in_trainings"]] == ["trn_demo_me"]

        # Viewing the unlinked guest row by concrete ID as another user does NOT leak caller account
        dossier_other = client.get("/api/v1/volunteers/v_001/dossier", headers=_auth(coord_tok))
        assert dossier_other.status_code == 200, dossier_other.text
        assert dossier_other.json()["account_id"] is None
        assert dossier_other.json()["opted_in_trainings"] == []

        # When show_badge is turned off (0), neither /dossier/me nor /certificate includes it
        with repo._transaction():
            repo._conn.execute(
                "UPDATE training_completions SET show_badge = 0, account_id = NULL WHERE training_id = 'trn_demo_me'"
            )
        dossier_off = client.get("/api/v1/volunteers/me/dossier", headers=_auth(vol_tok))
        cert_off = client.get("/api/v1/volunteer/me/certificate", headers=_auth(vol_tok))
        assert dossier_off.json()["opted_in_trainings"] == []
        assert cert_off.json()["opted_in_trainings"] == []
