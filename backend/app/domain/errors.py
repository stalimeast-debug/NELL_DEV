"""Domain exception hierarchy (pure Python, no FastAPI imports).

Frozen after M0.2.
"""

from __future__ import annotations

from typing import Any, Optional


class DomainError(Exception):
    code: str = "DOMAIN_ERROR"
    http_status: int = 400

    def __init__(self, message: str, details: Optional[dict[str, Any]] = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class InvalidCsvError(DomainError):
    code = "INVALID_CSV"
    http_status = 400


class UnauthorizedError(DomainError):
    code = "UNAUTHORIZED"
    http_status = 401


class InvalidCredentialsError(DomainError):
    code = "INVALID_CREDENTIALS"
    http_status = 401


class ForbiddenError(DomainError):
    code = "FORBIDDEN"
    http_status = 403


class NotFoundError(DomainError):
    code = "NOT_FOUND"
    http_status = 404


class ShiftNotFoundError(NotFoundError):
    code = "SHIFT_NOT_FOUND"


class VolunteerNotFoundError(NotFoundError):
    code = "VOLUNTEER_NOT_FOUND"


class AssignmentNotFoundError(NotFoundError):
    code = "ASSIGNMENT_NOT_FOUND"


class AlreadyAssignedError(DomainError):
    code = "ALREADY_ASSIGNED"
    http_status = 409


class ShiftFullError(DomainError):
    code = "SHIFT_FULL"
    http_status = 409


class ShiftOverlapError(DomainError):
    code = "SHIFT_OVERLAP"
    http_status = 409


class NotAvailableError(DomainError):
    code = "NOT_AVAILABLE"
    http_status = 422


class ValidationDomainError(DomainError):
    code = "VALIDATION_ERROR"
    http_status = 422
