"""Thin FastAPI router for V3 Wave 1 admin account management (zero app.repositories imports)."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Query, UploadFile

from app.dependencies import get_v3_accounts_service, require_roles
from app.domain.errors import InvalidCsvError
from app.domain.models import Role, UserContext
from app.v3_accounts.schemas import AccountCreateRequest, AccountUpdateRequest
from app.v3_accounts.service import V3AccountsService

router = APIRouter(prefix="/admin", tags=["v3-accounts"])

_ALLOWED_CSV_CONTENT_TYPES = {"text/csv", "application/vnd.ms-excel", "text/plain"}


def _validate_csv_upload_metadata(file: UploadFile) -> None:
    filename = (file.filename or "").lower()
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if not filename.endswith(".csv") and content_type not in _ALLOWED_CSV_CONTENT_TYPES:
        raise InvalidCsvError(
            "Please upload a .csv file.",
            {"filename": file.filename or "", "content_type": content_type},
        )


@router.get("/accounts")
async def list_accounts(
    role: Optional[Role] = Query(default=None),
    status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=100),
    _user: UserContext = Depends(require_roles(Role.ADMIN)),
    service: V3AccountsService = Depends(get_v3_accounts_service),
) -> dict[str, Any]:
    return service.list_accounts(role=role, status=status, search=search, limit=limit)


@router.post("/accounts", status_code=201)
async def create_account(
    payload: AccountCreateRequest,
    _user: UserContext = Depends(require_roles(Role.ADMIN)),
    service: V3AccountsService = Depends(get_v3_accounts_service),
) -> dict[str, Any]:
    return service.create_account(payload)


@router.patch("/accounts/{account_id}")
async def update_account(
    account_id: str,
    payload: AccountUpdateRequest,
    _user: UserContext = Depends(require_roles(Role.ADMIN)),
    service: V3AccountsService = Depends(get_v3_accounts_service),
) -> dict[str, Any]:
    return service.update_account(account_id, payload)


@router.post("/accounts/import")
async def import_accounts_csv(
    file: UploadFile = File(...),
    _user: UserContext = Depends(require_roles(Role.ADMIN)),
    service: V3AccountsService = Depends(get_v3_accounts_service),
) -> dict[str, Any]:
    content = await file.read()
    if content and content.strip() and b"\x00" not in content:
        _validate_csv_upload_metadata(file)
    return service.import_accounts_csv(content)


@router.post(
    "/events/{event_id}/volunteers/{volunteer_id}/promote-account",
    status_code=201,
)
async def promote_volunteer_to_account(
    event_id: str,
    volunteer_id: str,
    _user: UserContext = Depends(require_roles(Role.ADMIN)),
    service: V3AccountsService = Depends(get_v3_accounts_service),
) -> dict[str, Any]:
    return service.promote_volunteer_to_account(event_id, volunteer_id)
