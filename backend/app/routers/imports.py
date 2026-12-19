"""CSV import router (frozen thin HTTP layer)."""

from typing import Any

from fastapi import APIRouter, Depends, File, UploadFile

from app.dependencies import get_import_service, require_roles
from app.domain.errors import InvalidCsvError
from app.domain.models import Role, UserContext
from app.services.ports import ImportServicePort
from app.services.serialization import import_report_to_dict, shifts_import_to_dict

router = APIRouter(prefix="/import", tags=["import"])

ALLOWED_CONTENT_TYPES = {"text/csv", "application/vnd.ms-excel", "text/plain"}


def _validate_upload_metadata(file: UploadFile) -> None:
    filename = (file.filename or "").lower()
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if not filename.endswith(".csv") and content_type not in ALLOWED_CONTENT_TYPES:
        raise InvalidCsvError(
            "Please upload a .csv file.",
            {"filename": file.filename or "", "content_type": content_type},
        )


@router.post("/shifts")
async def import_shifts(
    file: UploadFile = File(...),
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    import_service: ImportServicePort = Depends(get_import_service),
) -> dict[str, Any]:
    content = await file.read()
    if content and content.strip() and b"\x00" not in content:
        _validate_upload_metadata(file)
    result = import_service.import_shifts(content)
    return shifts_import_to_dict(result)


@router.post("/volunteers")
async def import_volunteers(
    file: UploadFile = File(...),
    _user: UserContext = Depends(require_roles(Role.ORGANIZER)),
    import_service: ImportServicePort = Depends(get_import_service),
) -> dict[str, Any]:
    content = await file.read()
    if content and content.strip() and b"\x00" not in content:
        _validate_upload_metadata(file)
    report = import_service.import_volunteers(content)
    return import_report_to_dict(report)
