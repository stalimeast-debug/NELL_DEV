"""Pydantic v2 HTTP request schemas (API boundary only).

Must never be imported by app/domain/ or app/services/.
"""

from typing import Optional

from pydantic import BaseModel, Field

from app.domain.models import CheckinStatus


class LoginRequest(BaseModel):
    username: str
    password: str
    volunteer_id: Optional[str] = Field(default=None, max_length=128)


class AutoAssignRequest(BaseModel):
    reset_existing: bool = False


class AssignRequest(BaseModel):
    volunteer_id: str


class CheckinRequest(BaseModel):
    checkin_status: CheckinStatus
    late_minutes: Optional[int] = Field(default=None, ge=0)
