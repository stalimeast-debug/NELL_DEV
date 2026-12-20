"""Thin FastAPI router for V3 Wave 3 Maps & Staff Profiles (zero app.repositories imports)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.dependencies import get_v3_maps_profiles_service, require_v3_roles
from app.v3_events.auth_compat import ADMIN_ROLE_VALUE, CallerContext
from app.v3_maps_profiles.schemas import (
    PostLocationUpdateRequest,
    StaffProfileUpdateRequest,
)
from app.v3_maps_profiles.service import V3MapsProfilesService

router = APIRouter(tags=["v3-maps-profiles"])


@router.get("/events/{event_id}/map")
async def get_event_map(
    event_id: str,
    service: V3MapsProfilesService = Depends(get_v3_maps_profiles_service),
) -> dict[str, Any]:
    return service.get_event_map(event_id)


@router.put("/events/{event_id}/posts/{post_key}/location")
async def upsert_post_location(
    event_id: str,
    post_key: str,
    payload: PostLocationUpdateRequest,
    caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE, "organizer")),
    service: V3MapsProfilesService = Depends(get_v3_maps_profiles_service),
) -> dict[str, Any]:
    return service.upsert_post_location(event_id, post_key, payload, caller)


# Register static /staff/me/profile BEFORE dynamic /staff/{account_id}/profile.
@router.patch("/staff/me/profile")
async def update_my_staff_profile(
    payload: StaffProfileUpdateRequest,
    caller: CallerContext = Depends(
        require_v3_roles(ADMIN_ROLE_VALUE, "organizer", "coordinator")
    ),
    service: V3MapsProfilesService = Depends(get_v3_maps_profiles_service),
) -> dict[str, Any]:
    return service.update_my_staff_profile(payload, caller)


@router.get("/staff/{account_id}/profile")
async def get_staff_profile(
    account_id: str,
    service: V3MapsProfilesService = Depends(get_v3_maps_profiles_service),
) -> dict[str, Any]:
    return service.get_staff_profile(account_id)
