"""Thin FastAPI router for V3 Wave 1 Events endpoints (zero app.repositories imports)."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile

from app.dependencies import (
    get_optional_v3_caller,
    get_v3_events_service,
    require_v3_roles,
)
from app.v3_events.auth_compat import ADMIN_ROLE_VALUE, CallerContext
from app.v3_events.schemas import (
    EventApproveRequest,
    EventCreateRequest,
    EventStaffPutRequest,
    EventUpdateRequest,
)
from app.v3_events.service import V3EventsService

router = APIRouter(tags=["v3-events"])


@router.get("/events")
async def list_events(
    search: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    day: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    beginner_friendly: Optional[bool] = Query(default=None),
    status: Optional[str] = Query(default=None),
    post: Optional[str] = Query(default=None),
    caller: Optional[CallerContext] = Depends(get_optional_v3_caller),
    service: V3EventsService = Depends(get_v3_events_service),
) -> dict[str, Any]:
    return service.list_events(
        caller=caller,
        search=search,
        location=location,
        day=day,
        category=category,
        beginner_friendly=beginner_friendly,
        status=status,
        post=post,
    )


@router.get("/events/{event_id}")
async def get_event_detail(
    event_id: str,
    caller: Optional[CallerContext] = Depends(get_optional_v3_caller),
    service: V3EventsService = Depends(get_v3_events_service),
) -> dict[str, Any]:
    return service.get_event_detail(event_id, caller=caller)


@router.post("/events", status_code=201)
async def create_event(
    payload: EventCreateRequest,
    caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE, "organizer")),
    service: V3EventsService = Depends(get_v3_events_service),
) -> dict[str, Any]:
    return service.create_event(payload, caller=caller)


@router.patch("/events/{event_id}")
async def update_event(
    event_id: str,
    payload: EventUpdateRequest,
    caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE, "organizer")),
    service: V3EventsService = Depends(get_v3_events_service),
) -> dict[str, Any]:
    return service.update_event(event_id, payload, caller=caller)


@router.delete("/events/{event_id}")
async def delete_event(
    event_id: str,
    caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE, "organizer")),
    service: V3EventsService = Depends(get_v3_events_service),
) -> dict[str, Any]:
    return service.delete_event(event_id, caller=caller)


@router.post("/admin/events/{event_id}/approve")
async def approve_event(
    event_id: str,
    payload: EventApproveRequest,
    caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE)),
    service: V3EventsService = Depends(get_v3_events_service),
) -> dict[str, Any]:
    return service.approve_event(event_id, payload.status, caller=caller)


@router.put("/events/{event_id}/staff")
async def replace_event_staff(
    event_id: str,
    payload: EventStaffPutRequest,
    caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE)),
    service: V3EventsService = Depends(get_v3_events_service),
) -> dict[str, Any]:
    return service.replace_staff(event_id, payload.staff, caller=caller)


@router.post("/events/{event_id}/enroll", status_code=201)
async def enroll_in_event(
    event_id: str,
    caller: CallerContext = Depends(require_v3_roles("volunteer")),
    service: V3EventsService = Depends(get_v3_events_service),
) -> dict[str, Any]:
    return service.enroll_volunteer(event_id, caller=caller)


@router.delete("/events/{event_id}/enroll")
async def unenroll_from_event(
    event_id: str,
    caller: CallerContext = Depends(require_v3_roles("volunteer")),
    service: V3EventsService = Depends(get_v3_events_service),
) -> dict[str, Any]:
    return service.unenroll_volunteer(event_id, caller=caller)


@router.post("/events/{event_id}/cover")
async def upload_event_cover(
    event_id: str,
    file: UploadFile = File(...),
    caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE, "organizer")),
    service: V3EventsService = Depends(get_v3_events_service),
) -> dict[str, Any]:
    content = await file.read()
    return service.upload_event_cover(event_id, content, caller=caller)


@router.get("/events/{event_id}/cover")
async def get_event_cover(
    event_id: str,
    service: V3EventsService = Depends(get_v3_events_service),
) -> Response:
    data, media_type = service.get_event_cover(event_id)
    return Response(
        content=data,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=300"},
    )


@router.delete("/events/{event_id}/cover")
async def delete_event_cover(
    event_id: str,
    caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE, "organizer")),
    service: V3EventsService = Depends(get_v3_events_service),
) -> dict[str, Any]:
    return service.delete_event_cover(event_id, caller=caller)
