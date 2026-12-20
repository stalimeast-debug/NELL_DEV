"""Pydantic v2 request schemas for V3 Accounts HTTP endpoints.

Must never import fastapi or starlette.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, field_validator

from app.domain.models import Role
from app.v3_maps_profiles.social_links import validate_social_links


class AccountCreateRequest(BaseModel):
    username: str
    password: str
    role: Role
    display_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    is_super_admin: bool = False
    experience_tier: Literal["newcomer", "active", "mentor"] = "newcomer"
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


class AccountUpdateRequest(BaseModel):
    role: Optional[Role] = None
    status: Optional[Literal["active", "suspended"]] = None
    display_name: Optional[str] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    experience_tier: Optional[Literal["newcomer", "active", "mentor"]] = None
    email: Optional[str] = None
    phone: Optional[str] = None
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
