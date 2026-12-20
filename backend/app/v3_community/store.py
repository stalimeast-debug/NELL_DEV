"""SQLite persistence store for V3 Wave 3 Community (`swap_requests`, `puzzle_completions`).

Shares SQLiteRepository's WAL connection, RLock, and `_transaction()` manager.
Pure Python stdlib — zero FastAPI/Starlette imports.
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import AbstractContextManager
from typing import Any, Iterable, Optional

from app.repositories.event_scope import scope_entity_id
from app.repositories.sqlite_repo import SQLiteRepository
from app.v3_community.errors import SwapRequestExistsError


def _row_to_swap_request(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "event_id": str(row["event_id"]),
        "shift_id": str(row["shift_id"]),
        "out_volunteer_id": str(row["out_volunteer_id"]),
        "reason": str(row["reason"]) if row["reason"] is not None else None,
        "status": str(row["status"]),
        "accepted_by_volunteer_id": (
            str(row["accepted_by_volunteer_id"])
            if row["accepted_by_volunteer_id"] is not None
            else None
        ),
        "event_log_id": int(row["event_log_id"]) if row["event_log_id"] is not None else None,
        "created_at": str(row["created_at"]),
        "resolved_at": str(row["resolved_at"]) if row["resolved_at"] is not None else None,
    }


def _row_to_puzzle_completion(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "account_id": str(row["account_id"]),
        "puzzle_date": str(row["puzzle_date"]),
        "moves_count": int(row["moves_count"]),
        "duration_sec": int(row["duration_sec"]),
        "completed_at": str(row["completed_at"]),
    }


class V3CommunityStore:
    """SQLite store for `swap_requests` and `puzzle_completions`."""

    def __init__(self, repo: SQLiteRepository) -> None:
        self._repo = repo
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

    def _table_columns(self, table: str) -> set[str]:
        rows = self._conn.execute(f"PRAGMA table_info({table})").fetchall()
        return {str(r["name"]) for r in rows}

    def _init_schema(self) -> None:
        with self.transaction():
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS swap_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL,
                    shift_id TEXT NOT NULL,
                    out_volunteer_id TEXT NOT NULL,
                    reason TEXT,
                    status TEXT NOT NULL DEFAULT 'open',
                    accepted_by_volunteer_id TEXT,
                    event_log_id INTEGER,
                    created_at TEXT NOT NULL,
                    resolved_at TEXT
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_swap_requests_event_status "
                "ON swap_requests(event_id, status, created_at DESC)"
            )
            self._conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_swap_requests_open_unique "
                "ON swap_requests(event_id, shift_id, out_volunteer_id) "
                "WHERE status = 'open'"
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS puzzle_completions (
                    account_id TEXT NOT NULL,
                    puzzle_date TEXT NOT NULL,
                    moves_count INTEGER NOT NULL,
                    duration_sec INTEGER NOT NULL,
                    completed_at TEXT NOT NULL,
                    PRIMARY KEY (account_id, puzzle_date)
                )
                """
            )

    # ------------------------------------------------------------------
    # Volunteer resolution (scoped to event_id)
    # ------------------------------------------------------------------

    def resolve_caller_volunteer_in_event(
        self,
        event_id: str,
        *,
        volunteer_id: Optional[str],
        account_ids: Iterable[str],
    ) -> Optional[str]:
        """Resolve caller's volunteer row ID in `event_id`.

        Checks `volunteers.account_id` first, then falls back to `volunteer_id`
        scoped strictly to `event_id`.
        """
        with self.lock:
            vol_cols = self._table_columns("volunteers")
            has_event = "event_id" in vol_cols
            has_acc = "account_id" in vol_cols
            has_arch = "archived" in vol_cols
            arch_clause = " AND archived = 0" if has_arch else ""

            acc_list = [aid for aid in account_ids if aid]
            if has_acc and acc_list:
                placeholders = ",".join("?" for _ in acc_list)
                if has_event:
                    row = self._conn.execute(
                        f"SELECT id FROM volunteers "
                        f"WHERE event_id = ? AND account_id IN ({placeholders}){arch_clause} "
                        f"ORDER BY sort_order ASC, id ASC LIMIT 1",
                        [event_id, *acc_list],
                    ).fetchone()
                else:
                    row = self._conn.execute(
                        f"SELECT id FROM volunteers "
                        f"WHERE account_id IN ({placeholders}){arch_clause} "
                        f"ORDER BY sort_order ASC, id ASC LIMIT 1",
                        acc_list,
                    ).fetchone()
                if row is not None:
                    return str(row["id"])

            if volunteer_id:
                scoped_vid = scope_entity_id(volunteer_id, event_id)
                if has_event:
                    row = self._conn.execute(
                        f"SELECT id FROM volunteers "
                        f"WHERE event_id = ? AND id = ?{arch_clause} LIMIT 1",
                        (event_id, scoped_vid),
                    ).fetchone()
                else:
                    row = self._conn.execute(
                        f"SELECT id FROM volunteers "
                        f"WHERE id = ?{arch_clause} LIMIT 1",
                        (scoped_vid,),
                    ).fetchone()
                if row is not None:
                    return str(row["id"])

            return None

    # ------------------------------------------------------------------
    # Swap Requests CRUD
    # ------------------------------------------------------------------

    def list_open_swap_requests(self, event_id: str) -> list[dict[str, Any]]:
        """List all open swap requests in `event_id` joined with shift & outgoing name (zero PII)."""
        with self.lock:
            shift_cols = self._table_columns("shifts")
            vol_cols = self._table_columns("volunteers")
            where_clauses = ["sr.event_id = ?", "sr.status = 'open'"]
            params: list[Any] = [event_id]

            if "event_id" in shift_cols:
                where_clauses.append("s.event_id = sr.event_id")
            if "event_id" in vol_cols:
                where_clauses.append("v.event_id = sr.event_id")
            if "archived" in shift_cols:
                where_clauses.append("s.archived = 0")
            if "archived" in vol_cols:
                where_clauses.append("v.archived = 0")

            sql = (
                "SELECT "
                "sr.id, sr.event_id, sr.shift_id, sr.out_volunteer_id, "
                "sr.reason, sr.status, sr.created_at, "
                "s.day AS shift_day, s.start_time, s.end_time, s.post_name, "
                "v.full_name AS out_volunteer_name "
                "FROM swap_requests sr "
                "JOIN shifts s ON s.id = sr.shift_id "
                "JOIN volunteers v ON v.id = sr.out_volunteer_id "
                f"WHERE {' AND '.join(where_clauses)} "
                "ORDER BY sr.created_at DESC, sr.id DESC"
            )
            rows = self._conn.execute(sql, params).fetchall()
            return [
                {
                    "id": int(r["id"]),
                    "event_id": str(r["event_id"]),
                    "shift_id": str(r["shift_id"]),
                    "shift_day": str(r["shift_day"]),
                    "start_time": str(r["start_time"]),
                    "end_time": str(r["end_time"]),
                    "post_name": str(r["post_name"]),
                    "out_volunteer_id": str(r["out_volunteer_id"]),
                    "out_volunteer_name": str(r["out_volunteer_name"]),
                    "reason": str(r["reason"]) if r["reason"] is not None else None,
                    "status": str(r["status"]),
                    "created_at": str(r["created_at"]),
                }
                for r in rows
            ]

    def get_swap_request(self, request_id: int) -> Optional[dict[str, Any]]:
        with self.lock:
            row = self._conn.execute(
                "SELECT * FROM swap_requests WHERE id = ?",
                (int(request_id),),
            ).fetchone()
            return _row_to_swap_request(row) if row is not None else None

    def has_open_swap_request(
        self,
        event_id: str,
        shift_id: str,
        out_volunteer_id: str,
    ) -> bool:
        with self.lock:
            row = self._conn.execute(
                "SELECT 1 FROM swap_requests "
                "WHERE event_id = ? AND shift_id = ? AND out_volunteer_id = ? "
                "AND status = 'open' LIMIT 1",
                (event_id, shift_id, out_volunteer_id),
            ).fetchone()
            return row is not None

    def insert_swap_request_in_tx(
        self,
        *,
        event_id: str,
        shift_id: str,
        out_volunteer_id: str,
        reason: Optional[str],
        created_at: str,
    ) -> dict[str, Any]:
        try:
            cursor = self._conn.execute(
                """
                INSERT INTO swap_requests (
                    event_id, shift_id, out_volunteer_id, reason, status, created_at
                ) VALUES (?, ?, ?, ?, 'open', ?)
                """,
                (event_id, shift_id, out_volunteer_id, reason, created_at),
            )
        except sqlite3.IntegrityError as exc:
            raise SwapRequestExistsError(
                f"An open swap request already exists for shift '{shift_id}'.",
                {"event_id": event_id, "shift_id": shift_id},
            ) from exc

        req_id = int(cursor.lastrowid or 0)
        return {
            "id": req_id,
            "event_id": event_id,
            "shift_id": shift_id,
            "out_volunteer_id": out_volunteer_id,
            "reason": reason,
            "status": "open",
            "created_at": created_at,
        }

    def cancel_swap_request_in_tx(
        self,
        request_id: int,
        resolved_at: str,
    ) -> dict[str, Any]:
        self._conn.execute(
            "UPDATE swap_requests SET status = 'cancelled', resolved_at = ? WHERE id = ?",
            (resolved_at, int(request_id)),
        )
        return {
            "id": int(request_id),
            "status": "cancelled",
            "resolved_at": resolved_at,
        }

    def accept_swap_request_in_tx(
        self,
        request_id: int,
        *,
        accepted_by_volunteer_id: str,
        event_log_id: int,
        resolved_at: str,
    ) -> None:
        self._conn.execute(
            """
            UPDATE swap_requests
            SET status = 'accepted',
                accepted_by_volunteer_id = ?,
                event_log_id = ?,
                resolved_at = ?
            WHERE id = ?
            """,
            (accepted_by_volunteer_id, int(event_log_id), resolved_at, int(request_id)),
        )

    # ------------------------------------------------------------------
    # Daily Puzzle Completions
    # ------------------------------------------------------------------

    def get_puzzle_completion(
        self,
        account_id: str,
        puzzle_date: str,
    ) -> Optional[dict[str, Any]]:
        with self.lock:
            row = self._conn.execute(
                "SELECT account_id, puzzle_date, moves_count, duration_sec, completed_at "
                "FROM puzzle_completions "
                "WHERE account_id = ? AND puzzle_date = ?",
                (account_id, puzzle_date),
            ).fetchone()
            return _row_to_puzzle_completion(row) if row is not None else None

    def upsert_puzzle_completion(
        self,
        *,
        account_id: str,
        puzzle_date: str,
        moves_count: int,
        duration_sec: int,
        completed_at: str,
    ) -> dict[str, Any]:
        with self.transaction():
            self._conn.execute(
                """
                INSERT INTO puzzle_completions (
                    account_id, puzzle_date, moves_count, duration_sec, completed_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(account_id, puzzle_date) DO UPDATE SET
                    moves_count = MIN(puzzle_completions.moves_count, excluded.moves_count),
                    duration_sec = MIN(puzzle_completions.duration_sec, excluded.duration_sec)
                """,
                (account_id, puzzle_date, int(moves_count), int(duration_sec), completed_at),
            )
            row = self._conn.execute(
                "SELECT account_id, puzzle_date, moves_count, duration_sec, completed_at "
                "FROM puzzle_completions "
                "WHERE account_id = ? AND puzzle_date = ?",
                (account_id, puzzle_date),
            ).fetchone()
            assert row is not None
            return _row_to_puzzle_completion(row)
