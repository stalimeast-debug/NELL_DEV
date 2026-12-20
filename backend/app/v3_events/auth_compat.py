"""Standalone V3 auth/admin compatibility layer (pure Python, zero FastAPI imports).

Cleanly detects ``Role.ADMIN`` once ``feat/v3-w1-accounts`` is merged, while
accepting ``demo-admin-token`` and ``sessions.role == 'admin'`` rows standalone
without editing ``domain/models.py``, ``config.py``, or ``services/security.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.domain.errors import ForbiddenError, UnauthorizedError
from app.domain.models import Role
from app.services.ports import SecurityServicePort
from app.v3_accounts.errors import AccountSuspendedError
from app.v3_events.store import V3EventsStore

DEMO_ADMIN_TOKEN = "demo-admin-token"
_ADMIN_ROLE_ENUM = getattr(Role, "ADMIN", None)
ADMIN_ROLE_VALUE = _ADMIN_ROLE_ENUM.value if _ADMIN_ROLE_ENUM is not None else "admin"

__all__ = [
    "ADMIN_ROLE_VALUE",
    "AccountSuspendedError",
    "CallerContext",
    "DEMO_ADMIN_TOKEN",
    "assert_caller_roles",
    "resolve_caller",
    "resolve_caller_optional",
]


@dataclass(frozen=True, slots=True)
class CallerContext:
    user_id: str
    display_name: str
    role: str
    volunteer_id: Optional[str] = None
    account_id: Optional[str] = None

    @property
    def is_admin(self) -> bool:
        return self.role == ADMIN_ROLE_VALUE

    @property
    def is_organizer(self) -> bool:
        return self.role == Role.ORGANIZER.value

    @property
    def is_coordinator(self) -> bool:
        return self.role == Role.COORDINATOR.value

    @property
    def is_volunteer(self) -> bool:
        return self.role == Role.VOLUNTEER.value

    def staff_candidate_ids(self) -> tuple[str, ...]:
        """Return all account/user IDs that may appear in ``event_staff`` for this caller."""
        ids: list[str] = []
        for candidate in (self.account_id, self.user_id):
            if candidate and candidate not in ids:
                ids.append(candidate)
        if self.user_id == "organizer" and "acc_demo_organizer" not in ids:
            ids.append("acc_demo_organizer")
        elif self.account_id == "acc_demo_organizer" and "organizer" not in ids:
            ids.append("organizer")
        if self.user_id == "coordinator" and "acc_demo_coordinator" not in ids:
            ids.append("acc_demo_coordinator")
        elif self.account_id == "acc_demo_coordinator" and "coordinator" not in ids:
            ids.append("coordinator")
        if self.user_id == "admin" and "acc_demo_admin" not in ids:
            ids.append("acc_demo_admin")
        elif self.account_id == "acc_demo_admin" and "admin" not in ids:
            ids.append("admin")
        return tuple(ids)

    def account_candidate_ids(self) -> tuple[str, ...]:
        """Return candidate account IDs for enrollment/account lookup."""
        ids: list[str] = []
        for candidate in (self.account_id, self.user_id):
            if candidate and candidate not in ids:
                ids.append(candidate)
        return tuple(ids)


def resolve_caller(
    token: Optional[str],
    security: SecurityServicePort,
    store: V3EventsStore,
) -> CallerContext:
    """Resolve Bearer token to a ``CallerContext`` (supports admin compat + Role.ADMIN)."""
    if not token:
        raise UnauthorizedError("Please sign in to access this resource.")

    # 1. Inspect persisted sessions directly first so `sessions.role == 'admin'` works
    #    even before `Role.ADMIN` is added to `domain/models.py`.
    session_row = store.get_session_row(token)
    if session_row is not None:
        caller = CallerContext(
            user_id=session_row["user_id"],
            display_name=session_row["display_name"],
            role=session_row["role"],
            volunteer_id=session_row["volunteer_id"],
            account_id=session_row.get("account_id") or session_row["user_id"],
        )
        if store.is_account_suspended(caller.account_candidate_ids()):
            raise AccountSuspendedError("This platform account has been suspended.")
        return caller

    # 2. Static demo admin token compatibility while `feat/v3-w1-accounts` is in flight.
    if token == DEMO_ADMIN_TOKEN:
        if _ADMIN_ROLE_ENUM is not None:
            try:
                user = security.resolve_user(token)
                return CallerContext(
                    user_id=user.id,
                    display_name=user.display_name,
                    role=user.role.value,
                    volunteer_id=user.volunteer_id,
                    account_id=getattr(user, "account_id", None) or user.id,
                )
            except UnauthorizedError:
                pass
        return CallerContext(
            user_id="admin",
            display_name="Platform Admin",
            role=ADMIN_ROLE_VALUE,
            volunteer_id=None,
            account_id="acc_demo_admin",
        )

    # 3. Delegate standard tokens (and overridden test security services) to SecurityService.
    user = security.resolve_user(token)
    caller = CallerContext(
        user_id=user.id,
        display_name=user.display_name,
        role=user.role.value,
        volunteer_id=user.volunteer_id,
        account_id=getattr(user, "account_id", None) or user.id,
    )
    if store.is_account_suspended(caller.account_candidate_ids()):
        raise AccountSuspendedError("This platform account has been suspended.")
    return caller


def resolve_caller_optional(
    token: Optional[str],
    security: SecurityServicePort,
    store: V3EventsStore,
) -> Optional[CallerContext]:
    """Resolve Bearer token if valid; return ``None`` for anonymous or invalid tokens."""
    if not token:
        return None
    try:
        return resolve_caller(token, security, store)
    except UnauthorizedError:
        return None


def assert_caller_roles(caller: CallerContext, *allowed_roles: str) -> None:
    """Enforce allowed role names using the standard ``403 FORBIDDEN`` error envelope."""
    allowed_set = set(allowed_roles)
    if caller.role not in allowed_set:
        raise ForbiddenError(
            "You do not have permission to perform this action with your current role.",
            {
                "required_roles": sorted(allowed_set),
                "current_role": caller.role,
            },
        )
