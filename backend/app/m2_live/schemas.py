"""Pydantic v2 request schemas for M2 Live HTTP endpoints.

Must never import fastapi or starlette.
"""

from __future__ import annotations

from typing import Optional, Union

from pydantic import BaseModel

from app.domain.models import DayCode


class SwapRequest(BaseModel):
    out_volunteer_id: str
    in_volunteer_id: str
    reason: Optional[str] = None


class DropShiftRequest(BaseModel):
    reason: Optional[str] = None


class AvailabilitySlotInput(BaseModel):
    day: DayCode
    start_time: str
    end_time: str


class AvailabilityUpdateRequest(BaseModel):
    availability_slots: list[AvailabilitySlotInput]


class WalkInApplyRequest(BaseModel):
    full_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    age: Optional[int] = None
    preferred_post: Optional[str] = None
    availability_slots: Optional[list[AvailabilitySlotInput]] = None
    availability_raw: Optional[str] = None
    notes: Optional[Union[str, list[str]]] = None
