"""Public and volunteer schedule router (frozen thin HTTP layer; no PII)."""

from typing import Any

from fastapi import APIRouter, Depends

from app.dependencies import get_schedule_view_service, require_roles
from app.domain.models import Role, UserContext
from app.services.ports import ScheduleViewServicePort

router = APIRouter(tags=["schedule"])


@router.get("/public/schedule")
async def public_schedule(
    schedule_view: ScheduleViewServicePort = Depends(get_schedule_view_service),
) -> dict[str, Any]:
    return schedule_view.get_public_schedule()


@router.get("/volunteer/my-schedule")
async def my_schedule(
    user: UserContext = Depends(require_roles(Role.VOLUNTEER)),
    schedule_view: ScheduleViewServicePort = Depends(get_schedule_view_service),
) -> dict[str, Any]:
    return schedule_view.get_volunteer_schedule(user.volunteer_id)
