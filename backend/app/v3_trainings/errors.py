"""DomainError subclasses for V3 Wave 2 Trainings & Reminders (pure stdlib)."""

from __future__ import annotations

from app.domain.errors import DomainError


class TrainingNotFoundError(DomainError):
    code = "TRAINING_NOT_FOUND"
    http_status = 404


class InvalidTrainingSchemaError(DomainError):
    code = "INVALID_TRAINING_SCHEMA"
    http_status = 422


class ConfirmationLockedError(DomainError):
    code = "CONFIRMATION_LOCKED"
    http_status = 409
