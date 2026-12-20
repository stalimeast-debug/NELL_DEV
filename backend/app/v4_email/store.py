"""SQLite persistence store for V4 `email_outbox` (zero FastAPI/Starlette imports).

Shares SQLiteRepository's WAL connection, RLock, and `_transaction()` context manager.
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from typing import Any, Optional

from app.repositories.sqlite_repo import SQLiteRepository


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_email(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "event_id": str(row["event_id"]) if row["event_id"] is not None else None,
        "recipient_email": str(row["recipient_email"]),
        "recipient_name": str(row["recipient_name"] or ""),
        "category": str(row["category"]),
        "subject": str(row["subject"]),
        "body": str(row["body"]),
        "status": str(row["status"]),
        "error_message": str(row["error_message"]) if row["error_message"] is not None else None,
        "created_at": str(row["created_at"]),
        "sent_at": str(row["sent_at"]) if row["sent_at"] is not None else None,
    }


class V4EmailStore:
    """SQLite store for `email_outbox` audit and delivery tracking."""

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

    def _init_schema(self) -> None:
        with self.transaction():
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS email_outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT,
                    recipient_email TEXT NOT NULL,
                    recipient_name TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    body TEXT NOT NULL,
                    status TEXT NOT NULL,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    sent_at TEXT
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_email_outbox_status_created "
                "ON email_outbox(status, created_at DESC)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_email_outbox_event_cat "
                "ON email_outbox(event_id, category)"
            )

    def insert_email(
        self,
        *,
        event_id: Optional[str],
        recipient_email: str,
        recipient_name: str,
        category: str,
        subject: str,
        body: str,
        status: str,
        error_message: Optional[str] = None,
        sent_at: Optional[str] = None,
    ) -> dict[str, Any]:
        created_at = _utc_now_iso()
        with self.transaction():
            cur = self._conn.execute(
                """
                INSERT INTO email_outbox (
                    event_id, recipient_email, recipient_name, category,
                    subject, body, status, error_message, created_at, sent_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    recipient_email,
                    recipient_name,
                    category,
                    subject,
                    body,
                    status,
                    error_message,
                    created_at,
                    sent_at,
                ),
            )
            row_id = int(cur.lastrowid)
            row = self._conn.execute(
                "SELECT * FROM email_outbox WHERE id = ?",
                (row_id,),
            ).fetchone()
            assert row is not None
            return _row_to_email(row)

    def get_email(self, email_id: int) -> Optional[dict[str, Any]]:
        with self.lock:
            row = self._conn.execute(
                "SELECT * FROM email_outbox WHERE id = ?",
                (email_id,),
            ).fetchone()
            return _row_to_email(row) if row is not None else None

    def list_emails(
        self,
        *,
        status: Optional[str] = None,
        category: Optional[str] = None,
        event_id: Optional[str] = None,
        limit: int = 50,
    ) -> tuple[int, list[dict[str, Any]]]:
        where: list[str] = []
        params: list[Any] = []
        if status:
            where.append("status = ?")
            params.append(status.strip())
        if category:
            where.append("category = ?")
            params.append(category.strip())
        if event_id:
            where.append("event_id = ?")
            params.append(event_id.strip())
        where_sql = f" WHERE {' AND '.join(where)}" if where else ""
        clamped_limit = max(1, min(int(limit), 200))

        with self.lock:
            total = int(
                self._conn.execute(
                    f"SELECT COUNT(*) FROM email_outbox{where_sql}",
                    params,
                ).fetchone()[0]
            )
            rows = self._conn.execute(
                f"SELECT * FROM email_outbox{where_sql} ORDER BY id DESC LIMIT ?",
                [*params, clamped_limit],
            ).fetchall()
            return total, [_row_to_email(r) for r in rows]

    def update_email_delivery(
        self,
        email_id: int,
        *,
        status: str,
        error_message: Optional[str],
        sent_at: Optional[str],
    ) -> Optional[dict[str, Any]]:
        with self.transaction():
            cur = self._conn.execute(
                """
                UPDATE email_outbox
                SET status = ?, error_message = ?, sent_at = ?
                WHERE id = ?
                """,
                (status, error_message, sent_at, email_id),
            )
            if cur.rowcount == 0:
                return None
            row = self._conn.execute(
                "SELECT * FROM email_outbox WHERE id = ?",
                (email_id,),
            ).fetchone()
            return _row_to_email(row) if row is not None else None
