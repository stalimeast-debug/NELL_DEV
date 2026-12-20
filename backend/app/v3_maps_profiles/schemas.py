"""Pydantic v2 request schemas for V3 Wave 3 Maps & Staff Profiles.

Zero FastAPI/Starlette imports. Optional string fields accept explicit `null`
per Rule 6 of docs/backend-contracts.md.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class PostLocationUpdateRequest(BaseModel):
    post_name: Optional[str] = None
    description: Optional[str] = None
    assembly_point: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    maps_query: Optional[str] = None
    coordinator_account_id: Optional[str] = None


class StaffProfileUpdateRequest(BaseModel):
    display_name: Optional[str] = None
    avatar_url: Optional[str] = None
    bio: Optional[str] = None
