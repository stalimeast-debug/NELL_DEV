"""Thin FastAPI router for M2 Organizer endpoints (zero app.repositories imports)."""

from __future__ import annotations

from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, Query, Response

from app.dependencies import (
    get_m2_export_stats_service,
    get_m2_organizer_service,
    require_roles,
)
from app.domain.models import Role, UserContext
from app.m2_organizer.export_stats import ExportStatsService
from app.m2_organizer.schemas import (
    EventResetRequest,
    ShiftCreateRequest,
    ShiftUpdateRequest,
    VolunteerCreateRequest,
    VolunteerLoginRequest,
    VolunteerMergeRequest,
    VolunteerUpdateRequest,
)
from app.m2_organizer.service import M2OrganizerService

router = APIRouter(tags=["m2-organizer"])


@router.post("/shifts", status_code=201)
async def create_shift(
    payload: ShiftCreateRequest,
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    service: M2OrganizerService = Depends(get_m2_organizer_service),
) -> dict[str, Any]:
    return service.create_shift(payload)


@router.patch("/shifts/{shift_id}")
async def update_shift(
    shift_id: str,
    payload: ShiftUpdateRequest,
    recalculate_hours: bool = Query(default=False),
    force_unassign_conflicting: bool = Query(default=False),
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    service: M2OrganizerService = Depends(get_m2_organizer_service),
) -> dict[str, Any]:
    return service.update_shift(
        shift_id,
        payload,
        recalculate_hours=recalculate_hours,
        force_unassign_conflicting=force_unassign_conflicting,
    )


@router.delete("/shifts/{shift_id}")
async def delete_shift(
    shift_id: str,
    archive_if_checked_in: bool = Query(default=False),
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    service: M2OrganizerService = Depends(get_m2_organizer_service),
) -> dict[str, Any]:
    return service.delete_shift(shift_id, archive_if_checked_in=archive_if_checked_in)


@router.post("/volunteers", status_code=201)
async def create_volunteer(
    payload: VolunteerCreateRequest,
    allow_duplicate: bool = Query(default=False),
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    service: M2OrganizerService = Depends(get_m2_organizer_service),
) -> dict[str, Any]:
    return service.create_volunteer(payload, allow_duplicate=allow_duplicate)


@router.post("/volunteers/merge")
async def merge_volunteers(
    payload: VolunteerMergeRequest,
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    service: M2OrganizerService = Depends(get_m2_organizer_service),
) -> dict[str, Any]:
    return service.merge_volunteers(payload.primary_id, payload.secondary_id)


@router.patch("/volunteers/{volunteer_id}")
async def update_volunteer(
    volunteer_id: str,
    payload: VolunteerUpdateRequest,
    force_unassign_conflicting: bool = Query(default=False),
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    service: M2OrganizerService = Depends(get_m2_organizer_service),
) -> dict[str, Any]:
    return service.update_volunteer(
        volunteer_id,
        payload,
        force_unassign_conflicting=force_unassign_conflicting,
    )


@router.delete("/volunteers/{volunteer_id}")
async def delete_volunteer(
    volunteer_id: str,
    archive_if_checked_in: bool = Query(default=False),
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    service: M2OrganizerService = Depends(get_m2_organizer_service),
) -> dict[str, Any]:
    return service.delete_volunteer(
        volunteer_id,
        archive_if_checked_in=archive_if_checked_in,
    )


@router.post("/event/reset")
async def reset_event(
    payload: EventResetRequest,
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    service: M2OrganizerService = Depends(get_m2_organizer_service),
) -> dict[str, Any]:
    return service.reset_event(confirm=payload.confirm, mode=payload.mode)


@router.post("/auth/volunteer-login")
async def volunteer_login(
    payload: VolunteerLoginRequest,
    service: M2OrganizerService = Depends(get_m2_organizer_service),
) -> dict[str, Any]:
    return service.volunteer_login(payload.identifier)


@router.get("/auth/demo-volunteers")
async def list_demo_volunteers(
    service: M2OrganizerService = Depends(get_m2_organizer_service),
) -> dict[str, Any]:
    return service.list_demo_volunteers(limit=25)


@router.get("/stats/overview")
async def get_stats_overview(
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    export_stats: ExportStatsService = Depends(get_m2_export_stats_service),
) -> dict[str, Any]:
    return export_stats.get_stats_overview()


@router.get("/export/timesheet.csv")
async def export_timesheet_csv(
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    export_stats: ExportStatsService = Depends(get_m2_export_stats_service),
) -> Response:
    content = export_stats.export_timesheet_csv()
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="timesheet.csv"'},
    )


@router.get("/export/schedule.csv")
async def export_schedule_csv(
    export_stats: ExportStatsService = Depends(get_m2_export_stats_service),
) -> Response:
    content = export_stats.export_schedule_csv()
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="schedule.csv"'},
    )
