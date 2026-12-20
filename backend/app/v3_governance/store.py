"""SQLite persistence store for V3 Wave 2 Governance (`charter_documents`, `complaints`).

Shares SQLiteRepository's WAL connection, RLock, and `_transaction()` context manager.
Pure Python stdlib — zero FastAPI/Starlette imports.
"""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
import threading
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from typing import Any, Iterable, Optional

from app.repositories.sqlite_repo import SQLiteRepository
from app.v3_maps_profiles.social_links import parse_social_links_json

DEFAULT_CHARTER_ID = "default"
DEFAULT_CHARTER_TITLE = "Volunteer Platform Code of Conduct"
DEFAULT_CHARTER_CONTENT_MD = (
    "## Volunteer Platform Code of Conduct\n\n"
    "1. **Respect and inclusion.** Treat every volunteer, coordinator, organizer, and guest "
    "with dignity regardless of background or experience level.\n"
    "2. **Safety first.** Follow venue briefings, report hazards immediately, and never pressure "
    "anyone to perform unsafe tasks.\n"
    "3. **Fairness and privacy.** Never share personal contact details (email, phone, age) outside "
    "authorized event operations. Shift decisions must remain transparent and fair.\n"
    "4. **Accountability.** Anyone may submit an anonymous complaint regarding conduct, fairness, "
    "safety, or abuse of power. Complaints targeting administrators are append-only and cannot be "
    "viewed or moderated by the targeted administrator.\n"
)

_DEMO_STAFF_ALIAS_MAP: dict[str, str] = {
    "organizer": "acc_demo_organizer",
    "coordinator": "acc_demo_coordinator",
    "admin": "acc_demo_admin",
}

