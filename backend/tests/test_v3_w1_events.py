"""Comprehensive tests for V3 Wave 1 Events (multi-event isolation, RBAC/IDOR,
catalog/search, completeness, enroll/unenroll, archive-on-delete, zero PII, and AST).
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
)
from app.m2_live.service import M2LiveService
from app.m2_live.store import M2LiveStore
from app.m2_organizer.export_stats import ExportStatsService
from app.m2_organizer.import_merge import ImportMergeService
from app.m2_organizer.service import M2OrganizerService
from app.m2_organizer.store import M2OrganizerStore
from app.main import app
from app.repositories.event_scope import DEFAULT_EVENT_ID, get_active_event_id, use_event_id
from app.repositories.sqlite_repo import SQLiteRepository
from app.services.checkin import CheckinService
from app.services.import_service import ImportService
from app.services.parser.csv_parser import CsvParser
from app.services.schedule_view import ScheduleViewService
from app.services.scheduler import SchedulerService
from app.services.security import SecurityService
from app.v3_accounts.service import V3AccountsService
from app.v3_accounts.store import V3AccountsStore
from app.v3_events.auth_compat import DEMO_ADMIN_TOKEN
from app.v3_events.service import COMPLETENESS_CHECKS, V3EventsService
from app.v3_events.store import V3EventsStore

ADMIN_AUTH = {"Authorization": f"Bearer {DEMO_ADMIN_TOKEN}"}
ORG_AUTH = {"Authorization": "Bearer demo-organizer-token"}
COORD_AUTH = {"Authorization": "Bearer demo-coordinator-token"}
VOL_AUTH = {"Authorization": "Bearer demo-volunteer-token"}

SYNTHETIC_SHIFTS_CSV = (
    "id,day,start_time,end_time,post,min_volunteers,max_volunteers\n"
    "T01,sat,09:00,13:00,Înregistrare,1,3\n"
    "T02,sun,10:00,14:00,Info-point,1,2\n"
).encode("utf-8")

SYNTHETIC_VOLUNTEERS_CSV = (
    "nume,email,telefon,varsta,disponibilitate,post_preferat\n"
    "Elena Rusu,elena.rusu@evt2.example,+37360111222,22,sâmbătă,Înregistrare\n"
    "Mihai Lungu,mihai.lungu@evt2.example,+37360333444,17,duminică,Info-point\n"
).encode("utf-8")


@contextmanager
def _wired_v3_client(
    db_path: Path | str = ":memory:",
    *,
    seed_fixtures_if_empty: bool = True,
) -> Iterator[tuple[TestClient, SQLiteRepository, V3EventsStore, M2LiveStore, M2OrganizerStore]]:
    repo = SQLiteRepository(db_path=db_path, seed_fixtures_if_empty=seed_fixtures_if_empty)
    security = SecurityService(repo)
    import_svc = ImportService(repo, CsvParser())
    scheduler = SchedulerService(repo)
    checkin = CheckinService(repo)
    schedule_view = ScheduleViewService(repo, scheduler, security)
    org_store = M2OrganizerStore(repo)
    org_svc = M2OrganizerService(org_store, security, scheduler, checkin)
    export_stats = ExportStatsService(org_store, scheduler)
    import_merge = ImportMergeService(org_store, CsvParser())
    live_store = M2LiveStore(repo)
    live_svc = M2LiveService(live_store, scheduler)
    events_store = V3EventsStore(repo)
    events_svc = V3EventsService(events_store)

    app.dependency_overrides[get_security_service] = lambda: security
    app.dependency_overrides[get_import_service] = lambda: import_svc
    app.dependency_overrides[get_scheduler_service] = lambda: scheduler
    app.dependency_overrides[get_checkin_service] = lambda: checkin
    app.dependency_overrides[get_schedule_view_service] = lambda: schedule_view
    app.dependency_overrides[get_m2_organizer_service] = lambda: org_svc
    app.dependency_overrides[get_m2_export_stats_service] = lambda: export_stats
    app.dependency_overrides[get_m2_import_merge_service] = lambda: import_merge
    app.dependency_overrides[get_m2_live_service] = lambda: live_svc
    app.dependency_overrides[get_v3_events_store] = lambda: events_store
    app.dependency_overrides[get_v3_events_service] = lambda: events_svc

    try:
        yield TestClient(app), repo, events_store, live_store, org_store
    finally:
        app.dependency_overrides.clear()
        repo.close()


def _assert_zero_volunteer_pii(payload: Any) -> None:
    raw = json.dumps(payload, ensure_ascii=False).lower()
    for forbidden_key in ('"pii"', '"email"', '"all_emails"', '"phone"', '"age"', '"is_minor"'):
        assert forbidden_key not in raw, f"Forbidden PII key {forbidden_key} leaked in: {raw}"
    assert "@" not in raw, f"Email address leaked in: {raw}"
    assert "+373" not in raw, f"Phone number leaked in: {raw}"


# ---------------------------------------------------------------------------
# 1. Default event seeding and transparent M1/M2 compatibility
# ---------------------------------------------------------------------------


def test_default_event_seeded_and_transparent_m1_m2_compatibility(tmp_path: Path) -> None:
    assert get_active_event_id() == DEFAULT_EVENT_ID
    with use_event_id("evt_custom") as active:
        assert active == "evt_custom"
        assert get_active_event_id() == "evt_custom"
    assert get_active_event_id() == DEFAULT_EVENT_ID

    with _wired_v3_client(tmp_path / "default_compat.db") as (client, repo, events_store, _, _):
        assert events_store.event_exists(DEFAULT_EVENT_ID)
        default_ev = events_store.get_event(DEFAULT_EVENT_ID)
        assert default_ev is not None
        assert default_ev["status"] == "published"
        assert default_ev["title"] == "Default Event"

        # Public catalog includes evt_default
        catalog = client.get("/api/v1/events")
        assert catalog.status_code == 200
        body = catalog.json()
        assert body["total"] == 1
        assert body["items"][0]["id"] == DEFAULT_EVENT_ID

        # Omitting ?event_id= behaves identically to M1/M2 fixtures
        shifts_default = client.get("/api/v1/shifts", headers=ORG_AUTH)
        assert shifts_default.status_code == 200
        assert shifts_default.json()["summary"]["total_shifts"] == 14
        assert shifts_default.json()["items"][0]["id"] == "T01"

        vols_default = client.get("/api/v1/volunteers", headers=ORG_AUTH)
        assert vols_default.status_code == 200
        assert vols_default.json()["total"] == 20
        assert vols_default.json()["items"][0]["id"] == "v_001"
        assert "pii" in vols_default.json()["items"][0]

        pub_default = client.get("/api/v1/public/schedule")
        assert pub_default.status_code == 200
        assert pub_default.json()["summary"]["total_shifts"] == 14


# ---------------------------------------------------------------------------
# 2. Multi-event isolation (zero PK collisions, zero leakage across all surfaces)
# ---------------------------------------------------------------------------


def test_multi_event_isolation_zero_pk_collisions_and_zero_leakage(tmp_path: Path) -> None:
    with _wired_v3_client(tmp_path / "isolation.db") as (client, repo, _, _, org_store):
        # Capture evt_default baseline snapshot and db_version
        default_shifts_before = client.get("/api/v1/shifts", headers=ORG_AUTH).json()
        default_vols_before = client.get("/api/v1/volunteers", headers=ORG_AUTH).json()
        default_pub_before = client.get("/api/v1/public/schedule").json()
        default_db_ver_before = org_store.compute_db_version()

        # Admin creates evt_2 and assigns demo organizer & coordinator
        create_res = client.post(
            "/api/v1/events",
            headers=ADMIN_AUTH,
            json={"id": "evt_2", "title": "Winter Food Drive", "status": "published"},
        )
        assert create_res.status_code == 201, create_res.text
        assert create_res.json()["id"] == "evt_2"

        staff_res = client.put(
            "/api/v1/events/evt_2/staff",
            headers=ADMIN_AUTH,
            json={
                "staff": [
                    {"account_id": "organizer", "staff_role": "organizer"},
                    {"account_id": "coordinator", "staff_role": "coordinator"},
                ]
            },
        )
        assert staff_res.status_code == 200, staff_res.text

        # Import shifts with colliding IDs (T01, T02) into evt_2 -> zero PK collisions!
        imp_shifts = client.post(
            "/api/v1/import/shifts?event_id=evt_2",
            headers=ORG_AUTH,
            files={"file": ("ture.csv", SYNTHETIC_SHIFTS_CSV, "text/csv")},
        )
        assert imp_shifts.status_code == 200, imp_shifts.text
        assert imp_shifts.json()["shifts_count"] == 2

        # Import volunteers (v_001, v_002) into evt_2 using X-Event-Id header
        imp_vols = client.post(
            "/api/v1/import/volunteers",
            headers={**ORG_AUTH, "X-Event-Id": "evt_2"},
            files={"file": ("voluntari.csv", SYNTHETIC_VOLUNTEERS_CSV, "text/csv")},
        )
        assert imp_vols.status_code == 200, imp_vols.text
        assert imp_vols.json()["unique_volunteers"] == 2

        # Verify evt_2 shifts & volunteers use prefixed PKs and only return evt_2 data
        evt2_shifts = client.get("/api/v1/shifts?event_id=evt_2", headers=ORG_AUTH).json()
        assert evt2_shifts["summary"]["total_shifts"] == 2
        evt2_shift_ids = [item["id"] for item in evt2_shifts["items"]]
        assert evt2_shift_ids == ["evt_2:T01", "evt_2:T02"]

        evt2_vols = client.get("/api/v1/volunteers?event_id=evt_2", headers=ORG_AUTH).json()
        assert evt2_vols["total"] == 2
        assert all(v["id"].startswith("evt_2:") for v in evt2_vols["items"])
        assert {v["full_name"] for v in evt2_vols["items"]} == {"Elena Rusu", "Mihai Lungu"}

        # Auto-assign on evt_2 and trigger a walk-in on evt_2 (generates event_log + notifications)
        auto_res = client.post(
            "/api/v1/shifts/auto-assign?event_id=evt_2",
            headers=ORG_AUTH,
            json={"reset_existing": True},
        )
        assert auto_res.status_code == 200, auto_res.text
        assert auto_res.json()["assigned_total"] == 2

        walkin_res = client.post(
            "/api/v1/volunteers/apply?event_id=evt_2",
            json={
                "full_name": "Gate Walkin Evt2",
                "email": "walkin.evt2@example.md",
                "availability_raw": "sâmbătă",
            },
        )
        assert walkin_res.status_code == 201, walkin_res.text
        assert walkin_res.json()["volunteer_id"].startswith("evt_2:")

        # Public schedule on evt_2 returns ONLY evt_2 shifts
        evt2_pub = client.get("/api/v1/public/schedule?event_id=evt_2").json()
        assert evt2_pub["summary"]["total_shifts"] == 2
        assert [s["id"] for s in evt2_pub["shifts"]] == ["evt_2:T01", "evt_2:T02"]

        # Notifications & event log exist on evt_2 and NEVER leak into evt_default
        evt2_notifs = client.get("/api/v1/notifications?event_id=evt_2", headers=ORG_AUTH).json()
        assert len(evt2_notifs["items"]) >= 1
        evt2_log = client.get("/api/v1/events/log?event_id=evt_2", headers=ORG_AUTH).json()
        assert evt2_log["total"] >= 1

        default_notifs = client.get("/api/v1/notifications", headers=ORG_AUTH).json()
        assert default_notifs["items"] == []
        default_log = client.get("/api/v1/events/log", headers=ORG_AUTH).json()
        assert default_log["total"] == 0

        # evt_default shifts, volunteers, public schedule, and db_version are 100% untouched!
        assert client.get("/api/v1/shifts", headers=ORG_AUTH).json() == default_shifts_before
        assert client.get("/api/v1/volunteers", headers=ORG_AUTH).json() == default_vols_before
        assert (
            client.get("/api/v1/public/schedule").json()["shifts"]
            == default_pub_before["shifts"]
        )
        assert org_store.compute_db_version() == default_db_ver_before


# ---------------------------------------------------------------------------
# 3. Cross-event RBAC / IDOR & unknown event_id handling
# ---------------------------------------------------------------------------


def test_cross_event_rbac_idor_and_unknown_event(tmp_path: Path) -> None:
    with _wired_v3_client(tmp_path / "rbac.db") as (client, repo, _, _, _):
        # Create evt_2 as admin WITHOUT assigning demo organizer or coordinator
        created = client.post(
            "/api/v1/events",
            headers=ADMIN_AUTH,
            json={"id": "evt_2", "title": "Restricted Event", "status": "published"},
        )
        assert created.status_code == 201

        # Unassigned organizer gets 403 EVENT_ACCESS_DENIED on PATCH/DELETE /events/evt_2
        patch_denied = client.patch(
            "/api/v1/events/evt_2",
            headers=ORG_AUTH,
            json={"title": "Hijacked Title"},
        )
        assert patch_denied.status_code == 403
        assert patch_denied.json()["error"]["code"] == "EVENT_ACCESS_DENIED"

        delete_denied = client.delete("/api/v1/events/evt_2", headers=ORG_AUTH)
        assert delete_denied.status_code == 403
        assert delete_denied.json()["error"]["code"] == "EVENT_ACCESS_DENIED"

        # Unassigned organizer & coordinator get 403 EVENT_ACCESS_DENIED on operational routes
        for headers in (ORG_AUTH, COORD_AUTH):
            shifts_denied = client.get("/api/v1/shifts?event_id=evt_2", headers=headers)
            assert shifts_denied.status_code == 403
            assert shifts_denied.json()["error"]["code"] == "EVENT_ACCESS_DENIED"

            vols_denied = client.get(
                "/api/v1/volunteers",
                headers={**headers, "X-Event-Id": "evt_2"},
            )
            assert vols_denied.status_code == 403
            assert vols_denied.json()["error"]["code"] == "EVENT_ACCESS_DENIED"

        # Unassigned organizer cannot read /events/log for evt_2
        log_denied = client.get("/api/v1/events/log?event_id=evt_2", headers=ORG_AUTH)
        assert log_denied.status_code == 403
        assert log_denied.json()["error"]["code"] == "EVENT_ACCESS_DENIED"

        # Non-admin receives 403 FORBIDDEN on /approve and /staff
        for headers in (ORG_AUTH, COORD_AUTH, VOL_AUTH):
            appr = client.post(
                "/api/v1/admin/events/evt_2/approve",
                headers=headers,
                json={"status": "published"},
            )
            assert appr.status_code == 403
            assert appr.json()["error"]["code"] == "FORBIDDEN"

            staff_put = client.put(
                "/api/v1/events/evt_2/staff",
                headers=headers,
                json={"staff": [{"account_id": "organizer", "staff_role": "organizer"}]},
            )
            assert staff_put.status_code == 403
            assert staff_put.json()["error"]["code"] == "FORBIDDEN"

        # Unknown ?event_id=missing returns 404 EVENT_NOT_FOUND
        missing_op = client.get("/api/v1/shifts?event_id=missing", headers=ORG_AUTH)
        assert missing_op.status_code == 404
        assert missing_op.json()["error"]["code"] == "EVENT_NOT_FOUND"

        missing_detail = client.get("/api/v1/events/missing")
        assert missing_detail.status_code == 404
        assert missing_detail.json()["error"]["code"] == "EVENT_NOT_FOUND"

        # Organizer-created event starts as draft & auto-assigns creator; cannot self-publish
        org_created = client.post(
            "/api/v1/events",
            headers=ORG_AUTH,
            json={
                "id": "evt_org_draft",
                "title": "Organizer Draft",
                "status": "published",  # ignored for organizer
            },
        )
        assert org_created.status_code == 201
        assert org_created.json()["status"] == "draft"
        assert any(
            s["account_id"] == "organizer" and s["staff_role"] == "organizer"
            for s in org_created.json()["staff"]
        )

        # Organizer cannot self-publish via PATCH
        self_pub = client.patch(
            "/api/v1/events/evt_org_draft",
            headers=ORG_AUTH,
            json={"status": "published"},
        )
        assert self_pub.status_code == 403
        assert self_pub.json()["error"]["code"] == "FORBIDDEN"

        # Sessions table row with role='admin' also works cleanly
        with repo._transaction():
            repo._conn.execute(
                "INSERT INTO sessions (token, user_id, display_name, role, volunteer_id) "
                "VALUES (?, ?, ?, ?, ?)",
                ("session-admin-tok", "admin_2", "Second Admin", "admin", None),
            )
        approved = client.post(
            "/api/v1/admin/events/evt_org_draft/approve",
            headers={"Authorization": "Bearer session-admin-tok"},
            json={"status": "published"},
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "published"


# ---------------------------------------------------------------------------
# 4. Catalog & search filtering + draft hiding for public callers
# ---------------------------------------------------------------------------


def test_catalog_search_filters_and_draft_visibility(tmp_path: Path) -> None:
    with _wired_v3_client(tmp_path / "catalog.db") as (client, _, _, _, _):
        # Create published & draft events with distinct attributes
        r1 = client.post(
            "/api/v1/events",
            headers=ADMIN_AUTH,
            json={
                "id": "evt_eco",
                "title": "Green Park Cleanup",
                "description": "Plant trees and clean trails in Valea Morilor",
                "category": "environment",
                "location_name": "Chișinău",
                "address": "Str. Grigore Alexandrescu 1",
                "start_date": "2026-12-19",  # Saturday
                "end_date": "2026-12-20",    # Sunday
                "beginner_friendly": True,
                "status": "published",
            },
        )
        assert r1.status_code == 201

        r2 = client.post(
            "/api/v1/events",
            headers=ADMIN_AUTH,
            json={
                "id": "evt_med",
                "title": "First Aid Marathon Support",
                "description": "Medical logistics for city marathon",
                "category": "health",
                "location_name": "Bălți",
                "address": "Piața Vasile Alecsandri",
                "start_date": "2026-12-21",  # Monday
                "end_date": "2026-12-21",
                "beginner_friendly": False,
                "status": "published",
            },
        )
        assert r2.status_code == 201

        r3 = client.post(
            "/api/v1/events",
            headers=ADMIN_AUTH,
            json={
                "id": "evt_secret_draft",
                "title": "Secret Draft Gala",
                "category": "culture",
                "location_name": "Chișinău",
                "status": "draft",
            },
        )
        assert r3.status_code == 201

        # Public callers never see draft events (even if requesting ?status=draft)
        pub_all = client.get("/api/v1/events").json()
        pub_ids = {item["id"] for item in pub_all["items"]}
        assert "evt_eco" in pub_ids
        assert "evt_med" in pub_ids
        assert "evt_secret_draft" not in pub_ids

        pub_drafts = client.get("/api/v1/events?status=draft").json()
        assert pub_drafts["total"] == 0
        assert pub_drafts["items"] == []

        # Public detail on draft returns 404
        assert client.get("/api/v1/events/evt_secret_draft").status_code == 404

        # Admin sees draft events
        admin_drafts = client.get("/api/v1/events?status=draft", headers=ADMIN_AUTH).json()
        assert [item["id"] for item in admin_drafts["items"]] == ["evt_secret_draft"]

        # Filter by search (diacritic-insensitive)
        by_search = client.get("/api/v1/events?search=valea morilor").json()
        assert [i["id"] for i in by_search["items"]] == ["evt_eco"]

        # Filter by location (diacritic-insensitive)
        by_loc = client.get("/api/v1/events?location=balti").json()
        assert [i["id"] for i in by_loc["items"]] == ["evt_med"]

        # Filter by category
        by_cat = client.get("/api/v1/events?category=environment").json()
        assert [i["id"] for i in by_cat["items"]] == ["evt_eco"]

        # Filter by beginner_friendly=false
        by_bf = client.get("/api/v1/events?beginner_friendly=false").json()
        assert [i["id"] for i in by_bf["items"]] == ["evt_med"]

        # Filter by day (DayCode 'mon' matches evt_med; ISO date matches evt_eco)
        by_day_code = client.get("/api/v1/events?day=mon").json()
        assert [i["id"] for i in by_day_code["items"]] == ["evt_med"]

        by_iso_date = client.get("/api/v1/events?day=2026-12-20").json()
        assert [i["id"] for i in by_iso_date["items"]] == ["evt_eco"]


# ---------------------------------------------------------------------------
# 5. Completeness highlighting progression (0% -> 100%)
# ---------------------------------------------------------------------------


def test_completeness_highlighting_progression_to_100_percent(tmp_path: Path) -> None:
    with _wired_v3_client(tmp_path / "completeness.db") as (client, _, _, _, _):
        # Empty draft reports all 8 missing_fields and 0% completeness
        created = client.post(
            "/api/v1/events",
            headers=ORG_AUTH,
            json={"id": "evt_comp", "title": "Completeness Test Event"},
        )
        assert created.status_code == 201
        body = created.json()
        assert body["missing_fields"] == list(COMPLETENESS_CHECKS)
        assert body["completeness_percent"] == 0

        # Fill 5 metadata fields -> 3 operational checks remain (62% -> round(5/8*100)=62)
        patched = client.patch(
            "/api/v1/events/evt_comp",
            headers=ORG_AUTH,
            json={
                "description": "Community festival coordination",
                "location_name": "Chișinău Arena",
                "start_date": "2026-12-19",
                "end_date": "2026-12-20",
                "assembly_point": "Main Gate A",
                "lat": 47.0105,
                "lng": 28.8638,
            },
        )
        assert patched.status_code == 200, patched.text
        pbody = patched.json()
        assert pbody["missing_fields"] == [
            "assigned_coordinator",
            "shifts_defined",
            "all_shifts_covered",
        ]
        assert pbody["completeness_percent"] == 62
        assert pbody["venue_map"]["embed_url"] is not None
        assert "output=embed" in pbody["venue_map"]["embed_url"]

        # Assign coordinator (keep organizer too) -> 2 checks remain (75%)
        staff_res = client.put(
            "/api/v1/events/evt_comp/staff",
            headers=ADMIN_AUTH,
            json={
                "staff": [
                    {"account_id": "organizer", "staff_role": "organizer"},
                    {"account_id": "coordinator", "staff_role": "coordinator"},
                ]
            },
        )
        assert staff_res.status_code == 200
        assert staff_res.json()["missing_fields"] == [
            "shifts_defined",
            "all_shifts_covered",
        ]
        assert staff_res.json()["completeness_percent"] == 75

        # Import shifts (uncovered) -> only all_shifts_covered remains (88%)
        imp_s = client.post(
            "/api/v1/import/shifts?event_id=evt_comp",
            headers=ORG_AUTH,
            files={"file": ("ture.csv", SYNTHETIC_SHIFTS_CSV, "text/csv")},
        )
        assert imp_s.status_code == 200
        detail_uncovered = client.get("/api/v1/events/evt_comp", headers=ORG_AUTH).json()
        assert detail_uncovered["missing_fields"] == ["all_shifts_covered"]
        assert detail_uncovered["completeness_percent"] == 88

        # Import volunteers and auto-assign to cover all shifts -> 100% and missing_fields == []
        imp_v = client.post(
            "/api/v1/import/volunteers?event_id=evt_comp",
            headers=ORG_AUTH,
            files={"file": ("voluntari.csv", SYNTHETIC_VOLUNTEERS_CSV, "text/csv")},
        )
        assert imp_v.status_code == 200
        auto = client.post(
            "/api/v1/shifts/auto-assign?event_id=evt_comp",
            headers=ORG_AUTH,
            json={"reset_existing": True},
        )
        assert auto.status_code == 200
        assert auto.json()["uncovered_shifts_count"] == 0

        detail_full = client.get("/api/v1/events/evt_comp", headers=ORG_AUTH).json()
        assert detail_full["missing_fields"] == []
        assert detail_full["completeness_percent"] == 100


# ---------------------------------------------------------------------------
# 6. Enroll / unenroll lifecycle & safe archive-on-delete
# ---------------------------------------------------------------------------


def test_enroll_unenroll_and_archive_on_delete_preserves_checkins(tmp_path: Path) -> None:
    with _wired_v3_client(tmp_path / "enroll.db") as (client, repo, events_store, _, _):
        # Create published evt_enr and assign staff
        client.post(
            "/api/v1/events",
            headers=ADMIN_AUTH,
            json={"id": "evt_enr", "title": "Enrollment Event", "status": "published"},
        )
        client.put(
            "/api/v1/events/evt_enr/staff",
            headers=ADMIN_AUTH,
            json={
                "staff": [
                    {"account_id": "organizer", "staff_role": "organizer"},
                    {"account_id": "coordinator", "staff_role": "coordinator"},
                ]
            },
        )

        # Volunteer enrolls -> 201, zero PII, is_enrolled flips True
        enr = client.post("/api/v1/events/evt_enr/enroll", headers=VOL_AUTH)
        assert enr.status_code == 201, enr.text
        enr_body = enr.json()
        assert enr_body["event_id"] == "evt_enr"
        assert enr_body["volunteer_id"] == "evt_enr:enr_volunteer"
        assert enr_body["is_enrolled"] is True
        _assert_zero_volunteer_pii(enr_body)

        ev_detail = client.get("/api/v1/events/evt_enr", headers=VOL_AUTH).json()
        assert ev_detail["is_enrolled"] is True

        # Duplicate enroll -> 409 ALREADY_ENROLLED
        dup = client.post("/api/v1/events/evt_enr/enroll", headers=VOL_AUTH)
        assert dup.status_code == 409
        assert dup.json()["error"]["code"] == "ALREADY_ENROLLED"

        # Unenroll with zero check-ins -> 200
        unenr = client.delete("/api/v1/events/evt_enr/enroll", headers=VOL_AUTH)
        assert unenr.status_code == 200, unenr.text
        assert unenr.json()["is_enrolled"] is False

        ev_detail_after = client.get("/api/v1/events/evt_enr", headers=VOL_AUTH).json()
        assert ev_detail_after["is_enrolled"] is False

        # Re-enroll, add shift, assign volunteer, check them in -> unenroll blocked 409 HAS_CHECKINS
        re_enr = client.post("/api/v1/events/evt_enr/enroll", headers=VOL_AUTH)
        assert re_enr.status_code == 201
        enrolled_vid = re_enr.json()["volunteer_id"]

        # Give enrolled volunteer availability on Saturday for evt_enr
        avail = client.patch(
            f"/api/v1/volunteers/{enrolled_vid}?event_id=evt_enr",
            headers=ORG_AUTH,
            json={
                "availability_slots": [
                    {"day": "sat", "start_time": "08:00", "end_time": "16:00"}
                ]
            },
        )
        assert avail.status_code == 200, avail.text

        # Create shift in evt_enr, assign enrolled volunteer, record PRESENT check-in
        sh = client.post(
            "/api/v1/shifts?event_id=evt_enr",
            headers=ORG_AUTH,
            json={
                "id": "S01",
                "day": "sat",
                "start_time": "09:00",
                "end_time": "13:00",
                "post_name": "Registration",
                "min_volunteers": 1,
                "max_volunteers": 2,
            },
        )
        assert sh.status_code == 201, sh.text

        asg = client.post(
            "/api/v1/shifts/S01/assignments?event_id=evt_enr",
            headers=ORG_AUTH,
            json={"volunteer_id": enrolled_vid},
        )
        assert asg.status_code == 201, asg.text

        chk = client.put(
            f"/api/v1/shifts/S01/assignments/{enrolled_vid}/checkin?event_id=evt_enr",
            headers=COORD_AUTH,
            json={"checkin_status": "present"},
        )
        assert chk.status_code == 200, chk.text

        blocked_unenr = client.delete("/api/v1/events/evt_enr/enroll", headers=VOL_AUTH)
        assert blocked_unenr.status_code == 409
        assert blocked_unenr.json()["error"]["code"] == "HAS_CHECKINS"

        # DELETE event with check-ins archives instead of deleting and preserves check-in rows
        del_checked = client.delete("/api/v1/events/evt_enr", headers=ORG_AUTH)
        assert del_checked.status_code == 200, del_checked.text
        dbody = del_checked.json()
        assert dbody["archived"] is True
        assert dbody["deleted"] is False
        assert dbody["preserved_checkins"] == 1
        assert events_store.get_event("evt_enr")["status"] == "archived"  # type: ignore[index]
        assert events_store.count_event_checkins("evt_enr") == 1

        # DELETE clean event (no check-ins) hard-deletes cleanly
        client.post(
            "/api/v1/events",
            headers=ADMIN_AUTH,
            json={"id": "evt_temp", "title": "Temporary Event"},
        )
        del_clean = client.delete("/api/v1/events/evt_temp", headers=ADMIN_AUTH)
        assert del_clean.status_code == 200
        assert del_clean.json()["deleted"] is True
        assert del_clean.json()["archived"] is False
        assert not events_store.event_exists("evt_temp")

        # DELETE evt_default archives safely rather than deleting
        del_default = client.delete(f"/api/v1/events/{DEFAULT_EVENT_ID}", headers=ADMIN_AUTH)
        assert del_default.status_code == 200
        assert del_default.json()["archived"] is True
        assert del_default.json()["deleted"] is False
        assert events_store.event_exists(DEFAULT_EVENT_ID)


def test_defensive_account_link_columns_on_enroll(tmp_path: Path) -> None:
    """Verify enroll populates account_id & account_link_status if v3_accounts columns exist."""
    with _wired_v3_client(tmp_path / "accounts_compat.db") as (client, repo, _, _, _):
        with repo._transaction():
            repo._conn.execute("ALTER TABLE volunteers ADD COLUMN account_id TEXT NULL")
            repo._conn.execute(
                "ALTER TABLE volunteers ADD COLUMN account_link_status TEXT NOT NULL DEFAULT 'unlinked'"
            )

        client.post(
            "/api/v1/events",
            headers=ADMIN_AUTH,
            json={"id": "evt_acc", "title": "Account Link Event", "status": "published"},
        )
        enr = client.post("/api/v1/events/evt_acc/enroll", headers=VOL_AUTH)
        assert enr.status_code == 201, enr.text
        vid = enr.json()["volunteer_id"]

        row = repo._conn.execute(
            "SELECT account_id, account_link_status FROM volunteers WHERE id = ?",
            (vid,),
        ).fetchone()
        assert row is not None
        assert row["account_id"] == "volunteer"
        assert row["account_link_status"] == "linked"


# ---------------------------------------------------------------------------
# 7. Zero PII across event endpoints & strict AST architectural boundaries
# ---------------------------------------------------------------------------


def test_zero_pii_on_event_endpoints_and_ast_boundaries(tmp_path: Path) -> None:
    with _wired_v3_client(tmp_path / "pii_ast.db") as (client, _, _, _, _):
        # Populate evt_pii with volunteers that have full PII (email, phone, age)
        client.post(
            "/api/v1/events",
            headers=ADMIN_AUTH,
            json={"id": "evt_pii", "title": "PII Safety Event", "status": "published"},
        )
        staff_resp = client.put(
            "/api/v1/events/evt_pii/staff",
            headers=ADMIN_AUTH,
            json={
                "staff": [
                    {"account_id": "organizer", "staff_role": "organizer"},
                    {"account_id": "coordinator", "staff_role": "coordinator"},
                ]
            },
        )
        assert staff_resp.status_code == 200
        _assert_zero_volunteer_pii(staff_resp.json())

        client.post(
            "/api/v1/import/volunteers?event_id=evt_pii",
            headers=ORG_AUTH,
            files={"file": ("voluntari.csv", SYNTHETIC_VOLUNTEERS_CSV, "text/csv")},
        )

        # Catalog, detail, and enroll responses must never expose volunteer PII for ANY caller
        for headers in ({}, VOL_AUTH, COORD_AUTH, ORG_AUTH, ADMIN_AUTH):
            cat = client.get("/api/v1/events", headers=headers)
            assert cat.status_code == 200
            _assert_zero_volunteer_pii(cat.json())

            det = client.get("/api/v1/events/evt_pii", headers=headers)
            assert det.status_code == 200
            _assert_zero_volunteer_pii(det.json())

        enr = client.post("/api/v1/events/evt_pii/enroll", headers=VOL_AUTH)
        assert enr.status_code == 201
        _assert_zero_volunteer_pii(enr.json())

    # AST architectural boundary checks
    app_dir = Path(__file__).resolve().parent.parent / "app"

    # 1. event_scope.py and non-middleware v3_events modules must import ZERO fastapi/starlette
    framework_free_files = [
        app_dir / "repositories" / "event_scope.py",
        app_dir / "v3_events" / "errors.py",
        app_dir / "v3_events" / "schemas.py",
        app_dir / "v3_events" / "store.py",
        app_dir / "v3_events" / "service.py",
        app_dir / "v3_events" / "auth_compat.py",
    ]
    for path in framework_free_files:
        assert path.exists(), f"Missing expected module: {path}"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".", 1)[0] not in {"fastapi", "starlette"}, (
                        f"{path} imports forbidden web framework module '{alias.name}'"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".", 1)[0] not in {"fastapi", "starlette"}, (
                    f"{path} imports forbidden web framework module '{node.module}'"
                )

    # 2. routers/v3_events.py must import ZERO app.repositories
    router_file = app_dir / "routers" / "v3_events.py"
    assert router_file.exists()
    rtree = ast.parse(router_file.read_text(encoding="utf-8"), filename=str(router_file))
    for node in ast.walk(rtree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("app.repositories"), (
                    f"{router_file} directly imports repository '{alias.name}'"
                )
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert not node.module.startswith("app.repositories"), (
                f"{router_file} directly imports repository '{node.module}'"
            )


# ---------------------------------------------------------------------------
# 8. Cross-module integration: suspended organizer via EventScopeMiddleware
#    + full EventDetail response on PUT /api/v1/events/{id}/staff
# ---------------------------------------------------------------------------


def test_suspended_organizer_through_middleware_and_put_staff_event_detail(
    tmp_path: Path,
) -> None:
    repo = SQLiteRepository(db_path=tmp_path / "cross_mod.db", seed_fixtures_if_empty=True)
    acc_store = V3AccountsStore(repo)
    acc_svc = V3AccountsService(acc_store)
    security = SecurityService(repo, account_lookup=acc_store)
    import_svc = ImportService(
        repo,
        CsvParser(),
        on_volunteers_imported=acc_svc.reconcile_imported_volunteers,
    )
    scheduler = SchedulerService(repo)
    checkin = CheckinService(repo)
    schedule_view = ScheduleViewService(repo, scheduler, security)
    events_store = V3EventsStore(repo)
    events_svc = V3EventsService(events_store)

    app.dependency_overrides[get_security_service] = lambda: security
    app.dependency_overrides[get_import_service] = lambda: import_svc
    app.dependency_overrides[get_scheduler_service] = lambda: scheduler
    app.dependency_overrides[get_checkin_service] = lambda: checkin
    app.dependency_overrides[get_schedule_view_service] = lambda: schedule_view
    app.dependency_overrides[get_v3_accounts_service] = lambda: acc_svc
    app.dependency_overrides[get_v3_events_store] = lambda: events_store
    app.dependency_overrides[get_v3_events_service] = lambda: events_svc

    try:
        client = TestClient(app)

        # Admin creates a dedicated DB organizer account
        acc_res = client.post(
            "/api/v1/admin/accounts",
            headers=ADMIN_AUTH,
            json={
                "username": "org.susp",
                "password": "OrgPass!23",
                "role": "organizer",
                "display_name": "Suspended Organizer",
            },
        )
        assert acc_res.status_code == 201, acc_res.text
        org_account_id = acc_res.json()["id"]

        # Admin creates an event and assigns the organizer via PUT /staff
        ev_res = client.post(
            "/api/v1/events",
            headers=ADMIN_AUTH,
            json={
                "id": "evt_susp",
                "title": "Suspension Test Event",
                "location_name": "Chișinău",
                "status": "published",
            },
        )
        assert ev_res.status_code == 201, ev_res.text

        staff_res = client.put(
            "/api/v1/events/evt_susp/staff",
            headers=ADMIN_AUTH,
            json={
                "staff": [
                    {"account_id": org_account_id, "staff_role": "organizer"},
                ]
            },
        )
        assert staff_res.status_code == 200, staff_res.text
        staff_body = staff_res.json()
        detail_body = client.get("/api/v1/events/evt_susp", headers=ADMIN_AUTH).json()

        # PUT /staff returns full EventDetail + event_id key
        assert staff_body["event_id"] == "evt_susp"
        assert {k: v for k, v in staff_body.items() if k != "event_id"} == detail_body
        _assert_zero_volunteer_pii(staff_body)

        # Organizer logs in and accesses event-scoped operational route -> 200
        login_res = client.post(
            "/api/v1/auth/login",
            json={"username": "org.susp", "password": "OrgPass!23"},
        )
        assert login_res.status_code == 200, login_res.text
        org_headers = {"Authorization": f"Bearer {login_res.json()['token']}"}

        ok_res = client.get("/api/v1/shifts?event_id=evt_susp", headers=org_headers)
        assert ok_res.status_code == 200, ok_res.text

        # Admin suspends the organizer account
        susp_res = client.patch(
            f"/api/v1/admin/accounts/{org_account_id}",
            headers=ADMIN_AUTH,
            json={"status": "suspended"},
        )
        assert susp_res.status_code == 200, susp_res.text
        assert susp_res.json()["status"] == "suspended"

        # Suspended organizer hitting middleware-guarded routes gets 403 ACCOUNT_SUSPENDED (never 500)
        blocked_scoped = client.get("/api/v1/shifts?event_id=evt_susp", headers=org_headers)
        assert blocked_scoped.status_code == 403, blocked_scoped.text
        assert blocked_scoped.json()["error"]["code"] == "ACCOUNT_SUSPENDED"

        blocked_default = client.get("/api/v1/volunteers", headers=org_headers)
        assert blocked_default.status_code == 403, blocked_default.text
        assert blocked_default.json()["error"]["code"] == "ACCOUNT_SUSPENDED"

        # Static demo organizer token also returns 403 ACCOUNT_SUSPENDED when suspended
        susp_demo = client.patch(
            "/api/v1/admin/accounts/acc_demo_organizer",
            headers=ADMIN_AUTH,
            json={"status": "suspended"},
        )
        assert susp_demo.status_code == 200, susp_demo.text

        blocked_demo = client.get("/api/v1/shifts", headers=ORG_AUTH)
        assert blocked_demo.status_code == 403, blocked_demo.text
        assert blocked_demo.json()["error"]["code"] == "ACCOUNT_SUSPENDED"
    finally:
        app.dependency_overrides.clear()
        repo.close()


def test_create_and_update_event_accept_null_optional_strings(tmp_path: Path) -> None:
    db_path = tmp_path / "null_strings.db"
    with _wired_v3_client(db_path=db_path) as (client, _repo, _store, _live, _org):
        # Exact payload shape sent by EventEditorModal.tsx when optional fields are blank
        create_res = client.post(
            "/api/v1/events",
            headers=ADMIN_AUTH,
            json={
                "title": "Minimal Event",
                "description": None,
                "category": None,
                "location_name": None,
                "address": None,
                "assembly_point": None,
                "maps_query": None,
                "lat": None,
                "lng": None,
                "start_date": None,
                "end_date": None,
                "beginner_friendly": True,
                "status": "draft",
            },
        )
        assert create_res.status_code == 201, create_res.text
        created = create_res.json()
        event_id = created["id"]
        assert created["title"] == "Minimal Event"
        assert created["description"] == ""
        assert created["category"] == "general"
        assert created["location_name"] == ""
        assert created["address"] == ""
        assert created["assembly_point"] == ""
        assert created["maps_query"] == ""
        assert "description" in created["missing_fields"]
        assert "assembly_point" in created["missing_fields"]

        # Populate optional fields
        fill_res = client.patch(
            f"/api/v1/events/{event_id}",
            headers=ADMIN_AUTH,
            json={
                "description": "City marathon volunteer team",
                "category": "sport",
                "location_name": "Great National Assembly Square",
                "address": "Bd. Ștefan cel Mare",
                "assembly_point": "Main arch entrance",
                "maps_query": "Chisinau Great National Assembly Square",
            },
        )
        assert fill_res.status_code == 200, fill_res.text
        filled = fill_res.json()
        assert filled["description"] == "City marathon volunteer team"
        assert filled["category"] == "sport"
        assert filled["location_name"] == "Great National Assembly Square"
        assert filled["address"] == "Bd. Ștefan cel Mare"
        assert filled["assembly_point"] == "Main arch entrance"
        assert filled["maps_query"] == "Chisinau Great National Assembly Square"
        assert "description" not in filled["missing_fields"]
        assert "assembly_point" not in filled["missing_fields"]

        # Explicit null clears fields; omitted location_name stays preserved
        clear_res = client.patch(
            f"/api/v1/events/{event_id}",
            headers=ADMIN_AUTH,
            json={
                "description": None,
                "category": None,
                "address": None,
                "assembly_point": None,
                "maps_query": None,
            },
        )
        assert clear_res.status_code == 200, clear_res.text
        cleared = clear_res.json()
        assert cleared["description"] == ""
        assert cleared["category"] == "general"
        assert cleared["location_name"] == "Great National Assembly Square"
        assert cleared["address"] == ""
        assert cleared["assembly_point"] == ""
        assert cleared["maps_query"] == ""
        assert "description" in cleared["missing_fields"]
        assert "assembly_point" in cleared["missing_fields"]
