"""Public system runtime mode endpoint (zero repository or sqlite3 imports)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.dependencies import get_system_mode_info

router = APIRouter(prefix="/system", tags=["system"])


class SystemModeResponse(BaseModel):
    mode: Literal["demo", "clean"]
    demo_enabled: bool
    db_kind: Literal["sqlite_file", "sqlite_memory"]


@router.get("/mode", response_model=SystemModeResponse)
async def get_system_mode() -> SystemModeResponse:
    return SystemModeResponse(**get_system_mode_info())
