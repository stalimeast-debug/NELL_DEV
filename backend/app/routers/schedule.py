"""Public and volunteer schedule router (frozen thin HTTP layer; no PII)."""

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query

from app.dependencies import (
    get_optional_v3_caller,
    get_schedule_view_service,
    require_roles,
)
from app.domain.models import Role, UserContext
from app.services.ports import ScheduleViewServicePort
from app.v3_events.auth_compat import CallerContext

router = APIRouter(tags=["schedule"])


@router.get("/public/schedule")
async def public_schedule(
    event_id: Optional[str] = Query(default=None),
    all_events: bool = Query(default=False),
    caller: Optional[CallerContext] = Depends(get_optional_v3_caller),
    schedule_view: ScheduleViewServicePort = Depends(get_schedule_view_service),
) -> dict[str, Any]:
    return schedule_view.get_public_schedule(
        include_roster=(caller is not None),
        event_id=event_id,
        all_events=all_events,
    )


@router.get("/volunteer/my-schedule")
async def my_schedule(
    user: UserContext = Depends(require_roles(Role.VOLUNTEER)),
    schedule_view: ScheduleViewServicePort = Depends(get_schedule_view_service),
) -> dict[str, Any]:
    return schedule_view.get_volunteer_schedule(user.volunteer_id)
