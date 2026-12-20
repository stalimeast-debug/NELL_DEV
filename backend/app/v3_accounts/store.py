"""SQLite persistence helper for V3 Wave 1 platform accounts (Variant A).

Shares SQLiteRepository's WAL connection, RLock, and `_transaction()` manager.
Uses Python stdlib PBKDF2-HMAC-SHA256 for password hashing (zero external deps).
Must never import fastapi or starlette.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
from contextlib import AbstractContextManager
from datetime import datetime, timezone
from typing import Any, Optional

from app.config import DEMO_ACCOUNTS
from app.domain.errors import InvalidCredentialsError
from app.domain.models import Role, UserContext
from app.repositories.event_scope import DEFAULT_EVENT_ID, get_active_event_id
from app.repositories.sqlite_repo import SQLiteRepository
from app.services.parser.normalizers import normalize_email, normalize_phone
from app.v3_accounts.errors import AccountSuspendedError
from app.v3_maps_profiles.social_links import parse_social_links_json

PBKDF2_ITERATIONS = 100_000
PBKDF2_SCHEME = "pbkdf2_sha256"

_DEMO_ACCOUNT_IDS: dict[str, str] = {
    "admin": "acc_demo_admin",
    "organizer": "acc_demo_organizer",
    "coordinator": "acc_demo_coordinator",
    "volunteer": "acc_demo_volunteer",
}


def hash_password(password: str) -> str:
    """Hash a plaintext password using salted PBKDF2-HMAC-SHA256."""
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
    )
    return f"{PBKDF2_SCHEME}${PBKDF2_ITERATIONS}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification against a stored PBKDF2 hash."""
    parts = (stored_hash or "").split("$")
    if len(parts) != 4 or parts[0] != PBKDF2_SCHEME:
        return False
    try:
        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
    except ValueError:
        return False
    if iterations <= 0:
        return False
    candidate = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(candidate, expected)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _row_to_account_dict(row: sqlite3.Row) -> dict[str, Any]:
    """Serialize an accounts row; strictly omits `password_hash`."""
    email_norm = row["email_norm"]
    phone_norm = row["phone_norm"]
    return {
        "id": str(row["id"]),
        "username": str(row["username"]),
        "role": str(row["role"]),
        "is_super_admin": bool(int(row["is_super_admin"])),
        "status": str(row["status"]),
        "display_name": str(row["display_name"]),
        "email": email_norm,
        "email_norm": email_norm,
        "phone": phone_norm,
        "phone_norm": phone_norm,
        "avatar_url": row["avatar_url"],
        "bio": row["bio"],
        "experience_tier": str(row["experience_tier"]),
        "social_links": (
            parse_social_links_json(row["social_links_json"])
            if "social_links_json" in row.keys()
            else {}
        ),
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


class V3AccountsStore:
    """Persistent store for global platform `accounts` and Variant A roster linking."""

    def __init__(
        self,
        repo: SQLiteRepository,
        *,
        seed_demo_accounts: bool = True,
    ) -> None:
        self._repo = repo
        with self.lock:
            self._init_schema()
            if seed_demo_accounts:
                self._seed_demo_accounts()
            else:
                self._seed_bootstrap_admin()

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

    def _ensure_column(self, table: str, column: str, ddl: str) -> None:
        if column not in self._table_columns(table):
            self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

    def _init_schema(self) -> None:
        with self.transaction():
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    id TEXT PRIMARY KEY NOT NULL,
                    username TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL,
                    is_super_admin INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'active',
                    display_name TEXT NOT NULL,
                    email_norm TEXT,
                    phone_norm TEXT,
                    avatar_url TEXT,
                    bio TEXT,
                    experience_tier TEXT NOT NULL DEFAULT 'newcomer',
                    social_links_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            self._ensure_column(
                "accounts", "social_links_json", "TEXT NOT NULL DEFAULT '{}'"
            )
            self._conn.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_accounts_email_unique
                ON accounts(email_norm)
                WHERE email_norm IS NOT NULL AND email_norm != ''
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_accounts_role ON accounts(role)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_accounts_status ON accounts(status)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_accounts_phone ON accounts(phone_norm)"
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS revoked_account_sessions (
                    token_hash TEXT PRIMARY KEY NOT NULL,
                    account_id TEXT NOT NULL,
                    revoked_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_revoked_sessions_account "
                "ON revoked_account_sessions(account_id)"
            )
            self._ensure_column("volunteers", "account_id", "TEXT NULL")
            self._ensure_column(
                "volunteers",
                "account_link_status",
                "TEXT NOT NULL DEFAULT 'unlinked'",
            )
            self._ensure_column("sessions", "account_id", "TEXT NULL")

    def _seed_bootstrap_admin(self) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self.transaction():
            exists = self._conn.execute(
                "SELECT 1 FROM accounts WHERE role = 'admin' LIMIT 1"
            ).fetchone()
            if exists is not None:
                return
            password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD") or "admin123"
            self._conn.execute(
                """
                INSERT OR IGNORE INTO accounts (
                    id, username, password_hash, role, is_super_admin,
                    status, display_name, email_norm, phone_norm,
                    avatar_url, bio, experience_tier, created_at, updated_at
                ) VALUES (?, ?, ?, 'admin', 1, 'active', ?, NULL, NULL, NULL, NULL, 'newcomer', ?, ?)
                """,
                (
                    "acc_bootstrap_admin",
                    "admin",
                    hash_password(password),
                    "Platform Admin",
                    now,
                    now,
                ),
            )

    def _seed_demo_accounts(self) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self.transaction():
            for demo in DEMO_ACCOUNTS:
                acc_id = _DEMO_ACCOUNT_IDS.get(demo.username, f"acc_demo_{demo.username}")
                exists = self._conn.execute(
                    "SELECT 1 FROM accounts WHERE id = ? OR LOWER(username) = LOWER(?)",
                    (acc_id, demo.username),
                ).fetchone()
                if exists is not None:
                    continue
                is_super = 1 if demo.username == "admin" else 0
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO accounts (
                        id, username, password_hash, role, is_super_admin,
                        status, display_name, email_norm, phone_norm,
                        avatar_url, bio, experience_tier, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 'active', ?, NULL, NULL, NULL, NULL, 'newcomer', ?, ?)
                    """,
                    (
                        acc_id,
                        demo.username,
                        hash_password(demo.password),
                        demo.role.value,
                        is_super,
                        demo.display_name,
                        now,
                        now,
                    ),
                )

    # ------------------------------------------------------------------
    # Account CRUD queries
    # ------------------------------------------------------------------

    def get_account_row_by_id(self, account_id: str) -> Optional[sqlite3.Row]:
        with self.lock:
            return self._conn.execute(
                "SELECT * FROM accounts WHERE id = ?",
                (account_id,),
            ).fetchone()

    def get_account_row_by_username(self, username: str) -> Optional[sqlite3.Row]:
        with self.lock:
            return self._conn.execute(
                "SELECT * FROM accounts WHERE LOWER(username) = LOWER(?)",
                (username,),
            ).fetchone()

    def get_account_row_by_email(self, email_norm: str) -> Optional[sqlite3.Row]:
        with self.lock:
            return self._conn.execute(
                "SELECT * FROM accounts WHERE email_norm = ?",
                (email_norm,),
            ).fetchone()

    def list_accounts(
        self,
        *,
        role: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 100,
    ) -> tuple[int, list[dict[str, Any]]]:
        where_clauses: list[str] = []
        params: list[Any] = []
        if role:
            where_clauses.append("role = ?")
            params.append(role)
        if status:
            where_clauses.append("status = ?")
            params.append(status)
        if search and search.strip():
            pattern = f"%{_escape_like(search.strip().lower())}%"
            where_clauses.append(
                "("
                "LOWER(username) LIKE ? ESCAPE '\\' "
                "OR LOWER(display_name) LIKE ? ESCAPE '\\' "
                "OR (email_norm IS NOT NULL AND LOWER(email_norm) LIKE ? ESCAPE '\\') "
                "OR (phone_norm IS NOT NULL AND LOWER(phone_norm) LIKE ? ESCAPE '\\')"
                ")"
            )
            params.extend([pattern, pattern, pattern, pattern])

        where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        with self.lock:
            total = int(
                self._conn.execute(
                    f"SELECT COUNT(*) FROM accounts{where_sql}",
                    params,
                ).fetchone()[0]
            )
            rows = self._conn.execute(
                f"SELECT * FROM accounts{where_sql} ORDER BY username ASC, id ASC LIMIT ?",
                [*params, int(limit)],
            ).fetchall()
            return total, [_row_to_account_dict(r) for r in rows]

    def insert_account(
        self,
        *,
        account_id: str,
        username: str,
        password_hash: str,
        role: Role,
        display_name: str,
        email_norm: Optional[str] = None,
        phone_norm: Optional[str] = None,
        avatar_url: Optional[str] = None,
        bio: Optional[str] = None,
        experience_tier: str = "newcomer",
        is_super_admin: bool = False,
        status: str = "active",
        social_links_json: str = "{}",
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        self._conn.execute(
            """
            INSERT INTO accounts (
                id, username, password_hash, role, is_super_admin,
                status, display_name, email_norm, phone_norm,
                avatar_url, bio, experience_tier, social_links_json,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                account_id,
                username,
                password_hash,
                role.value,
                1 if is_super_admin else 0,
                status,
                display_name,
                email_norm,
                phone_norm,
                avatar_url,
                bio,
                experience_tier,
                social_links_json,
                now,
                now,
            ),
        )
        row = self._conn.execute(
            "SELECT * FROM accounts WHERE id = ?",
            (account_id,),
        ).fetchone()
        return _row_to_account_dict(row)

    def update_account_fields(
        self,
        account_id: str,
        fields: dict[str, Any],
    ) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        sets = [f"{col} = ?" for col in fields.keys()]
        params = [*fields.values(), now, account_id]
        sets.append("updated_at = ?")
        self._conn.execute(
            f"UPDATE accounts SET {', '.join(sets)} WHERE id = ?",
            params,
        )
        row = self._conn.execute(
            "SELECT * FROM accounts WHERE id = ?",
            (account_id,),
        ).fetchone()
        return _row_to_account_dict(row)

    # ------------------------------------------------------------------
    # Session revocation & AccountAuthPort implementation
    # ------------------------------------------------------------------

    def delete_sessions_for_account(self, account_id: str) -> int:
        acc_row = self.get_account_row_by_id(account_id)
        username = str(acc_row["username"]) if acc_row is not None else ""
        now = datetime.now(timezone.utc).isoformat()
        rows = self._conn.execute(
            "SELECT token FROM sessions WHERE account_id = ? OR (? != '' AND user_id = ?)",
            (account_id, username, username),
        ).fetchall()
        tokens = [str(r["token"]) for r in rows]
        for tok in tokens:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO revoked_account_sessions (
                    token_hash, account_id, revoked_at
                ) VALUES (?, ?, ?)
                """,
                (_hash_token(tok), account_id, now),
            )
        cursor = self._conn.execute(
            "DELETE FROM sessions WHERE account_id = ? OR (? != '' AND user_id = ?)",
            (account_id, username, username),
        )
        return int(cursor.rowcount)

    def _resolve_volunteer_id_for_account(self, acc_row: sqlite3.Row) -> Optional[str]:
        if str(acc_row["role"]) != Role.VOLUNTEER.value:
            return None
        acc_id = str(acc_row["id"])
        active_event_id = get_active_event_id()
        vol_cols = self._table_columns("volunteers")
        where_parts = ["account_id = ?"]
        params: list[Any] = [acc_id]
        if "event_id" in vol_cols:
            where_parts.append("event_id = ?")
            params.append(active_event_id)
        if "archived" in vol_cols:
            where_parts.append("archived = 0")

        linked = self._conn.execute(
            f"SELECT id FROM volunteers WHERE {' AND '.join(where_parts)} ORDER BY id ASC LIMIT 1",
            params,
        ).fetchone()
        if linked is not None:
            return str(linked["id"])

        # Fallback for demo volunteer account (`v_001` or first active volunteer) on evt_default only.
        if active_event_id == DEFAULT_EVENT_ID and str(acc_row["username"]) == "volunteer":
            archived_clause = " AND archived = 0" if "archived" in vol_cols else ""
            event_clause = " AND event_id = ?" if "event_id" in vol_cols else ""
            event_params: tuple[Any, ...] = (active_event_id,) if "event_id" in vol_cols else ()
            v001 = self._conn.execute(
                f"SELECT id FROM volunteers WHERE id = 'v_001'{event_clause}{archived_clause} LIMIT 1",
                event_params,
            ).fetchone()
            if v001 is not None:
                return "v_001"
            first = self._conn.execute(
                f"SELECT id FROM volunteers WHERE 1=1{event_clause}{archived_clause} ORDER BY id ASC LIMIT 1",
                event_params,
            ).fetchone()
            if first is not None:
                return str(first["id"])

        return None

    def authenticate(self, username: str, password: str) -> Optional[UserContext]:
        with self.lock:
            row = self.get_account_row_by_username(username)
            if row is None:
                return None
            if not verify_password(password, str(row["password_hash"])):
                raise InvalidCredentialsError(
                    "Invalid username or password. Please check your credentials and try again."
                )
            if str(row["status"]) == "suspended":
                raise AccountSuspendedError(
                    "This account has been suspended. Please contact a platform administrator."
                )
            acc_id = str(row["id"])
            role = Role(str(row["role"]))
            volunteer_id = self._resolve_volunteer_id_for_account(row)
            return UserContext(
                id=str(row["username"]),
                display_name=str(row["display_name"]),
                role=role,
                volunteer_id=volunteer_id,
                account_id=acc_id,
            )

    def bind_session_account(self, token: str, account_id: str) -> None:
        with self.transaction():
            self._conn.execute(
                "UPDATE sessions SET account_id = ? WHERE token = ?",
                (account_id, token),
            )

    def resolve_active_account(
        self,
        user: UserContext,
        token: Optional[str] = None,
    ) -> UserContext:
        with self.lock:
            acc_row: Optional[sqlite3.Row] = None
            if token:
                sess = self._conn.execute(
                    "SELECT account_id FROM sessions WHERE token = ?",
                    (token,),
                ).fetchone()
                if sess is not None and sess["account_id"]:
                    acc_row = self.get_account_row_by_id(str(sess["account_id"]))
            if acc_row is None and user.account_id:
                acc_row = self.get_account_row_by_id(user.account_id)
            if acc_row is None:
                acc_row = self.get_account_row_by_username(user.id)

            if acc_row is None:
                return user
            if str(acc_row["status"]) == "suspended":
                raise AccountSuspendedError(
                    "This account has been suspended. Please contact a platform administrator."
                )
            acc_id = str(acc_row["id"])
            resolved_volunteer_id = user.volunteer_id
            if user.role == Role.VOLUNTEER:
                active_event_id = get_active_event_id()
                vol_cols = self._table_columns("volunteers")
                where_parts = ["account_id = ?"]
                params: list[Any] = [acc_id]
                if "event_id" in vol_cols:
                    where_parts.append("event_id = ?")
                    params.append(active_event_id)
                if "archived" in vol_cols:
                    where_parts.append("archived = 0")
                linked = self._conn.execute(
                    f"SELECT id FROM volunteers WHERE {' AND '.join(where_parts)} ORDER BY id ASC LIMIT 1",
                    params,
                ).fetchone()
                if linked is not None:
                    resolved_volunteer_id = str(linked["id"])
                elif active_event_id == DEFAULT_EVENT_ID:
                    resolved_volunteer_id = user.volunteer_id
                else:
                    if user.volunteer_id:
                        check_parts = ["id = ?"]
                        check_params: list[Any] = [user.volunteer_id]
                        if "event_id" in vol_cols:
                            check_parts.append("event_id = ?")
                            check_params.append(active_event_id)
                        if "archived" in vol_cols:
                            check_parts.append("archived = 0")
                        exists = self._conn.execute(
                            f"SELECT 1 FROM volunteers WHERE {' AND '.join(check_parts)} LIMIT 1",
                            check_params,
                        ).fetchone()
                        resolved_volunteer_id = user.volunteer_id if exists is not None else None
                    else:
                        resolved_volunteer_id = None
            return UserContext(
                id=user.id,
                display_name=user.display_name,
                role=user.role,
                volunteer_id=resolved_volunteer_id,
                account_id=acc_id,
            )

    def check_revoked_suspended_token(self, token: str) -> None:
        with self.lock:
            row = self._conn.execute(
                """
                SELECT a.status
                FROM revoked_account_sessions r
                JOIN accounts a ON a.id = r.account_id
                WHERE r.token_hash = ?
                """,
                (_hash_token(token),),
            ).fetchone()
            if row is not None and str(row["status"]) == "suspended":
                raise AccountSuspendedError(
                    "This account has been suspended. Please contact a platform administrator."
                )

    # ------------------------------------------------------------------
    # Variant A contact matching & volunteer roster linking
    # ------------------------------------------------------------------

    def find_unique_account_by_contact(
        self,
        email_norm: Optional[str],
        phone_norm: Optional[str],
        *,
        extra_emails: tuple[str, ...] = (),
    ) -> Optional[str]:
        """Match a unique account by normalized email(s) first, else unique phone."""
        emails: list[str] = []
        for raw in (email_norm, *extra_emails):
            norm = normalize_email(raw)
            if norm and norm not in emails:
                emails.append(norm)

        with self.lock:
            if emails:
                placeholders = ",".join("?" for _ in emails)
                rows = self._conn.execute(
                    f"SELECT id FROM accounts WHERE status = 'active' AND email_norm IN ({placeholders})",
                    emails,
                ).fetchall()
                unique_ids = {str(r["id"]) for r in rows}
                if len(unique_ids) == 1:
                    return next(iter(unique_ids))
                if len(unique_ids) > 1:
                    return None

            norm_phone = normalize_phone(phone_norm)
            if norm_phone:
                rows = self._conn.execute(
                    "SELECT id FROM accounts WHERE status = 'active' AND phone_norm = ?",
                    (norm_phone,),
                ).fetchall()
                unique_ids = {str(r["id"]) for r in rows}
                if len(unique_ids) == 1:
                    return next(iter(unique_ids))
            return None

    def link_volunteers_to_accounts_in_tx(
        self,
        event_id: Optional[str] = None,
        *,
        reset_unmatched: bool = False,
    ) -> dict[str, int]:
        """Reconcile volunteers.account_id and account_link_status against `accounts`."""
        vol_cols = self._table_columns("volunteers")
        where_clauses: list[str] = []
        params: list[Any] = []
        if "archived" in vol_cols:
            where_clauses.append("archived = 0")
        if event_id is not None and "event_id" in vol_cols:
            where_clauses.append("event_id = ?")
            params.append(event_id)
        where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        rows = self._conn.execute(
            "SELECT id, pii_email, pii_all_emails_json, pii_phone, account_id, account_link_status "
            f"FROM volunteers{where_sql}",
            params,
        ).fetchall()

        linked = 0
        unlinked = 0
        for row in rows:
            raw_all = row["pii_all_emails_json"]
            extra: tuple[str, ...] = ()
            if raw_all:
                try:
                    extra = tuple(json.loads(raw_all))
                except (TypeError, ValueError):
                    extra = ()
            matched_acc_id = self.find_unique_account_by_contact(
                row["pii_email"],
                row["pii_phone"],
                extra_emails=extra,
            )
            if matched_acc_id is not None:
                self._conn.execute(
                    "UPDATE volunteers SET account_id = ?, account_link_status = 'linked' WHERE id = ?",
                    (matched_acc_id, str(row["id"])),
                )
                linked += 1
            elif reset_unmatched:
                self._conn.execute(
                    "UPDATE volunteers SET account_id = NULL, account_link_status = 'unlinked' WHERE id = ?",
                    (str(row["id"]),),
                )
                unlinked += 1
            elif row["account_id"] is None:
                unlinked += 1
        return {"linked": linked, "unlinked": unlinked}

    # ------------------------------------------------------------------
    # Defensive event lookup & promotion helpers
    # ------------------------------------------------------------------

    def event_exists(self, event_id: str) -> bool:
        with self.lock:
            has_events_table = (
                self._conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'events'"
                ).fetchone()
                is not None
            )
            if has_events_table:
                row = self._conn.execute(
                    "SELECT 1 FROM events WHERE id = ?",
                    (event_id,),
                ).fetchone()
                return row is not None
            return event_id == "evt_default"

    def get_volunteer_for_promotion(
        self,
        event_id: str,
        volunteer_id: str,
    ) -> Optional[sqlite3.Row]:
        vol_cols = self._table_columns("volunteers")
        where = ["id = ?"]
        params: list[Any] = [volunteer_id]
        if "event_id" in vol_cols:
            where.append("event_id = ?")
            params.append(event_id)
        if "archived" in vol_cols:
            where.append("archived = 0")
        with self.lock:
            return self._conn.execute(
                f"SELECT * FROM volunteers WHERE {' AND '.join(where)}",
                params,
            ).fetchone()

    def link_volunteer_row(self, volunteer_id: str, account_id: str) -> None:
        self._conn.execute(
            "UPDATE volunteers SET account_id = ?, account_link_status = 'linked' WHERE id = ?",
            (account_id, volunteer_id),
        )
