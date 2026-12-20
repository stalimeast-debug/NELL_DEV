"""Thin FastAPI router for V3 Wave 2 Trainings & Reminders (zero app.repositories imports)."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query

from app.dependencies import (
    get_optional_v3_caller,
    get_v3_trainings_service,
    require_v3_roles,
)
from app.v3_events.auth_compat import ADMIN_ROLE_VALUE, CallerContext
from app.v3_trainings.schemas import (
    ShiftConfirmRequest,
    ShiftReminderRequest,
    TrainingCompleteRequest,
    TrainingCreateRequest,
    TrainingReviewRequest,
    TrainingUpdateRequest,
)
from app.v3_trainings.service import V3TrainingsService

router = APIRouter(tags=["v3-trainings"])


@router.get("/trainings")
async def list_trainings(
    status: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    caller: Optional[CallerContext] = Depends(get_optional_v3_caller),
    service: V3TrainingsService = Depends(get_v3_trainings_service),
) -> dict[str, Any]:
    return service.list_trainings(
        caller,
        status=status,
        category=category,
        search=search,
    )


@router.get("/trainings/{training_id}")
async def get_training(
    training_id: str,
    caller: Optional[CallerContext] = Depends(get_optional_v3_caller),
    service: V3TrainingsService = Depends(get_v3_trainings_service),
) -> dict[str, Any]:
    return service.get_training(training_id, caller)


@router.post("/trainings", status_code=201)
async def create_training(
    payload: TrainingCreateRequest,
    caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE, "organizer")),
    service: V3TrainingsService = Depends(get_v3_trainings_service),
) -> dict[str, Any]:
    return service.create_training(payload, caller)


@router.patch("/trainings/{training_id}")
async def update_training(
    training_id: str,
    payload: TrainingUpdateRequest,
    caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE, "organizer")),
    service: V3TrainingsService = Depends(get_v3_trainings_service),
) -> dict[str, Any]:
    return service.update_training(training_id, payload, caller)


@router.post("/admin/trainings/{training_id}/review")
async def review_training(
    training_id: str,
    payload: TrainingReviewRequest,
    caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE)),
    service: V3TrainingsService = Depends(get_v3_trainings_service),
) -> dict[str, Any]:
    return service.review_training(training_id, payload, caller)


@router.post("/trainings/{training_id}/complete")
async def complete_training(
    training_id: str,
    payload: TrainingCompleteRequest,
    caller: CallerContext = Depends(require_v3_roles("volunteer")),
    service: V3TrainingsService = Depends(get_v3_trainings_service),
) -> dict[str, Any]:
    return service.complete_training(training_id, payload, caller)


@router.post("/shifts/{shift_id}/reminders")
async def send_shift_reminders(
    shift_id: str,
    payload: ShiftReminderRequest,
    _caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE, "organizer")),
    service: V3TrainingsService = Depends(get_v3_trainings_service),
) -> dict[str, Any]:
    return service.send_shift_reminders(shift_id, payload)


@router.post("/volunteer/shifts/{shift_id}/confirm")
async def confirm_volunteer_shift(
    shift_id: str,
    payload: ShiftConfirmRequest,
    caller: CallerContext = Depends(require_v3_roles("volunteer")),
    service: V3TrainingsService = Depends(get_v3_trainings_service),
) -> dict[str, Any]:
    return service.confirm_volunteer_shift(shift_id, payload, caller)
