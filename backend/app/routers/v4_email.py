"""Thin admin-only FastAPI router for V4 Email Outbox (zero app.repositories imports)."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_v4_email_service, require_v3_roles
from app.v3_events.auth_compat import ADMIN_ROLE_VALUE, CallerContext
from app.v4_email.schemas import EmailOutboxItem, EmailOutboxListResponse
from app.v4_email.service import EmailService

router = APIRouter(prefix="/admin/email-outbox", tags=["v4-email"])


@router.get("", response_model=EmailOutboxListResponse)
async def list_email_outbox(
    status: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    event_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE)),
    service: EmailService = Depends(get_v4_email_service),
) -> EmailOutboxListResponse:
    result = service.list_outbox(
        status=status,
        category=category,
        event_id=event_id,
        limit=limit,
    )
    return EmailOutboxListResponse(**result)


@router.post("/{email_id}/resend", response_model=EmailOutboxItem)
async def resend_email_outbox_item(
    email_id: int,
    _caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE)),
    service: EmailService = Depends(get_v4_email_service),
) -> EmailOutboxItem:
    return EmailOutboxItem(**service.resend_email(email_id))
