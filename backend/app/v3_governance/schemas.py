"""Pydantic v2 request schemas for V3 Wave 2 Governance (zero FastAPI/Starlette imports)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel

ComplaintTargetRole = Literal["organizer", "coordinator", "admin"]
ComplaintCategory = Literal["conduct", "fairness", "safety", "abuse_of_power", "other"]
ComplaintStatus = Literal["open", "reviewing", "resolved"]


class CharterUpdateRequest(BaseModel):
    title: str
    content_md: str


class ComplaintCreateRequest(BaseModel):
    target_role: ComplaintTargetRole
    target_account_id: str
    event_id: Optional[str] = None
    category: ComplaintCategory
    body: str


class ComplaintUpdateRequest(BaseModel):
    status: ComplaintStatus
    resolution_note: Optional[str] = None


class VolunteerSkillsUpdateRequest(BaseModel):
    skills: list[str]
