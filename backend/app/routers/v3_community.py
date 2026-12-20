"""Thin FastAPI router for V3 Wave 3 Community (zero app.repositories imports)."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, Query

from app.dependencies import get_v3_community_service, require_v3_roles
from app.v3_community.schemas import PuzzleCompleteRequest, SwapRequestCreate
from app.v3_community.service import V3CommunityService
from app.v3_events.auth_compat import CallerContext

router = APIRouter(tags=["v3-community"])


@router.get("/volunteer/swap-requests")
async def list_swap_requests(
    event_id: Optional[str] = Query(default=None),
    caller: CallerContext = Depends(require_v3_roles("volunteer")),
    service: V3CommunityService = Depends(get_v3_community_service),
) -> dict[str, Any]:
    return service.list_swap_requests(caller, event_id=event_id)


@router.post("/volunteer/shifts/{shift_id}/swap-request", status_code=201)
async def create_swap_request(
    shift_id: str,
    payload: Optional[SwapRequestCreate] = Body(default=None),
    caller: CallerContext = Depends(require_v3_roles("volunteer")),
    service: V3CommunityService = Depends(get_v3_community_service),
) -> dict[str, Any]:
    reason = payload.reason if payload is not None else None
    return service.create_swap_request(shift_id, reason, caller)


@router.delete("/volunteer/swap-requests/{request_id}")
async def cancel_swap_request(
    request_id: int,
    caller: CallerContext = Depends(require_v3_roles("volunteer")),
    service: V3CommunityService = Depends(get_v3_community_service),
) -> dict[str, Any]:
    return service.cancel_swap_request(request_id, caller)


@router.post("/volunteer/swap-requests/{request_id}/accept")
async def accept_swap_request(
    request_id: int,
    caller: CallerContext = Depends(require_v3_roles("volunteer")),
    service: V3CommunityService = Depends(get_v3_community_service),
) -> dict[str, Any]:
    return service.accept_swap_request(request_id, caller)


@router.get("/community/daily-puzzle")
async def get_daily_puzzle(
    caller: CallerContext = Depends(require_v3_roles("volunteer")),
    service: V3CommunityService = Depends(get_v3_community_service),
) -> dict[str, Any]:
    return service.get_daily_puzzle(caller)


@router.post("/community/daily-puzzle/complete")
async def complete_daily_puzzle(
    payload: PuzzleCompleteRequest,
    caller: CallerContext = Depends(require_v3_roles("volunteer")),
    service: V3CommunityService = Depends(get_v3_community_service),
) -> dict[str, Any]:
    return service.complete_daily_puzzle(payload, caller)
