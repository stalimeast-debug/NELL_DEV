"""Development/demo helper to reset persisted SQLite demo fixtures."""

from fastapi import APIRouter

from app.dependencies import reset_state

router = APIRouter(prefix="/dev", tags=["dev"])


@router.post("/reset")
async def reset_dev_state() -> dict[str, bool]:
    reset_state()
    return {"reset": True}
