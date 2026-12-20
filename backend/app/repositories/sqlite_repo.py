"""Persistent SQLite implementation of StoragePort (stdlib sqlite3 only).

Thread-safe, transactionally atomic, WAL-enabled for file-backed databases,
and behaviorally equivalent to InMemoryRepository.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from app.domain.models import (
    Assignment,
    AvailabilitySlot,
    AvailabilityStatus,
    CheckinStatus,
    DayCode,
    Role,
    Shift,
    UserContext,
    Volunteer,
    VolunteerPII,
    day_order,
)
from app.repositories.event_scope import (
    DEFAULT_EVENT_ID,
    get_active_event_id,
    scope_entity_id,
)
from app.repositories.mock_fixtures import build_fixtures

_EMAIL_SEP = "\x1f"
_SQLITE_CHUNK_SIZE = 500


def _normalize_search(text: str) -> str:
    """Normalize text for diacritic- and case-insensitive substring matching."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.strip().lower()


def _escape_like(value: str) -> str:
    """Escape SQLite LIKE metacharacters (\\, %, _) for ESCAPE '\\'."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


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


class SQLiteRepository:
    """SQLite-backed StoragePort implementation returning fresh domain copies."""

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        *,
        seed_fixtures_if_empty: bool = False,
    ) -> None:
        self._db_path_str = str(db_path)
        self._is_memory = self._db_path_str == ":memory:"
        if not self._is_memory:
            Path(self._db_path_str).parent.mkdir(parents=True, exist_ok=True)

        self._lock = threading.RLock()
        self._tx_depth = 0
        self._closed = False
        self._conn = sqlite3.connect(
            self._db_path_str,
            check_same_thread=False,
            isolation_level=None,
        )
        self._conn.row_factory = sqlite3.Row

        with self._lock:
            self._conn.execute("PRAGMA foreign_keys = ON;")
            self._conn.execute("PRAGMA busy_timeout = 5000;")
            if not self._is_memory:
                self._conn.execute("PRAGMA journal_mode = WAL;")
                self._conn.execute("PRAGMA synchronous = NORMAL;")
            self._init_schema()
            if seed_fixtures_if_empty:
                with self._transaction():
                    event_id = get_active_event_id()
                    shifts_count = int(
                        self._conn.execute(
                            "SELECT COUNT(*) FROM shifts WHERE event_id = ?",
                            (event_id,),
                        ).fetchone()[0]
                    )
                    volunteers_count = int(
                        self._conn.execute(
                            "SELECT COUNT(*) FROM volunteers WHERE event_id = ?",
                            (event_id,),
                        ).fetchone()[0]
                    )
                    if shifts_count == 0 and volunteers_count == 0:
                        self._reset_to_fixtures_in_tx()

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._conn.close()
                self._closed = True

    def __enter__(self) -> SQLiteRepository:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        """Execute a block inside a single atomic SQLite transaction (supports nesting)."""
        with self._lock:
            if self._tx_depth == 0:
                self._conn.execute("BEGIN IMMEDIATE")
                self._tx_depth = 1
                try:
                    yield
                except BaseException:
                    self._tx_depth = 0
                    if self._conn.in_transaction:
                        self._conn.execute("ROLLBACK")
                    raise
                else:
                    self._tx_depth = 0
                    if self._conn.in_transaction:
                        self._conn.execute("COMMIT")
            else:
                savepoint = f"sp_{self._tx_depth}"
                self._tx_depth += 1
                self._conn.execute(f"SAVEPOINT {savepoint}")
                try:
                    yield
                except BaseException:
                    self._tx_depth -= 1
                    if self._conn.in_transaction:
                        self._conn.execute(f"ROLLBACK TO SAVEPOINT {savepoint}")
                        self._conn.execute(f"RELEASE SAVEPOINT {savepoint}")
                    raise
                else:
                    self._tx_depth -= 1
                    if self._conn.in_transaction:
                        self._conn.execute(f"RELEASE SAVEPOINT {savepoint}")

    def _init_schema(self) -> None:
        with self._transaction():
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS shifts (
                    id TEXT PRIMARY KEY NOT NULL,
                    day TEXT NOT NULL,
                    day_order INTEGER NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    duration_hours REAL NOT NULL,
                    post_key TEXT NOT NULL,
                    post_name TEXT NOT NULL,
                    min_volunteers INTEGER NOT NULL,
                    max_volunteers INTEGER NOT NULL,
                    sort_order INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS volunteers (
                    id TEXT PRIMARY KEY NOT NULL,
                    full_name TEXT NOT NULL,
                    full_name_norm TEXT NOT NULL,
                    availability_raw TEXT,
                    availability_status TEXT NOT NULL,
                    preferred_post TEXT,
                    merged_count INTEGER NOT NULL DEFAULT 1,
                    notes_json TEXT NOT NULL DEFAULT '[]',
                    pii_present INTEGER NOT NULL DEFAULT 0,
                    pii_email TEXT,
                    pii_email_norm TEXT,
                    pii_all_emails_json TEXT NOT NULL DEFAULT '[]',
                    pii_all_emails_norm TEXT,
                    pii_phone TEXT,
                    pii_phone_norm TEXT,
                    pii_age INTEGER,
                    sort_order INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS availability_slots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    volunteer_id TEXT NOT NULL REFERENCES volunteers(id) ON DELETE CASCADE,
                    day TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    slot_order INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS assignments (
                    shift_id TEXT NOT NULL REFERENCES shifts(id) ON DELETE CASCADE,
                    volunteer_id TEXT NOT NULL REFERENCES volunteers(id) ON DELETE CASCADE,
                    checkin_status TEXT NOT NULL,
                    late_minutes INTEGER NOT NULL DEFAULT 0,
                    worked_hours REAL NOT NULL DEFAULT 0.0,
                    checked_in_at TEXT,
                    PRIMARY KEY (shift_id, volunteer_id)
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY NOT NULL,
                    user_id TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    volunteer_id TEXT
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_shifts_day_post ON shifts(day, post_key)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_volunteers_status ON volunteers(availability_status)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_volunteers_name_norm ON volunteers(full_name_norm)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_slots_volunteer ON availability_slots(volunteer_id)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_slots_day ON availability_slots(day)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_assignments_volunteer ON assignments(volunteer_id)"
            )
            # M2 Organizer additive columns (idempotent for existing databases).
            self._ensure_column("shifts", "archived", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column("shifts", "source", "TEXT NOT NULL DEFAULT 'csv'")
            self._ensure_column("volunteers", "archived", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column("volunteers", "source", "TEXT NOT NULL DEFAULT 'csv'")
            self._ensure_column(
                "volunteers", "availability_source", "TEXT NOT NULL DEFAULT 'csv'"
            )
            # V3 Wave 1 multi-event additive columns & indexes (idempotent).
            self._ensure_column(
                "shifts", "event_id", f"TEXT NOT NULL DEFAULT '{DEFAULT_EVENT_ID}'"
            )
            self._ensure_column(
                "volunteers", "event_id", f"TEXT NOT NULL DEFAULT '{DEFAULT_EVENT_ID}'"
            )
            self._ensure_column(
                "assignments", "event_id", f"TEXT NOT NULL DEFAULT '{DEFAULT_EVENT_ID}'"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_shifts_event_id ON shifts(event_id)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_volunteers_event_id ON volunteers(event_id)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_assignments_event_id ON assignments(event_id)"
            )

    def _ensure_column(self, table: str, column: str, ddl: str) -> None:
        existing = {
            row["name"]
            for row in self._conn.execute(f"PRAGMA table_info({table})").fetchall()
        }
        if column not in existing:
            self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

    def reset_to_fixtures(self) -> None:
        """Reset shifts, volunteers, and assignments to fixtures while preserving sessions."""
        with self._transaction():
            self._reset_to_fixtures_in_tx()

    def _reset_to_fixtures_in_tx(self) -> None:
        event_id = get_active_event_id()
        shifts, volunteers, assignments = build_fixtures()
        self._conn.execute("DELETE FROM assignments WHERE event_id = ?", (event_id,))
        self._conn.execute(
            "DELETE FROM availability_slots "
            "WHERE volunteer_id IN (SELECT id FROM volunteers WHERE event_id = ?)",
            (event_id,),
        )
        self._conn.execute("DELETE FROM shifts WHERE event_id = ?", (event_id,))
        self._conn.execute("DELETE FROM volunteers WHERE event_id = ?", (event_id,))
        self._upsert_shifts_in_tx(shifts)
        self._upsert_volunteers_in_tx(volunteers)
        self._insert_assignments_in_tx(assignments)
        self._sync_seeded_confirmations_in_tx(event_id)

    def _sync_seeded_confirmations_in_tx(self, event_id: str) -> None:
        cols = {
            str(row["name"])
            for row in self._conn.execute("PRAGMA table_info(assignments)").fetchall()
        }
        if not {"confirmation_status", "confirmed_at"}.issubset(cols):
            return
        now_iso = datetime.now(timezone.utc).isoformat()
        if "event_id" in cols:
            self._conn.execute(
                """
                UPDATE assignments
                SET confirmation_status = 'confirmed',
                    confirmed_at = COALESCE(checked_in_at, ?)
                WHERE event_id = ? AND checkin_status != 'pending'
                """,
                (now_iso, event_id),
            )
            self._conn.execute(
                """
                UPDATE assignments
                SET confirmation_status = 'invited',
                    confirmed_at = NULL
                WHERE event_id = ? AND checkin_status = 'pending'
                """,
                (event_id,),
            )
        else:
            self._conn.execute(
                """
                UPDATE assignments
                SET confirmation_status = 'confirmed',
                    confirmed_at = COALESCE(checked_in_at, ?)
                WHERE checkin_status != 'pending'
                """,
                (now_iso,),
            )
            self._conn.execute(
                """
                UPDATE assignments
                SET confirmation_status = 'invited',
                    confirmed_at = NULL
                WHERE checkin_status = 'pending'
                """,
            )

    # ------------------------------------------------------------------
    # Internal serialization / deserialization helpers
    # ------------------------------------------------------------------

    @staticmethod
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

    @staticmethod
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

    @staticmethod
    def _row_to_assignment(row: sqlite3.Row) -> Assignment:
        return Assignment(
            shift_id=row["shift_id"],
            volunteer_id=row["volunteer_id"],
            checkin_status=CheckinStatus(row["checkin_status"]),
            late_minutes=int(row["late_minutes"]),
            worked_hours=float(row["worked_hours"]),
            checked_in_at=_parse_iso_datetime(row["checked_in_at"]),
        )

    @staticmethod
    def _row_to_user_context(row: sqlite3.Row) -> UserContext:
        return UserContext(
            id=row["user_id"],
            display_name=row["display_name"],
            role=Role(row["role"]),
            volunteer_id=row["volunteer_id"],
        )

    def _upsert_shifts_in_tx(self, shifts: list[Shift]) -> None:
        event_id = get_active_event_id()
        rows = [
            (
                scope_entity_id(shift.id, event_id),
                shift.day.value,
                day_order(shift.day),
                shift.start_time,
                shift.end_time,
                float(shift.duration_hours),
                shift.post_key,
                shift.post_name,
                int(shift.min_volunteers),
                int(shift.max_volunteers),
                idx,
                event_id,
            )
            for idx, shift in enumerate(shifts)
        ]
        if rows:
            self._conn.executemany(
                """
                INSERT INTO shifts (
                    id, day, day_order, start_time, end_time, duration_hours,
                    post_key, post_name, min_volunteers, max_volunteers, sort_order, event_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    day = excluded.day,
                    day_order = excluded.day_order,
                    start_time = excluded.start_time,
                    end_time = excluded.end_time,
                    duration_hours = excluded.duration_hours,
                    post_key = excluded.post_key,
                    post_name = excluded.post_name,
                    min_volunteers = excluded.min_volunteers,
                    max_volunteers = excluded.max_volunteers,
                    sort_order = excluded.sort_order,
                    event_id = excluded.event_id,
                    archived = 0,
                    source = 'csv'
                """,
                rows,
            )

    def _upsert_volunteers_in_tx(self, volunteers: list[Volunteer]) -> None:
        event_id = get_active_event_id()
        for idx, vol in enumerate(volunteers):
            scoped_vol_id = scope_entity_id(vol.id, event_id)
            full_name_norm = _normalize_search(vol.full_name)
            notes_json = json.dumps(list(vol.notes), ensure_ascii=False)
            if vol.pii is not None:
                pii_present = 1
                pii_email = vol.pii.email
                pii_email_norm = _normalize_search(pii_email) if pii_email else None
                pii_all_emails_json = json.dumps(list(vol.pii.all_emails), ensure_ascii=False)
                pii_all_emails_norm = (
                    _EMAIL_SEP.join(_normalize_search(e) for e in vol.pii.all_emails)
                    if vol.pii.all_emails
                    else None
                )
                pii_phone = vol.pii.phone
                pii_phone_norm = _normalize_search(pii_phone) if pii_phone else None
                pii_age = vol.pii.age
            else:
                pii_present = 0
                pii_email = None
                pii_email_norm = None
                pii_all_emails_json = "[]"
                pii_all_emails_norm = None
                pii_phone = None
                pii_phone_norm = None
                pii_age = None

            self._conn.execute(
                """
                INSERT INTO volunteers (
                    id, full_name, full_name_norm, availability_raw, availability_status,
                    preferred_post, merged_count, notes_json, pii_present,
                    pii_email, pii_email_norm, pii_all_emails_json, pii_all_emails_norm,
                    pii_phone, pii_phone_norm, pii_age, sort_order, event_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    full_name = excluded.full_name,
                    full_name_norm = excluded.full_name_norm,
                    availability_raw = excluded.availability_raw,
                    availability_status = excluded.availability_status,
                    preferred_post = excluded.preferred_post,
                    merged_count = excluded.merged_count,
                    notes_json = excluded.notes_json,
                    pii_present = excluded.pii_present,
                    pii_email = excluded.pii_email,
                    pii_email_norm = excluded.pii_email_norm,
                    pii_all_emails_json = excluded.pii_all_emails_json,
                    pii_all_emails_norm = excluded.pii_all_emails_norm,
                    pii_phone = excluded.pii_phone,
                    pii_phone_norm = excluded.pii_phone_norm,
                    pii_age = excluded.pii_age,
                    sort_order = excluded.sort_order,
                    event_id = excluded.event_id,
                    archived = 0,
                    source = 'csv',
                    availability_source = 'csv'
                """,
                (
                    scoped_vol_id,
                    vol.full_name,
                    full_name_norm,
                    vol.availability_raw,
                    vol.availability_status.value,
                    vol.preferred_post,
                    int(vol.merged_count),
                    notes_json,
                    pii_present,
                    pii_email,
                    pii_email_norm,
                    pii_all_emails_json,
                    pii_all_emails_norm,
                    pii_phone,
                    pii_phone_norm,
                    pii_age,
                    idx,
                    event_id,
                ),
            )
            self._conn.execute(
                "DELETE FROM availability_slots WHERE volunteer_id = ?",
                (scoped_vol_id,),
            )
            if vol.availability_slots:
                self._conn.executemany(
                    """
                    INSERT INTO availability_slots (
                        volunteer_id, day, start_time, end_time, slot_order
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            scoped_vol_id,
                            slot.day.value,
                            slot.start_time,
                            slot.end_time,
                            slot_idx,
                        )
                        for slot_idx, slot in enumerate(vol.availability_slots)
                    ],
                )

    def _insert_assignments_in_tx(self, assignments: list[Assignment]) -> None:
        if not assignments:
            return
        event_id = get_active_event_id()
        self._conn.executemany(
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
            [
                (
                    scope_entity_id(a.shift_id, event_id),
                    scope_entity_id(a.volunteer_id, event_id),
                    a.checkin_status.value,
                    int(a.late_minutes),
                    float(a.worked_hours),
                    _format_iso_datetime(a.checked_in_at),
                    event_id,
                )
                for a in assignments
            ],
        )

    def _load_slots_for_volunteers(
        self,
        volunteer_ids: list[str],
    ) -> dict[str, list[AvailabilitySlot]]:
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

    @staticmethod
    def _matches_search_exact(vol: Volunteer, needle: str) -> bool:
        if needle in _normalize_search(vol.full_name):
            return True
        if vol.pii is not None:
            if vol.pii.email and needle in _normalize_search(vol.pii.email):
                return True
            if any(needle in _normalize_search(email) for email in vol.pii.all_emails):
                return True
            if vol.pii.phone and needle in _normalize_search(vol.pii.phone):
                return True
        return False

    # ------------------------------------------------------------------
    # StoragePort — Shifts
    # ------------------------------------------------------------------

    def replace_shifts(self, shifts: list[Shift]) -> None:
        with self._transaction():
            event_id = get_active_event_id()
            new_ids = {scope_entity_id(s.id, event_id) for s in shifts}
            existing_ids = {
                row[0]
                for row in self._conn.execute(
                    "SELECT id FROM shifts WHERE event_id = ?",
                    (event_id,),
                ).fetchall()
            }
            removed_ids = existing_ids - new_ids
            if removed_ids:
                self._conn.executemany(
                    "DELETE FROM shifts WHERE id = ? AND event_id = ?",
                    [(sid, event_id) for sid in removed_ids],
                )
            self._upsert_shifts_in_tx(shifts)

    def list_shifts(
        self,
        day: Optional[DayCode] = None,
        post_key: Optional[str] = None,
    ) -> list[Shift]:
        event_id = get_active_event_id()
        where_clauses: list[str] = ["event_id = ?", "archived = 0"]
        params: list[Any] = [event_id]
        if day is not None:
            where_clauses.append("day = ?")
            params.append(day.value)
        if post_key is not None:
            where_clauses.append("post_key = ?")
            params.append(post_key)

        sql = "SELECT * FROM shifts"
        if where_clauses:
            sql += " WHERE " + " AND ".join(where_clauses)
        sql += " ORDER BY day_order ASC, start_time ASC, id ASC"

        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [self._row_to_shift(row) for row in rows]

    def get_shift(self, shift_id: str) -> Optional[Shift]:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(shift_id, event_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM shifts WHERE id = ? AND event_id = ? AND archived = 0",
                (scoped_id, event_id),
            ).fetchone()
            return self._row_to_shift(row) if row is not None else None

    def get_event_days(self) -> tuple[DayCode, ...]:
        event_id = get_active_event_id()
        with self._lock:
            rows = self._conn.execute(
                "SELECT DISTINCT day, day_order FROM shifts "
                "WHERE event_id = ? AND archived = 0 ORDER BY day_order ASC",
                (event_id,),
            ).fetchall()
            return tuple(DayCode(row["day"]) for row in rows)

    # ------------------------------------------------------------------
    # StoragePort — Volunteers
    # ------------------------------------------------------------------

    def replace_volunteers(self, volunteers: list[Volunteer]) -> None:
        with self._transaction():
            event_id = get_active_event_id()
            new_ids = {scope_entity_id(v.id, event_id) for v in volunteers}
            existing_ids = {
                row[0]
                for row in self._conn.execute(
                    "SELECT id FROM volunteers WHERE event_id = ?",
                    (event_id,),
                ).fetchall()
            }
            removed_ids = existing_ids - new_ids
            if removed_ids:
                self._conn.executemany(
                    "DELETE FROM volunteers WHERE id = ? AND event_id = ?",
                    [(vid, event_id) for vid in removed_ids],
                )
            self._upsert_volunteers_in_tx(volunteers)

    def list_volunteers(
        self,
        search: Optional[str] = None,
        include_pii_in_search: bool = False,
        availability_status: Optional[AvailabilityStatus] = None,
        day: Optional[DayCode] = None,
    ) -> list[Volunteer]:
        event_id = get_active_event_id()
        needle = _normalize_search(search) if search else ""
        where_clauses: list[str] = ["v.event_id = ?", "v.archived = 0"]
        params: list[Any] = [event_id]

        if availability_status is not None:
            where_clauses.append("v.availability_status = ?")
            params.append(availability_status.value)

        if day is not None:
            where_clauses.append(
                "EXISTS ("
                "SELECT 1 FROM availability_slots s "
                "WHERE s.volunteer_id = v.id AND s.day = ?"
                ")"
            )
            params.append(day.value)

        if needle:
            pattern = f"%{_escape_like(needle)}%"
            if include_pii_in_search:
                where_clauses.append(
                    "("
                    "v.full_name_norm LIKE ? ESCAPE '\\' "
                    "OR ("
                    "v.pii_present = 1 AND ("
                    "(v.pii_email_norm IS NOT NULL AND v.pii_email_norm LIKE ? ESCAPE '\\') "
                    "OR (v.pii_phone_norm IS NOT NULL AND v.pii_phone_norm LIKE ? ESCAPE '\\') "
                    "OR (v.pii_all_emails_norm IS NOT NULL AND v.pii_all_emails_norm LIKE ? ESCAPE '\\')"
                    ")"
                    ")"
                    ")"
                )
                params.extend([pattern, pattern, pattern, pattern])
            else:
                # Security invariant: PII columns are never referenced in WHERE when False.
                where_clauses.append("v.full_name_norm LIKE ? ESCAPE '\\'")
                params.append(pattern)

        sql = "SELECT v.* FROM volunteers v"
        if where_clauses:
            sql += " WHERE " + " AND ".join(where_clauses)
        sql += " ORDER BY v.id ASC"

        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            if not rows:
                return []
            vol_ids = [row["id"] for row in rows]
            slots_by_vol = self._load_slots_for_volunteers(vol_ids)
            volunteers = [
                self._row_to_volunteer(row, slots_by_vol.get(row["id"], []))
                for row in rows
            ]

        if needle and include_pii_in_search and _EMAIL_SEP in needle:
            volunteers = [v for v in volunteers if self._matches_search_exact(v, needle)]

        return volunteers

    def get_volunteer(self, volunteer_id: str) -> Optional[Volunteer]:
        event_id = get_active_event_id()
        scoped_id = scope_entity_id(volunteer_id, event_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM volunteers WHERE id = ? AND event_id = ? AND archived = 0",
                (scoped_id, event_id),
            ).fetchone()
            if row is None:
                return None
            slots = self._load_slots_for_volunteers([scoped_id]).get(scoped_id, [])
            return self._row_to_volunteer(row, slots)

    # ------------------------------------------------------------------
    # StoragePort — Assignments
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

        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            return [self._row_to_assignment(row) for row in rows]

    def get_assignment(
        self,
        shift_id: str,
        volunteer_id: str,
    ) -> Optional[Assignment]:
        event_id = get_active_event_id()
        scoped_shift = scope_entity_id(shift_id, event_id)
        scoped_vol = scope_entity_id(volunteer_id, event_id)
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM assignments "
                "WHERE event_id = ? AND shift_id = ? AND volunteer_id = ?",
                (event_id, scoped_shift, scoped_vol),
            ).fetchone()
            return self._row_to_assignment(row) if row is not None else None

    def upsert_assignment(self, assignment: Assignment) -> None:
        with self._transaction():
            self._insert_assignments_in_tx([assignment])

    def replace_assignments(self, assignments: list[Assignment]) -> None:
        with self._transaction():
            event_id = get_active_event_id()
            self._conn.execute(
                "DELETE FROM assignments WHERE event_id = ?",
                (event_id,),
            )
            self._insert_assignments_in_tx(assignments)

    def delete_assignment(self, shift_id: str, volunteer_id: str) -> bool:
        event_id = get_active_event_id()
        scoped_shift = scope_entity_id(shift_id, event_id)
        scoped_vol = scope_entity_id(volunteer_id, event_id)
        with self._transaction():
            cursor = self._conn.execute(
                "DELETE FROM assignments "
                "WHERE event_id = ? AND shift_id = ? AND volunteer_id = ?",
                (event_id, scoped_shift, scoped_vol),
            )
            return cursor.rowcount > 0

    # ------------------------------------------------------------------
    # StoragePort — Sessions
    # ------------------------------------------------------------------

    def save_session(self, token: str, user: UserContext) -> None:
        with self._transaction():
            self._conn.execute(
                """
                INSERT OR REPLACE INTO sessions (
                    token, user_id, display_name, role, volunteer_id
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    token,
                    user.id,
                    user.display_name,
                    user.role.value,
                    user.volunteer_id,
                ),
            )

    def get_session(self, token: str) -> Optional[UserContext]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM sessions WHERE token = ?",
                (token,),
            ).fetchone()
            return self._row_to_user_context(row) if row is not None else None

    def delete_session(self, token: str) -> None:
        with self._transaction():
            self._conn.execute(
                "DELETE FROM sessions WHERE token = ?",
                (token,),
            )
