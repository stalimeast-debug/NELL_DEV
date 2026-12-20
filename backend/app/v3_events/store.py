"""SQLite store for V3 Events (`events` and `event_staff`) sharing SQLiteRepository.

Pure Python stdlib sqlite3 — zero FastAPI/Starlette imports. Defensively inspects
optional columns/tables introduced by parallel Wave 1 branch `feat/v3-w1-accounts`.
"""

from __future__ import annotations

import atexit
import shutil
import sqlite3
import tempfile
import threading
import unicodedata
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from app.repositories.event_scope import DEFAULT_EVENT_ID, scope_entity_id
from app.repositories.sqlite_repo import SQLiteRepository
from app.v3_maps_profiles.social_links import parse_social_links_json

_DEFAULT_STAFF_SEED: tuple[tuple[str, str, str, Optional[str]], ...] = (
    (DEFAULT_EVENT_ID, "organizer", "organizer", None),
    (DEFAULT_EVENT_ID, "acc_demo_organizer", "organizer", None),
    (DEFAULT_EVENT_ID, "coordinator", "coordinator", None),
    (DEFAULT_EVENT_ID, "acc_demo_coordinator", "coordinator", None),
)

_DEMO_STAFF_DISPLAY_NAMES: dict[str, str] = {
    "organizer": "Event Organizer",
    "acc_demo_organizer": "Event Organizer",
    "coordinator": "Shift Coordinator",
    "acc_demo_coordinator": "Shift Coordinator",
    "admin": "Platform Admin",
    "acc_demo_admin": "Platform Admin",
}


