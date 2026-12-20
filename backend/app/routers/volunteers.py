"""Volunteer router (frozen thin HTTP layer; delegates PII enforcement to service)."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.dependencies import (
    get_schedule_view_service,
    get_v3_governance_service,
    require_roles,
)
from app.domain.models import AvailabilityStatus, DayCode, Role, UserContext
from app.services.ports import ScheduleViewServicePort
from app.v3_governance.service import V3GovernanceService

router = APIRouter(prefix="/volunteers", tags=["volunteers"])


@router.get("")
async def list_volunteers(
    search: Optional[str] = Query(default=None),
    availability_status: Optional[AvailabilityStatus] = Query(default=None),
    day: Optional[DayCode] = Query(default=None),
    skill: Optional[str] = Query(default=None),
    user: UserContext = Depends(require_roles(Role.ORGANIZER, Role.COORDINATOR)),
    schedule_view: ScheduleViewServicePort = Depends(get_schedule_view_service),
    governance: V3GovernanceService = Depends(get_v3_governance_service),
) -> JSONResponse:
    payload = schedule_view.list_volunteers(
        actor=user,
        search=search,
        availability_status=availability_status,
        day=day,
    )
    return JSONResponse(
        content=governance.enrich_volunteers_payload(payload, skill_filter=skill)
    )


@router.get("/{volunteer_id}")
async def get_volunteer(
    volunteer_id: str,
    user: UserContext = Depends(
        require_roles(Role.ORGANIZER, Role.COORDINATOR, Role.VOLUNTEER)
    ),
    schedule_view: ScheduleViewServicePort = Depends(get_schedule_view_service),
    governance: V3GovernanceService = Depends(get_v3_governance_service),
) -> JSONResponse:
    payload = schedule_view.get_volunteer_detail(actor=user, volunteer_id=volunteer_id)
    return JSONResponse(content=governance.enrich_volunteer_detail(payload))
