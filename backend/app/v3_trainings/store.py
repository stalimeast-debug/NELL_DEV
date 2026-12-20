"""SQLite persistence store for V3 Wave 2 Trainings & Reminders.

Shares SQLiteRepository's WAL connection, RLock, and `_transaction()` manager.
Pure Python stdlib — zero FastAPI/Starlette imports.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import threading
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

from app.repositories.event_scope import scope_entity_id
from app.repositories.sqlite_repo import SQLiteRepository

STARTER_TRAINING_ID = "trn_orientation_basics"
STARTER_TRAINING_CONTENT: dict[str, Any] = {
    "schema_version": 1,
    "summary": "Quick 5-minute introduction to volunteer shift etiquette, privacy, and check-in.",
    "cards": [
        {
            "id": "card_1",
            "title": "Before Your Shift",
            "body_md": (
                "Confirm your shift at least 72 hours ahead when possible, review your assigned post "
                "details, and plan to arrive 10 minutes before the shift start time."
            ),
            "tip": "If plans change, release or decline your shift early so another volunteer can step in.",
        },
        {
            "id": "card_2",
            "title": "Arrival, Check-In & Lateness",
            "body_md": (
                "Head to the event assembly point and find your post coordinator. Check in using your "
                "personal QR pass or by giving your name so hours are tracked accurately."
            ),
            "tip": "If you are running late, notify your coordinator or organizer right away instead of skipping silently.",
        },
        {
            "id": "card_3",
            "title": "Privacy & Personal Data",
            "body_md": (
                "Coordinators and public schedules follow a zero-PII rule. Never share volunteer emails, "
                "phone numbers, or ages publicly or outside authorized event operations."
            ),
            "tip": "Refer contact requests directly to an authorized event organizer.",
        },
        {
            "id": "card_4",
            "title": "Safety & Incident Escalation",
            "body_md": (
                "Watch for venue hazards such as blocked exits, spills, or overcrowded queues. "
                "Pause any unsafe activity immediately and escalate to your coordinator or organizer."
            ),
            "tip": "Report near-misses as well as incidents so the team can fix risks early.",
        },
        {
            "id": "card_5",
            "title": "Respect, Charter & Anonymous Feedback",
            "body_md": (
                "Work with guests and teammates patiently—many volunteers are first-timers. "
                "Review the Volunteer Charter for shared expectations and use anonymous complaints if an issue needs formal review."
            ),
            "tip": "If you need coverage before check-in, post your shift on the Community Swap Board.",
        },
    ],
    "quiz": [
        {
            "id": "q_1",
            "question": "What should you do if you can no longer attend an upcoming shift?",
            "options": [
                "Decline or release it early so the team can arrange coverage",
                "Ignore it and let the coordinator guess",
                "Wait until after the shift ends to mention it",
            ],
            "correct_index": 0,
            "explanation": "Early notice gives organizers time to assign a backup volunteer.",
        },
        {
            "id": "q_2",
            "question": "What is the best action if you realize you will arrive 15 minutes late to your shift?",
            "options": [
                "Skip the shift without telling anyone",
                "Notify your post coordinator right away and check in on arrival",
                "Ask a random guest to cover your post",
            ],
            "correct_index": 1,
            "explanation": "Prompt notice lets your coordinator cover the opening minutes and record check-in properly.",
        },
        {
            "id": "q_3",
            "question": "How should you handle volunteer emails, phone numbers, and ages during an event?",
            "options": [
                "Post them on the public schedule so teams can coordinate faster",
                "Read them aloud at the assembly point",
                "Never share personal contact details outside authorized event operations",
            ],
            "correct_index": 2,
            "explanation": "Public schedules and coordinators operate under a strict zero-PII rule.",
        },
        {
            "id": "q_4",
            "question": "You spot an unsafe hazard at your post (such as a blocked exit). What should you do first?",
            "options": [
                "Pause the unsafe activity and escalate immediately to your coordinator or organizer",
                "Wait until the end of your shift to write a note",
                "Leave your post unannounced without warning anyone",
            ],
            "correct_index": 0,
            "explanation": "Immediate escalation protects guests and volunteers before an incident occurs.",
        },
        {
            "id": "q_5",
            "question": "Where can you review community expectations or report a concern confidentially?",
            "options": [
                "Post private details in a public event comment",
                "Read the Volunteer Charter and use the anonymous complaints channel",
                "Keep the concern to yourself permanently",
            ],
            "correct_index": 1,
            "explanation": "The Volunteer Charter defines shared standards, and complaints can be filed anonymously.",
        },
        {
            "id": "q_6",
            "question": "Before check-in begins, how should you handle a shift you need someone else to take over?",
            "options": [
                "Tell nobody and hope another team handles it",
                "Hand your QR pass to a friend who is not registered",
                "Use the replacement or swap flow so coverage stays tracked in the roster",
            ],
            "correct_index": 2,
            "explanation": "Tracked swaps keep attendance, coverage counts, and safety rosters accurate.",
        },
    ],
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_training_row(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "title": str(row["title"]),
        "description": str(row["description"]) if row["description"] is not None else None,
        "category": str(row["category"]),
        "duration_minutes": int(row["duration_minutes"]),
        "content_json": str(row["content_json"]),
        "status": str(row["status"]),
        "author_account_id": str(row["author_account_id"]),
        "author_role": str(row["author_role"]),
        "review_note": str(row["review_note"]) if row["review_note"] is not None else None,
        "reviewed_by_account_id": (
            str(row["reviewed_by_account_id"])
            if row["reviewed_by_account_id"] is not None
            else None
        ),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


class V3TrainingsStore:
    """SQLite store for `trainings`, `training_completions`, and assignment confirmation columns."""

    def __init__(self, repo: SQLiteRepository) -> None:
        self._repo = repo
        self._completion_salt = secrets.token_hex(32)
        with self.lock:
            self._init_schema()

    @property
    def lock(self) -> threading.RLock:
        return self._repo._lock

    @property
    def _conn(self) -> sqlite3.Connection:
        return self._repo._conn

    def transaction(self) -> AbstractContextManager[None]:
        return self._repo._transaction()

    def compute_completion_hash(self, training_id: str, caller_key: str) -> str:
        """Deterministic server-side completion hash (NEVER exposed in API responses)."""
        payload = f"{self._completion_salt}:{training_id}:{caller_key}".encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def _table_columns(self, table: str) -> set[str]:
        rows = self._conn.execute(f"PRAGMA table_info({table})").fetchall()
        return {str(r["name"]) for r in rows}

    def _ensure_column(self, table: str, column: str, ddl: str) -> None:
        if column not in self._table_columns(table):
            self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

    def _init_schema(self) -> None:
        now = _utc_now_iso()
        with self.transaction():
            self._conn.execute(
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
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_trainings_status ON trainings(status)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_trainings_category ON trainings(category)"
            )
            self._conn.execute(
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
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_training_completions_account_badge "
                "ON training_completions(account_id, show_badge)"
            )

            # Idempotent Wave 2 assignment confirmation & reminder tracking columns
            self._ensure_column(
                "assignments",
                "confirmation_status",
                "TEXT NOT NULL DEFAULT 'unconfirmed'",
            )
            self._ensure_column("assignments", "confirmed_at", "TEXT")
            self._ensure_column("assignments", "reminder_72h_sent_at", "TEXT")
            self._ensure_column("assignments", "reminder_24h_sent_at", "TEXT")

            # V4 chronological fixture confirmation defaults (idempotent)
            self._conn.execute(
                """
                UPDATE assignments
                SET confirmation_status = 'confirmed',
                    confirmed_at = COALESCE(confirmed_at, checked_in_at, ?)
                WHERE checkin_status != 'pending'
                  AND (confirmation_status != 'confirmed' OR confirmed_at IS NULL)
                """,
                (now,),
            )
            self._conn.execute(
                """
                UPDATE assignments
                SET confirmation_status = 'invited'
                WHERE checkin_status = 'pending'
                  AND confirmation_status = 'unconfirmed'
                """
            )

            count = int(
                self._conn.execute("SELECT COUNT(*) FROM trainings").fetchone()[0]
            )
            if count == 0:
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO trainings (
                        id, title, description, category, duration_minutes,
                        content_json, status, author_account_id, author_role,
                        review_note, reviewed_by_account_id, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        STARTER_TRAINING_ID,
                        "Volunteer Orientation Basics",
                        "Essential shift readiness, check-in, and privacy practices.",
                        "orientation",
                        5,
                        json.dumps(STARTER_TRAINING_CONTENT, ensure_ascii=False),
                        "published",
                        "acc_demo_admin",
                        "admin",
                        None,
                        "acc_demo_admin",
                        now,
                        now,
                    ),
                )
            else:
                starter_row = self._conn.execute(
                    "SELECT content_json, status, author_account_id FROM trainings WHERE id = ?",
                    (STARTER_TRAINING_ID,),
                ).fetchone()
                if (
                    starter_row is not None
                    and str(starter_row["author_account_id"]) == "acc_demo_admin"
                    and str(starter_row["status"]) == "published"
                ):
                    try:
                        existing_content = json.loads(str(starter_row["content_json"]))
                    except (ValueError, TypeError):
                        existing_content = None
                    if (
                        isinstance(existing_content, dict)
                        and isinstance(existing_content.get("quiz"), list)
                        and len(existing_content["quiz"]) <= 1
                    ):
                        self._conn.execute(
                            "UPDATE trainings SET content_json = ?, updated_at = ? WHERE id = ?",
                            (
                                json.dumps(STARTER_TRAINING_CONTENT, ensure_ascii=False),
                                now,
                                STARTER_TRAINING_ID,
                            ),
                        )

    # ------------------------------------------------------------------
    # Trainings CRUD & Moderation
    # ------------------------------------------------------------------

    def list_trainings(self) -> list[dict[str, Any]]:
        with self.lock:
            rows = self._conn.execute(
                "SELECT * FROM trainings ORDER BY created_at DESC, id ASC"
            ).fetchall()
            return [_row_to_training_row(r) for r in rows]

    def get_training(self, training_id: str) -> Optional[dict[str, Any]]:
        with self.lock:
            row = self._conn.execute(
                "SELECT * FROM trainings WHERE id = ?",
                (training_id,),
            ).fetchone()
            return _row_to_training_row(row) if row is not None else None

    def insert_training_in_tx(
        self,
        *,
        training_id: str,
        title: str,
        description: Optional[str],
        category: str,
        duration_minutes: int,
        content_json: str,
        status: str,
        author_account_id: str,
        author_role: str,
        reviewed_by_account_id: Optional[str] = None,
    ) -> dict[str, Any]:
        now = _utc_now_iso()
        self._conn.execute(
            """
            INSERT INTO trainings (
                id, title, description, category, duration_minutes,
                content_json, status, author_account_id, author_role,
                review_note, reviewed_by_account_id, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?)
            """,
            (
                training_id,
                title,
                description,
                category,
                int(duration_minutes),
                content_json,
                status,
                author_account_id,
                author_role,
                reviewed_by_account_id,
                now,
                now,
            ),
        )
        created = self.get_training(training_id)
        assert created is not None
        return created

    def update_training_in_tx(
        self,
        training_id: str,
        updates: dict[str, Any],
    ) -> dict[str, Any]:
        now = _utc_now_iso()
        sets: list[str] = ["updated_at = ?"]
        params: list[Any] = [now]
        for col, val in updates.items():
            sets.append(f"{col} = ?")
            params.append(val)
        params.append(training_id)
        self._conn.execute(
            f"UPDATE trainings SET {', '.join(sets)} WHERE id = ?",
            params,
        )
        updated = self.get_training(training_id)
        assert updated is not None
        return updated

    # ------------------------------------------------------------------
    # Anonymous & Idempotent Completions
    # ------------------------------------------------------------------

    def get_completion_counts(self) -> dict[str, int]:
        with self.lock:
            rows = self._conn.execute(
                "SELECT training_id, COUNT(*) AS cnt FROM training_completions GROUP BY training_id"
            ).fetchall()
            return {str(r["training_id"]): int(r["cnt"]) for r in rows}

    def get_completion_count(self, training_id: str) -> int:
        with self.lock:
            row = self._conn.execute(
                "SELECT COUNT(*) FROM training_completions WHERE training_id = ?",
                (training_id,),
            ).fetchone()
            return int(row[0]) if row is not None else 0

    def get_caller_completions(self, training_ids: Iterable[str], caller_key: str) -> dict[str, bool]:
        """Return {training_id: show_badge_bool} for completed trainings of caller."""
        result: dict[str, bool] = {}
        ids_list = list(training_ids)
        if not ids_list:
            return result
        hashes = {
            self.compute_completion_hash(tid, caller_key): tid
            for tid in ids_list
        }
        hash_keys = list(hashes.keys())
        placeholders = ",".join("?" for _ in hash_keys)
        with self.lock:
            rows = self._conn.execute(
                f"SELECT training_id, completion_hash, show_badge "
                f"FROM training_completions WHERE completion_hash IN ({placeholders})",
                hash_keys,
            ).fetchall()
            for r in rows:
                tid = str(r["training_id"])
                if hashes.get(str(r["completion_hash"])) == tid:
                    result[tid] = bool(int(r["show_badge"]))
        return result

    def upsert_completion_in_tx(
        self,
        *,
        training_id: str,
        completion_hash: str,
        account_id: Optional[str],
        show_badge: bool,
    ) -> int:
        """Idempotently record/toggle completion without inflating completion_count."""
        now = _utc_now_iso()
        self._conn.execute(
            """
            INSERT INTO training_completions (
                training_id, completion_hash, account_id, show_badge, completed_at
            ) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(training_id, completion_hash) DO UPDATE SET
                account_id = excluded.account_id,
                show_badge = excluded.show_badge
            """,
            (
                training_id,
                completion_hash,
                account_id,
                1 if show_badge else 0,
                now,
            ),
        )
        return self.get_completion_count(training_id)

    # ------------------------------------------------------------------
    # Assignment Confirmation & Reminder Helpers
    # ------------------------------------------------------------------

    def get_confirmations_map(
        self,
        event_id: str,
    ) -> dict[tuple[str, str], tuple[str, Optional[str]]]:
        """Return {(shift_id, volunteer_id): (confirmation_status, confirmed_at)} for ScheduleViewService."""
        with self.lock:
            cols = self._table_columns("assignments")
            if "confirmation_status" not in cols or "confirmed_at" not in cols:
                return {}
            if "event_id" in cols:
                rows = self._conn.execute(
                    "SELECT shift_id, volunteer_id, confirmation_status, confirmed_at "
                    "FROM assignments WHERE event_id = ?",
                    (event_id,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT shift_id, volunteer_id, confirmation_status, confirmed_at "
                    "FROM assignments"
                ).fetchall()
            result: dict[tuple[str, str], tuple[str, Optional[str]]] = {}
            for r in rows:
                status = str(r["confirmation_status"] or "unconfirmed")
                confirmed_at = (
                    str(r["confirmed_at"]) if r["confirmed_at"] is not None else None
                )
                result[(str(r["shift_id"]), str(r["volunteer_id"]))] = (
                    status,
                    confirmed_at,
                )
            return result

    def mark_shift_reminders_sent_in_tx(
        self,
        *,
        event_id: str,
        shift_id: str,
        kind: str,
        sent_at: str,
    ) -> None:
        scoped_shift = scope_entity_id(shift_id, event_id)
        col = (
            "reminder_72h_sent_at"
            if kind == "confirmation_72h"
            else "reminder_24h_sent_at"
        )
        assign_cols = self._table_columns("assignments")
        if "event_id" in assign_cols:
            self._conn.execute(
                f"UPDATE assignments SET {col} = ? WHERE event_id = ? AND shift_id = ?",
                (sent_at, event_id, scoped_shift),
            )
        else:
            self._conn.execute(
                f"UPDATE assignments SET {col} = ? WHERE shift_id = ?",
                (sent_at, scoped_shift),
            )

    def update_assignment_confirmation_in_tx(
        self,
        *,
        event_id: str,
        shift_id: str,
        volunteer_id: str,
        status: str,
        confirmed_at: Optional[str],
    ) -> None:
        scoped_shift = scope_entity_id(shift_id, event_id)
        scoped_vol = scope_entity_id(volunteer_id, event_id)
        assign_cols = self._table_columns("assignments")
        if "confirmation_status" not in assign_cols or "confirmed_at" not in assign_cols:
            return
        if "event_id" in assign_cols:
            self._conn.execute(
                "UPDATE assignments SET confirmation_status = ?, confirmed_at = ? "
                "WHERE event_id = ? AND shift_id = ? AND volunteer_id = ?",
                (status, confirmed_at, event_id, scoped_shift, scoped_vol),
            )
        else:
            self._conn.execute(
                "UPDATE assignments SET confirmation_status = ?, confirmed_at = ? "
                "WHERE shift_id = ? AND volunteer_id = ?",
                (status, confirmed_at, scoped_shift, scoped_vol),
            )

    def set_assignment_confirmation(
        self,
        *,
        event_id: str,
        shift_id: str,
        volunteer_id: str,
        status: str,
        confirmed_at: Optional[str],
    ) -> None:
        with self.transaction():
            self.update_assignment_confirmation_in_tx(
                event_id=event_id,
                shift_id=shift_id,
                volunteer_id=volunteer_id,
                status=status,
                confirmed_at=confirmed_at,
            )

    def delete_assignment_in_tx(
        self,
        *,
        event_id: str,
        shift_id: str,
        volunteer_id: str,
    ) -> bool:
        scoped_shift = scope_entity_id(shift_id, event_id)
        scoped_vol = scope_entity_id(volunteer_id, event_id)
        assign_cols = self._table_columns("assignments")
        if "event_id" in assign_cols:
            cur = self._conn.execute(
                "DELETE FROM assignments WHERE event_id = ? AND shift_id = ? AND volunteer_id = ?",
                (event_id, scoped_shift, scoped_vol),
            )
        else:
            cur = self._conn.execute(
                "DELETE FROM assignments WHERE shift_id = ? AND volunteer_id = ?",
                (scoped_shift, scoped_vol),
            )
        return cur.rowcount > 0

    def get_volunteer_contact(
        self,
        event_id: str,
        volunteer_id: str,
    ) -> tuple[str, str]:
        """Return (email, full_name) strictly for internal email delivery (never HTTP JSON)."""
        scoped_vol = scope_entity_id(volunteer_id, event_id)
        vol_cols = self._table_columns("volunteers")
        email_expr = "pii_email" if "pii_email" in vol_cols else "NULL"
        with self.lock:
            if "event_id" in vol_cols:
                row = self._conn.execute(
                    f"SELECT {email_expr} AS email, full_name FROM volunteers "
                    "WHERE event_id = ? AND id = ? LIMIT 1",
                    (event_id, scoped_vol),
                ).fetchone()
            else:
                row = self._conn.execute(
                    f"SELECT {email_expr} AS email, full_name FROM volunteers "
                    "WHERE id = ? LIMIT 1",
                    (scoped_vol,),
                ).fetchone()
        if row is None:
            return ("", volunteer_id)
        email = str(row["email"]).strip() if row["email"] else ""
        full_name = str(row["full_name"] or volunteer_id)
        return (email, full_name)

    def find_volunteer_id_for_caller(
        self,
        event_id: str,
        *,
        volunteer_id: Optional[str],
        account_ids: Iterable[str],
    ) -> Optional[str]:
        with self.lock:
            vol_cols = self._table_columns("volunteers")
            has_event = "event_id" in vol_cols
            has_acc = "account_id" in vol_cols
            has_arch = "archived" in vol_cols
            arch_clause = " AND archived = 0" if has_arch else ""

            if volunteer_id:
                scoped_vid = scope_entity_id(volunteer_id, event_id)
                if has_event:
                    row = self._conn.execute(
                        f"SELECT id FROM volunteers WHERE event_id = ? AND id = ?{arch_clause} LIMIT 1",
                        (event_id, scoped_vid),
                    ).fetchone()
                else:
                    row = self._conn.execute(
                        f"SELECT id FROM volunteers WHERE id = ?{arch_clause} LIMIT 1",
                        (scoped_vid,),
                    ).fetchone()
                if row is not None:
                    return str(row["id"])

            acc_list = [aid for aid in account_ids if aid]
            if has_acc and acc_list:
                ph = ",".join("?" for _ in acc_list)
                if has_event:
                    row = self._conn.execute(
                        f"SELECT id FROM volunteers WHERE event_id = ? AND account_id IN ({ph}){arch_clause} "
                        "ORDER BY sort_order ASC, id ASC LIMIT 1",
                        [event_id, *acc_list],
                    ).fetchone()
                else:
                    row = self._conn.execute(
                        f"SELECT id FROM volunteers WHERE account_id IN ({ph}){arch_clause} "
                        "ORDER BY sort_order ASC, id ASC LIMIT 1",
                        acc_list,
                    ).fetchone()
                if row is not None:
                    return str(row["id"])
            return None
