"""DomainError subclasses for V3 Wave 3 Community (pure stdlib)."""

from __future__ import annotations

from app.domain.errors import DomainError


class SwapRequestNotFoundError(DomainError):
    code = "SWAP_REQUEST_NOT_FOUND"
    http_status = 404


class SwapRequestExistsError(DomainError):
    code = "SWAP_REQUEST_EXISTS"
    http_status = 409


class SwapRequestClosedError(DomainError):
    code = "SWAP_REQUEST_CLOSED"
    http_status = 409
