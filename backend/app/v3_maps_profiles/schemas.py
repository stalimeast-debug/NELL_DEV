"""Pydantic v2 request schemas for V3 Wave 3 Maps & Staff Profiles.

Zero FastAPI/Starlette imports. Optional string fields accept explicit `null`
per Rule 6 of docs/backend-contracts.md.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, field_validator

from app.v3_maps_profiles.social_links import validate_social_links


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
    social_links: Optional[dict[str, Optional[str]]] = None

    @field_validator("social_links")
    @classmethod
    def _validate_social(
        cls,
        value: Optional[dict[str, Optional[str]]],
    ) -> Optional[dict[str, str]]:
        if value is None:
            return None
        return validate_social_links(value)
