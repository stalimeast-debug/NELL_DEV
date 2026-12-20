"""Thin FastAPI router for M2 Live endpoints (zero app.repositories imports)."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, Query

from app.dependencies import get_m2_live_service, require_roles
from app.domain.models import Role, UserContext
from app.m2_live.schemas import (
    AvailabilityUpdateRequest,
    DropShiftRequest,
    SwapRequest,
    WalkInApplyRequest,
)
from app.m2_live.service import M2LiveService

router = APIRouter(tags=["m2-live"])


@router.get("/shifts/{shift_id}/swap-candidates")
async def get_swap_candidates(
    shift_id: str,
    _user: UserContext = Depends(require_roles(Role.ORGANIZER, Role.COORDINATOR)),
    service: M2LiveService = Depends(get_m2_live_service),
) -> dict[str, Any]:
    return service.list_swap_candidates(shift_id)


@router.post("/shifts/{shift_id}/swap")
async def swap_shift_volunteer(
    shift_id: str,
    payload: SwapRequest,
    user: UserContext = Depends(require_roles(Role.ORGANIZER, Role.COORDINATOR)),
    service: M2LiveService = Depends(get_m2_live_service),
) -> dict[str, Any]:
    return service.swap_volunteer(
        shift_id=shift_id,
        out_volunteer_id=payload.out_volunteer_id,
        in_volunteer_id=payload.in_volunteer_id,
        reason=payload.reason,
        actor=user,
    )


@router.get("/volunteer/open-shifts")
async def list_open_shifts(
    user: UserContext = Depends(require_roles(Role.VOLUNTEER)),
    service: M2LiveService = Depends(get_m2_live_service),
) -> dict[str, Any]:
    return service.list_open_shifts(user)


@router.post("/volunteer/shifts/{shift_id}/signup", status_code=201)
async def signup_for_shift(
    shift_id: str,
    user: UserContext = Depends(require_roles(Role.VOLUNTEER)),
    service: M2LiveService = Depends(get_m2_live_service),
) -> dict[str, Any]:
    return service.signup_for_shift(shift_id, user)


@router.post("/volunteer/shifts/{shift_id}/drop")
async def drop_shift(
    shift_id: str,
    payload: Optional[DropShiftRequest] = Body(default=None),
    user: UserContext = Depends(require_roles(Role.VOLUNTEER)),
    service: M2LiveService = Depends(get_m2_live_service),
) -> dict[str, Any]:
    return service.drop_shift(
        shift_id,
        payload.reason if payload is not None else None,
        user,
    )


@router.put("/volunteer/me/availability")
async def update_my_availability(
    payload: AvailabilityUpdateRequest,
    user: UserContext = Depends(require_roles(Role.VOLUNTEER)),
    service: M2LiveService = Depends(get_m2_live_service),
) -> dict[str, Any]:
    return service.update_my_availability(payload.availability_slots, user)


@router.post("/volunteers/apply", status_code=201)
async def apply_walk_in(
    payload: WalkInApplyRequest,
    service: M2LiveService = Depends(get_m2_live_service),
) -> dict[str, Any]:
    return service.apply_walk_in(payload)


@router.delete("/volunteer/me/application")
async def withdraw_my_application(
    user: UserContext = Depends(require_roles(Role.VOLUNTEER)),
    service: M2LiveService = Depends(get_m2_live_service),
) -> dict[str, Any]:
    return service.withdraw_my_application(user)


@router.get("/notifications")
async def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50),
    event_id: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    all_events: bool = Query(default=False),
    user: UserContext = Depends(
        require_roles(Role.ORGANIZER, Role.COORDINATOR, Role.VOLUNTEER)
    ),
    service: M2LiveService = Depends(get_m2_live_service),
) -> dict[str, Any]:
    return service.list_notifications(
        user,
        unread_only=unread_only,
        limit=limit,
        event_id=event_id,
        category=category,
        all_events=all_events,
    )


@router.post("/notifications/read-all")
async def mark_all_notifications_read(
    user: UserContext = Depends(
        require_roles(Role.ORGANIZER, Role.COORDINATOR, Role.VOLUNTEER)
    ),
    service: M2LiveService = Depends(get_m2_live_service),
) -> dict[str, Any]:
    return service.mark_all_notifications_read(user)


@router.post("/notifications/{notification_id}/read")
async def mark_notification_read(
    notification_id: int,
    user: UserContext = Depends(
        require_roles(Role.ORGANIZER, Role.COORDINATOR, Role.VOLUNTEER)
    ),
    service: M2LiveService = Depends(get_m2_live_service),
) -> dict[str, Any]:
    return service.mark_notification_read(notification_id, user)


@router.get("/events/log")
async def list_event_log(
    event_type: Optional[str] = Query(default=None),
    shift_id: Optional[str] = Query(default=None),
    limit: int = Query(default=100),
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    service: M2LiveService = Depends(get_m2_live_service),
) -> dict[str, Any]:
    return service.list_event_log(
        event_type=event_type,
        shift_id=shift_id,
        limit=limit,
    )
