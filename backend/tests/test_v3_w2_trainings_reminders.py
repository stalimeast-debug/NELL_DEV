"""Comprehensive tests for V3 Wave 2 Trainings & Reminders:
TrainingContent schema validator, trainings CRUD/moderation lifecycle, anonymous
idempotent completion & quiz scoring, 72h/24h PII-free reminders, confirmation
tracking & check-in lock, notification categories/filters/staffing alerts, and AST.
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
    get_m2_live_service,
    get_schedule_view_service,
    get_scheduler_service,
    get_security_service,
    get_v3_accounts_service,
    get_v3_events_service,
    get_v3_events_store,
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
from app.v3_trainings.schemas import validate_training_content
from app.v3_trainings.service import V3TrainingsService
from app.v3_trainings.store import STARTER_TRAINING_ID, V3TrainingsStore


def _valid_content(
    *,
    cards: list[dict[str, Any]] | None = None,
    quiz: list[dict[str, Any]] | None = None,
    schema_version: Any = 1,
) -> dict[str, Any]:
    return {
        "schema_version": schema_version,
        "summary": "Practical briefing for event volunteers.",
        "cards": (
            cards
            if cards is not None
            else [
                {
                    "id": "c1",
                    "title": "Welcome",
                    "body_md": "Arrive 10 minutes early and smile.",
                    "tip": "Bring water!",
                }
            ]
        ),
        "quiz": (
            quiz
            if quiz is not None
            else [
                {
                    "id": "q1",
                    "question": "When should you arrive?",
                    "options": ["10 minutes early", "1 hour late"],
                    "correct_index": 0,
                    "explanation": "Early arrival keeps handoffs smooth.",
                },
                {
                    "id": "q2",
                    "question": "Should you share volunteer phone numbers publicly?",
                    "options": ["Yes", "No"],
                    "correct_index": 1,
                },
            ]
        ),
    }


@contextmanager
def _wired_trainings_client(
    db_path: Path | str,
    *,
    seed_fixtures_if_empty: bool = True,
) -> Iterator[
    tuple[
        TestClient,
        SQLiteRepository,
        V3EventsStore,
        M2LiveStore,
        V3TrainingsStore,
    ]
]:
    repo = SQLiteRepository(db_path=db_path, seed_fixtures_if_empty=seed_fixtures_if_empty)
    acc_store = V3AccountsStore(repo)
    acc_svc = V3AccountsService(acc_store)
    security = SecurityService(repo, account_lookup=acc_store)
    import_svc = ImportService(repo, CsvParser())
    scheduler = SchedulerService(repo)
    checkin = CheckinService(repo)
    events_store = V3EventsStore(repo)
    events_svc = V3EventsService(events_store)
    live_store = M2LiveStore(repo)
    live_svc = M2LiveService(live_store, scheduler)
    trainings_store = V3TrainingsStore(repo)
    trainings_svc = V3TrainingsService(trainings_store, live_store)
    schedule_view = ScheduleViewService(
        repo,
        scheduler,
        security,
        confirmation_lookup=trainings_store,
    )

    app.dependency_overrides[get_security_service] = lambda: security
    app.dependency_overrides[get_import_service] = lambda: import_svc
    app.dependency_overrides[get_scheduler_service] = lambda: scheduler
    app.dependency_overrides[get_checkin_service] = lambda: checkin
    app.dependency_overrides[get_schedule_view_service] = lambda: schedule_view
    app.dependency_overrides[get_m2_live_service] = lambda: live_svc
    app.dependency_overrides[get_v3_accounts_service] = lambda: acc_svc
    app.dependency_overrides[get_v3_events_store] = lambda: events_store
    app.dependency_overrides[get_v3_events_service] = lambda: events_svc
    app.dependency_overrides[get_v3_trainings_service] = lambda: trainings_svc

    try:
        yield TestClient(app), repo, events_store, live_store, trainings_store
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


def test_training_content_schema_validation(tmp_path: Path) -> None:
    with _wired_trainings_client(tmp_path / "schema.db") as (client, *_):
        admin_tok = _login(client, "admin", "admin123")

        bad_cases: list[tuple[str, dict[str, Any]]] = [
            ("schema_version=2", _valid_content(schema_version=2)),
            ("schema_version=True", _valid_content(schema_version=True)),
            ("empty cards", _valid_content(cards=[])),
            (
                "31 cards",
                _valid_content(
                    cards=[
                        {"id": f"c{i}", "title": f"T{i}", "body_md": "Body"}
                        for i in range(31)
                    ]
                ),
            ),
            (
                "quiz options len 1",
                _valid_content(
                    quiz=[
                        {
                            "id": "q1",
                            "question": "Only one?",
                            "options": ["Sole option"],
                            "correct_index": 0,
                        }
                    ]
                ),
            ),
            (
                "correct_index out of range",
                _valid_content(
                    quiz=[
                        {
                            "id": "q1",
                            "question": "Out of range?",
                            "options": ["A", "B"],
                            "correct_index": 2,
                        }
                    ]
                ),
            ),
        ]

        for label, content in bad_cases:
            res = client.post(
                "/api/v1/trainings",
                headers=_auth(admin_tok),
                json={
                    "title": f"Bad {label}",
                    "description": "Should fail",
                    "category": "safety",
                    "duration_minutes": 10,
                    "content": content,
                },
            )
            assert res.status_code == 422, f"{label}: {res.status_code} {res.text}"
            assert res.json()["error"]["code"] == "INVALID_TRAINING_SCHEMA", label


def test_trainings_lifecycle_rbac_and_null_clearing(tmp_path: Path) -> None:
    with _wired_trainings_client(tmp_path / "lifecycle.db") as (
        client,
        _repo,
        events_store,
        *_rest,
    ):
        admin_tok = _login(client, "admin", "admin123")
        org1_tok = _login(client, "organizer", "organizer123")
        vol_tok = _login(client, "volunteer", "volunteer123")

        # Create second organizer attached to evt_default for standalone middleware compatibility
        org2_res = client.post(
            "/api/v1/admin/accounts",
            headers=_auth(admin_tok),
            json={
                "username": "org.other",
                "password": "StrongPass!1",
                "role": "organizer",
                "display_name": "Other Org",
                "email": "org.other@example.org",
            },
        )
        assert org2_res.status_code == 201, org2_res.text
        org2_id = org2_res.json()["id"]
        with events_store.transaction():
            events_store.add_event_staff_in_tx("evt_default", org2_id, "organizer")
        org2_tok = _login(client, "org.other", "StrongPass!1")

        # Seeded starter published training visible publicly
        pub_list = client.get("/api/v1/trainings")
        assert pub_list.status_code == 200, pub_list.text
        assert any(item["id"] == STARTER_TRAINING_ID for item in pub_list.json()["items"])

        # Admin creation publishes immediately
        adm_create = client.post(
            "/api/v1/trainings",
            headers=_auth(admin_tok),
            json={
                "title": "Radio Protocol",
                "description": "Quick guide",
                "category": "ops",
                "duration_minutes": 8,
                "content": _valid_content(),
            },
        )
        assert adm_create.status_code == 201, adm_create.text
        assert adm_create.json()["status"] == "published"

        # Organizer creation enters pending_approval and is hidden from volunteers
        org_create = client.post(
            "/api/v1/trainings",
            headers=_auth(org1_tok),
            json={
                "title": "Crowd Safety",
                "description": "Initial description",
                "category": "safety",
                "duration_minutes": 12,
                "content": _valid_content(),
                "submit_for_review": True,
            },
        )
        assert org_create.status_code == 201, org_create.text
        trn_id = org_create.json()["id"]
        assert org_create.json()["status"] == "pending_approval"

        vol_get_hidden = client.get(f"/api/v1/trainings/{trn_id}", headers=_auth(vol_tok))
        assert vol_get_hidden.status_code == 404
        assert vol_get_hidden.json()["error"]["code"] == "TRAINING_NOT_FOUND"

        # Admin rejects with review_note
        rej = client.post(
            f"/api/v1/admin/trainings/{trn_id}/review",
            headers=_auth(admin_tok),
            json={"decision": "rejected", "review_note": "Add radio channel details."},
        )
        assert rej.status_code == 200, rej.text
        assert rej.json()["status"] == "rejected"
        assert rej.json()["review_note"] == "Add radio channel details."

        # Non-author organizer cannot edit -> 403 FORBIDDEN
        other_patch = client.patch(
            f"/api/v1/trainings/{trn_id}",
            headers=_auth(org2_tok),
            json={"title": "Hijacked"},
        )
        assert other_patch.status_code == 403
        assert other_patch.json()["error"]["code"] == "FORBIDDEN"

        # Authoring organizer edits (explicit null clears description) and resubmits
        resubmit = client.patch(
            f"/api/v1/trainings/{trn_id}",
            headers=_auth(org1_tok),
            json={"description": None, "submit_for_review": True},
        )
        assert resubmit.status_code == 200, resubmit.text
        assert resubmit.json()["description"] is None
        assert resubmit.json()["status"] == "pending_approval"

        # Admin publishes -> visible to volunteer
        pub = client.post(
            f"/api/v1/admin/trainings/{trn_id}/review",
            headers=_auth(admin_tok),
            json={"decision": "published", "review_note": "Looks great!"},
        )
        assert pub.status_code == 200
        assert pub.json()["status"] == "published"

        vol_get = client.get(f"/api/v1/trainings/{trn_id}", headers=_auth(vol_tok))
        assert vol_get.status_code == 200
        assert vol_get.json()["title"] == "Crowd Safety"


def test_anonymous_idempotent_completion_and_quiz_scoring(tmp_path: Path) -> None:
    with _wired_trainings_client(tmp_path / "complete.db") as (client, repo, *_):
        admin_tok = _login(client, "admin", "admin123")
        vol_tok = _login(client, "volunteer", "volunteer123")

        created = client.post(
            "/api/v1/trainings",
            headers=_auth(admin_tok),
            json={
                "title": "Quiz Training",
                "category": "orientation",
                "duration_minutes": 6,
                "content": _valid_content(),
            },
        )
        assert created.status_code == 201
        trn_id = created.json()["id"]

        # Complete anonymously (show_badge=False) with 1/2 right quiz answers
        c1 = client.post(
            f"/api/v1/trainings/{trn_id}/complete",
            headers=_auth(vol_tok),
            json={"quiz_answers": {"q1": 0, "q2": 0}, "show_badge": False},
        )
        assert c1.status_code == 200, c1.text
        assert "completion_hash" not in c1.text
        b1 = c1.json()
        assert b1["completed"] is True
        assert b1["show_badge"] is False
        assert b1["quiz_score"] == 1
        assert b1["quiz_total"] == 2
        assert b1["completion_count"] == 1

        row1 = repo._conn.execute(
            "SELECT account_id, show_badge FROM training_completions WHERE training_id = ?",
            (trn_id,),
        ).fetchone()
        assert row1["account_id"] is None
        assert row1["show_badge"] == 0

        summary1 = client.get(f"/api/v1/trainings/{trn_id}", headers=_auth(vol_tok)).json()
        assert summary1["caller_completed"] is True
        assert summary1["caller_show_badge"] is False
        assert "completion_hash" not in str(summary1)

        # Toggle show_badge=True -> completion_count stays 1, account_id populated
        c2 = client.post(
            f"/api/v1/trainings/{trn_id}/complete",
            headers=_auth(vol_tok),
            json={"quiz_answers": {"q1": 0, "q2": 1}, "show_badge": True},
        )
        assert c2.status_code == 200, c2.text
        assert c2.json()["completion_count"] == 1
        assert c2.json()["quiz_score"] == 2
        assert c2.json()["show_badge"] is True
        row2 = repo._conn.execute(
            "SELECT account_id, show_badge FROM training_completions WHERE training_id = ?",
            (trn_id,),
        ).fetchone()
        assert row2["account_id"] == "acc_demo_volunteer"
        assert row2["show_badge"] == 1

        # Toggle back to show_badge=False -> completion_count stays 1, account_id cleared to NULL
        c3 = client.post(
            f"/api/v1/trainings/{trn_id}/complete",
            headers=_auth(vol_tok),
            json={"show_badge": False},
        )
        assert c3.status_code == 200, c3.text
        assert c3.json()["completion_count"] == 1
        assert c3.json()["quiz_score"] is None
        assert c3.json()["show_badge"] is False
        row3 = repo._conn.execute(
            "SELECT account_id, show_badge FROM training_completions WHERE training_id = ?",
            (trn_id,),
        ).fetchone()
        assert row3["account_id"] is None
        assert row3["show_badge"] == 0


def test_reminders_confirmation_lock_and_staffing_alerts(tmp_path: Path) -> None:
    with _wired_trainings_client(tmp_path / "reminders.db") as (
        client,
        repo,
        _events_store,
        _live_store,
        _trn_store,
    ):
        admin_tok = _login(client, "admin", "admin123")
        org_tok = _login(client, "organizer", "organizer123")
        coord_tok = _login(client, "coordinator", "coordinator123")
        vol_tok = _login(client, "volunteer", "volunteer123")  # v_001 on T05 (present) & T08 (pending)

        # Coordinator and volunteer forbidden from sending shift reminders
        for tok in (coord_tok, vol_tok):
            denied = client.post(
                "/api/v1/shifts/T08/reminders",
                headers=_auth(tok),
                json={"kind": "confirmation_72h"},
            )
            assert denied.status_code == 403
            assert denied.json()["error"]["code"] == "FORBIDDEN"

        # Organizer sends 72h confirmation reminder; Admin sends 24h reminder (ZERO PII in mailto_digest)
        for tok, kind, expected_cat, col_name in (
            (org_tok, "confirmation_72h", "confirmation", "reminder_72h_sent_at"),
            (admin_tok, "reminder_24h", "shift", "reminder_24h_sent_at"),
        ):
            rem = client.post(
                "/api/v1/shifts/T08/reminders",
                headers=_auth(tok),
                json={"kind": kind},
            )
            assert rem.status_code == 200, rem.text
            rb = rem.json()
            assert rb["shift_id"] == "T08"
            assert rb["kind"] == kind
            assert rb["sent_count"] >= 1
            assert rb["mailto_digest"]["recipients_count"] == rb["sent_count"]
            for forbidden in ("@", "+373", "gheorghe.railean"):
                assert forbidden not in rem.text

            sent_row = repo._conn.execute(
                f"SELECT {col_name} FROM assignments WHERE shift_id = 'T08' AND volunteer_id = 'v_001'"
            ).fetchone()
            assert sent_row is not None and sent_row[col_name] is not None

            vol_notifs = client.get(
                f"/api/v1/notifications?category={expected_cat}&event_id=evt_default",
                headers=_auth(vol_tok),
            )
            assert vol_notifs.status_code == 200, vol_notifs.text
            assert any(
                n["shift_id"] == "T08" and n["category"] == expected_cat
                for n in vol_notifs.json()["items"]
            )

        # Volunteer confirms pending T08 -> visible on BOTH GET /shifts and GET /volunteer/my-schedule
        conf = client.post(
            "/api/v1/volunteer/shifts/T08/confirm",
            headers=_auth(vol_tok),
            json={"status": "confirmed"},
        )
        assert conf.status_code == 200, conf.text
        assert conf.json()["confirmation_status"] == "confirmed"
        assert conf.json()["alert_emitted"] is False
        assert conf.json()["confirmed_at"] is not None

        shifts_res = client.get("/api/v1/shifts", headers=_auth(org_tok))
        assert shifts_res.status_code == 200
        t08 = next(s for s in shifts_res.json()["items"] if s["id"] == "T08")
        v1_asgn = next(a for a in t08["assignments"] if a["volunteer_id"] == "v_001")
        assert v1_asgn["confirmation_status"] == "confirmed"
        assert v1_asgn["confirmed_at"] == conf.json()["confirmed_at"]

        my_sched = client.get("/api/v1/volunteer/my-schedule", headers=_auth(vol_tok))
        assert my_sched.status_code == 200
        my_t08 = next(s for s in my_sched.json()["shifts"] if s["id"] == "T08")
        assert my_t08["confirmation_status"] == "confirmed"
        assert my_t08["confirmed_at"] == conf.json()["confirmed_at"]

        # Volunteer switches to declined -> staffing_alert emitted to BOTH organizer and coordinator
        decl = client.post(
            "/api/v1/volunteer/shifts/T08/confirm",
            headers=_auth(vol_tok),
            json={"status": "declined"},
        )
        assert decl.status_code == 200, decl.text
        assert decl.json()["alert_emitted"] is True

        for staff_tok in (org_tok, coord_tok):
            alerts = client.get(
                "/api/v1/notifications?category=staffing_alert&event_id=evt_default",
                headers=_auth(staff_tok),
            )
            assert alerts.status_code == 200, alerts.text
            items = alerts.json()["items"]
            assert any(n["shift_id"] == "T08" and n["category"] == "staffing_alert" for n in items)
            # Verify M2 + V3 notification keys preserved
            required_keys = {
                "id",
                "event_id",
                "category",
                "shift_id",
                "recipient_role",
                "recipient_volunteer_id",
                "event_log_id",
                "title",
                "message",
                "is_read",
                "created_at",
            }
            assert required_keys.issubset(items[0].keys())

        # Invalid notification category -> 422 VALIDATION_ERROR
        bad_cat = client.get(
            "/api/v1/notifications?category=does_not_exist",
            headers=_auth(org_tok),
        )
        assert bad_cat.status_code == 422
        assert bad_cat.json()["error"]["code"] == "VALIDATION_ERROR"

        # Coordinator marks v_001 present on T08 -> subsequent confirm returns 409 CONFIRMATION_LOCKED
        ci = client.put(
            "/api/v1/shifts/T08/assignments/v_001/checkin",
            headers=_auth(coord_tok),
            json={"checkin_status": "present"},
        )
        assert ci.status_code == 200, ci.text
        locked = client.post(
            "/api/v1/volunteer/shifts/T08/confirm",
            headers=_auth(vol_tok),
            json={"status": "confirmed"},
        )
        assert locked.status_code == 409
        assert locked.json()["error"]["code"] == "CONFIRMATION_LOCKED"


def test_staffing_alerts_on_full_signup_and_uncovered_drop(tmp_path: Path) -> None:
    with _wired_trainings_client(tmp_path / "alerts.db") as (client, repo, *_):
        org_tok = _login(client, "organizer", "organizer123")
        coord_tok = _login(client, "coordinator", "coordinator123")
        vol_tok = _login(client, "volunteer", "volunteer123")  # v_001

        # Clear existing assignments on T14 and set capacity min=1, max=1
        repo._conn.execute("DELETE FROM assignments WHERE shift_id = 'T14'")
        repo._conn.execute(
            "UPDATE shifts SET min_volunteers = 1, max_volunteers = 1 WHERE id = 'T14'"
        )
        repo._conn.commit()

        # Signup fills T14 -> staffing_alert to BOTH organizer and coordinator
        su = client.post("/api/v1/volunteer/shifts/T14/signup", headers=_auth(vol_tok))
        assert su.status_code == 201, su.text
        assert su.json()["shift_coverage"]["coverage_status"] == "full"

        for staff_tok in (org_tok, coord_tok):
            res = client.get(
                "/api/v1/notifications?category=staffing_alert",
                headers=_auth(staff_tok),
            )
            assert res.status_code == 200
            assert any(
                n["shift_id"] == "T14" and "full" in n["title"].lower()
                for n in res.json()["items"]
            )

        # Drop leaves T14 uncovered -> staffing_alert to BOTH organizer and coordinator
        dr = client.post("/api/v1/volunteer/shifts/T14/drop", headers=_auth(vol_tok))
        assert dr.status_code == 200, dr.text
        assert dr.json()["shift_coverage"]["is_uncovered"] is True

        for staff_tok in (org_tok, coord_tok):
            res = client.get(
                "/api/v1/notifications?category=staffing_alert",
                headers=_auth(staff_tok),
            )
            assert res.status_code == 200
            assert any(
                n["shift_id"] == "T14" and "uncovered" in n["title"].lower()
                for n in res.json()["items"]
            )


def test_starter_training_fresh_seed_content_and_scoring(tmp_path: Path) -> None:
    with _wired_trainings_client(tmp_path / "starter_fresh.db") as (client, *_):
        vol_tok = _login(client, "volunteer", "volunteer123")
        detail_res = client.get(f"/api/v1/trainings/{STARTER_TRAINING_ID}")
        assert detail_res.status_code == 200, detail_res.text
        content = detail_res.json()["content"]
        validated = validate_training_content(content)
        assert len(validated["cards"]) == 5
        assert len(validated["quiz"]) == 6

        quiz_answers: dict[str, int] = {}
        for item in validated["quiz"]:
            assert len(item["options"]) == 3
            assert all(opt.strip() for opt in item["options"])
            assert 0 <= item["correct_index"] < len(item["options"])
            quiz_answers[item["id"]] = item["correct_index"]

        complete_res = client.post(
            f"/api/v1/trainings/{STARTER_TRAINING_ID}/complete",
            headers=_auth(vol_tok),
            json={"quiz_answers": quiz_answers, "show_badge": False},
        )
        assert complete_res.status_code == 200, complete_res.text
        body = complete_res.json()
        assert body["quiz_score"] == 6
        assert body["quiz_total"] == 6


def test_starter_training_legacy_row_upgrades_idempotently(tmp_path: Path) -> None:
    db_path = tmp_path / "starter_legacy.db"
    legacy_content = {
        "schema_version": 1,
        "summary": "Legacy summary",
        "cards": [
            {"id": "card_1", "title": "Old 1", "body_md": "Legacy body 1."},
            {"id": "card_2", "title": "Old 2", "body_md": "Legacy body 2."},
        ],
        "quiz": [
            {
                "id": "q_1",
                "question": "Legacy question?",
                "options": ["Yes", "No"],
                "correct_index": 0,
            }
        ],
    }

    with _wired_trainings_client(db_path) as (_client, repo, *_):
        repo._conn.execute(
            "UPDATE trainings SET content_json = ?, author_account_id = 'acc_demo_admin', status = 'published' "
            "WHERE id = ?",
            (json.dumps(legacy_content), STARTER_TRAINING_ID),
        )
        repo._conn.commit()

    with _wired_trainings_client(db_path) as (client, *_):
        res = client.get(f"/api/v1/trainings/{STARTER_TRAINING_ID}")
        assert res.status_code == 200, res.text
        content = res.json()["content"]
        assert len(content["cards"]) == 5
        assert len(content["quiz"]) == 6


def test_starter_training_customized_row_not_overwritten(tmp_path: Path) -> None:
    # (a) Admin-edited row with >= 2 quiz items keeps custom content
    db_multi_quiz = tmp_path / "starter_custom_quiz.db"
    custom_two_quiz = _valid_content()
    with _wired_trainings_client(db_multi_quiz) as (_client, repo, *_):
        repo._conn.execute(
            "UPDATE trainings SET content_json = ?, author_account_id = 'acc_demo_admin', status = 'published' "
            "WHERE id = ?",
            (json.dumps(custom_two_quiz), STARTER_TRAINING_ID),
        )
        repo._conn.commit()

    with _wired_trainings_client(db_multi_quiz) as (client, *_):
        res = client.get(f"/api/v1/trainings/{STARTER_TRAINING_ID}")
        assert res.status_code == 200, res.text
        content = res.json()["content"]
        assert content["summary"] == custom_two_quiz["summary"]
        assert len(content["cards"]) == 1
        assert len(content["quiz"]) == 2

    # (b) Custom author with <= 1 quiz item keeps custom content
    db_custom_author = tmp_path / "starter_custom_author.db"
    custom_one_quiz = _valid_content(
        quiz=[
            {
                "id": "q1",
                "question": "Custom author question?",
                "options": ["Keep", "Drop"],
                "correct_index": 0,
            }
        ]
    )
    with _wired_trainings_client(db_custom_author) as (_client, repo, *_):
        repo._conn.execute(
            "UPDATE trainings SET content_json = ?, author_account_id = 'acc_custom_admin', status = 'published' "
            "WHERE id = ?",
            (json.dumps(custom_one_quiz), STARTER_TRAINING_ID),
        )
        repo._conn.commit()

    with _wired_trainings_client(db_custom_author) as (client, *_):
        res = client.get(f"/api/v1/trainings/{STARTER_TRAINING_ID}")
        assert res.status_code == 200, res.text
        content = res.json()["content"]
        assert content["summary"] == custom_one_quiz["summary"]
        assert len(content["cards"]) == 1
        assert len(content["quiz"]) == 1


def test_trainings_and_m2_live_ast_purity() -> None:
    app_dir = Path(__file__).resolve().parent.parent / "app"

    for pkg in ("v3_trainings", "m2_live"):
        for py_file in (app_dir / pkg).rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        assert alias.name.split(".", 1)[0] not in {"fastapi", "starlette"}, (
                            f"{py_file} imports forbidden module {alias.name}"
                        )
                elif isinstance(node, ast.ImportFrom) and node.module:
                    assert node.module.split(".", 1)[0] not in {"fastapi", "starlette"}, (
                        f"{py_file} imports forbidden module {node.module}"
                    )

    for router_name in ("v3_trainings.py", "m2_live.py"):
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
