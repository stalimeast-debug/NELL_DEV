"""Volunteer router (frozen thin HTTP layer; delegates PII enforcement to service)."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.dependencies import get_current_user, get_schedule_view_service, require_roles
from app.domain.models import AvailabilityStatus, DayCode, Role, UserContext
from app.services.ports import ScheduleViewServicePort

router = APIRouter(prefix="/volunteers", tags=["volunteers"])


@router.get("")
async def list_volunteers(
    search: Optional[str] = Query(default=None),
    availability_status: Optional[AvailabilityStatus] = Query(default=None),
    day: Optional[DayCode] = Query(default=None),
    user: UserContext = Depends(require_roles(Role.ORGANIZER, Role.COORDINATOR)),
    schedule_view: ScheduleViewServicePort = Depends(get_schedule_view_service),
) -> JSONResponse:
    payload = schedule_view.list_volunteers(
        actor=user,
        search=search,
        availability_status=availability_status,
        day=day,
    )
    return JSONResponse(content=payload)


@router.get("/{volunteer_id}")
async def get_volunteer(
    volunteer_id: str,
    user: UserContext = Depends(get_current_user),
    schedule_view: ScheduleViewServicePort = Depends(get_schedule_view_service),
) -> JSONResponse:
    payload = schedule_view.get_volunteer_detail(actor=user, volunteer_id=volunteer_id)
    return JSONResponse(content=payload)
