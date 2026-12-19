"""SQLite persistence helper for the M2 Organizer contour.

Reuses the injected SQLiteRepository connection, RLock, and transaction manager
so every write shares a single WAL connection without creating extra handles.
"""

from __future__ import annotations

import hashlib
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


class M2OrganizerStore:
    """Low-level SQLite operations sharing SQLiteRepository's connection and lock."""

    def __init__(self, repo: SQLiteRepository) -> None:
        self._repo = repo
        self._init_schema()

    @property
    def lock(self) -> threading.RLock:
        return self._repo._lock

    def transaction(self) -> AbstractContextManager[None]:
        return self._repo._transaction()

    @property
    def _conn(self) -> sqlite3.Connection:
        return self._repo._conn

    def _init_schema(self) -> None:
        with self.transaction():
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS import_previews (
                    preview_id TEXT PRIMARY KEY NOT NULL,
                    kind TEXT NOT NULL,
                    db_version TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_import_previews_expires "
                "ON import_previews(expires_at)"
            )
            existing_cols = {
                str(r["name"])
                for r in self._conn.execute("PRAGMA table_info(import_previews)").fetchall()
            }
            if "event_id" not in existing_cols:
                self._conn.execute(
                    f"ALTER TABLE import_previews ADD COLUMN event_id TEXT NOT NULL DEFAULT '{DEFAULT_EVENT_ID}'"
                )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_import_previews_event_id "
                "ON import_previews(event_id)"
            )

    # ------------------------------------------------------------------
    # Slots & metadata helpers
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
            for row in rows:
                slots_by_vol.setdefault(row["volunteer_id"], []).append(
                    AvailabilitySlot(
                        day=DayCode(row["day"]),
                        start_time=row["start_time"],
                        end_time=row["end_time"],
                    )
                )
        return slots_by_vol

    def _replace_volunteer_slots(
        self,
        volunteer_id: str,
        slots: list[AvailabilitySlot],
    ) -> None:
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

    def _volunteer_pii_columns(
        self,
        pii: Optional[VolunteerPII],
    ) -> tuple[int, Optional[str], Optional[str], str, Optional[str], Optional[str], Optional[str], Optional[int]]:
        if pii is None:
            return (0, None, None, "[]", None, None, None, None)
        email_norm = _normalize_search(pii.email) if pii.email else None
        all_emails_list = list(pii.all_emails)
        all_emails_json = json.dumps(all_emails_list, ensure_ascii=False)
        all_emails_norm = (
            _EMAIL_SEP.join(_normalize_search(e) for e in all_emails_list)
            if all_emails_list
            else None
        )
        phone_norm = _normalize_search(pii.phone) if pii.phone else None
        return (
            1,
            pii.email,
            email_norm,
            all_emails_json,
            all_emails_norm,
            pii.phone,
            phone_norm,
            pii.age,
        )

    # ------------------------------------------------------------------
    # Shifts (active & raw/archived)
    # ------------------------------------------------------------------

    def get_shift(self, shift_id: str, *, include_archived: bool = False) -> Optional[Shift]:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(shift_id, event_id)
        with self.lock:
            if include_archived:
                row = self._conn.execute(
                    "SELECT * FROM shifts WHERE id = ? AND event_id = ?",
                    (scoped_id, event_id),
                ).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT * FROM shifts WHERE id = ? AND event_id = ? AND archived = 0",
                    (scoped_id, event_id),
                ).fetchone()
            return _row_to_shift(row) if row is not None else None

    def get_shift_record(self, shift_id: str) -> Optional[tuple[Shift, int, str]]:
        """Return (shift, archived, source) including archived rows."""
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(shift_id, event_id)
        with self.lock:
            row = self._conn.execute(
                "SELECT * FROM shifts WHERE id = ? AND event_id = ?",
                (scoped_id, event_id),
            ).fetchone()
            if row is None:
                return None
            return (_row_to_shift(row), int(row["archived"]), str(row["source"]))

    def list_shifts(self, *, include_archived: bool = False) -> list[Shift]:
        event_id = get_active_event_id()
        with self.lock:
            if include_archived:
                rows = self._conn.execute(
                    "SELECT * FROM shifts WHERE event_id = ? "
                    "ORDER BY day_order ASC, start_time ASC, id ASC",
                    (event_id,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM shifts WHERE event_id = ? AND archived = 0 "
                    "ORDER BY day_order ASC, start_time ASC, id ASC",
                    (event_id,),
                ).fetchall()
            return [_row_to_shift(r) for r in rows]

    def list_shift_records(self, *, include_archived: bool = True) -> dict[str, tuple[Shift, int, str]]:
        event_id = get_active_event_id()
        with self.lock:
            sql = "SELECT * FROM shifts WHERE event_id = ?"
            if not include_archived:
                sql += " AND archived = 0"
            sql += " ORDER BY day_order ASC, start_time ASC, id ASC"
            rows = self._conn.execute(sql, (event_id,)).fetchall()
            return {
                r["id"]: (_row_to_shift(r), int(r["archived"]), str(r["source"]))
                for r in rows
            }

    def get_event_days(self) -> tuple[DayCode, ...]:
        return self._repo.get_event_days()

    def insert_shift(
        self,
        shift: Shift,
        *,
        source: str = "manual",
        archived: int = 0,
    ) -> None:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(shift.id, event_id)
        max_order = self._conn.execute(
            "SELECT COALESCE(MAX(sort_order), -1) FROM shifts WHERE event_id = ?",
            (event_id,),
        ).fetchone()[0]
        self._conn.execute(
            """
            INSERT INTO shifts (
                id, day, day_order, start_time, end_time, duration_hours,
                post_key, post_name, min_volunteers, max_volunteers,
                sort_order, archived, source, event_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                scoped_id,
                shift.day.value,
                day_order(shift.day),
                shift.start_time,
                shift.end_time,
                float(shift.duration_hours),
                shift.post_key,
                shift.post_name,
                int(shift.min_volunteers),
                int(shift.max_volunteers),
                int(max_order) + 1,
                int(archived),
                source,
                event_id,
            ),
        )

    def update_shift(
        self,
        shift: Shift,
        *,
        source: Optional[str] = None,
        archived: Optional[int] = None,
    ) -> None:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(shift.id, event_id)
        sets = [
            "day = ?",
            "day_order = ?",
            "start_time = ?",
            "end_time = ?",
            "duration_hours = ?",
            "post_key = ?",
            "post_name = ?",
            "min_volunteers = ?",
            "max_volunteers = ?",
        ]
        params: list[Any] = [
            shift.day.value,
            day_order(shift.day),
            shift.start_time,
            shift.end_time,
            float(shift.duration_hours),
            shift.post_key,
            shift.post_name,
            int(shift.min_volunteers),
            int(shift.max_volunteers),
        ]
        if source is not None:
            sets.append("source = ?")
            params.append(source)
        if archived is not None:
            sets.append("archived = ?")
            params.append(int(archived))
        params.extend([scoped_id, event_id])
        self._conn.execute(
            f"UPDATE shifts SET {', '.join(sets)} WHERE id = ? AND event_id = ?",
            params,
        )

    def archive_shift(self, shift_id: str) -> None:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(shift_id, event_id)
        self._conn.execute(
            "UPDATE shifts SET archived = 1 WHERE id = ? AND event_id = ?",
            (scoped_id, event_id),
        )

    def delete_shift(self, shift_id: str) -> None:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(shift_id, event_id)
        self._conn.execute(
            "DELETE FROM shifts WHERE id = ? AND event_id = ?",
            (scoped_id, event_id),
        )

    # ------------------------------------------------------------------
    # Volunteers (active & raw/archived)
    # ------------------------------------------------------------------

    def get_volunteer(
        self,
        volunteer_id: str,
        *,
        include_archived: bool = False,
    ) -> Optional[Volunteer]:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(volunteer_id, event_id)
        with self.lock:
            if include_archived:
                row = self._conn.execute(
                    "SELECT * FROM volunteers WHERE id = ? AND event_id = ?",
                    (scoped_id, event_id),
                ).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT * FROM volunteers WHERE id = ? AND event_id = ? AND archived = 0",
                    (scoped_id, event_id),
                ).fetchone()
            if row is None:
                return None
            slots = self._load_slots([scoped_id]).get(scoped_id, [])
            return _row_to_volunteer(row, slots)

    def list_volunteers(self, *, include_archived: bool = False) -> list[Volunteer]:
        event_id = get_active_event_id()
        with self.lock:
            sql = "SELECT * FROM volunteers WHERE event_id = ?"
            if not include_archived:
                sql += " AND archived = 0"
            sql += " ORDER BY id ASC"
            rows = self._conn.execute(sql, (event_id,)).fetchall()
            if not rows:
                return []
            vol_ids = [r["id"] for r in rows]
            slots_map = self._load_slots(vol_ids)
            return [_row_to_volunteer(r, slots_map.get(r["id"], [])) for r in rows]

    def list_volunteer_records(
        self,
        *,
        include_archived: bool = False,
    ) -> list[tuple[Volunteer, int, str, str]]:
        """Return (volunteer, archived, source, availability_source) tuples."""
        event_id = get_active_event_id()
        with self.lock:
            sql = "SELECT * FROM volunteers WHERE event_id = ?"
            if not include_archived:
                sql += " AND archived = 0"
            sql += " ORDER BY id ASC"
            rows = self._conn.execute(sql, (event_id,)).fetchall()
            if not rows:
                return []
            vol_ids = [r["id"] for r in rows]
            slots_map = self._load_slots(vol_ids)
            return [
                (
                    _row_to_volunteer(r, slots_map.get(r["id"], [])),
                    int(r["archived"]),
                    str(r["source"]),
                    str(r["availability_source"]),
                )
                for r in rows
            ]

    def next_volunteer_id(self) -> str:
        """Allocate next unique v_NNN ID across all rows in the active event (including archived)."""
        event_id = get_active_event_id()
        with self.lock:
            rows = self._conn.execute(
                "SELECT id FROM volunteers WHERE event_id = ?",
                (event_id,),
            ).fetchall()
            max_num = 0
            existing_ids: set[str] = set()
            for row in rows:
                vid = str(row[0])
                existing_ids.add(vid)
                code = display_code_for_id(vid, event_id)
                match = _VOL_ID_RE.match(code)
                if match:
                    max_num = max(max_num, int(match.group(1)))
            candidate_num = max_num + 1
            while scope_entity_id(f"v_{candidate_num:03d}", event_id) in existing_ids:
                candidate_num += 1
            return scope_entity_id(f"v_{candidate_num:03d}", event_id)

    def insert_volunteer(
        self,
        volunteer: Volunteer,
        *,
        source: str = "manual",
        availability_source: str = "manual",
        archived: int = 0,
    ) -> None:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(volunteer.id, event_id)
        max_order = self._conn.execute(
            "SELECT COALESCE(MAX(sort_order), -1) FROM volunteers WHERE event_id = ?",
            (event_id,),
        ).fetchone()[0]
        pii_cols = self._volunteer_pii_columns(volunteer.pii)
        self._conn.execute(
            """
            INSERT INTO volunteers (
                id, full_name, full_name_norm, availability_raw, availability_status,
                preferred_post, merged_count, notes_json, pii_present,
                pii_email, pii_email_norm, pii_all_emails_json, pii_all_emails_norm,
                pii_phone, pii_phone_norm, pii_age, sort_order,
                archived, source, availability_source, event_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                scoped_id,
                volunteer.full_name,
                _normalize_search(volunteer.full_name),
                volunteer.availability_raw,
                volunteer.availability_status.value,
                volunteer.preferred_post,
                int(volunteer.merged_count),
                json.dumps(list(volunteer.notes), ensure_ascii=False),
                *pii_cols,
                int(max_order) + 1,
                int(archived),
                source,
                availability_source,
                event_id,
            ),
        )
        self._replace_volunteer_slots(scoped_id, volunteer.availability_slots)

    def update_volunteer(
        self,
        volunteer: Volunteer,
        *,
        source: Optional[str] = None,
        availability_source: Optional[str] = None,
        archived: Optional[int] = None,
    ) -> None:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(volunteer.id, event_id)
        pii_cols = self._volunteer_pii_columns(volunteer.pii)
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
        params: list[Any] = [
            volunteer.full_name,
            _normalize_search(volunteer.full_name),
            volunteer.availability_raw,
            volunteer.availability_status.value,
            volunteer.preferred_post,
            int(volunteer.merged_count),
            json.dumps(list(volunteer.notes), ensure_ascii=False),
            *pii_cols,
        ]
        if source is not None:
            sets.append("source = ?")
            params.append(source)
        if availability_source is not None:
            sets.append("availability_source = ?")
            params.append(availability_source)
        if archived is not None:
            sets.append("archived = ?")
            params.append(int(archived))
        params.extend([scoped_id, event_id])
        self._conn.execute(
            f"UPDATE volunteers SET {', '.join(sets)} WHERE id = ? AND event_id = ?",
            params,
        )
        self._replace_volunteer_slots(scoped_id, volunteer.availability_slots)

    def archive_volunteer(self, volunteer_id: str) -> None:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(volunteer_id, event_id)
        self._conn.execute(
            "UPDATE volunteers SET archived = 1 WHERE id = ? AND event_id = ?",
            (scoped_id, event_id),
        )

    def delete_volunteer(self, volunteer_id: str) -> None:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(volunteer_id, event_id)
        self._conn.execute(
            "DELETE FROM volunteers WHERE id = ? AND event_id = ?",
            (scoped_id, event_id),
        )

    def list_demo_volunteers(self, limit: int = 25) -> list[dict[str, str]]:
        event_id = get_active_event_id()
        with self.lock:
            rows = self._conn.execute(
                "SELECT id, full_name FROM volunteers WHERE event_id = ? AND archived = 0 "
                "ORDER BY id ASC LIMIT ?",
                (event_id, int(limit)),
            ).fetchall()
            return [{"id": str(r["id"]), "full_name": str(r["full_name"])} for r in rows]

    # ------------------------------------------------------------------
    # Assignments
    # ------------------------------------------------------------------

    def list_assignments(
        self,
        shift_id: Optional[str] = None,
        volunteer_id: Optional[str] = None,
    ) -> list[Assignment]:
        event_id = get_active_event_id()
        where_clauses: list[str] = ["event_id = ?"]
        params: list[Any] = [event_id]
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

    def upsert_assignment(self, assignment: Assignment) -> None:
        event_id = get_active_event_id()
        self._conn.execute(
            """
            INSERT INTO assignments (
                shift_id, volunteer_id, checkin_status, late_minutes,
                worked_hours, checked_in_at, event_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(shift_id, volunteer_id) DO UPDATE SET
                checkin_status = excluded.checkin_status,
                late_minutes = excluded.late_minutes,
                worked_hours = excluded.worked_hours,
                checked_in_at = excluded.checked_in_at,
                event_id = excluded.event_id
            """,
            (
                scope_entity_id(assignment.shift_id, event_id),
                scope_entity_id(assignment.volunteer_id, event_id),
                assignment.checkin_status.value,
                int(assignment.late_minutes),
                float(assignment.worked_hours),
                _format_iso_datetime(assignment.checked_in_at),
                event_id,
            ),
        )

    def delete_assignment(self, shift_id: str, volunteer_id: str) -> bool:
        event_id = get_active_event_id()
        cursor = self._conn.execute(
            "DELETE FROM assignments "
            "WHERE event_id = ? AND shift_id = ? AND volunteer_id = ?",
            (
                event_id,
                scope_entity_id(shift_id, event_id),
                scope_entity_id(volunteer_id, event_id),
            ),
        )
        return cursor.rowcount > 0

    def delete_pending_assignments_for_shift(self, shift_id: str) -> int:
        event_id = get_active_event_id()
        cursor = self._conn.execute(
            "DELETE FROM assignments "
            "WHERE event_id = ? AND shift_id = ? AND checkin_status = ?",
            (
                event_id,
                scope_entity_id(shift_id, event_id),
                CheckinStatus.PENDING.value,
            ),
        )
        return cursor.rowcount

    def delete_pending_assignments_for_volunteer(self, volunteer_id: str) -> int:
        event_id = get_active_event_id()
        cursor = self._conn.execute(
            "DELETE FROM assignments "
            "WHERE event_id = ? AND volunteer_id = ? AND checkin_status = ?",
            (
                event_id,
                scope_entity_id(volunteer_id, event_id),
                CheckinStatus.PENDING.value,
            ),
        )
        return cursor.rowcount

    def delete_assignments_for_shift(self, shift_id: str) -> int:
        event_id = get_active_event_id()
        cursor = self._conn.execute(
            "DELETE FROM assignments WHERE event_id = ? AND shift_id = ?",
            (event_id, scope_entity_id(shift_id, event_id)),
        )
        return cursor.rowcount

    def transfer_assignments(self, from_volunteer_id: str, to_volunteer_id: str) -> int:
        event_id = get_active_event_id()
        cursor = self._conn.execute(
            "UPDATE assignments SET volunteer_id = ? "
            "WHERE event_id = ? AND volunteer_id = ?",
            (
                scope_entity_id(to_volunteer_id, event_id),
                event_id,
                scope_entity_id(from_volunteer_id, event_id),
            ),
        )
        return cursor.rowcount

    # ------------------------------------------------------------------
    # Sessions & event reset
    # ------------------------------------------------------------------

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

    def _clear_optional_live_tables_in_tx(self) -> None:
        event_id = get_active_event_id()
        for table in ("notifications", "event_log"):
            exists = self._conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                (table,),
            ).fetchone()
            if exists is not None:
                cols = {
                    str(r["name"])
                    for r in self._conn.execute(f"PRAGMA table_info({table})").fetchall()
                }
                if "event_id" in cols:
                    self._conn.execute(
                        f"DELETE FROM {table} WHERE event_id = ?",
                        (event_id,),
                    )
                else:
                    self._conn.execute(f"DELETE FROM {table}")

    def clear_event_data_in_tx(self) -> None:
        """Delete shifts, volunteers, slots, assignments, and previews for the active event."""
        event_id = get_active_event_id()
        self._clear_optional_live_tables_in_tx()
        self._conn.execute("DELETE FROM import_previews WHERE event_id = ?", (event_id,))
        self._conn.execute("DELETE FROM assignments WHERE event_id = ?", (event_id,))
        self._conn.execute(
            "DELETE FROM availability_slots "
            "WHERE volunteer_id IN (SELECT id FROM volunteers WHERE event_id = ?)",
            (event_id,),
        )
        self._conn.execute("DELETE FROM shifts WHERE event_id = ?", (event_id,))
        self._conn.execute("DELETE FROM volunteers WHERE event_id = ?", (event_id,))

    def reset_to_fixtures_in_tx(self) -> None:
        event_id = get_active_event_id()
        self._clear_optional_live_tables_in_tx()
        self._conn.execute("DELETE FROM import_previews WHERE event_id = ?", (event_id,))
        self._repo._reset_to_fixtures_in_tx()

    # ------------------------------------------------------------------
    # Optimistic concurrency checksum & import_previews CRUD
    # ------------------------------------------------------------------

    def compute_db_version(self) -> str:
        """Deterministic SHA-256 snapshot digest of the active event's operational tables."""
        event_id = get_active_event_id()
        with self.lock:
            digest = hashlib.sha256()
            for table, query, params in (
                (
                    "shifts",
                    "SELECT id, day, start_time, end_time, duration_hours, post_key, "
                    "post_name, min_volunteers, max_volunteers, archived, source "
                    "FROM shifts WHERE event_id = ? ORDER BY id ASC",
                    (event_id,),
                ),
                (
                    "volunteers",
                    "SELECT id, full_name, availability_raw, availability_status, "
                    "preferred_post, merged_count, notes_json, pii_present, pii_email, "
                    "pii_all_emails_json, pii_phone, pii_age, archived, source, "
                    "availability_source FROM volunteers WHERE event_id = ? ORDER BY id ASC",
                    (event_id,),
                ),
                (
                    "slots",
                    "SELECT volunteer_id, day, start_time, end_time, slot_order "
                    "FROM availability_slots "
                    "WHERE volunteer_id IN (SELECT id FROM volunteers WHERE event_id = ?) "
                    "ORDER BY volunteer_id ASC, slot_order ASC, id ASC",
                    (event_id,),
                ),
                (
                    "assignments",
                    "SELECT shift_id, volunteer_id, checkin_status, late_minutes, "
                    "worked_hours, checked_in_at FROM assignments "
                    "WHERE event_id = ? ORDER BY shift_id ASC, volunteer_id ASC",
                    (event_id,),
                ),
            ):
                digest.update(table.encode("utf-8"))
                for row in self._conn.execute(query, params).fetchall():
                    encoded = json.dumps(list(row), ensure_ascii=False, separators=(",", ":"))
                    digest.update(encoded.encode("utf-8"))
                    digest.update(b"\n")
            return digest.hexdigest()

    def purge_expired_previews(self, now_iso: Optional[str] = None) -> int:
        event_id = get_active_event_id()
        cutoff = now_iso or datetime.now(timezone.utc).isoformat()
        cursor = self._conn.execute(
            "DELETE FROM import_previews WHERE event_id = ? AND expires_at <= ?",
            (event_id, cutoff),
        )
        return cursor.rowcount

    def save_preview(
        self,
        preview_id: str,
        kind: str,
        db_version: str,
        payload: dict[str, Any],
        created_at: str,
        expires_at: str,
    ) -> None:
        event_id = get_active_event_id()
        self.purge_expired_previews(created_at)
        self._conn.execute(
            """
            INSERT INTO import_previews (
                preview_id, kind, db_version, payload_json, created_at, expires_at, event_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                preview_id,
                kind,
                db_version,
                json.dumps(payload, ensure_ascii=False),
                created_at,
                expires_at,
                event_id,
            ),
        )

    def get_preview(
        self,
        preview_id: str,
        kind: str,
    ) -> Optional[dict[str, Any]]:
        event_id = get_active_event_id()
        row = self._conn.execute(
            "SELECT preview_id, kind, db_version, payload_json, created_at, expires_at "
            "FROM import_previews WHERE preview_id = ? AND kind = ? AND event_id = ?",
            (preview_id, kind, event_id),
        ).fetchone()
        if row is None:
            return None
        return {
            "preview_id": str(row["preview_id"]),
            "kind": str(row["kind"]),
            "db_version": str(row["db_version"]),
            "payload": json.loads(row["payload_json"]),
            "created_at": str(row["created_at"]),
            "expires_at": str(row["expires_at"]),
        }

    def delete_preview(self, preview_id: str) -> None:
        event_id = get_active_event_id()
        self._conn.execute(
            "DELETE FROM import_previews WHERE preview_id = ? AND event_id = ?",
            (preview_id, event_id),
        )
