"""Pydantic v2 response schemas for V4 Email Outbox (zero FastAPI/Starlette imports)."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class EmailOutboxItem(BaseModel):
    id: int
    event_id: Optional[str] = None
    recipient_email: str
    recipient_name: str
    category: str
    subject: str
    body: str
    status: str
    error_message: Optional[str] = None
    created_at: str
    sent_at: Optional[str] = None


class EmailOutboxListResponse(BaseModel):
    total: int
    items: list[EmailOutboxItem]


class EmailResendResponse(EmailOutboxItem):
    pass
