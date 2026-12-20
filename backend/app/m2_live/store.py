"""SQLite persistence helper for the M2 Live contour.

Exclusively owns `event_log` and `notifications` tables. Reuses the injected
SQLiteRepository connection, RLock, and `_transaction()` manager without editing
`sqlite_repo.py`. Defensively detects optional columns added by `feat/m2-be-organizer`.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import unicodedata
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from typing import Any, Optional

from app.domain.models import (
    Assignment,
    AvailabilitySlot,
    AvailabilityStatus,
    CheckinStatus,
    DayCode,
    Shift,
    UserContext,
    Volunteer,
    VolunteerPII,
    day_order,
)
from app.repositories.event_scope import (
    DEFAULT_EVENT_ID,
    display_code_for_id,
    get_active_event_id,
    scope_entity_id,
)
from app.repositories.sqlite_repo import SQLiteRepository

_EMAIL_SEP = "\x1f"
_VOL_ID_RE = re.compile(r"^v_(\d+)$")
_SQLITE_CHUNK_SIZE = 500


def _normalize_search(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.strip().lower()


def _parse_iso_datetime(value: Optional[str]) -> Optional[datetime]:
    if value is None:
        return None
    if value.endswith("Z"):
        value = f"{value[:-1]}+00:00"
    return datetime.fromisoformat(value)


def _format_iso_datetime(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    return value.isoformat()


def _row_to_shift(row: sqlite3.Row) -> Shift:
    return Shift(
        id=row["id"],
        day=DayCode(row["day"]),
        start_time=row["start_time"],
        end_time=row["end_time"],
        duration_hours=float(row["duration_hours"]),
        post_key=row["post_key"],
        post_name=row["post_name"],
        min_volunteers=int(row["min_volunteers"]),
        max_volunteers=int(row["max_volunteers"]),
    )


def _row_to_volunteer(
    row: sqlite3.Row,
    slots: list[AvailabilitySlot],
) -> Volunteer:
    pii: Optional[VolunteerPII] = None
    if int(row["pii_present"]) != 0:
        raw_emails = json.loads(row["pii_all_emails_json"])
        pii = VolunteerPII(
            email=row["pii_email"],
            all_emails=tuple(raw_emails),
            phone=row["pii_phone"],
            age=row["pii_age"],
        )
    notes = list(json.loads(row["notes_json"]))
    return Volunteer(
        id=row["id"],
        full_name=row["full_name"],
        availability_raw=row["availability_raw"],
        availability_status=AvailabilityStatus(row["availability_status"]),
        availability_slots=list(slots),
        preferred_post=row["preferred_post"],
        merged_count=int(row["merged_count"]),
        notes=notes,
        pii=pii,
    )


def _row_to_assignment(row: sqlite3.Row) -> Assignment:
    return Assignment(
        shift_id=row["shift_id"],
        volunteer_id=row["volunteer_id"],
        checkin_status=CheckinStatus(row["checkin_status"]),
        late_minutes=int(row["late_minutes"]),
        worked_hours=float(row["worked_hours"]),
        checked_in_at=_parse_iso_datetime(row["checked_in_at"]),
    )


def _row_to_notification(row: sqlite3.Row) -> dict[str, Any]:
    keys = set(row.keys())
    return {
        "id": int(row["id"]),
        "event_id": str(row["event_id"]) if "event_id" in keys and row["event_id"] is not None else DEFAULT_EVENT_ID,
        "category": str(row["category"]) if "category" in keys and row["category"] is not None else "shift",
        "shift_id": str(row["shift_id"]) if "shift_id" in keys and row["shift_id"] is not None else None,
        "recipient_role": str(row["recipient_role"]),
        "recipient_volunteer_id": row["recipient_volunteer_id"],
        "event_log_id": row["event_log_id"],
        "title": str(row["title"]),
        "message": str(row["message"]),
        "is_read": bool(row["is_read"]),
        "created_at": str(row["created_at"]),
    }


def _row_to_event_log(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "event_type": str(row["event_type"]),
        "shift_id": row["shift_id"],
        "actor_role": row["actor_role"],
        "actor_id": row["actor_id"],
        "subject_volunteer_id": row["subject_volunteer_id"],
        "related_volunteer_id": row["related_volunteer_id"],
        "summary": str(row["summary"]),
        "metadata": json.loads(row["metadata_json"] or "{}"),
        "created_at": str(row["created_at"]),
    }


class M2LiveStore:
    """SQLite store for M2 Live operations sharing SQLiteRepository's connection."""

    def __init__(self, repo: SQLiteRepository) -> None:
        self._repo = repo
        with self.lock:
            shift_cols = self._table_columns("shifts")
            vol_cols = self._table_columns("volunteers")
            assign_cols = self._table_columns("assignments")
            self.has_shifts_archived: bool = "archived" in shift_cols
            self.has_volunteers_archived: bool = "archived" in vol_cols
            self.has_volunteers_source: bool = "source" in vol_cols
            self.has_volunteers_availability_source: bool = (
                "availability_source" in vol_cols
            )
            self.has_shifts_event_id: bool = "event_id" in shift_cols
            self.has_volunteers_event_id: bool = "event_id" in vol_cols
            self.has_assignments_event_id: bool = "event_id" in assign_cols
            self._init_schema()

    @property
    def lock(self) -> threading.RLock:
        return self._repo._lock

    @property
    def _conn(self) -> sqlite3.Connection:
        return self._repo._conn

    def transaction(self) -> AbstractContextManager[None]:
        return self._repo._transaction()

    def _table_columns(self, table: str) -> set[str]:
        rows = self._conn.execute(f"PRAGMA table_info({table})").fetchall()
        return {str(r["name"]) for r in rows}

    def _init_schema(self) -> None:
        with self.transaction():
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS event_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    shift_id TEXT,
                    actor_role TEXT,
                    actor_id TEXT,
                    subject_volunteer_id TEXT,
                    related_volunteer_id TEXT,
                    summary TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_event_log_created_at "
                "ON event_log(created_at DESC)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_event_log_shift_id "
                "ON event_log(shift_id)"
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    recipient_role TEXT NOT NULL,
                    recipient_volunteer_id TEXT,
                    event_log_id INTEGER REFERENCES event_log(id) ON DELETE SET NULL,
                    title TEXT NOT NULL,
                    message TEXT NOT NULL,
                    is_read INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_notifications_scope "
                "ON notifications(recipient_role, recipient_volunteer_id, is_read, created_at DESC)"
            )
            # V3 Wave 1 idempotent multi-event columns and indexes.
            for table in ("event_log", "notifications"):
                cols = self._table_columns(table)
                if "event_id" not in cols:
                    self._conn.execute(
                        f"ALTER TABLE {table} ADD COLUMN event_id TEXT NOT NULL DEFAULT '{DEFAULT_EVENT_ID}'"
                    )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_event_log_event_id ON event_log(event_id)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_notifications_event_id ON notifications(event_id)"
            )
            # V3 Wave 2 idempotent notification category, account recipient, and shift_id columns.
            notif_cols = self._table_columns("notifications")
            if "category" not in notif_cols:
                self._conn.execute(
                    "ALTER TABLE notifications ADD COLUMN category TEXT NOT NULL DEFAULT 'shift'"
                )
            if "recipient_account_id" not in notif_cols:
                self._conn.execute(
                    "ALTER TABLE notifications ADD COLUMN recipient_account_id TEXT NULL"
                )
            if "shift_id" not in notif_cols:
                self._conn.execute(
                    "ALTER TABLE notifications ADD COLUMN shift_id TEXT NULL"
                )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_notifications_event_category "
                "ON notifications(event_id, category)"
            )

    # ------------------------------------------------------------------
    # Shifts
    # ------------------------------------------------------------------

    def get_shift(self, shift_id: str) -> Optional[Shift]:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(shift_id, event_id)
        where = ["id = ?"]
        params: list[Any] = [scoped_id]
        if self.has_shifts_event_id:
            where.append("event_id = ?")
            params.append(event_id)
        if self.has_shifts_archived:
            where.append("archived = 0")
        sql = f"SELECT * FROM shifts WHERE {' AND '.join(where)}"
        with self.lock:
            row = self._conn.execute(sql, params).fetchone()
            return _row_to_shift(row) if row is not None else None

    def list_shifts(self) -> list[Shift]:
        event_id = get_active_event_id()
        where: list[str] = []
        params: list[Any] = []
        if self.has_shifts_event_id:
            where.append("event_id = ?")
            params.append(event_id)
        if self.has_shifts_archived:
            where.append("archived = 0")
        sql = "SELECT * FROM shifts"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY day_order ASC, start_time ASC, id ASC"
        with self.lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [_row_to_shift(r) for r in rows]

    def get_event_days(self) -> tuple[DayCode, ...]:
        event_id = get_active_event_id()
        where: list[str] = []
        params: list[Any] = []
        if self.has_shifts_event_id:
            where.append("event_id = ?")
            params.append(event_id)
        if self.has_shifts_archived:
            where.append("archived = 0")
        sql = "SELECT DISTINCT day, day_order FROM shifts"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY day_order ASC"
        with self.lock:
            rows = self._conn.execute(sql, params).fetchall()
            return tuple(DayCode(r["day"]) for r in rows)

    # ------------------------------------------------------------------
    # Volunteers
    # ------------------------------------------------------------------

    def _load_slots(self, volunteer_ids: list[str]) -> dict[str, list[AvailabilitySlot]]:
        slots_by_vol: dict[str, list[AvailabilitySlot]] = {}
        if not volunteer_ids:
            return slots_by_vol
        for offset in range(0, len(volunteer_ids), _SQLITE_CHUNK_SIZE):
            chunk = volunteer_ids[offset : offset + _SQLITE_CHUNK_SIZE]
            placeholders = ",".join("?" for _ in chunk)
            rows = self._conn.execute(
                f"""
                SELECT volunteer_id, day, start_time, end_time
                FROM availability_slots
                WHERE volunteer_id IN ({placeholders})
                ORDER BY volunteer_id ASC, slot_order ASC, id ASC
                """,
                chunk,
            ).fetchall()
            for r in rows:
                slots_by_vol.setdefault(r["volunteer_id"], []).append(
                    AvailabilitySlot(
                        day=DayCode(r["day"]),
                        start_time=r["start_time"],
                        end_time=r["end_time"],
                    )
                )
        return slots_by_vol

    def _replace_slots(self, volunteer_id: str, slots: list[AvailabilitySlot]) -> None:
        self._conn.execute(
            "DELETE FROM availability_slots WHERE volunteer_id = ?",
            (volunteer_id,),
        )
        if slots:
            self._conn.executemany(
                """
                INSERT INTO availability_slots (
                    volunteer_id, day, start_time, end_time, slot_order
                ) VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (volunteer_id, s.day.value, s.start_time, s.end_time, idx)
                    for idx, s in enumerate(slots)
                ],
            )

    @staticmethod
    def _pii_columns(
        pii: Optional[VolunteerPII],
    ) -> tuple[int, Optional[str], Optional[str], str, Optional[str], Optional[str], Optional[str], Optional[int]]:
        if pii is None:
            return (0, None, None, "[]", None, None, None, None)
        email_norm = _normalize_search(pii.email) if pii.email else None
        emails_list = list(pii.all_emails)
        emails_json = json.dumps(emails_list, ensure_ascii=False)
        emails_norm = (
            _EMAIL_SEP.join(_normalize_search(e) for e in emails_list)
            if emails_list
            else None
        )
        phone_norm = _normalize_search(pii.phone) if pii.phone else None
        return (
            1,
            pii.email,
            email_norm,
            emails_json,
            emails_norm,
            pii.phone,
            phone_norm,
            pii.age,
        )

    def get_volunteer(self, volunteer_id: str) -> Optional[Volunteer]:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(volunteer_id, event_id)
        where = ["id = ?"]
        params: list[Any] = [scoped_id]
        if self.has_volunteers_event_id:
            where.append("event_id = ?")
            params.append(event_id)
        if self.has_volunteers_archived:
            where.append("archived = 0")
        sql = f"SELECT * FROM volunteers WHERE {' AND '.join(where)}"
        with self.lock:
            row = self._conn.execute(sql, params).fetchone()
            if row is None:
                return None
            slots = self._load_slots([scoped_id]).get(scoped_id, [])
            return _row_to_volunteer(row, slots)

    def list_volunteers(self) -> list[Volunteer]:
        event_id = get_active_event_id()
        where: list[str] = []
        params: list[Any] = []
        if self.has_volunteers_event_id:
            where.append("event_id = ?")
            params.append(event_id)
        if self.has_volunteers_archived:
            where.append("archived = 0")
        sql = "SELECT * FROM volunteers"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY id ASC"
        with self.lock:
            rows = self._conn.execute(sql, params).fetchall()
            if not rows:
                return []
            vol_ids = [r["id"] for r in rows]
            slots_map = self._load_slots(vol_ids)
            return [_row_to_volunteer(r, slots_map.get(r["id"], [])) for r in rows]

    def next_volunteer_id(self) -> str:
        event_id = get_active_event_id()
        with self.lock:
            if self.has_volunteers_event_id:
                rows = self._conn.execute(
                    "SELECT id FROM volunteers WHERE event_id = ?",
                    (event_id,),
                ).fetchall()
            else:
                rows = self._conn.execute("SELECT id FROM volunteers").fetchall()
            max_num = 0
            existing_ids: set[str] = set()
            for r in rows:
                vid = str(r[0])
                existing_ids.add(vid)
                code = display_code_for_id(vid, event_id)
                match = _VOL_ID_RE.match(code)
                if match:
                    max_num = max(max_num, int(match.group(1)))
            candidate = max_num + 1
            while scope_entity_id(f"v_{candidate:03d}", event_id) in existing_ids:
                candidate += 1
            return scope_entity_id(f"v_{candidate:03d}", event_id)

    def insert_walk_in_volunteer(self, volunteer: Volunteer) -> None:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(volunteer.id, event_id)
        if self.has_volunteers_event_id:
            max_order = self._conn.execute(
                "SELECT COALESCE(MAX(sort_order), -1) FROM volunteers WHERE event_id = ?",
                (event_id,),
            ).fetchone()[0]
        else:
            max_order = self._conn.execute(
                "SELECT COALESCE(MAX(sort_order), -1) FROM volunteers"
            ).fetchone()[0]
        columns = [
            "id",
            "full_name",
            "full_name_norm",
            "availability_raw",
            "availability_status",
            "preferred_post",
            "merged_count",
            "notes_json",
            "pii_present",
            "pii_email",
            "pii_email_norm",
            "pii_all_emails_json",
            "pii_all_emails_norm",
            "pii_phone",
            "pii_phone_norm",
            "pii_age",
            "sort_order",
        ]
        values: list[Any] = [
            scoped_id,
            volunteer.full_name,
            _normalize_search(volunteer.full_name),
            volunteer.availability_raw,
            volunteer.availability_status.value,
            volunteer.preferred_post,
            int(volunteer.merged_count),
            json.dumps(list(volunteer.notes), ensure_ascii=False),
            *self._pii_columns(volunteer.pii),
            int(max_order) + 1,
        ]
        if self.has_volunteers_archived:
            columns.append("archived")
            values.append(0)
        if self.has_volunteers_source:
            columns.append("source")
            values.append("walk_in")
        if self.has_volunteers_availability_source:
            columns.append("availability_source")
            values.append("manual")
        if self.has_volunteers_event_id:
            columns.append("event_id")
            values.append(event_id)

        placeholders = ", ".join("?" for _ in columns)
        self._conn.execute(
            f"INSERT INTO volunteers ({', '.join(columns)}) VALUES ({placeholders})",
            values,
        )
        self._replace_slots(scoped_id, volunteer.availability_slots)

    def update_volunteer_profile(
        self,
        volunteer: Volunteer,
        *,
        set_manual_availability: bool = False,
    ) -> None:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(volunteer.id, event_id)
        sets = [
            "full_name = ?",
            "full_name_norm = ?",
            "availability_raw = ?",
            "availability_status = ?",
            "preferred_post = ?",
            "merged_count = ?",
            "notes_json = ?",
            "pii_present = ?",
            "pii_email = ?",
            "pii_email_norm = ?",
            "pii_all_emails_json = ?",
            "pii_all_emails_norm = ?",
            "pii_phone = ?",
            "pii_phone_norm = ?",
            "pii_age = ?",
        ]
        values: list[Any] = [
            volunteer.full_name,
            _normalize_search(volunteer.full_name),
            volunteer.availability_raw,
            volunteer.availability_status.value,
            volunteer.preferred_post,
            int(volunteer.merged_count),
            json.dumps(list(volunteer.notes), ensure_ascii=False),
            *self._pii_columns(volunteer.pii),
        ]
        if set_manual_availability and self.has_volunteers_availability_source:
            sets.append("availability_source = ?")
            values.append("manual")
        where_sql = "id = ?"
        values.append(scoped_id)
        if self.has_volunteers_event_id:
            where_sql += " AND event_id = ?"
            values.append(event_id)
        self._conn.execute(
            f"UPDATE volunteers SET {', '.join(sets)} WHERE {where_sql}",
            values,
        )
        self._replace_slots(scoped_id, volunteer.availability_slots)

    def update_volunteer_availability(
        self,
        volunteer_id: str,
        status: AvailabilityStatus,
        availability_raw: Optional[str],
        slots: list[AvailabilitySlot],
    ) -> None:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(volunteer_id, event_id)
        sets = ["availability_status = ?", "availability_raw = ?"]
        values: list[Any] = [status.value, availability_raw]
        if self.has_volunteers_availability_source:
            sets.append("availability_source = ?")
            values.append("manual")
        where_sql = "id = ?"
        values.append(scoped_id)
        if self.has_volunteers_event_id:
            where_sql += " AND event_id = ?"
            values.append(event_id)
        self._conn.execute(
            f"UPDATE volunteers SET {', '.join(sets)} WHERE {where_sql}",
            values,
        )
        self._replace_slots(scoped_id, slots)

    def withdraw_volunteer(self, volunteer_id: str) -> None:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(volunteer_id, event_id)
        if self.has_assignments_event_id:
            self._conn.execute(
                "DELETE FROM assignments WHERE event_id = ? AND volunteer_id = ?",
                (event_id, scoped_id),
            )
        else:
            self._conn.execute(
                "DELETE FROM assignments WHERE volunteer_id = ?",
                (scoped_id,),
            )
        self._conn.execute(
            "DELETE FROM sessions WHERE volunteer_id = ?",
            (scoped_id,),
        )
        if self.has_volunteers_archived:
            if self.has_volunteers_event_id:
                self._conn.execute(
                    "UPDATE volunteers SET archived = 1 WHERE event_id = ? AND id = ?",
                    (event_id, scoped_id),
                )
            else:
                self._conn.execute(
                    "UPDATE volunteers SET archived = 1 WHERE id = ?",
                    (scoped_id,),
                )
        else:
            if self.has_volunteers_event_id:
                self._conn.execute(
                    "DELETE FROM volunteers WHERE event_id = ? AND id = ?",
                    (event_id, scoped_id),
                )
            else:
                self._conn.execute(
                    "DELETE FROM volunteers WHERE id = ?",
                    (scoped_id,),
                )

    # ------------------------------------------------------------------
    # Assignments & Sessions
    # ------------------------------------------------------------------

    def list_assignments(
        self,
        shift_id: Optional[str] = None,
        volunteer_id: Optional[str] = None,
    ) -> list[Assignment]:
        event_id = get_active_event_id()
        where_clauses: list[str] = []
        params: list[Any] = []
        if self.has_assignments_event_id:
            where_clauses.append("event_id = ?")
            params.append(event_id)
        if shift_id is not None:
            where_clauses.append("shift_id = ?")
            params.append(scope_entity_id(shift_id, event_id))
        if volunteer_id is not None:
            where_clauses.append("volunteer_id = ?")
            params.append(scope_entity_id(volunteer_id, event_id))
        sql = "SELECT * FROM assignments"
        if where_clauses:
            sql += " WHERE " + " AND ".join(where_clauses)
        sql += " ORDER BY rowid ASC"
        with self.lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [_row_to_assignment(r) for r in rows]

    def get_assignment(self, shift_id: str, volunteer_id: str) -> Optional[Assignment]:
        event_id = get_active_event_id()
        scoped_shift = scope_entity_id(shift_id, event_id)
        scoped_vol = scope_entity_id(volunteer_id, event_id)
        with self.lock:
            if self.has_assignments_event_id:
                row = self._conn.execute(
                    "SELECT * FROM assignments "
                    "WHERE event_id = ? AND shift_id = ? AND volunteer_id = ?",
                    (event_id, scoped_shift, scoped_vol),
                ).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT * FROM assignments WHERE shift_id = ? AND volunteer_id = ?",
                    (scoped_shift, scoped_vol),
                ).fetchone()
            return _row_to_assignment(row) if row is not None else None

    def insert_assignment(self, assignment: Assignment) -> None:
        event_id = get_active_event_id()
        scoped_shift = scope_entity_id(assignment.shift_id, event_id)
        scoped_vol = scope_entity_id(assignment.volunteer_id, event_id)
        if self.has_assignments_event_id:
            self._conn.execute(
                """
                INSERT INTO assignments (
                    shift_id, volunteer_id, checkin_status, late_minutes,
                    worked_hours, checked_in_at, event_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scoped_shift,
                    scoped_vol,
                    assignment.checkin_status.value,
                    int(assignment.late_minutes),
                    float(assignment.worked_hours),
                    _format_iso_datetime(assignment.checked_in_at),
                    event_id,
                ),
            )
        else:
            self._conn.execute(
                """
                INSERT INTO assignments (
                    shift_id, volunteer_id, checkin_status, late_minutes,
                    worked_hours, checked_in_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    scoped_shift,
                    scoped_vol,
                    assignment.checkin_status.value,
                    int(assignment.late_minutes),
                    float(assignment.worked_hours),
                    _format_iso_datetime(assignment.checked_in_at),
                ),
            )

    def delete_assignment(self, shift_id: str, volunteer_id: str) -> bool:
        event_id = get_active_event_id()
        scoped_shift = scope_entity_id(shift_id, event_id)
        scoped_vol = scope_entity_id(volunteer_id, event_id)
        if self.has_assignments_event_id:
            cursor = self._conn.execute(
                "DELETE FROM assignments "
                "WHERE event_id = ? AND shift_id = ? AND volunteer_id = ?",
                (event_id, scoped_shift, scoped_vol),
            )
        else:
            cursor = self._conn.execute(
                "DELETE FROM assignments WHERE shift_id = ? AND volunteer_id = ?",
                (scoped_shift, scoped_vol),
            )
        return cursor.rowcount > 0

    def save_session(self, token: str, user: UserContext) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO sessions (
                token, user_id, display_name, role, volunteer_id
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (token, user.id, user.display_name, user.role.value, user.volunteer_id),
        )

    def delete_sessions_for_volunteer(self, volunteer_id: str) -> int:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(volunteer_id, event_id)
        cursor = self._conn.execute(
            "DELETE FROM sessions WHERE volunteer_id = ?",
            (scoped_id,),
        )
        return cursor.rowcount

    # ------------------------------------------------------------------
    # Event Log & Offline Notifications (strictly PII-free payloads)
    # ------------------------------------------------------------------

    def insert_event_log(
        self,
        *,
        event_type: str,
        shift_id: Optional[str],
        actor_role: Optional[str],
        actor_id: Optional[str],
        subject_volunteer_id: Optional[str],
        related_volunteer_id: Optional[str],
        summary: str,
        metadata: Optional[dict[str, Any]] = None,
    ) -> int:
        event_id = get_active_event_id()
        created_at = datetime.now(timezone.utc).isoformat()
        cursor = self._conn.execute(
            """
            INSERT INTO event_log (
                event_type, shift_id, actor_role, actor_id,
                subject_volunteer_id, related_volunteer_id,
                summary, metadata_json, created_at, event_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event_type,
                scope_entity_id(shift_id, event_id) if shift_id else None,
                actor_role,
                actor_id,
                scope_entity_id(subject_volunteer_id, event_id)
                if subject_volunteer_id
                else None,
                scope_entity_id(related_volunteer_id, event_id)
                if related_volunteer_id
                else None,
                summary,
                json.dumps(metadata or {}, ensure_ascii=False),
                created_at,
                event_id,
            ),
        )
        return int(cursor.lastrowid or 0)

    def insert_notification(
        self,
        *,
        recipient_role: str,
        recipient_volunteer_id: Optional[str],
        event_log_id: Optional[int],
        title: str,
        message: str,
        category: str = "shift",
        shift_id: Optional[str] = None,
        recipient_account_id: Optional[str] = None,
    ) -> int:
        event_id = get_active_event_id()
        created_at = datetime.now(timezone.utc).isoformat()
        scoped_recipient_vol = (
            scope_entity_id(recipient_volunteer_id, event_id)
            if recipient_volunteer_id
            else None
        )
        scoped_shift_id = scope_entity_id(shift_id, event_id) if shift_id else None
        cursor = self._conn.execute(
            """
            INSERT INTO notifications (
                recipient_role, recipient_volunteer_id, event_log_id,
                title, message, is_read, created_at, event_id,
                category, shift_id, recipient_account_id
            ) VALUES (?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
            """,
            (
                recipient_role,
                scoped_recipient_vol,
                event_log_id,
                title,
                message,
                created_at,
                event_id,
                category,
                scoped_shift_id,
                recipient_account_id,
            ),
        )
        return int(cursor.lastrowid or 0)

    @staticmethod
    def _resolve_staff_candidate_ids(
        actor_role: str,
        actor_account_id: Optional[str],
    ) -> list[str]:
        candidates: list[str] = []
        if actor_account_id:
            candidates.append(actor_account_id)
        if actor_role == "organizer":
            for alias in ("acc_demo_organizer", "organizer"):
                if alias in candidates or not actor_account_id:
                    if alias not in candidates:
                        candidates.append(alias)
        elif actor_role == "coordinator":
            for alias in ("acc_demo_coordinator", "coordinator"):
                if alias in candidates or not actor_account_id:
                    if alias not in candidates:
                        candidates.append(alias)
        return candidates

    def _table_exists(self, table_name: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table_name,),
        ).fetchone()
        return row is not None

    def _list_staff_event_ids_for_role(
        self,
        staff_role: str,
        candidate_ids: list[str],
    ) -> list[str]:
        if not self._table_exists("event_staff"):
            return [DEFAULT_EVENT_ID]
        if not candidate_ids:
            return []
        placeholders = ",".join("?" for _ in candidate_ids)
        rows = self._conn.execute(
            f"SELECT DISTINCT event_id FROM event_staff "
            f"WHERE staff_role = ? AND account_id IN ({placeholders})",
            [staff_role, *candidate_ids],
        ).fetchall()
        return [str(r["event_id"]) for r in rows]

    def _list_volunteer_ids_for_account(
        self,
        volunteer_id: Optional[str],
        account_id: Optional[str],
    ) -> list[str]:
        ids: list[str] = []
        if volunteer_id:
            ids.append(volunteer_id)
        if account_id:
            vol_cols = self._table_columns("volunteers")
            if "account_id" in vol_cols:
                rows = self._conn.execute(
                    "SELECT id FROM volunteers WHERE account_id = ?",
                    (account_id,),
                ).fetchall()
                for r in rows:
                    vid = str(r["id"])
                    if vid not in ids:
                        ids.append(vid)
        return ids

    @staticmethod
    def _notification_scope_clause(
        actor_role: str,
        volunteer_id: Optional[str],
        event_id: str,
        *,
        actor_account_id: Optional[str] = None,
    ) -> tuple[str, list[Any]]:
        if actor_role == "volunteer":
            scoped_vol = scope_entity_id(volunteer_id, event_id) if volunteer_id else ""
            if scoped_vol and actor_account_id:
                return (
                    "event_id = ? AND recipient_role = ? "
                    "AND (recipient_volunteer_id = ? OR recipient_account_id = ?)",
                    [event_id, "volunteer", scoped_vol, actor_account_id],
                )
            if scoped_vol:
                return (
                    "event_id = ? AND recipient_role = ? AND recipient_volunteer_id = ?",
                    [event_id, "volunteer", scoped_vol],
                )
            if actor_account_id:
                return (
                    "event_id = ? AND recipient_role = ? AND recipient_account_id = ?",
                    [event_id, "volunteer", actor_account_id],
                )
            return ("1 = 0", [])
        if actor_account_id:
            return (
                "event_id = ? AND recipient_role = ? "
                "AND (recipient_account_id IS NULL OR recipient_account_id = ?)",
                [event_id, actor_role, actor_account_id],
            )
        return (
            "event_id = ? AND recipient_role = ? AND recipient_account_id IS NULL",
            [event_id, actor_role],
        )

    def list_notifications(
        self,
        *,
        actor_role: str,
        volunteer_id: Optional[str],
        unread_only: bool,
        limit: int,
        event_id: Optional[str] = None,
        category: Optional[str] = None,
        actor_account_id: Optional[str] = None,
        all_events: bool = False,
    ) -> tuple[int, list[dict[str, Any]]]:
        with self.lock:
            if all_events:
                if actor_role == "volunteer":
                    vol_ids = self._list_volunteer_ids_for_account(
                        volunteer_id, actor_account_id
                    )
                    if vol_ids and actor_account_id:
                        ph = ",".join("?" for _ in vol_ids)
                        scope_sql = (
                            f"recipient_role = ? AND (recipient_volunteer_id IN ({ph}) "
                            "OR recipient_account_id = ?)"
                        )
                        scope_params: list[Any] = ["volunteer", *vol_ids, actor_account_id]
                    elif vol_ids:
                        ph = ",".join("?" for _ in vol_ids)
                        scope_sql = f"recipient_role = ? AND recipient_volunteer_id IN ({ph})"
                        scope_params = ["volunteer", *vol_ids]
                    elif actor_account_id:
                        scope_sql = "recipient_role = ? AND recipient_account_id = ?"
                        scope_params = ["volunteer", actor_account_id]
                    else:
                        return 0, []
                else:
                    candidates = self._resolve_staff_candidate_ids(
                        actor_role, actor_account_id
                    )
                    event_ids = self._list_staff_event_ids_for_role(
                        actor_role, candidates
                    )
                    if not event_ids:
                        return 0, []
                    ev_ph = ",".join("?" for _ in event_ids)
                    if actor_account_id:
                        scope_sql = (
                            f"event_id IN ({ev_ph}) AND recipient_role = ? "
                            "AND (recipient_account_id IS NULL OR recipient_account_id = ?)"
                        )
                        scope_params = [*event_ids, actor_role, actor_account_id]
                    else:
                        scope_sql = (
                            f"event_id IN ({ev_ph}) AND recipient_role = ? "
                            "AND recipient_account_id IS NULL"
                        )
                        scope_params = [*event_ids, actor_role]
            else:
                target_event_id = (event_id or "").strip() or get_active_event_id()
                scope_sql, scope_params = self._notification_scope_clause(
                    actor_role,
                    volunteer_id,
                    target_event_id,
                    actor_account_id=actor_account_id,
                )

            filter_sql = scope_sql
            filter_params = list(scope_params)
            if category:
                filter_sql += " AND category = ?"
                filter_params.append(category)

            unread_count = int(
                self._conn.execute(
                    f"SELECT COUNT(*) FROM notifications WHERE {filter_sql} AND is_read = 0",
                    filter_params,
                ).fetchone()[0]
            )
            where_sql = filter_sql
            params = list(filter_params)
            if unread_only:
                where_sql += " AND is_read = 0"
            params.append(int(limit))
            rows = self._conn.execute(
                f"SELECT * FROM notifications WHERE {where_sql} "
                "ORDER BY created_at DESC, id DESC LIMIT ?",
                params,
            ).fetchall()
            return unread_count, [_row_to_notification(r) for r in rows]

    def mark_notification_read(
        self,
        *,
        notification_id: int,
        actor_role: str,
        volunteer_id: Optional[str],
        actor_account_id: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        event_id = get_active_event_id()
        scope_sql, scope_params = self._notification_scope_clause(
            actor_role,
            volunteer_id,
            event_id,
            actor_account_id=actor_account_id,
        )
        cursor = self._conn.execute(
            f"UPDATE notifications SET is_read = 1 WHERE id = ? AND {scope_sql}",
            [int(notification_id), *scope_params],
        )
        if cursor.rowcount == 0:
            return None
        row = self._conn.execute(
            f"SELECT * FROM notifications WHERE id = ? AND {scope_sql}",
            [int(notification_id), *scope_params],
        ).fetchone()
        return _row_to_notification(row) if row is not None else None

    def mark_all_notifications_read(
        self,
        *,
        actor_role: str,
        volunteer_id: Optional[str],
        actor_account_id: Optional[str] = None,
    ) -> int:
        event_id = get_active_event_id()
        scope_sql, scope_params = self._notification_scope_clause(
            actor_role,
            volunteer_id,
            event_id,
            actor_account_id=actor_account_id,
        )
        cursor = self._conn.execute(
            f"UPDATE notifications SET is_read = 1 WHERE {scope_sql} AND is_read = 0",
            scope_params,
        )
        return int(cursor.rowcount)

    def list_event_log(
        self,
        *,
        event_type: Optional[str],
        shift_id: Optional[str],
        limit: int,
    ) -> list[dict[str, Any]]:
        event_id = get_active_event_id()
        where_clauses: list[str] = ["event_id = ?"]
        params: list[Any] = [event_id]
        if event_type:
            where_clauses.append("event_type = ?")
            params.append(event_type)
        if shift_id:
            where_clauses.append("shift_id = ?")
            params.append(scope_entity_id(shift_id, event_id))
        sql = "SELECT * FROM event_log WHERE " + " AND ".join(where_clauses)
        sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(int(limit))
        with self.lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [_row_to_event_log(r) for r in rows]
