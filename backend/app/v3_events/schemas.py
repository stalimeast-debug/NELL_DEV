"""Pydantic v2 request schemas for V3 Events (zero FastAPI/Starlette imports)."""

from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

EventStatusLiteral = Literal["draft", "pending_approval", "published", "archived"]
ApproveStatusLiteral = Literal["published", "draft", "archived"]
StaffRoleLiteral = Literal["organizer", "coordinator"]


def _validate_iso_date(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    try:
        date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError("Date must be in ISO format YYYY-MM-DD.") from exc
    return cleaned


class EventCreateRequest(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64)
    slug: Optional[str] = Field(default=None, max_length=120)
    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(default="", max_length=5000)
    category: Optional[str] = Field(default="general", max_length=80)
    location_name: Optional[str] = Field(default="", max_length=200)
    address: Optional[str] = Field(default="", max_length=300)
    lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    lng: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    maps_query: Optional[str] = Field(default="", max_length=300)
    assembly_point: Optional[str] = Field(default="", max_length=300)
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    beginner_friendly: bool = True
    status: Optional[EventStatusLiteral] = None

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Event title must not be empty.")
        return cleaned

    @field_validator("start_date", "end_date")
    @classmethod
    def _validate_dates(cls, value: Optional[str]) -> Optional[str]:
        return _validate_iso_date(value)


class EventUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=5000)
    category: Optional[str] = Field(default=None, max_length=80)
    location_name: Optional[str] = Field(default=None, max_length=200)
    address: Optional[str] = Field(default=None, max_length=300)
    lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    lng: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    maps_query: Optional[str] = Field(default=None, max_length=300)
    assembly_point: Optional[str] = Field(default=None, max_length=300)
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    beginner_friendly: Optional[bool] = None
    status: Optional[EventStatusLiteral] = None

    @field_validator("title")
    @classmethod
    def _validate_title(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Event title must not be empty.")
        return cleaned

    @field_validator("start_date", "end_date")
    @classmethod
    def _validate_dates(cls, value: Optional[str]) -> Optional[str]:
        return _validate_iso_date(value)


class EventApproveRequest(BaseModel):
    status: ApproveStatusLiteral


class EventStaffMemberInput(BaseModel):
    account_id: str = Field(..., min_length=1, max_length=128)
    staff_role: StaffRoleLiteral
    post_key: Optional[str] = Field(default=None, max_length=120)

    @field_validator("account_id")
    @classmethod
    def _validate_account_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("account_id must not be empty.")
        return cleaned

    @field_validator("post_key")
    @classmethod
    def _validate_post_key(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class EventStaffPutRequest(BaseModel):
    staff: list[EventStaffMemberInput] = Field(default_factory=list)
