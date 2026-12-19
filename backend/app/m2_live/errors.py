"""DomainError subclasses for the M2 Live contour (pure stdlib)."""

from __future__ import annotations

from app.domain.errors import DomainError


class CheckinLockedError(DomainError):
    code = "CHECKIN_LOCKED"
    http_status = 409


class ActiveShiftConflictError(DomainError):
    code = "ACTIVE_SHIFT_CONFLICT"
    http_status = 409


class HasCheckinsError(DomainError):
    code = "HAS_CHECKINS"
    http_status = 409


class AmbiguousContactError(DomainError):
    code = "AMBIGUOUS_CONTACT"
    http_status = 409
