"""Business logic for V3 Wave 1 platform accounts and Variant A roster linking.

Pure Python + domain/services/store (zero fastapi/starlette imports).
"""

from __future__ import annotations

import csv
import io
import json
import re
import secrets
from typing import Any, Optional

from app.domain.errors import (
    InvalidCsvError,
    ValidationDomainError,
    VolunteerNotFoundError,
)
from app.domain.models import Role
from app.repositories.event_scope import get_active_event_id
from app.services.parser.normalizers import (
    clean_spaces,
    make_key,
    normalize_email,
    normalize_phone,
)
from app.v3_accounts.errors import (
    AccountExistsError,
    AccountNotFoundError,
    EventNotFoundError,
)
from app.v3_accounts.schemas import AccountCreateRequest, AccountUpdateRequest
from app.v3_accounts.store import V3AccountsStore, hash_password
from app.v3_maps_profiles.social_links import validate_social_links

MAX_IMPORT_ROWS = 5000
MIN_PASSWORD_LEN = 6
_VALID_ROLES = {r.value for r in Role}
_VALID_TIERS = {"newcomer", "active", "mentor"}
_SLUG_RE = re.compile(r"[^a-z0-9_]+")

_ACCOUNT_CSV_COLUMNS: dict[str, tuple[str, ...]] = {
    "username": ("username", "user", "login", "utilizator"),
    "password": ("password", "parola", "pass"),
    "role": ("role", "rol"),
    "display_name": ("display_name", "display name", "full_name", "full name", "nume", "name"),
    "email": ("email", "e-mail", "mail"),
    "phone": ("phone", "telefon", "tel", "mobile"),
    "bio": ("bio", "description", "about", "notes"),
    "experience_tier": ("experience_tier", "experience tier", "tier"),
    "avatar_url": ("avatar_url", "avatar url", "avatar"),
    "is_super_admin": ("is_super_admin", "super_admin", "super admin"),
}


def _slug_username(raw: str) -> str:
    cleaned = make_key(raw).replace(" ", "_").replace("-", "_")
    slug = _SLUG_RE.sub("_", cleaned).strip("_")
    return slug or "volunteer"


def _parse_bool(raw: str) -> bool:
    return raw.strip().lower() in {"1", "true", "yes", "y", "da"}


