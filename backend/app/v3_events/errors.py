"""DomainError subclasses for V3 Events (pure stdlib, zero FastAPI imports)."""

from __future__ import annotations

from app.domain.errors import DomainError


class EventNotFoundError(DomainError):
    code = "EVENT_NOT_FOUND"
    http_status = 404


class EventAccessDeniedError(DomainError):
    code = "EVENT_ACCESS_DENIED"
    http_status = 403


class AlreadyEnrolledError(DomainError):
    code = "ALREADY_ENROLLED"
    http_status = 409


class HasCheckinsError(DomainError):
    code = "HAS_CHECKINS"
    http_status = 409
