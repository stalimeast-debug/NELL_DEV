"""Thin FastAPI router for M2 Live endpoints (zero app.repositories imports)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.dependencies import get_m2_live_service, require_roles
from app.domain.models import Role, UserContext
from app.m2_live.schemas import SwapRequest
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
