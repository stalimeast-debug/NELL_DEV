"""DomainError subclasses for the V3 Accounts contour (pure stdlib)."""

from __future__ import annotations

from app.domain.errors import DomainError
from app.v3_events.errors import EventNotFoundError

__all__ = [
    "AccountExistsError",
    "AccountNotFoundError",
    "AccountSuspendedError",
    "EventNotFoundError",
]


class AccountExistsError(DomainError):
    code = "ACCOUNT_EXISTS"
    http_status = 409


class AccountNotFoundError(DomainError):
    code = "ACCOUNT_NOT_FOUND"
    http_status = 404


class AccountSuspendedError(DomainError):
    code = "ACCOUNT_SUSPENDED"
    http_status = 403
