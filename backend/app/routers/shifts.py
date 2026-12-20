"""Shifts & assignments router (frozen thin HTTP layer)."""

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.dependencies import (
    get_current_user,
    get_schedule_view_service,
    get_scheduler_service,
    require_roles,
)
from app.domain.models import DayCode, Role, UserContext
from app.schemas import AssignRequest, AutoAssignRequest
from app.services.ports import ScheduleViewServicePort, SchedulerServicePort
from app.services.serialization import (
    assignment_mutation_to_dict,
    auto_assign_to_dict,
    coverage_to_dict,
)

router = APIRouter(prefix="/shifts", tags=["shifts"])


@router.get("")
async def list_shifts(
    day: Optional[DayCode] = Query(default=None),
    post_key: Optional[str] = Query(default=None),
    only_uncovered: bool = Query(default=False),
    _user: UserContext = Depends(get_current_user),
    schedule_view: ScheduleViewServicePort = Depends(get_schedule_view_service),
) -> dict[str, Any]:
    return schedule_view.list_shifts(
        day=day,
        post_key=post_key,
        only_uncovered=only_uncovered,
    )


@router.post("/auto-assign")
async def auto_assign(
    payload: AutoAssignRequest,
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    scheduler: SchedulerServicePort = Depends(get_scheduler_service),
) -> dict[str, Any]:
    summary = scheduler.auto_assign(reset_existing=payload.reset_existing)
    return auto_assign_to_dict(summary)


@router.get("/{shift_id}/candidates")
async def get_candidates(
    shift_id: str,
    user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    scheduler: SchedulerServicePort = Depends(get_scheduler_service),
    schedule_view: ScheduleViewServicePort = Depends(get_schedule_view_service),
) -> JSONResponse:
    # Preserves M0.1 Volunteer[] shape (with organizer PII) plus additive ranking fields.
    infos = scheduler.list_candidates(shift_id=shift_id)
    listing = schedule_view.list_volunteers(actor=user)
    vols_by_id = {item["id"]: item for item in listing["items"]}
    items: list[dict[str, Any]] = []
    for info in infos:
        entry = dict(vols_by_id[info.id])
        entry["matches_preferred_post"] = info.matches_preferred_post
        entry["current_shifts_count"] = info.current_shifts_count
        items.append(entry)
    return JSONResponse(content={"shift_id": shift_id, "items": items})


@router.post("/{shift_id}/assignments", status_code=201)
async def assign_volunteer(
    shift_id: str,
    payload: AssignRequest,
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    scheduler: SchedulerServicePort = Depends(get_scheduler_service),
) -> dict[str, Any]:
    result = scheduler.assign(shift_id=shift_id, volunteer_id=payload.volunteer_id)
    return assignment_mutation_to_dict(result)


@router.delete("/{shift_id}/assignments/{volunteer_id}")
async def unassign_volunteer(
    shift_id: str,
    volunteer_id: str,
    reason: Optional[str] = Query(default=None, max_length=500),
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    scheduler: SchedulerServicePort = Depends(get_scheduler_service),
) -> dict[str, Any]:
    coverage = scheduler.unassign(
        shift_id=shift_id,
        volunteer_id=volunteer_id,
        reason=reason,
    )
    clean_reason = reason.strip() if reason is not None else None
    return {
        "shift_id": shift_id,
        "volunteer_id": volunteer_id,
        "reason": clean_reason,
        "shift_coverage": coverage_to_dict(coverage),
    }