class V3AccountsService:
    """Implements exclusive admin account management and Variant A roster linking."""

    def __init__(
        self,
        store: V3AccountsStore,
        email_service: Optional[Any] = None,
    ) -> None:
        self._store = store
        self._email_service = email_service

    def list_accounts(
        self,
        *,
        role: Optional[Role] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        safe_limit = max(1, min(500, int(limit)))
        if status is not None and status not in ("active", "suspended"):
            raise ValidationDomainError(
                "Invalid account status filter. Expected 'active' or 'suspended'.",
                {"field": "status", "value": status},
            )
        total, items = self._store.list_accounts(
            role=role.value if role is not None else None,
            status=status,
            search=search,
            limit=safe_limit,
        )
        return {"total": total, "items": items}

    def create_account(self, payload: AccountCreateRequest) -> dict[str, Any]:
        username = clean_spaces(payload.username)
        if not username:
            raise ValidationDomainError("username cannot be empty.", {"field": "username"})
        if len(payload.password) < MIN_PASSWORD_LEN:
            raise ValidationDomainError(
                f"password must be at least {MIN_PASSWORD_LEN} characters long.",
                {"field": "password", "min_length": MIN_PASSWORD_LEN},
            )
        display_name = clean_spaces(payload.display_name)
        if not display_name:
            raise ValidationDomainError(
                "display_name cannot be empty.",
                {"field": "display_name"},
            )
        email_norm = normalize_email(payload.email)
        phone_norm = normalize_phone(payload.phone)
        bio = clean_spaces(payload.bio) or None if payload.bio is not None else None
        avatar_url = (
            clean_spaces(payload.avatar_url) or None
            if payload.avatar_url is not None
            else None
        )

        with self._store.transaction():
            if self._store.get_account_row_by_username(username) is not None:
                raise AccountExistsError(
                    f"Account with username '{username}' already exists.",
                    {"field": "username", "username": username},
                )
            if email_norm and self._store.get_account_row_by_email(email_norm) is not None:
                raise AccountExistsError(
                    f"Account with email '{email_norm}' already exists.",
                    {"field": "email"},
                )
            account_id = f"acc_{secrets.token_urlsafe(8)}"
            account = self._store.insert_account(
                account_id=account_id,
                username=username,
                password_hash=hash_password(payload.password),
                role=payload.role,
                display_name=display_name,
                email_norm=email_norm,
                phone_norm=phone_norm,
                avatar_url=avatar_url,
                bio=bio,
                experience_tier=payload.experience_tier,
                is_super_admin=bool(payload.is_super_admin),
                status="active",
                social_links_json=json.dumps(
                    validate_social_links(payload.social_links), sort_keys=True
                ),
            )
            self._store.link_volunteers_to_accounts_in_tx(reset_unmatched=False)
        if self._email_service is not None and account.get("email_norm"):
            self._email_service.queue_email(
                event_id=None,
                recipient_email=str(account["email_norm"]),
                recipient_name=str(account["display_name"]),
                category="account_created",
                subject="Your Volunteer Event Coordinator account is ready",
                body=(
                    f"Hello {account['display_name']},\n\n"
                    f"An account has been created for you.\n"
                    f"Username: {account['username']}\n"
                    f"Role: {account['role']}\n\n"
                    f"Please contact your administrator for your initial sign-in credentials.\n"
                ),
            )
        return account

    def update_account(
        self,
        account_id: str,
        payload: AccountUpdateRequest,
    ) -> dict[str, Any]:
        fields_set = payload.model_fields_set
        with self._store.transaction():
            existing = self._store.get_account_row_by_id(account_id)
            if existing is None:
                raise AccountNotFoundError(
                    f"Account '{account_id}' was not found.",
                    {"account_id": account_id},
                )

            updates: dict[str, Any] = {}
            contact_changed = False

            if "role" in fields_set and payload.role is not None:
                updates["role"] = payload.role.value
            if "status" in fields_set and payload.status is not None:
                updates["status"] = payload.status
            if "display_name" in fields_set and payload.display_name is not None:
                clean_name = clean_spaces(payload.display_name)
                if not clean_name:
                    raise ValidationDomainError(
                        "display_name cannot be empty.",
                        {"field": "display_name"},
                    )
                updates["display_name"] = clean_name
            if "bio" in fields_set:
                updates["bio"] = (
                    clean_spaces(payload.bio) or None if payload.bio is not None else None
                )
            if "avatar_url" in fields_set:
                updates["avatar_url"] = (
                    clean_spaces(payload.avatar_url) or None
                    if payload.avatar_url is not None
                    else None
                )
            if "experience_tier" in fields_set and payload.experience_tier is not None:
                updates["experience_tier"] = payload.experience_tier
            if "social_links" in fields_set:
                updates["social_links_json"] = json.dumps(
                    validate_social_links(payload.social_links), sort_keys=True
                )
            if "email" in fields_set:
                new_email = normalize_email(payload.email)
                if new_email:
                    collision = self._store.get_account_row_by_email(new_email)
                    if collision is not None and str(collision["id"]) != account_id:
                        raise AccountExistsError(
                            f"Account with email '{new_email}' already exists.",
                            {"field": "email"},
                        )
                updates["email_norm"] = new_email
                contact_changed = True
            if "phone" in fields_set:
                updates["phone_norm"] = normalize_phone(payload.phone)
                contact_changed = True

            if updates:
                updated = self._store.update_account_fields(account_id, updates)
            else:
                updated = self._store.update_account_fields(account_id, {})

            if contact_changed:
                vol_cols = self._store._table_columns("volunteers")
                if "account_id" in vol_cols:
                    vol_sets: list[str] = []
                    vol_params: list[Any] = []
                    if "email_norm" in updates:
                        new_email = updates["email_norm"]
                        if "pii_email" in vol_cols:
                            vol_sets.append("pii_email = ?")
                            vol_params.append(new_email)
                        if "pii_email_norm" in vol_cols:
                            vol_sets.append("pii_email_norm = ?")
                            vol_params.append(new_email.lower() if new_email else None)
                        if "pii_all_emails_json" in vol_cols:
                            emails_list = [new_email] if new_email else []
                            vol_sets.append("pii_all_emails_json = ?")
                            vol_params.append(json.dumps(emails_list))
                        if "pii_all_emails_norm" in vol_cols:
                            vol_sets.append("pii_all_emails_norm = ?")
                            vol_params.append(new_email.lower() if new_email else None)
                    if "phone_norm" in updates:
                        new_phone = updates["phone_norm"]
                        if "pii_phone" in vol_cols:
                            vol_sets.append("pii_phone = ?")
                            vol_params.append(new_phone)
                        if "pii_phone_norm" in vol_cols:
                            vol_sets.append("pii_phone_norm = ?")
                            vol_params.append(new_phone.lower() if new_phone else None)
                    if vol_sets and "pii_present" in vol_cols:
                        if updates.get("email_norm") or updates.get("phone_norm"):
                            vol_sets.append("pii_present = 1")
                    if vol_sets:
                        vol_params.append(account_id)
                        self._store._conn.execute(
                            f"UPDATE volunteers SET {', '.join(vol_sets)} WHERE account_id = ?",
                            vol_params,
                        )

            if updates.get("status") == "suspended":
                self._store.delete_sessions_for_account(account_id)
            elif contact_changed or updates.get("status") == "active":
                self._store.link_volunteers_to_accounts_in_tx(reset_unmatched=False)

        return updated

    def import_accounts_csv(self, content: bytes) -> dict[str, Any]:
        if not content or not content.strip():
            raise InvalidCsvError(
                "The uploaded CSV file is empty. Please upload a valid accounts CSV."
            )
        if b"\x00" in content:
            raise InvalidCsvError(
                "The uploaded file appears to be binary and is not a valid CSV file."
            )
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise InvalidCsvError(
                "The uploaded file could not be decoded as UTF-8 CSV text."
            ) from exc

        reader = csv.DictReader(io.StringIO(text, newline=""))
        if reader.fieldnames is None:
            raise InvalidCsvError("The uploaded CSV file does not contain a header row.")

        headers = [(h or "").strip() for h in reader.fieldnames]
        non_empty_headers = [h for h in headers if h]
        if len(non_empty_headers) < 2:
            raise InvalidCsvError(
                "The accounts CSV header row must contain at least 2 columns.",
                {"columns_found": len(non_empty_headers)},
            )
        reader.fieldnames = headers

        by_key = {make_key(h): h for h in headers if h}
        col_map = {
            canonical: next((by_key[a] for a in aliases if a in by_key), None)
            for canonical, aliases in _ACCOUNT_CSV_COLUMNS.items()
        }
        missing = [req for req in ("username", "role") if col_map[req] is None]
        if missing:
            raise InvalidCsvError(
                f"Accounts CSV is missing required column(s): {', '.join(missing)}.",
                {"missing_columns": missing, "headers": headers},
            )

        data_rows: list[tuple[int, dict[str, str]]] = []
        for raw_row in reader:
            cleaned: dict[str, str] = {}
            for k, v in raw_row.items():
                if k is None:
                    continue
                cleaned[k] = v.strip() if isinstance(v, str) else ""
            if not any(cleaned.values()):
                continue
            data_rows.append((reader.line_num, cleaned))
            if len(data_rows) > MAX_IMPORT_ROWS:
                raise InvalidCsvError(
                    f"Accounts CSV exceeds the maximum allowed limit of {MAX_IMPORT_ROWS} rows.",
                    {"max_rows": MAX_IMPORT_ROWS},
                )

        if not data_rows:
            raise InvalidCsvError("The accounts CSV contains no data rows.")

        def _val(row_dict: dict[str, str], field: str) -> str:
            header = col_map.get(field)
            return row_dict.get(header, "") if header else ""

        created = 0
        skipped = 0
        conflicts: list[dict[str, Any]] = []
        warnings: list[str] = []

        with self._store.transaction():
            for line_num, row_dict in data_rows:
                username = clean_spaces(_val(row_dict, "username"))
                raw_role = clean_spaces(_val(row_dict, "role")).lower()
                email_norm = normalize_email(_val(row_dict, "email"))
                phone_norm = normalize_phone(_val(row_dict, "phone"))
                raw_password = _val(row_dict, "password")
                display_name = clean_spaces(_val(row_dict, "display_name")) or username
                bio = clean_spaces(_val(row_dict, "bio")) or None
                avatar_url = clean_spaces(_val(row_dict, "avatar_url")) or None
                raw_tier = clean_spaces(_val(row_dict, "experience_tier")).lower()
                tier = raw_tier if raw_tier in _VALID_TIERS else "newcomer"
                is_super = _parse_bool(_val(row_dict, "is_super_admin"))

                if not username:
                    skipped += 1
                    conflicts.append(
                        {
                            "row_number": line_num,
                            "username": "",
                            "email": email_norm,
                            "reason": "missing_username",
                            "message": f"Row {line_num}: username is empty.",
                        }
                    )
                    continue

                if raw_role not in _VALID_ROLES:
                    skipped += 1
                    conflicts.append(
                        {
                            "row_number": line_num,
                            "username": username,
                            "email": email_norm,
                            "reason": "invalid_role",
                            "message": f"Row {line_num}: unrecognized role '{raw_role}'.",
                        }
                    )
                    continue

                if self._store.get_account_row_by_username(username) is not None:
                    skipped += 1
                    conflicts.append(
                        {
                            "row_number": line_num,
                            "username": username,
                            "email": email_norm,
                            "reason": "duplicate_username",
                            "message": f"Row {line_num}: username '{username}' already exists.",
                        }
                    )
                    continue

                if email_norm and self._store.get_account_row_by_email(email_norm) is not None:
                    skipped += 1
                    conflicts.append(
                        {
                            "row_number": line_num,
                            "username": username,
                            "email": email_norm,
                            "reason": "duplicate_email",
                            "message": f"Row {line_num}: email '{email_norm}' already exists.",
                        }
                    )
                    continue

                if raw_password:
                    if len(raw_password) < MIN_PASSWORD_LEN:
                        skipped += 1
                        conflicts.append(
                            {
                                "row_number": line_num,
                                "username": username,
                                "email": email_norm,
                                "reason": "weak_password",
                                "message": (
                                    f"Row {line_num}: password must be at least "
                                    f"{MIN_PASSWORD_LEN} characters."
                                ),
                            }
                        )
                        continue
                    password_to_hash = raw_password
                else:
                    password_to_hash = secrets.token_urlsafe(16)
                    warnings.append(
                        f"Row {line_num} ({username}): no password provided; generated a random temporary password."
                    )

                if raw_tier and raw_tier not in _VALID_TIERS:
                    warnings.append(
                        f"Row {line_num} ({username}): unknown experience_tier '{raw_tier}'; defaulted to 'newcomer'."
                    )

                account_id = f"acc_{secrets.token_urlsafe(8)}"
                self._store.insert_account(
                    account_id=account_id,
                    username=username,
                    password_hash=hash_password(password_to_hash),
                    role=Role(raw_role),
                    display_name=display_name,
                    email_norm=email_norm,
                    phone_norm=phone_norm,
                    avatar_url=avatar_url,
                    bio=bio,
                    experience_tier=tier,
                    is_super_admin=is_super,
                    status="active",
                )
                created += 1

            self._store.link_volunteers_to_accounts_in_tx(reset_unmatched=False)

        return {
            "created": created,
            "skipped": skipped,
            "conflicts": conflicts,
            "warnings": warnings,
        }

    def promote_volunteer_to_account(
        self,
        event_id: str,
        volunteer_id: str,
    ) -> dict[str, Any]:
        with self._store.transaction():
            if not self._store.event_exists(event_id):
                raise EventNotFoundError(
                    f"Event '{event_id}' was not found.",
                    {"event_id": event_id},
                )
            vol_row = self._store.get_volunteer_for_promotion(event_id, volunteer_id)
            if vol_row is None:
                raise VolunteerNotFoundError(
                    f"Volunteer '{volunteer_id}' was not found in event '{event_id}'.",
                    {"event_id": event_id, "volunteer_id": volunteer_id},
                )

            existing_acc_id = vol_row["account_id"]
            link_status = str(vol_row["account_link_status"] or "unlinked")
            if existing_acc_id or link_status == "linked":
                raise AccountExistsError(
                    f"Volunteer '{volunteer_id}' is already linked to a platform account.",
                    {"volunteer_id": volunteer_id, "account_id": existing_acc_id},
                )

            email_norm = normalize_email(vol_row["pii_email"])
            if not email_norm and vol_row["pii_all_emails_json"]:
                try:
                    parsed_emails = json.loads(vol_row["pii_all_emails_json"])
                    if parsed_emails:
                        email_norm = normalize_email(parsed_emails[0])
                except (TypeError, ValueError):
                    pass
            phone_norm = normalize_phone(vol_row["pii_phone"])

            if email_norm and self._store.get_account_row_by_email(email_norm) is not None:
                raise AccountExistsError(
                    f"An account with email '{email_norm}' already exists.",
                    {"field": "email"},
                )

            base_username = (
                _slug_username(email_norm.split("@", 1)[0])
                if email_norm
                else _slug_username(str(vol_row["full_name"]))
            )
            username = base_username
            if self._store.get_account_row_by_username(username) is not None:
                if email_norm:
                    candidate = f"{base_username}_{_slug_username(volunteer_id)}"
                    if self._store.get_account_row_by_username(candidate) is not None:
                        raise AccountExistsError(
                            f"Account username '{candidate}' already exists.",
                            {"field": "username"},
                        )
                    username = candidate
                else:
                    raise AccountExistsError(
                        f"Account username '{username}' already exists.",
                        {"field": "username"},
                    )

            account_id = f"acc_{secrets.token_urlsafe(8)}"
            temp_password = secrets.token_urlsafe(16)
            account = self._store.insert_account(
                account_id=account_id,
                username=username,
                password_hash=hash_password(temp_password),
                role=Role.VOLUNTEER,
                display_name=str(vol_row["full_name"]),
                email_norm=email_norm,
                phone_norm=phone_norm,
                status="active",
            )
            self._store.link_volunteer_row(volunteer_id, account_id)

        if self._email_service is not None and account.get("email_norm"):
            self._email_service.queue_email(
                event_id=event_id,
                recipient_email=str(account["email_norm"]),
                recipient_name=str(account["display_name"]),
                category="account_created",
                subject="Your volunteer platform account has been created",
                body=(
                    f"Hello {account['display_name']},\n\n"
                    f"Your volunteer profile has been linked to a platform account.\n"
                    f"Username: {account['username']}\n"
                    f"Role: {account['role']}\n\n"
                    f"Please contact your administrator for your initial sign-in credentials.\n"
                ),
            )

        return {
            "account": account,
            "account_id": account["id"],
            "volunteer_id": volunteer_id,
            "event_id": event_id,
            "account_link_status": "linked",
        }

    def reconcile_imported_volunteers(self) -> dict[str, int]:
        """Variant A post-import hook: link matching roster rows in the active event without creating accounts."""
        with self._store.transaction():
            return self._store.link_volunteers_to_accounts_in_tx(
                event_id=get_active_event_id(),
                reset_unmatched=True,
            )

    def reconcile_active_event_volunteers(self) -> dict[str, int]:
        """Variant A post-change hook: link matching roster rows in the active event without clearing existing links."""
        with self._store.transaction():
            return self._store.link_volunteers_to_accounts_in_tx(
                event_id=get_active_event_id(),
                reset_unmatched=False,
            )
