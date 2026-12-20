"""Pydantic v2 request schemas for V3 Wave 3 Community (zero FastAPI/Starlette imports)."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel


class SwapRequestCreate(BaseModel):
    reason: Optional[str] = None


class PuzzleCompleteRequest(BaseModel):
    puzzle_date: str
    moves_count: int
    duration_sec: int
