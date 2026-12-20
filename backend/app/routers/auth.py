"""Authentication router (frozen thin HTTP layer)."""

from typing import Any, Optional

from fastapi import APIRouter, Depends, Response

from app.dependencies import get_bearer_token, get_current_user, get_security_service
from app.domain.models import UserContext
from app.schemas import LoginRequest
from app.services.ports import SecurityServicePort
from app.services.serialization import user_to_dict

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
async def login(
    payload: LoginRequest,
    security: SecurityServicePort = Depends(get_security_service),
) -> dict[str, Any]:
    token, user = security.login(
        payload.username,
        payload.password,
        volunteer_id=payload.volunteer_id,
    )
    return {"token": token, "user": user_to_dict(user)}


@router.get("/me")
async def me(user: UserContext = Depends(get_current_user)) -> dict[str, Any]:
    return user_to_dict(user)


@router.post("/logout", status_code=204)
async def logout(
    token: Optional[str] = Depends(get_bearer_token),
    _user: UserContext = Depends(get_current_user),
    security: SecurityServicePort = Depends(get_security_service),
) -> Response:
    if token:
        security.logout(token)
    return Response(status_code=204)
