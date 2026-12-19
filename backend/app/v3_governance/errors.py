"""DomainError subclasses for V3 Wave 2 Governance (pure stdlib, zero FastAPI imports)."""

from __future__ import annotations

from app.domain.errors import DomainError


class ComplaintNotFoundError(DomainError):
    code = "COMPLAINT_NOT_FOUND"
    http_status = 404


class SelfModerationForbiddenError(DomainError):
    code = "SELF_MODERATION_FORBIDDEN"
    http_status = 403