def _normalize_search(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.strip().lower()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_event(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "slug": str(row["slug"]),
        "title": str(row["title"]),
        "description": str(row["description"] or ""),
        "category": str(row["category"] or "general"),
        "location_name": str(row["location_name"] or ""),
        "address": str(row["address"] or ""),
        "lat": float(row["lat"]) if row["lat"] is not None else None,
        "lng": float(row["lng"]) if row["lng"] is not None else None,
        "maps_query": str(row["maps_query"] or ""),
        "assembly_point": str(row["assembly_point"] or ""),
        "start_date": str(row["start_date"]) if row["start_date"] is not None else None,
        "end_date": str(row["end_date"]) if row["end_date"] is not None else None,
        "beginner_friendly": bool(row["beginner_friendly"]),
        "status": str(row["status"]),
        "cover_image_url": (
            str(row["cover_image_url"] or "")
            if "cover_image_url" in row.keys()
            else ""
        ),
        "social_links": (
            parse_social_links_json(row["social_links_json"])
            if "social_links_json" in row.keys()
            else {}
        ),
        "created_by_account_id": (
            str(row["created_by_account_id"])
            if row["created_by_account_id"] is not None
            else None
        ),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


class V3EventsStore:
    """SQLite store for `events` and `event_staff` sharing SQLiteRepository's connection."""

    def __init__(
        self,
        repo: SQLiteRepository,
        *,
        seed_demo_staff: bool = True,
    ) -> None:
        self._repo = repo
        self._temp_uploads_dir: Optional[Path] = None
        self._init_schema(seed_demo_staff=seed_demo_staff)

    def resolve_uploads_dir(self) -> Path:
        """Resolve uploads directory beside active SQLite DB, or temp dir for :memory:."""
        db_path_str = getattr(self._repo, "_db_path_str", ":memory:")
        if db_path_str == ":memory:":
            if self._temp_uploads_dir is None:
                tmp_dir = Path(tempfile.mkdtemp(prefix="nell_uploads_"))
                self._temp_uploads_dir = tmp_dir
                atexit.register(shutil.rmtree, tmp_dir, True)
            return self._temp_uploads_dir
        return Path(db_path_str).resolve().parent / "uploads"

    def _ensure_column(self, table: str, column: str, ddl: str) -> None:
        if column not in self._table_columns(table):
            self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

    @property
    def lock(self) -> threading.RLock:
        return self._repo._lock

    @property
    def _conn(self) -> sqlite3.Connection:
        return self._repo._conn

    def transaction(self) -> AbstractContextManager[None]:
        return self._repo._transaction()

    def _table_exists(self, table: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table,),
        ).fetchone()
        return row is not None

    def _table_columns(self, table: str) -> set[str]:
        if not self._table_exists(table):
            return set()
        rows = self._conn.execute(f"PRAGMA table_info({table})").fetchall()
        return {str(r["name"]) for r in rows}

    def _init_schema(self, *, seed_demo_staff: bool = True) -> None:
        with self.transaction():
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id TEXT PRIMARY KEY NOT NULL,
                    slug TEXT UNIQUE NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT 'general',
                    location_name TEXT NOT NULL DEFAULT '',
                    address TEXT NOT NULL DEFAULT '',
                    lat REAL,
                    lng REAL,
                    maps_query TEXT NOT NULL DEFAULT '',
                    assembly_point TEXT NOT NULL DEFAULT '',
                    start_date TEXT,
                    end_date TEXT,
                    beginner_friendly INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL DEFAULT 'draft',
                    cover_image_url TEXT NOT NULL DEFAULT '',
                    social_links_json TEXT NOT NULL DEFAULT '{}',
                    created_by_account_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            self._ensure_column("events", "cover_image_url", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column("events", "social_links_json", "TEXT NOT NULL DEFAULT '{}'")
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_events_status ON events(status)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_events_category ON events(category)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_events_location ON events(location_name)"
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS event_staff (
                    event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                    account_id TEXT NOT NULL,
                    staff_role TEXT NOT NULL,
                    post_key TEXT,
                    PRIMARY KEY (event_id, account_id, staff_role)
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_event_staff_account "
                "ON event_staff(account_id)"
            )
            now = _utc_now_iso()
            self._conn.execute(
                """
                INSERT OR IGNORE INTO events (
                    id, slug, title, description, category, location_name, address,
                    lat, lng, maps_query, assembly_point, start_date, end_date,
                    beginner_friendly, status, created_by_account_id, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    DEFAULT_EVENT_ID,
                    "default-event",
                    "Default Event",
                    "Default volunteer coordination event",
                    "general",
                    "",
                    "",
                    None,
                    None,
                    "",
                    "",
                    None,
                    None,
                    1,
                    "published",
                    "admin",
                    now,
                    now,
                ),
            )
            if seed_demo_staff:
                self._conn.executemany(
                    """
                    INSERT OR IGNORE INTO event_staff (
                        event_id, account_id, staff_role, post_key
                    ) VALUES (?, ?, ?, ?)
                    """,
                    _DEFAULT_STAFF_SEED,
                )

    # ------------------------------------------------------------------
    # Events CRUD
    # ------------------------------------------------------------------

    def event_exists(self, event_id: str) -> bool:
        with self.lock:
            row = self._conn.execute(
                "SELECT 1 FROM events WHERE id = ?",
                (event_id,),
            ).fetchone()
            return row is not None

    def get_event(self, event_id: str) -> Optional[dict[str, Any]]:
        with self.lock:
            row = self._conn.execute(
                "SELECT * FROM events WHERE id = ?",
                (event_id,),
            ).fetchone()
            return _row_to_event(row) if row is not None else None

    def list_events(self) -> list[dict[str, Any]]:
        with self.lock:
            rows = self._conn.execute(
                "SELECT * FROM events ORDER BY created_at ASC, id ASC"
            ).fetchall()
            return [_row_to_event(r) for r in rows]

    def slug_exists(
        self,
        slug: str,
        *,
        exclude_event_id: Optional[str] = None,
    ) -> bool:
        with self.lock:
            if exclude_event_id is not None:
                row = self._conn.execute(
                    "SELECT 1 FROM events WHERE slug = ? AND id != ?",
                    (slug, exclude_event_id),
                ).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT 1 FROM events WHERE slug = ?",
                    (slug,),
                ).fetchone()
            return row is not None

    def insert_event(self, event: dict[str, Any]) -> None:
        self._conn.execute(
            """
            INSERT INTO events (
                id, slug, title, description, category, location_name, address,
                lat, lng, maps_query, assembly_point, start_date, end_date,
                beginner_friendly, status, cover_image_url, social_links_json,
                created_by_account_id, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event["id"],
                event["slug"],
                event["title"],
                event.get("description", ""),
                event.get("category", "general"),
                event.get("location_name", ""),
                event.get("address", ""),
                event.get("lat"),
                event.get("lng"),
                event.get("maps_query", ""),
                event.get("assembly_point", ""),
                event.get("start_date"),
                event.get("end_date"),
                1 if event.get("beginner_friendly", True) else 0,
                event["status"],
                event.get("cover_image_url", ""),
                event.get("social_links_json", "{}"),
                event.get("created_by_account_id"),
                event["created_at"],
                event["updated_at"],
            ),
        )

    def get_event_shift_posts(self, event_id: str) -> list[tuple[str, str]]:
        """Return (post_name, post_key) pairs for non-archived shifts of an event."""
        with self.lock:
            shift_cols = self._table_columns("shifts")
            if not shift_cols:
                return []
            where = ["archived = 0"] if "archived" in shift_cols else []
            params: list[Any] = []
            if "event_id" in shift_cols:
                where.append("event_id = ?")
                params.append(event_id)
            sql = "SELECT post_name, post_key FROM shifts"
            if where:
                sql += " WHERE " + " AND ".join(where)
            rows = self._conn.execute(sql, params).fetchall()
            return [(str(r["post_name"] or ""), str(r["post_key"] or "")) for r in rows]

    def update_event(self, event_id: str, updates: dict[str, Any]) -> None:
        if not updates:
            return
        sets: list[str] = []
        params: list[Any] = []
        for col, val in updates.items():
            sets.append(f"{col} = ?")
            if col == "beginner_friendly":
                params.append(1 if val else 0)
            else:
                params.append(val)
        params.append(event_id)
        self._conn.execute(
            f"UPDATE events SET {', '.join(sets)} WHERE id = ?",
            params,
        )

    def count_event_checkins(self, event_id: str) -> int:
        with self.lock:
            assign_cols = self._table_columns("assignments")
            if "event_id" in assign_cols:
                row = self._conn.execute(
                    "SELECT COUNT(*) FROM assignments "
                    "WHERE event_id = ? AND checkin_status != 'pending'",
                    (event_id,),
                ).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT COUNT(*) FROM assignments WHERE checkin_status != 'pending'"
                ).fetchone()
            return int(row[0]) if row is not None else 0

    def delete_event_cascade_in_tx(self, event_id: str) -> None:
        """Delete an event and all of its scoped rows inside an active transaction."""
        for table in ("notifications", "event_log", "import_previews"):
            cols = self._table_columns(table)
            if "event_id" in cols:
                self._conn.execute(f"DELETE FROM {table} WHERE event_id = ?", (event_id,))

        assign_cols = self._table_columns("assignments")
        if "event_id" in assign_cols:
            self._conn.execute("DELETE FROM assignments WHERE event_id = ?", (event_id,))

        vol_cols = self._table_columns("volunteers")
        if "event_id" in vol_cols:
            self._conn.execute(
                "DELETE FROM availability_slots "
                "WHERE volunteer_id IN (SELECT id FROM volunteers WHERE event_id = ?)",
                (event_id,),
            )
            self._conn.execute("DELETE FROM volunteers WHERE event_id = ?", (event_id,))

        shift_cols = self._table_columns("shifts")
        if "event_id" in shift_cols:
            self._conn.execute("DELETE FROM shifts WHERE event_id = ?", (event_id,))

        self._conn.execute("DELETE FROM event_staff WHERE event_id = ?", (event_id,))
        self._conn.execute("DELETE FROM events WHERE id = ?", (event_id,))

    # ------------------------------------------------------------------
    # Event Staff
    # ------------------------------------------------------------------

    def get_event_staff(self, event_id: str) -> list[dict[str, Any]]:
        with self.lock:
            rows = self._conn.execute(
                "SELECT event_id, account_id, staff_role, post_key "
                "FROM event_staff WHERE event_id = ? "
                "ORDER BY staff_role ASC, account_id ASC",
                (event_id,),
            ).fetchall()

            accounts_by_id: dict[str, tuple[str, Optional[str]]] = {}
            if rows and self._table_exists("accounts"):
                acc_cols = self._table_columns("accounts")
                if {"id", "display_name"}.issubset(acc_cols):
                    avatar_expr = "avatar_url" if "avatar_url" in acc_cols else "NULL"
                    acc_ids = list({str(r["account_id"]) for r in rows})
                    placeholders = ",".join("?" for _ in acc_ids)
                    acc_rows = self._conn.execute(
                        f"SELECT id, display_name, {avatar_expr} AS avatar_url "
                        f"FROM accounts WHERE id IN ({placeholders})",
                        acc_ids,
                    ).fetchall()
                    for ar in acc_rows:
                        accounts_by_id[str(ar["id"])] = (
                            str(ar["display_name"]),
                            ar["avatar_url"],
                        )

            result: list[dict[str, Any]] = []
            for r in rows:
                acc_id = str(r["account_id"])
                display_name, avatar_url = accounts_by_id.get(
                    acc_id,
                    (_DEMO_STAFF_DISPLAY_NAMES.get(acc_id, acc_id), None),
                )
                result.append(
                    {
                        "account_id": acc_id,
                        "staff_role": str(r["staff_role"]),
                        "post_key": r["post_key"],
                        "display_name": display_name,
                        "avatar_url": avatar_url,
                    }
                )
            return result

    def add_event_staff_in_tx(
        self,
        event_id: str,
        account_id: str,
        staff_role: str,
        post_key: Optional[str] = None,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO event_staff (event_id, account_id, staff_role, post_key)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(event_id, account_id, staff_role) DO UPDATE SET
                post_key = excluded.post_key
            """,
            (event_id, account_id, staff_role, post_key),
        )

    def replace_event_staff_in_tx(
        self,
        event_id: str,
        staff_items: list[dict[str, Any]],
    ) -> None:
        self._conn.execute("DELETE FROM event_staff WHERE event_id = ?", (event_id,))
        if staff_items:
            self._conn.executemany(
                """
                INSERT INTO event_staff (event_id, account_id, staff_role, post_key)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (
                        event_id,
                        item["account_id"],
                        item["staff_role"],
                        item.get("post_key"),
                    )
                    for item in staff_items
                ],
            )

    def is_event_staff(
        self,
        event_id: str,
        account_ids: Iterable[str],
        *,
        staff_role: Optional[str] = None,
    ) -> bool:
        candidates = [cid for cid in account_ids if cid]
        if not candidates:
            return False
        placeholders = ",".join("?" for _ in candidates)
        sql = (
            f"SELECT 1 FROM event_staff WHERE event_id = ? "
            f"AND account_id IN ({placeholders})"
        )
        params: list[Any] = [event_id, *candidates]
        if staff_role is not None:
            sql += " AND staff_role = ?"
            params.append(staff_role)
        sql += " LIMIT 1"
        with self.lock:
            return self._conn.execute(sql, params).fetchone() is not None

    def list_staff_event_ids(self, account_ids: Iterable[str]) -> set[str]:
        candidates = [cid for cid in account_ids if cid]
        if not candidates:
            return set()
        placeholders = ",".join("?" for _ in candidates)
        with self.lock:
            rows = self._conn.execute(
                f"SELECT DISTINCT event_id FROM event_staff "
                f"WHERE account_id IN ({placeholders})",
                candidates,
            ).fetchall()
            return {str(r["event_id"]) for r in rows}

    # ------------------------------------------------------------------
    # Metrics for completeness & catalog filters
    # ------------------------------------------------------------------

    def get_event_operational_metrics(self, event_id: str) -> dict[str, Any]:
        with self.lock:
            shift_cols = self._table_columns("shifts")
            vol_cols = self._table_columns("volunteers")
            assign_cols = self._table_columns("assignments")

            shift_where = ["archived = 0"] if "archived" in shift_cols else []
            shift_params: list[Any] = []
            if "event_id" in shift_cols:
                shift_where.append("event_id = ?")
                shift_params.append(event_id)
            shift_sql = "SELECT id, day, min_volunteers FROM shifts"
            if shift_where:
                shift_sql += " WHERE " + " AND ".join(shift_where)
            shift_rows = self._conn.execute(shift_sql, shift_params).fetchall()

            assign_where: list[str] = []
            assign_params: list[Any] = []
            if "event_id" in assign_cols:
                assign_where.append("event_id = ?")
                assign_params.append(event_id)
            assign_sql = "SELECT shift_id, COUNT(*) AS cnt FROM assignments"
            if assign_where:
                assign_sql += " WHERE " + " AND ".join(assign_where)
            assign_sql += " GROUP BY shift_id"
            counts_by_shift = {
                str(r["shift_id"]): int(r["cnt"])
                for r in self._conn.execute(assign_sql, assign_params).fetchall()
            }

            shifts_count = len(shift_rows)
            shift_days = {str(r["day"]) for r in shift_rows}
            all_shifts_covered = shifts_count > 0 and all(
                counts_by_shift.get(str(r["id"]), 0) >= int(r["min_volunteers"])
                for r in shift_rows
            )

            vol_where = ["archived = 0"] if "archived" in vol_cols else []
            vol_params: list[Any] = []
            if "event_id" in vol_cols:
                vol_where.append("event_id = ?")
                vol_params.append(event_id)
            vol_sql = "SELECT COUNT(*) FROM volunteers"
            if vol_where:
                vol_sql += " WHERE " + " AND ".join(vol_where)
            volunteers_count = int(
                self._conn.execute(vol_sql, vol_params).fetchone()[0]
            )

            coord_count = int(
                self._conn.execute(
                    "SELECT COUNT(*) FROM event_staff "
                    "WHERE event_id = ? AND staff_role = 'coordinator'",
                    (event_id,),
                ).fetchone()[0]
            )

            return {
                "shifts_count": shifts_count,
                "volunteers_count": volunteers_count,
                "shift_days": shift_days,
                "all_shifts_covered": all_shifts_covered,
                "has_coordinator": coord_count >= 1,
            }

    # ------------------------------------------------------------------
    # Session & Account Compatibility Helpers
    # ------------------------------------------------------------------

    def get_session_row(self, token: str) -> Optional[dict[str, Any]]:
        with self.lock:
            sess_cols = self._table_columns("sessions")
            if not sess_cols:
                return None
            acc_expr = "account_id" if "account_id" in sess_cols else "NULL AS account_id"
            row = self._conn.execute(
                f"SELECT token, user_id, display_name, role, volunteer_id, {acc_expr} "
                "FROM sessions WHERE token = ?",
                (token,),
            ).fetchone()
            if row is None:
                return None
            return {
                "token": str(row["token"]),
                "user_id": str(row["user_id"]),
                "display_name": str(row["display_name"]),
                "role": str(row["role"]),
                "volunteer_id": row["volunteer_id"],
                "account_id": row["account_id"],
            }

    def is_account_suspended(self, account_ids: Iterable[str]) -> bool:
        candidates = [cid for cid in account_ids if cid]
        if not candidates:
            return False
        with self.lock:
            acc_cols = self._table_columns("accounts")
            if not {"id", "status"}.issubset(acc_cols):
                return False
            placeholders = ",".join("?" for _ in candidates)
            row = self._conn.execute(
                f"SELECT 1 FROM accounts WHERE id IN ({placeholders}) AND status = 'suspended' LIMIT 1",
                candidates,
            ).fetchone()
            return row is not None

    # ------------------------------------------------------------------
    # Volunteer Enrollment (defensive account_id / account_link_status)
    # ------------------------------------------------------------------

    def _base_volunteer_id(self, volunteer_id: Optional[str]) -> Optional[str]:
        if not volunteer_id:
            return None
        if ":" in volunteer_id:
            return volunteer_id.split(":", 1)[1]
        return volunteer_id

    def find_enrolled_volunteer_row(
        self,
        event_id: str,
        *,
        volunteer_id: Optional[str],
        account_ids: Iterable[str],
        include_archived: bool = False,
    ) -> Optional[dict[str, Any]]:
        with self.lock:
            vol_cols = self._table_columns("volunteers")
            has_event_id = "event_id" in vol_cols
            has_archived = "archived" in vol_cols
            has_account_id = "account_id" in vol_cols

            candidates_vol_ids: list[str] = []
            acc_list = [aid for aid in account_ids if aid]
            if event_id == DEFAULT_EVENT_ID:
                base_vid = self._base_volunteer_id(volunteer_id)
                if base_vid:
                    candidates_vol_ids.append(base_vid)
                if volunteer_id and volunteer_id not in candidates_vol_ids:
                    candidates_vol_ids.append(volunteer_id)
            for aid in acc_list:
                enr_vid = scope_entity_id(f"enr_{aid}", event_id)
                if enr_vid not in candidates_vol_ids:
                    candidates_vol_ids.append(enr_vid)

            match_parts: list[str] = []
            params: list[Any] = []
            if candidates_vol_ids:
                ph = ",".join("?" for _ in candidates_vol_ids)
                match_parts.append(f"id IN ({ph})")
                params.extend(candidates_vol_ids)
            if has_account_id and acc_list:
                ph = ",".join("?" for _ in acc_list)
                match_parts.append(f"account_id IN ({ph})")
                params.extend(acc_list)
            if not match_parts:
                return None

            where: list[str] = [f"({' OR '.join(match_parts)})"]
            if has_event_id:
                where.append("event_id = ?")
                params.append(event_id)
            if has_archived and not include_archived:
                where.append("archived = 0")

            archived_expr = "archived" if has_archived else "0 AS archived"
            row = self._conn.execute(
                f"SELECT id, full_name, {archived_expr} FROM volunteers "
                f"WHERE {' AND '.join(where)} ORDER BY id ASC LIMIT 1",
                params,
            ).fetchone()
            if row is None:
                return None
            return {
                "id": str(row["id"]),
                "full_name": str(row["full_name"]),
                "archived": int(row["archived"]),
            }

    def list_enrolled_event_ids(
        self,
        *,
        volunteer_id: Optional[str],
        account_ids: Iterable[str],
    ) -> set[str]:
        with self.lock:
            vol_cols = self._table_columns("volunteers")
            if "event_id" not in vol_cols:
                return set()
            has_archived = "archived" in vol_cols
            has_account_id = "account_id" in vol_cols

            event_ids = [
                str(r["id"])
                for r in self._conn.execute("SELECT id FROM events").fetchall()
            ]
            acc_list = [aid for aid in account_ids if aid]
            base_vid = self._base_volunteer_id(volunteer_id)

            enrolled: set[str] = set()
            if has_account_id and acc_list:
                ph = ",".join("?" for _ in acc_list)
                sql = f"SELECT DISTINCT event_id FROM volunteers WHERE account_id IN ({ph})"
                if has_archived:
                    sql += " AND archived = 0"
                for r in self._conn.execute(sql, acc_list).fetchall():
                    enrolled.add(str(r["event_id"]))

            candidate_ids: list[str] = []
            for eid in event_ids:
                if eid == DEFAULT_EVENT_ID and base_vid:
                    candidate_ids.append(base_vid)
                for aid in acc_list:
                    candidate_ids.append(scope_entity_id(f"enr_{aid}", eid))
            if candidate_ids:
                unique_ids = list(dict.fromkeys(candidate_ids))
                ph = ",".join("?" for _ in unique_ids)
                sql = f"SELECT DISTINCT event_id FROM volunteers WHERE id IN ({ph})"
                if has_archived:
                    sql += " AND archived = 0"
                for r in self._conn.execute(sql, unique_ids).fetchall():
                    enrolled.add(str(r["event_id"]))
            return enrolled

    def enroll_volunteer_in_tx(
        self,
        event_id: str,
        *,
        target_volunteer_id: str,
        full_name: str,
        account_id: Optional[str],
        reactivate_existing_id: Optional[str] = None,
    ) -> str:
        vol_cols = self._table_columns("volunteers")
        has_archived = "archived" in vol_cols
        has_source = "source" in vol_cols
        has_avail_source = "availability_source" in vol_cols
        has_event_id = "event_id" in vol_cols
        has_account_id = "account_id" in vol_cols
        has_link_status = "account_link_status" in vol_cols

        if reactivate_existing_id is not None:
            sets: list[str] = ["full_name = ?", "full_name_norm = ?"]
            params: list[Any] = [full_name, _normalize_search(full_name)]
            if has_archived:
                sets.append("archived = 0")
            if has_account_id and account_id:
                sets.append("account_id = ?")
                params.append(account_id)
            if has_link_status and account_id:
                sets.append("account_link_status = ?")
                params.append("linked")
            params.append(reactivate_existing_id)
            self._conn.execute(
                f"UPDATE volunteers SET {', '.join(sets)} WHERE id = ?",
                params,
            )
            return reactivate_existing_id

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
            target_volunteer_id,
            full_name,
            _normalize_search(full_name),
            None,
            "empty",
            None,
            1,
            "[]",
            0,
            None,
            None,
            "[]",
            None,
            None,
            None,
            None,
            int(max_order) + 1,
        ]
        if has_archived:
            columns.append("archived")
            values.append(0)
        if has_source:
            columns.append("source")
            values.append("enroll")
        if has_avail_source:
            columns.append("availability_source")
            values.append("manual")
        if has_event_id:
            columns.append("event_id")
            values.append(event_id)
        if has_account_id:
            columns.append("account_id")
            values.append(account_id)
        if has_link_status:
            columns.append("account_link_status")
            values.append("linked" if account_id else "unlinked")

        placeholders = ", ".join("?" for _ in columns)
        self._conn.execute(
            f"INSERT INTO volunteers ({', '.join(columns)}) VALUES ({placeholders})",
            values,
        )
        return target_volunteer_id

    def count_volunteer_checkins_in_event(
        self,
        event_id: str,
        volunteer_id: str,
    ) -> int:
        with self.lock:
            assign_cols = self._table_columns("assignments")
            if "event_id" in assign_cols:
                row = self._conn.execute(
                    "SELECT COUNT(*) FROM assignments "
                    "WHERE event_id = ? AND volunteer_id = ? AND checkin_status != 'pending'",
                    (event_id, volunteer_id),
                ).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT COUNT(*) FROM assignments "
                    "WHERE volunteer_id = ? AND checkin_status != 'pending'",
                    (volunteer_id,),
                ).fetchone()
            return int(row[0]) if row is not None else 0

    def unenroll_volunteer_in_tx(self, event_id: str, volunteer_id: str) -> None:
        assign_cols = self._table_columns("assignments")
        if "event_id" in assign_cols:
            self._conn.execute(
                "DELETE FROM assignments WHERE event_id = ? AND volunteer_id = ?",
                (event_id, volunteer_id),
            )
        else:
            self._conn.execute(
                "DELETE FROM assignments WHERE volunteer_id = ?",
                (volunteer_id,),
            )
        self._conn.execute(
            "DELETE FROM availability_slots WHERE volunteer_id = ?",
            (volunteer_id,),
        )
        vol_cols = self._table_columns("volunteers")
        if "event_id" in vol_cols:
            self._conn.execute(
                "DELETE FROM volunteers WHERE event_id = ? AND id = ?",
                (event_id, volunteer_id),
            )
        else:
            self._conn.execute(
                "DELETE FROM volunteers WHERE id = ?",
                (volunteer_id,),
            )
