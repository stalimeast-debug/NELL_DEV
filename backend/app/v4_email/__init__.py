"""V4 offline-safe email outbox and optional stdlib SMTP package."""

from app.v4_email.service import EmailService
from app.v4_email.store import V4EmailStore

__all__ = ["EmailService", "V4EmailStore"]
