"""Check-in router (frozen thin HTTP layer)."""

from typing import Any

from fastapi import APIRouter, Depends

from app.dependencies import get_checkin_service, require_roles
from app.domain.models import Role, UserContext
from app.schemas import CheckinRequest
from app.services.ports import CheckinServicePort
from app.services.serialization import checkin_result_to_dict

router = APIRouter(prefix="/shifts", tags=["checkin"])


@router.put("/{shift_id}/assignments/{volunteer_id}/checkin")
async def checkin_volunteer(
    shift_id: str,
    volunteer_id: str,
    payload: CheckinRequest,
    _user: UserContext = Depends(require_roles(Role.COORDINATOR, Role.ORGANIZER)),
    checkin_service: CheckinServicePort = Depends(get_checkin_service),
) -> dict[str, Any]:
    result = checkin_service.record_checkin(
        shift_id=shift_id,
        volunteer_id=volunteer_id,
        status=payload.checkin_status,
        late_minutes=payload.late_minutes,
    )
    return checkin_result_to_dict(result)
