"""Pydantic v2 request schemas for M2 Organizer HTTP endpoints.

Must never import fastapi or starlette.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.domain.models import DayCode


class AvailabilitySlotInput(BaseModel):
    day: DayCode
    start_time: str
    end_time: str


class ShiftCreateRequest(BaseModel):
    id: str
    day: DayCode
    start_time: str
    end_time: str
    post_key: Optional[str] = None
    post_name: str
    min_volunteers: int = Field(ge=0)
    max_volunteers: int = Field(ge=0)


class ShiftUpdateRequest(BaseModel):
    day: Optional[DayCode] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    post_key: Optional[str] = None
    post_name: Optional[str] = None
    min_volunteers: Optional[int] = Field(default=None, ge=0)
    max_volunteers: Optional[int] = Field(default=None, ge=0)
    recalculate_hours: bool = False
    force_unassign_conflicting: bool = False


class VolunteerPIIInput(BaseModel):
    email: Optional[str] = None
    all_emails: Optional[list[str]] = None
    phone: Optional[str] = None
    age: Optional[int] = None


class VolunteerCreateRequest(BaseModel):
    full_name: str
    preferred_post: Optional[str] = None
    notes: list[str] = Field(default_factory=list)
    availability_slots: list[AvailabilitySlotInput] = Field(default_factory=list)
    availability_raw: Optional[str] = None
    pii: Optional[VolunteerPIIInput] = None
    allow_duplicate: bool = False


class VolunteerUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    preferred_post: Optional[str] = None
    notes: Optional[list[str]] = None
    availability_raw: Optional[str] = None
    availability_slots: Optional[list[AvailabilitySlotInput]] = None
    pii: Optional[VolunteerPIIInput] = None
    force_unassign_conflicting: bool = False


class VolunteerMergeRequest(BaseModel):
    primary_id: str
    secondary_id: str


class EventResetRequest(BaseModel):
    confirm: bool = False
    mode: Literal["empty", "fixtures"] = "empty"


class VolunteerLoginRequest(BaseModel):
    identifier: str


class ShiftsApplyRequest(BaseModel):
    preview_id: str
    resolutions: dict[str, Literal["skip", "overwrite"]] = Field(default_factory=dict)


class VolunteersApplyRequest(BaseModel):
    preview_id: str
    resolutions: dict[
        str,
        Literal["skip", "overwrite", "merge_fields", "create_new"],
    ] = Field(default_factory=dict)
    split_group_ids: list[str] = Field(default_factory=list)
