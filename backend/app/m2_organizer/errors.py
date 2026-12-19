"""DomainError subclasses for the M2 Organizer contour (pure stdlib)."""

from __future__ import annotations

from app.domain.errors import DomainError


class ShiftExistsError(DomainError):
    code = "SHIFT_EXISTS"
    http_status = 409


class HasCheckinsError(DomainError):
    code = "HAS_CHECKINS"
    http_status = 409


class ShiftUpdateConflictError(DomainError):
    code = "SHIFT_UPDATE_CONFLICT"
    http_status = 409


class DuplicateContactError(DomainError):
    code = "DUPLICATE_CONTACT"
    http_status = 409


class ActiveShiftConflictError(DomainError):
    code = "ACTIVE_SHIFT_CONFLICT"
    http_status = 409


class MergeOverlapConflictError(DomainError):
    code = "MERGE_OVERLAP_CONFLICT"
    http_status = 409


class ConfirmationRequiredError(DomainError):
    code = "CONFIRMATION_REQUIRED"
    http_status = 422


class StalePreviewError(DomainError):
    code = "STALE_PREVIEW"
    http_status = 409


class PreviewNotFoundError(DomainError):
    code = "PREVIEW_NOT_FOUND"
    http_status = 404


class PreviewExpiredError(DomainError):
    code = "PREVIEW_EXPIRED"
    http_status = 410
