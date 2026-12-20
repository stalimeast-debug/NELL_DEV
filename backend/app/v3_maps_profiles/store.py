"""SQLite persistence helper for V3 Wave 3 Maps (`event_posts`) & Staff Profiles.

Shares SQLiteRepository's WAL connection, RLock, and `_transaction()` manager.
Pure Python stdlib sqlite3 — zero FastAPI/Starlette imports.
Strictly selects only non-PII columns (never email_norm, phone_norm, or password_hash).
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import AbstractContextManager
from typing import Any, Iterable, Optional

from app.repositories.sqlite_repo import SQLiteRepository
from app.v3_maps_profiles.social_links import parse_social_links_json

_ALLOWED_PROFILE_COLUMNS: frozenset[str] = frozenset(
    {"display_name", "avatar_url", "bio", "social_links_json"}
)


def _row_to_event_post(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "event_id": str(row["event_id"]),
        "post_key": str(row["post_key"]),
        "post_name": str(row["post_name"]),
        "description": row["description"],
        "assembly_point": row["assembly_point"],
        "lat": float(row["lat"]) if row["lat"] is not None else None,
        "lng": float(row["lng"]) if row["lng"] is not None else None,
        "maps_query": row["maps_query"],
        "coordinator_account_id": row["coordinator_account_id"],
    }


def _row_to_staff_account(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "display_name": str(row["display_name"]),
        "role": str(row["role"]),
        "avatar_url": row["avatar_url"],
        "bio": row["bio"],
        "social_links": (
            parse_social_links_json(row["social_links_json"])
            if "social_links_json" in row.keys()
            else {}
        ),
    }


class V3MapsProfilesStore:
    """SQLite store for `event_posts` and public non-PII staff profile queries."""

    def __init__(self, repo: SQLiteRepository) -> None:
        self._repo = repo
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
                CREATE TABLE IF NOT EXISTS event_posts (
                    event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
                    post_key TEXT NOT NULL,
                    post_name TEXT NOT NULL,
                    description TEXT,
                    assembly_point TEXT,
                    lat REAL,
                    lng REAL,
                    maps_query TEXT,
                    coordinator_account_id TEXT,
                    PRIMARY KEY (event_id, post_key)
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_event_posts_event "
                "ON event_posts(event_id)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_event_posts_coord "
                "ON event_posts(coordinator_account_id)"
            )
            acc_cols = self._table_columns("accounts")
            if acc_cols and "social_links_json" not in acc_cols:
                self._conn.execute(
                    "ALTER TABLE accounts ADD COLUMN social_links_json TEXT NOT NULL DEFAULT '{}'"
                )

    def get_event_map_row(self, event_id: str) -> Optional[dict[str, Any]]:
        with self.lock:
            row = self._conn.execute(
                """
                SELECT id, location_name, address, assembly_point, lat, lng, maps_query
                FROM events
                WHERE id = ?
                """,
                (event_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "id": str(row["id"]),
            "location_name": row["location_name"],
            "address": row["address"],
            "assembly_point": row["assembly_point"],
            "lat": float(row["lat"]) if row["lat"] is not None else None,
            "lng": float(row["lng"]) if row["lng"] is not None else None,
            "maps_query": row["maps_query"],
        }

    def is_event_organizer(self, event_id: str, account_ids: Iterable[str]) -> bool:
        candidates = tuple(dict.fromkeys(cid for cid in account_ids if cid))
        if not candidates:
            return False
        placeholders = ",".join("?" for _ in candidates)
        with self.lock:
            row = self._conn.execute(
                f"""
                SELECT 1
                FROM event_staff
                WHERE event_id = ?
                  AND staff_role = 'organizer'
                  AND account_id IN ({placeholders})
                LIMIT 1
                """,
                (event_id, *candidates),
            ).fetchone()
        return row is not None

    def list_event_posts(self, event_id: str) -> list[dict[str, Any]]:
        with self.lock:
            rows = self._conn.execute(
                """
                SELECT event_id, post_key, post_name, description, assembly_point,
                       lat, lng, maps_query, coordinator_account_id
                FROM event_posts
                WHERE event_id = ?
                ORDER BY post_key
                """,
                (event_id,),
            ).fetchall()
        return [_row_to_event_post(r) for r in rows]

    def get_event_post(self, event_id: str, post_key: str) -> Optional[dict[str, Any]]:
        with self.lock:
            row = self._conn.execute(
                """
                SELECT event_id, post_key, post_name, description, assembly_point,
                       lat, lng, maps_query, coordinator_account_id
                FROM event_posts
                WHERE event_id = ? AND post_key = ?
                """,
                (event_id, post_key),
            ).fetchone()
        return _row_to_event_post(row) if row is not None else None

    def list_shift_posts(self, event_id: str) -> list[tuple[str, str]]:
        with self.lock:
            cols = self._table_columns("shifts")
            where_clauses = ["event_id = ?"]
            if "archived" in cols:
                where_clauses.append("archived = 0")
            where_sql = " AND ".join(where_clauses)
            rows = self._conn.execute(
                f"""
                SELECT post_key, post_name
                FROM shifts
                WHERE {where_sql}
                ORDER BY sort_order, id
                """,
                (event_id,),
            ).fetchall()
        seen: dict[str, str] = {}
        for row in rows:
            pk = str(row["post_key"]).strip()
            if pk and pk not in seen:
                seen[pk] = str(row["post_name"]).strip() or pk
        return list(seen.items())

    def upsert_event_post(
        self,
        *,
        event_id: str,
        post_key: str,
        post_name: str,
        description: Optional[str],
        assembly_point: Optional[str],
        lat: Optional[float],
        lng: Optional[float],
        maps_query: Optional[str],
        coordinator_account_id: Optional[str],
    ) -> dict[str, Any]:
        with self.transaction():
            self._conn.execute(
                """
                INSERT INTO event_posts (
                    event_id, post_key, post_name, description, assembly_point,
                    lat, lng, maps_query, coordinator_account_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(event_id, post_key) DO UPDATE SET
                    post_name = excluded.post_name,
                    description = excluded.description,
                    assembly_point = excluded.assembly_point,
                    lat = excluded.lat,
                    lng = excluded.lng,
                    maps_query = excluded.maps_query,
                    coordinator_account_id = excluded.coordinator_account_id
                """,
                (
                    event_id,
                    post_key,
                    post_name,
                    description,
                    assembly_point,
                    lat,
                    lng,
                    maps_query,
                    coordinator_account_id,
                ),
            )
            row = self._conn.execute(
                """
                SELECT event_id, post_key, post_name, description, assembly_point,
                       lat, lng, maps_query, coordinator_account_id
                FROM event_posts
                WHERE event_id = ? AND post_key = ?
                """,
                (event_id, post_key),
            ).fetchone()
        assert row is not None
        return _row_to_event_post(row)

    def get_account_role_and_name(self, account_id: str) -> Optional[dict[str, Any]]:
        with self.lock:
            row = self._conn.execute(
                """
                SELECT id, role, display_name
                FROM accounts
                WHERE id = ?
                """,
                (account_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "id": str(row["id"]),
            "role": str(row["role"]),
            "display_name": str(row["display_name"]),
        }

    def get_display_names_by_ids(
        self, account_ids: Iterable[str]
    ) -> dict[str, str]:
        ids = tuple(dict.fromkeys(aid for aid in account_ids if aid))
        if not ids:
            return {}
        placeholders = ",".join("?" for _ in ids)
        with self.lock:
            rows = self._conn.execute(
                f"""
                SELECT id, display_name
                FROM accounts
                WHERE id IN ({placeholders})
                """,
                ids,
            ).fetchall()
        return {str(r["id"]): str(r["display_name"]) for r in rows}

    def get_staff_account(self, account_id: str) -> Optional[dict[str, Any]]:
        with self.lock:
            acc_cols = self._table_columns("accounts")
            social_expr = (
                "social_links_json"
                if "social_links_json" in acc_cols
                else "'{}' AS social_links_json"
            )
            row = self._conn.execute(
                f"""
                SELECT id, display_name, role, avatar_url, bio, {social_expr}
                FROM accounts
                WHERE id = ?
                  AND role IN ('admin', 'organizer', 'coordinator')
                """,
                (account_id,),
            ).fetchone()
        return _row_to_staff_account(row) if row is not None else None

    def find_staff_account_by_candidates(
        self, account_ids: Iterable[str]
    ) -> Optional[dict[str, Any]]:
        for candidate in dict.fromkeys(cid for cid in account_ids if cid):
            account = self.get_staff_account(candidate)
            if account is not None:
                return account
        return None

    def update_staff_profile(
        self,
        account_id: str,
        updates: dict[str, Any],
        updated_at: str,
    ) -> Optional[dict[str, Any]]:
        filtered = {
            k: v for k, v in updates.items() if k in _ALLOWED_PROFILE_COLUMNS
        }
        with self.transaction():
            if filtered:
                assignments = [f"{col} = ?" for col in filtered]
                params: list[Any] = list(filtered.values())
                assignments.append("updated_at = ?")
                params.append(updated_at)
                params.append(account_id)
                self._conn.execute(
                    f"""
                    UPDATE accounts
                    SET {", ".join(assignments)}
                    WHERE id = ? AND role IN ('admin', 'organizer', 'coordinator')
                    """,
                    params,
                )
            acc_cols = self._table_columns("accounts")
            social_expr = (
                "social_links_json"
                if "social_links_json" in acc_cols
                else "'{}' AS social_links_json"
            )
            row = self._conn.execute(
                f"""
                SELECT id, display_name, role, avatar_url, bio, {social_expr}
                FROM accounts
                WHERE id = ? AND role IN ('admin', 'organizer', 'coordinator')
                """,
                (account_id,),
            ).fetchone()
        return _row_to_staff_account(row) if row is not None else None

    def list_curated_events(
        self, account_ids: Iterable[str]
    ) -> list[dict[str, Any]]:
        candidates = tuple(dict.fromkeys(cid for cid in account_ids if cid))
        if not candidates:
            return []
        placeholders = ",".join("?" for _ in candidates)
        with self.lock:
            rows = self._conn.execute(
                f"""
                SELECT es.event_id, e.title, e.status, es.staff_role, es.post_key
                FROM event_staff es
                JOIN events e ON e.id = es.event_id
                WHERE es.account_id IN ({placeholders})
                ORDER BY es.event_id, es.staff_role
                """,
                candidates,
            ).fetchall()
        deduped: dict[tuple[str, str], dict[str, Any]] = {}
        for row in rows:
            event_id = str(row["event_id"])
            staff_role = str(row["staff_role"])
            post_key = str(row["post_key"]).strip() if row["post_key"] else None
            key = (event_id, staff_role)
            existing = deduped.get(key)
            if existing is None:
                deduped[key] = {
                    "event_id": event_id,
                    "title": str(row["title"]),
                    "status": str(row["status"]),
                    "staff_role": staff_role,
                    "post_key": post_key or None,
                }
            elif existing["post_key"] is None and post_key:
                existing["post_key"] = post_key
        return list(deduped.values())

    def list_coordinator_post_keys(self, account_ids: Iterable[str]) -> list[str]:
        candidates = tuple(dict.fromkeys(cid for cid in account_ids if cid))
        if not candidates:
            return []
        placeholders = ",".join("?" for _ in candidates)
        with self.lock:
            rows = self._conn.execute(
                f"""
                SELECT DISTINCT post_key
                FROM event_posts
                WHERE coordinator_account_id IN ({placeholders})
                ORDER BY post_key
                """,
                candidates,
            ).fetchall()
        return [str(r["post_key"]) for r in rows if r["post_key"]]