_DEMO_STAFF_FALLBACK_NAMES: dict[str, str] = {
    "organizer": "Event Organizer",
    "acc_demo_organizer": "Event Organizer",
    "coordinator": "Shift Coordinator",
    "acc_demo_coordinator": "Shift Coordinator",
    "admin": "Platform Admin",
    "acc_demo_admin": "Platform Admin",
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_charter(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "version": int(row["version"]),
        "title": str(row["title"]),
        "content_md": str(row["content_md"]),
        "updated_by_account_id": (
            str(row["updated_by_account_id"])
            if row["updated_by_account_id"] is not None
            else None
        ),
        "updated_at": str(row["updated_at"]),
    }


def _row_to_complaint(row: sqlite3.Row) -> dict[str, Any]:
    """Serialize a complaint row; strictly NEVER includes `reporter_hash`."""
    return {
        "id": int(row["id"]),
        "event_id": str(row["event_id"]) if row["event_id"] is not None else None,
        "target_role": str(row["target_role"]),
        "target_account_id": str(row["target_account_id"]),
        "target_display_name": (
            str(row["target_display_name"])
            if row["target_display_name"] is not None
            else None
        ),
        "category": str(row["category"]),
        "body": str(row["body"]),
        "is_append_only": bool(int(row["is_append_only"])),
        "status": str(row["status"]),
        "resolution_note": (
            str(row["resolution_note"])
            if row["resolution_note"] is not None
            else None
        ),
        "reviewed_by_account_id": (
            str(row["reviewed_by_account_id"])
            if row["reviewed_by_account_id"] is not None
            else None
        ),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


class V3GovernanceStore:
    """SQLite store for Charter, Anonymous Complaints, Dossier, and Certificate reads."""

    def __init__(self, repo: SQLiteRepository) -> None:
        self._repo = repo
        self._reporter_salt = secrets.token_hex(32)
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

    def hash_reporter(self, caller_key: str) -> str:
        """Compute one-way salted SHA-256 reporter hash for anti-spam (never returned)."""
        payload = f"{self._reporter_salt}:{caller_key}".encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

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

    def _init_schema(self) -> None:
        now = _utc_now_iso()
        with self.transaction():
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS charter_documents (
                    id TEXT PRIMARY KEY NOT NULL,
                    version INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    content_md TEXT NOT NULL,
                    updated_by_account_id TEXT,
                    updated_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                INSERT OR IGNORE INTO charter_documents (
                    id, version, title, content_md, updated_by_account_id, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    DEFAULT_CHARTER_ID,
                    1,
                    DEFAULT_CHARTER_TITLE,
                    DEFAULT_CHARTER_CONTENT_MD,
                    None,
                    now,
                ),
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS complaints (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT,
                    target_role TEXT NOT NULL,
                    target_account_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    body TEXT NOT NULL,
                    reporter_hash TEXT NOT NULL,
                    is_append_only INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'open',
                    resolution_note TEXT,
                    reviewed_by_account_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_complaints_status_created "
                "ON complaints(status, created_at DESC)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_complaints_target_account "
                "ON complaints(target_account_id)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_complaints_target_role "
                "ON complaints(target_role)"
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS volunteer_social_links (
                    volunteer_id TEXT PRIMARY KEY,
                    social_links_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS volunteer_skills (
                    volunteer_id TEXT NOT NULL,
                    skill_key TEXT NOT NULL,
                    label TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (volunteer_id, skill_key)
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_volunteer_skills_key "
                "ON volunteer_skills(skill_key)"
            )

    # ------------------------------------------------------------------
    # Charter
    # ------------------------------------------------------------------

    def get_charter(self, doc_id: str = DEFAULT_CHARTER_ID) -> dict[str, Any]:
        with self.lock:
            row = self._conn.execute(
                "SELECT id, version, title, content_md, updated_by_account_id, updated_at "
                "FROM charter_documents WHERE id = ?",
                (doc_id,),
            ).fetchone()
            if row is not None:
                return _row_to_charter(row)
            now = _utc_now_iso()
            with self.transaction():
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO charter_documents (
                        id, version, title, content_md, updated_by_account_id, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        doc_id,
                        1,
                        DEFAULT_CHARTER_TITLE,
                        DEFAULT_CHARTER_CONTENT_MD,
                        None,
                        now,
                    ),
                )
            row = self._conn.execute(
                "SELECT id, version, title, content_md, updated_by_account_id, updated_at "
                "FROM charter_documents WHERE id = ?",
                (doc_id,),
            ).fetchone()
            assert row is not None
            return _row_to_charter(row)

    def update_charter_in_tx(
        self,
        *,
        title: str,
        content_md: str,
        updated_by_account_id: Optional[str],
        doc_id: str = DEFAULT_CHARTER_ID,
    ) -> dict[str, Any]:
        now = _utc_now_iso()
        existing = self._conn.execute(
            "SELECT version FROM charter_documents WHERE id = ?",
            (doc_id,),
        ).fetchone()
        if existing is None:
            self._conn.execute(
                """
                INSERT INTO charter_documents (
                    id, version, title, content_md, updated_by_account_id, updated_at
                ) VALUES (?, 1, ?, ?, ?, ?)
                """,
                (doc_id, title, content_md, updated_by_account_id, now),
            )
        else:
            self._conn.execute(
                """
                UPDATE charter_documents
                SET version = version + 1,
                    title = ?,
                    content_md = ?,
                    updated_by_account_id = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (title, content_md, updated_by_account_id, now, doc_id),
            )
        row = self._conn.execute(
            "SELECT id, version, title, content_md, updated_by_account_id, updated_at "
            "FROM charter_documents WHERE id = ?",
            (doc_id,),
        ).fetchone()
        assert row is not None
        return _row_to_charter(row)

    # ------------------------------------------------------------------
    # Events, Staff & Non-PII Account Lookups
    # ------------------------------------------------------------------

    def event_exists(self, event_id: str) -> bool:
        with self.lock:
            if not self._table_exists("events"):
                return False
            row = self._conn.execute(
                "SELECT 1 FROM events WHERE id = ?",
                (event_id,),
            ).fetchone()
            return row is not None

    def get_event(self, event_id: str) -> Optional[dict[str, Any]]:
        with self.lock:
            if not self._table_exists("events"):
                return None
            row = self._conn.execute(
                "SELECT id, title, start_date, end_date, status FROM events WHERE id = ?",
                (event_id,),
            ).fetchone()
            if row is None:
                return None
            return {
                "id": str(row["id"]),
                "title": str(row["title"]),
                "start_date": str(row["start_date"]) if row["start_date"] is not None else None,
                "end_date": str(row["end_date"]) if row["end_date"] is not None else None,
                "status": str(row["status"]),
            }

    def get_account_public(self, account_id: str) -> Optional[dict[str, Any]]:
        """Read non-PII account fields ONLY (never reads password_hash, email, or phone)."""
        with self.lock:
            if not self._table_exists("accounts"):
                return None
            row = self._conn.execute(
                "SELECT id, username, role, status, display_name, avatar_url, experience_tier "
                "FROM accounts WHERE id = ?",
                (account_id,),
            ).fetchone()
            if row is None:
                return None
            return {
                "id": str(row["id"]),
                "username": str(row["username"]),
                "role": str(row["role"]),
                "status": str(row["status"]),
                "display_name": str(row["display_name"]),
                "avatar_url": str(row["avatar_url"]) if row["avatar_url"] is not None else None,
                "experience_tier": str(row["experience_tier"]),
            }

    def is_event_organizer(self, event_id: str, account_ids: Iterable[str]) -> bool:
        candidates = [cid for cid in account_ids if cid]
        if not candidates:
            return False
        with self.lock:
            if not self._table_exists("event_staff"):
                return False
            placeholders = ",".join("?" for _ in candidates)
            row = self._conn.execute(
                f"SELECT 1 FROM event_staff "
                f"WHERE event_id = ? AND staff_role = 'organizer' "
                f"AND account_id IN ({placeholders}) LIMIT 1",
                [event_id, *candidates],
            ).fetchone()
            return row is not None

    def list_active_admin_targets(self, exclude_ids: set[str]) -> list[dict[str, Any]]:
        with self.lock:
            if not self._table_exists("accounts"):
                return []
            rows = self._conn.execute(
                "SELECT id, display_name FROM accounts "
                "WHERE role = 'admin' AND status = 'active' "
                "ORDER BY display_name ASC, id ASC"
            ).fetchall()
            items: list[dict[str, Any]] = []
            for r in rows:
                acc_id = str(r["id"])
                if acc_id in exclude_ids:
                    continue
                items.append(
                    {
                        "account_id": acc_id,
                        "display_name": str(r["display_name"]),
                        "role": "admin",
                        "event_id": None,
                    }
                )
            return items

    def list_staff_targets(
        self,
        *,
        event_id: Optional[str],
        exclude_ids: set[str],
    ) -> list[dict[str, Any]]:
        with self.lock:
            if not self._table_exists("event_staff"):
                return []
            if event_id:
                rows = self._conn.execute(
                    "SELECT event_id, account_id, staff_role FROM event_staff "
                    "WHERE event_id = ? AND staff_role IN ('organizer', 'coordinator') "
                    "ORDER BY staff_role ASC, account_id ASC",
                    (event_id,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT event_id, account_id, staff_role FROM event_staff "
                    "WHERE staff_role IN ('organizer', 'coordinator') "
                    "ORDER BY event_id ASC, staff_role ASC, account_id ASC"
                ).fetchall()

            accounts_by_id: dict[str, dict[str, Any]] = {}
            if self._table_exists("accounts"):
                acc_rows = self._conn.execute(
                    "SELECT id, display_name, role, status FROM accounts"
                ).fetchall()
                for ar in acc_rows:
                    accounts_by_id[str(ar["id"])] = {
                        "display_name": str(ar["display_name"]),
                        "role": str(ar["role"]),
                        "status": str(ar["status"]),
                    }

            seen: set[tuple[str, str, str]] = set()
            items: list[dict[str, Any]] = []
            for r in rows:
                raw_acc_id = str(r["account_id"])
                staff_role = str(r["staff_role"])
                row_event_id = str(r["event_id"])
                resolved_id = raw_acc_id
                if resolved_id not in accounts_by_id:
                    alias = _DEMO_STAFF_ALIAS_MAP.get(raw_acc_id)
                    if alias and alias in accounts_by_id:
                        resolved_id = alias
                if resolved_id in exclude_ids or raw_acc_id in exclude_ids:
                    continue
                acc_info = accounts_by_id.get(resolved_id)
                if acc_info is not None and acc_info["status"] != "active":
                    continue
                if acc_info is not None and acc_info["role"] != staff_role:
                    continue
                dedupe_key = (resolved_id, staff_role, row_event_id)
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                display_name = (
                    acc_info["display_name"]
                    if acc_info is not None
                    else _DEMO_STAFF_FALLBACK_NAMES.get(raw_acc_id, resolved_id)
                )
                items.append(
                    {
                        "account_id": resolved_id,
                        "display_name": display_name,
                        "role": staff_role,
                        "event_id": row_event_id,
                    }
                )
            return items

    # ------------------------------------------------------------------
    # Complaints (strictly zero reporter_hash exposure)
    # ------------------------------------------------------------------

    def insert_complaint_in_tx(
        self,
        *,
        event_id: Optional[str],
        target_role: str,
        target_account_id: str,
        category: str,
        body: str,
        reporter_hash: str,
        is_append_only: bool,
    ) -> dict[str, Any]:
        now = _utc_now_iso()
        cur = self._conn.execute(
            """
            INSERT INTO complaints (
                event_id, target_role, target_account_id, category, body,
                reporter_hash, is_append_only, status, resolution_note,
                reviewed_by_account_id, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'open', NULL, NULL, ?, ?)
            """,
            (
                event_id,
                target_role,
                target_account_id,
                category,
                body,
                reporter_hash,
                1 if is_append_only else 0,
                now,
                now,
            ),
        )
        complaint_id = int(cur.lastrowid)
        return {
            "id": complaint_id,
            "complaint_id": complaint_id,
            "status": "open",
            "is_append_only": bool(is_append_only),
            "created_at": now,
        }

    def get_complaint(self, complaint_id: int) -> Optional[dict[str, Any]]:
        with self.lock:
            has_accounts = self._table_exists("accounts")
            if has_accounts:
                row = self._conn.execute(
                    """
                    SELECT c.id, c.event_id, c.target_role, c.target_account_id,
                           a.display_name AS target_display_name,
                           c.category, c.body, c.is_append_only, c.status,
                           c.resolution_note, c.reviewed_by_account_id,
                           c.created_at, c.updated_at
                    FROM complaints c
                    LEFT JOIN accounts a ON a.id = c.target_account_id
                    WHERE c.id = ?
                    """,
                    (complaint_id,),
                ).fetchone()
            else:
                row = self._conn.execute(
                    """
                    SELECT id, event_id, target_role, target_account_id,
                           NULL AS target_display_name,
                           category, body, is_append_only, status,
                           resolution_note, reviewed_by_account_id,
                           created_at, updated_at
                    FROM complaints
                    WHERE id = ?
                    """,
                    (complaint_id,),
                ).fetchone()
            return _row_to_complaint(row) if row is not None else None

    def list_complaints(
        self,
        *,
        exclude_target_ids: Iterable[str],
        status: Optional[str] = None,
        target_role: Optional[str] = None,
        event_id: Optional[str] = None,
        limit: int = 100,
    ) -> tuple[int, list[dict[str, Any]]]:
        where: list[str] = []
        params: list[Any] = []

        excluded = [eid for eid in exclude_target_ids if eid]
        if excluded:
            ph = ",".join("?" for _ in excluded)
            where.append(f"c.target_account_id NOT IN ({ph})")
            params.extend(excluded)
        if status:
            where.append("c.status = ?")
            params.append(status)
        if target_role:
            where.append("c.target_role = ?")
            params.append(target_role)
        if event_id:
            where.append("c.event_id = ?")
            params.append(event_id)

        where_sql = f" WHERE {' AND '.join(where)}" if where else ""
        with self.lock:
            total = int(
                self._conn.execute(
                    f"SELECT COUNT(*) FROM complaints c{where_sql}",
                    params,
                ).fetchone()[0]
            )
            has_accounts = self._table_exists("accounts")
            if has_accounts:
                sql = (
                    "SELECT c.id, c.event_id, c.target_role, c.target_account_id, "
                    "a.display_name AS target_display_name, "
                    "c.category, c.body, c.is_append_only, c.status, "
                    "c.resolution_note, c.reviewed_by_account_id, "
                    "c.created_at, c.updated_at "
                    "FROM complaints c "
                    "LEFT JOIN accounts a ON a.id = c.target_account_id"
                    f"{where_sql} ORDER BY c.created_at DESC, c.id DESC LIMIT ?"
                )
            else:
                sql = (
                    "SELECT c.id, c.event_id, c.target_role, c.target_account_id, "
                    "NULL AS target_display_name, "
                    "c.category, c.body, c.is_append_only, c.status, "
                    "c.resolution_note, c.reviewed_by_account_id, "
                    "c.created_at, c.updated_at "
                    f"FROM complaints c{where_sql} "
                    "ORDER BY c.created_at DESC, c.id DESC LIMIT ?"
                )
            rows = self._conn.execute(sql, [*params, int(limit)]).fetchall()
            return total, [_row_to_complaint(r) for r in rows]

    def update_complaint_in_tx(
        self,
        complaint_id: int,
        *,
        status: str,
        update_resolution_note: bool,
        resolution_note: Optional[str],
        reviewed_by_account_id: Optional[str],
    ) -> dict[str, Any]:
        """Update moderation fields ONLY; never alters body, target, or is_append_only."""
        now = _utc_now_iso()
        if update_resolution_note:
            self._conn.execute(
                """
                UPDATE complaints
                SET status = ?,
                    resolution_note = ?,
                    reviewed_by_account_id = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (status, resolution_note, reviewed_by_account_id, now, complaint_id),
            )
        else:
            self._conn.execute(
                """
                UPDATE complaints
                SET status = ?,
                    reviewed_by_account_id = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (status, reviewed_by_account_id, now, complaint_id),
            )
        updated = self.get_complaint(complaint_id)
        assert updated is not None
        return updated

    # ------------------------------------------------------------------
    # Volunteer Account-Link Enrichment (Wave 1 carryover)
    # ------------------------------------------------------------------

    def get_volunteer_account_links(
        self,
        event_id: str,
    ) -> dict[str, tuple[Optional[str], str]]:
        with self.lock:
            vol_cols = self._table_columns("volunteers")
            if "account_id" not in vol_cols or "account_link_status" not in vol_cols:
                return {}
            if "event_id" in vol_cols:
                rows = self._conn.execute(
                    "SELECT id, account_id, account_link_status FROM volunteers WHERE event_id = ?",
                    (event_id,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT id, account_id, account_link_status FROM volunteers"
                ).fetchall()
            result: dict[str, tuple[Optional[str], str]] = {}
            for r in rows:
                acc_id = str(r["account_id"]) if r["account_id"] is not None else None
                status = str(r["account_link_status"] or ("linked" if acc_id else "unlinked"))
                result[str(r["id"])] = (acc_id, status)
            return result

    # ------------------------------------------------------------------
    # Defensive Opted-in Trainings Read (decoupled from feat/v3-w2-trainings-reminders)
    # ------------------------------------------------------------------

    def list_opted_in_trainings(self, account_id: str) -> list[dict[str, str]]:
        with self.lock:
            if not (
                self._table_exists("trainings")
                and self._table_exists("training_completions")
            ):
                return []
            rows = self._conn.execute(
                """
                SELECT tc.training_id, t.title, t.category, tc.completed_at
                FROM training_completions tc
                JOIN trainings t ON t.id = tc.training_id
                WHERE tc.account_id = ? AND tc.show_badge = 1
                ORDER BY tc.completed_at DESC, tc.id DESC
                """,
                (account_id,),
            ).fetchall()
            return [
                {
                    "training_id": str(r["training_id"]),
                    "title": str(r["title"]),
                    "category": str(r["category"]),
                    "completed_at": str(r["completed_at"]),
                }
                for r in rows
            ]

    # ------------------------------------------------------------------
    # Dossier & Certificate Queries
    # ------------------------------------------------------------------

    def _volunteer_select_sql(self) -> str:
        vol_cols = self._table_columns("volunteers")
        acc_expr = "account_id" if "account_id" in vol_cols else "NULL AS account_id"
        link_expr = (
            "account_link_status"
            if "account_link_status" in vol_cols
            else "'unlinked' AS account_link_status"
        )
        arch_expr = "archived" if "archived" in vol_cols else "0 AS archived"
        return (
            f"SELECT id, event_id, full_name, preferred_post, notes_json, "
            f"pii_present, pii_email, pii_all_emails_json, pii_phone, pii_age, "
            f"{acc_expr}, {link_expr}, {arch_expr} FROM volunteers"
        )

    @staticmethod
    def _row_to_vol_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": str(row["id"]),
            "event_id": str(row["event_id"]),
            "full_name": str(row["full_name"]),
            "preferred_post": (
                str(row["preferred_post"])
                if row["preferred_post"] is not None
                else None
            ),
            "notes_json": str(row["notes_json"] or "[]"),
            "pii_present": int(row["pii_present"] or 0),
            "pii_email": str(row["pii_email"]) if row["pii_email"] is not None else None,
            "pii_all_emails_json": str(row["pii_all_emails_json"] or "[]"),
            "pii_phone": str(row["pii_phone"]) if row["pii_phone"] is not None else None,
            "pii_age": int(row["pii_age"]) if row["pii_age"] is not None else None,
            "account_id": str(row["account_id"]) if row["account_id"] is not None else None,
            "account_link_status": str(row["account_link_status"] or "unlinked"),
            "archived": int(row["archived"] or 0),
        }

    def get_volunteer_row(
        self,
        volunteer_id: str,
        *,
        event_id: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        with self.lock:
            base = self._volunteer_select_sql()
            if event_id is not None:
                row = self._conn.execute(
                    f"{base} WHERE id = ? AND event_id = ?",
                    (volunteer_id, event_id),
                ).fetchone()
            else:
                row = self._conn.execute(
                    f"{base} WHERE id = ?",
                    (volunteer_id,),
                ).fetchone()
            return self._row_to_vol_dict(row) if row is not None else None

    def find_volunteer_for_caller(
        self,
        event_id: str,
        *,
        volunteer_id: Optional[str],
        account_ids: Iterable[str],
    ) -> Optional[dict[str, Any]]:
        acc_list = [aid for aid in account_ids if aid]
        with self.lock:
            vol_cols = self._table_columns("volunteers")
            has_acc = "account_id" in vol_cols
            has_arch = "archived" in vol_cols
            arch_order = "archived ASC, " if has_arch else ""
            base = self._volunteer_select_sql()

            # 1. Exact volunteer_id in active event_id
            if volunteer_id:
                row = self._conn.execute(
                    f"{base} WHERE id = ? AND event_id = ? LIMIT 1",
                    (volunteer_id, event_id),
                ).fetchone()
                if row is not None:
                    return self._row_to_vol_dict(row)

            # 2. Linked by account_id in active event_id
            if has_acc and acc_list:
                ph = ",".join("?" for _ in acc_list)
                row = self._conn.execute(
                    f"{base} WHERE event_id = ? AND account_id IN ({ph}) "
                    f"ORDER BY {arch_order}sort_order ASC, id ASC LIMIT 1",
                    [event_id, *acc_list],
                ).fetchone()
                if row is not None:
                    return self._row_to_vol_dict(row)

            # 3. Fallback: exact volunteer_id across events
            if volunteer_id:
                row = self._conn.execute(
                    f"{base} WHERE id = ? LIMIT 1",
                    (volunteer_id,),
                ).fetchone()
                if row is not None:
                    return self._row_to_vol_dict(row)

            # 4. Fallback: linked account_id across any event
            if has_acc and acc_list:
                ph = ",".join("?" for _ in acc_list)
                row = self._conn.execute(
                    f"{base} WHERE account_id IN ({ph}) "
                    f"ORDER BY {arch_order}event_id ASC, id ASC LIMIT 1",
                    acc_list,
                ).fetchone()
                if row is not None:
                    return self._row_to_vol_dict(row)

            return None

    def list_volunteers_by_account_id(self, account_id: str) -> list[dict[str, Any]]:
        with self.lock:
            vol_cols = self._table_columns("volunteers")
            if "account_id" not in vol_cols:
                return []
            base = self._volunteer_select_sql()
            rows = self._conn.execute(
                f"{base} WHERE account_id = ? ORDER BY event_id ASC, id ASC",
                (account_id,),
            ).fetchall()
            return [self._row_to_vol_dict(r) for r in rows]

    def list_volunteers_by_account_ids(
        self,
        account_ids: Iterable[str],
    ) -> list[dict[str, Any]]:
        acc_list = [aid for aid in account_ids if aid]
        if not acc_list:
            return []
        with self.lock:
            vol_cols = self._table_columns("volunteers")
            if "account_id" not in vol_cols:
                return []
            ph = ",".join("?" for _ in acc_list)
            base = self._volunteer_select_sql()
            rows = self._conn.execute(
                f"{base} WHERE account_id IN ({ph}) ORDER BY event_id ASC, id ASC",
                acc_list,
            ).fetchall()
            return [self._row_to_vol_dict(r) for r in rows]

    def list_verified_assignments_for_volunteers(
        self,
        volunteer_ids: list[str],
    ) -> list[dict[str, Any]]:
        if not volunteer_ids:
            return []
        with self.lock:
            ph = ",".join("?" for _ in volunteer_ids)
            has_events = self._table_exists("events")
            if has_events:
                rows = self._conn.execute(
                    f"""
                    SELECT a.shift_id, a.volunteer_id, a.event_id,
                           a.checkin_status, a.worked_hours,
                           e.title AS event_title, e.start_date, e.end_date
                    FROM assignments a
                    LEFT JOIN events e ON e.id = a.event_id
                    WHERE a.volunteer_id IN ({ph})
                      AND a.checkin_status IN ('present', 'late')
                    ORDER BY COALESCE(e.start_date, '9999-12-31') ASC, a.event_id ASC, a.shift_id ASC
                    """,
                    volunteer_ids,
                ).fetchall()
            else:
                rows = self._conn.execute(
                    f"""
                    SELECT a.shift_id, a.volunteer_id, a.event_id,
                           a.checkin_status, a.worked_hours,
                           a.event_id AS event_title, NULL AS start_date, NULL AS end_date
                    FROM assignments a
                    WHERE a.volunteer_id IN ({ph})
                      AND a.checkin_status IN ('present', 'late')
                    ORDER BY a.event_id ASC, a.shift_id ASC
                    """,
                    volunteer_ids,
                ).fetchall()
            return [
                {
                    "shift_id": str(r["shift_id"]),
                    "volunteer_id": str(r["volunteer_id"]),
                    "event_id": str(r["event_id"]),
                    "checkin_status": str(r["checkin_status"]),
                    "worked_hours": float(r["worked_hours"] or 0.0),
                    "event_title": (
                        str(r["event_title"])
                        if r["event_title"] is not None
                        else str(r["event_id"])
                    ),
                    "start_date": str(r["start_date"]) if r["start_date"] is not None else None,
                    "end_date": str(r["end_date"]) if r["end_date"] is not None else None,
                }
                for r in rows
            ]

    def list_shifts_for_volunteer_in_event(
        self,
        volunteer_id: str,
        event_id: str,
    ) -> list[dict[str, Any]]:
        with self.lock:
            rows = self._conn.execute(
                """
                SELECT a.shift_id, s.day, s.start_time, s.end_time,
                       s.post_name, a.checkin_status, a.worked_hours
                FROM assignments a
                JOIN shifts s ON s.id = a.shift_id
                WHERE a.volunteer_id = ? AND s.event_id = ?
                ORDER BY s.day_order ASC, s.start_time ASC, a.shift_id ASC
                """,
                (volunteer_id, event_id),
            ).fetchall()
            return [
                {
                    "shift_id": str(r["shift_id"]),
                    "day": str(r["day"]),
                    "start_time": str(r["start_time"]),
                    "end_time": str(r["end_time"]),
                    "post_name": str(r["post_name"]),
                    "checkin_status": str(r["checkin_status"]),
                    "worked_hours": round(float(r["worked_hours"] or 0.0), 2),
                }
                for r in rows
            ]

    # ------------------------------------------------------------------
    # Volunteer Private Social Links
    # ------------------------------------------------------------------

    def get_volunteer_social_links(
        self, volunteer_id: str
    ) -> Optional[dict[str, str]]:
        with self.lock:
            row = self._conn.execute(
                "SELECT social_links_json FROM volunteer_social_links "
                "WHERE volunteer_id = ?",
                (volunteer_id,),
            ).fetchone()
        if row is None:
            return None
        return parse_social_links_json(row["social_links_json"])

    def upsert_volunteer_social_links_in_tx(
        self, volunteer_id: str, social_links_json: str
    ) -> dict[str, str]:
        now = _utc_now_iso()
        self._conn.execute(
            """
            INSERT INTO volunteer_social_links (volunteer_id, social_links_json, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(volunteer_id) DO UPDATE SET
                social_links_json = excluded.social_links_json,
                updated_at = excluded.updated_at
            """,
            (volunteer_id, social_links_json, now),
        )
        return parse_social_links_json(social_links_json)

    def get_account_social_links(self, account_id: str) -> dict[str, str]:
        with self.lock:
            if not self._table_exists("accounts"):
                return {}
            cols = self._table_columns("accounts")
            if "social_links_json" not in cols:
                return {}
            row = self._conn.execute(
                "SELECT social_links_json FROM accounts WHERE id = ?",
                (account_id,),
            ).fetchone()
        if row is None:
            return {}
        return parse_social_links_json(row["social_links_json"])

    # ------------------------------------------------------------------
    # Volunteer Skills (V5 Stretch)
    # ------------------------------------------------------------------

    def replace_volunteer_skills_in_tx(
        self,
        volunteer_id: str,
        skills: list[tuple[str, str]],
        updated_at: str,
    ) -> None:
        self._conn.execute(
            "DELETE FROM volunteer_skills WHERE volunteer_id = ?",
            (volunteer_id,),
        )
        if skills:
            self._conn.executemany(
                """
                INSERT INTO volunteer_skills (volunteer_id, skill_key, label, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (volunteer_id, skill_key, label, updated_at)
                    for skill_key, label in skills
                ],
            )

    def get_volunteer_skills_map(
        self,
        volunteer_ids: list[str],
    ) -> dict[str, list[str]]:
        unique_ids = [vid for vid in dict.fromkeys(volunteer_ids) if vid]
        if not unique_ids:
            return {}
        with self.lock:
            if not self._table_exists("volunteer_skills"):
                return {}
            placeholders = ",".join("?" for _ in unique_ids)
            rows = self._conn.execute(
                f"SELECT volunteer_id, label FROM volunteer_skills "
                f"WHERE volunteer_id IN ({placeholders}) "
                f"ORDER BY label COLLATE NOCASE ASC, label ASC, skill_key ASC",
                unique_ids,
            ).fetchall()
            grouped: dict[str, list[str]] = {}
            seen_per_vol: dict[str, set[str]] = {}
            for r in rows:
                vid = str(r["volunteer_id"])
                label = str(r["label"])
                seen = seen_per_vol.setdefault(vid, set())
                if label in seen:
                    continue
                seen.add(label)
                grouped.setdefault(vid, []).append(label)
            return grouped

    def get_volunteer_skills(self, volunteer_id: str) -> list[str]:
        if not volunteer_id:
            return []
        return self.get_volunteer_skills_map([volunteer_id]).get(volunteer_id, [])
