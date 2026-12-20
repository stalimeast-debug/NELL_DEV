"""Pydantic v2 request schemas for V3 Wave 2 Governance (zero FastAPI/Starlette imports)."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, field_validator

from app.v3_maps_profiles.social_links import validate_social_links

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


class VolunteerSocialLinksUpdateRequest(BaseModel):
    social_links: dict[str, Optional[str]]

    @field_validator("social_links")
    @classmethod
    def _validate_links(cls, value: dict[str, Optional[str]]) -> dict[str, str]:
        return validate_social_links(value)


class VolunteerSkillsUpdateRequest(BaseModel):
    skills: list[str]
