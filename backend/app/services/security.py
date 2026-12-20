"""Authentication, RBAC checks, and server-side PII stripping service."""

from __future__ import annotations

import secrets
from typing import Any, Optional, Protocol

from app.config import ACCOUNTS_BY_USERNAME, DemoAccount, STATIC_TOKENS
from app.domain.errors import (
    ForbiddenError,
    InvalidCredentialsError,
    UnauthorizedError,
    VolunteerNotFoundError,
)
from app.domain.models import Role, UserContext, Volunteer
from app.repositories.event_scope import DEFAULT_EVENT_ID, get_active_event_id
from app.repositories.port import StoragePort
from app.services.serialization import slot_to_dict


class AccountAuthPort(Protocol):
    """Optional DB account lookup & suspension port implemented by V3AccountsStore."""

    def authenticate(self, username: str, password: str) -> Optional[UserContext]: ...

    def bind_session_account(self, token: str, account_id: str) -> None: ...

    def resolve_active_account(
        self,
        user: UserContext,
        token: Optional[str] = None,
    ) -> UserContext: ...

    def check_revoked_suspended_token(self, token: str) -> None: ...


def _account_to_context(account: DemoAccount) -> UserContext:
    return UserContext(
        id=account.username,
        display_name=account.display_name,
        role=account.role,
        volunteer_id=account.volunteer_id,
    )


class SecurityService:
    """Implements SecurityServicePort over a StoragePort session store."""

    def __init__(
        self,
        repo: StoragePort,
        account_lookup: Optional[AccountAuthPort] = None,
        allow_demo_accounts: bool = True,
    ) -> None:
        self._repo = repo
        self._account_lookup = account_lookup
        self._allow_demo_accounts = allow_demo_accounts

    def _resolve_demo_context(self, account: DemoAccount) -> UserContext:
        if account.role == Role.VOLUNTEER and account.volunteer_id is not None:
            if get_active_event_id() != DEFAULT_EVENT_ID:
                return UserContext(
                    id=account.username,
                    display_name=account.display_name,
                    role=account.role,
                    volunteer_id=None,
                )
            if self._repo.get_volunteer(account.volunteer_id) is None:
                volunteers = self._repo.list_volunteers()
                if volunteers:
                    first = volunteers[0]
                    return UserContext(
                        id=account.username,
                        display_name=first.full_name,
                        role=account.role,
                        volunteer_id=first.id,
                    )
                return UserContext(
                    id=account.username,
                    display_name=account.display_name,
                    role=account.role,
                    volunteer_id=None,
                )
        return _account_to_context(account)

    def login(
        self,
        username: str,
        password: str,
        volunteer_id: Optional[str] = None,
    ) -> tuple[str, UserContext]:
        requested_vol_id = (volunteer_id or "").strip() or None
        if (
            self._allow_demo_accounts
            and username == "volunteer"
            and requested_vol_id is not None
        ):
            verified = False
            if self._account_lookup is not None:
                db_user = self._account_lookup.authenticate(username, password)
                if db_user is not None:
                    verified = True
            if not verified:
                account = ACCOUNTS_BY_USERNAME.get(username)
                if account is None or account.password != password:
                    raise InvalidCredentialsError(
                        "Invalid username or password. Please check your credentials and try again."
                    )
            vol = self._repo.get_volunteer(requested_vol_id)
            if vol is None:
                raise VolunteerNotFoundError(
                    f"Volunteer '{requested_vol_id}' was not found.",
                    {"volunteer_id": requested_vol_id},
                )
            token = secrets.token_urlsafe(24)
            user = UserContext(
                id=f"volunteer:{vol.id}",
                display_name=vol.full_name,
                role=Role.VOLUNTEER,
                volunteer_id=vol.id,
                account_id=None,
            )
            self._repo.save_session(token, user)
            return token, user

        if self._account_lookup is not None:
            db_user = self._account_lookup.authenticate(username, password)
            if db_user is not None:
                token = secrets.token_urlsafe(24)
                self._repo.save_session(token, db_user)
                if db_user.account_id:
                    self._account_lookup.bind_session_account(token, db_user.account_id)
                return token, db_user

        if not self._allow_demo_accounts:
            raise InvalidCredentialsError(
                "Invalid username or password. Please check your credentials and try again."
            )

        account = ACCOUNTS_BY_USERNAME.get(username)
        if account is None or account.password != password:
            raise InvalidCredentialsError(
                "Invalid username or password. Please check your credentials and try again."
            )
        token = secrets.token_urlsafe(24)
        user = self._resolve_demo_context(account)
        self._repo.save_session(token, user)
        return token, user

    def resolve_user(self, token: Optional[str]) -> UserContext:
        if not token:
            raise UnauthorizedError("Please sign in to access this resource.")
        user = self._repo.get_session(token)
        if user is not None:
            if self._account_lookup is not None:
                return self._account_lookup.resolve_active_account(user, token=token)
            return user
        if self._allow_demo_accounts:
            static_account = STATIC_TOKENS.get(token)
            if static_account is not None:
                ctx = self._resolve_demo_context(static_account)
                if self._account_lookup is not None:
                    return self._account_lookup.resolve_active_account(ctx)
                return ctx
        if self._account_lookup is not None:
            self._account_lookup.check_revoked_suspended_token(token)
        raise UnauthorizedError(
            "Your session token is invalid or has expired. Please sign in again."
        )

    def logout(self, token: str) -> None:
        self._repo.delete_session(token)

    def assert_role(self, user: UserContext, *allowed: Role) -> None:
        allowed_set = set(allowed)
        if user.role not in allowed_set:
            raise ForbiddenError(
                "You do not have permission to perform this action with your current role.",
                {
                    "required_roles": sorted(r.value for r in allowed_set),
                    "current_role": user.role.value,
                },
            )

    def serialize_volunteer(
        self,
        volunteer: Volunteer,
        role: Role,
        assigned_shift_ids: list[str],
        total_worked_hours: float,
    ) -> dict[str, Any]:
        """Serialize a volunteer; physically omit `pii` for all roles except organizer."""
        data: dict[str, Any] = {
            "id": volunteer.id,
            "full_name": volunteer.full_name,
            "availability_raw": volunteer.availability_raw,
            "availability_status": volunteer.availability_status.value,
            "availability_slots": [slot_to_dict(s) for s in volunteer.availability_slots],
            "preferred_post": volunteer.preferred_post,
            "merged_count": volunteer.merged_count,
            "notes": list(volunteer.notes),
            "assigned_shift_ids": sorted(assigned_shift_ids),
            "total_worked_hours": round(total_worked_hours, 2),
        }
        if role == Role.ORGANIZER:
            pii = volunteer.pii
            data["pii"] = (
                {
                    "email": pii.email,
                    "all_emails": list(pii.all_emails),
                    "phone": pii.phone,
                    "age": pii.age,
                }
                if pii is not None
                else None
            )
            data["is_minor"] = bool(pii is not None and pii.age is not None and pii.age < 18)
        return data
