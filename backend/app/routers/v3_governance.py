"""Thin FastAPI router for V3 Wave 2 Governance (zero app.repositories imports)."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Query

from app.dependencies import (
    get_v3_caller,
    get_v3_governance_service,
    require_v3_roles,
)
from app.v3_events.auth_compat import ADMIN_ROLE_VALUE, CallerContext
from app.v3_governance.schemas import (
    CharterUpdateRequest,
    ComplaintCreateRequest,
    ComplaintUpdateRequest,
    VolunteerSocialLinksUpdateRequest,
    VolunteerSkillsUpdateRequest,
)
from app.v3_governance.service import V3GovernanceService

router = APIRouter(tags=["v3-governance"])


@router.get("/charter")
async def get_charter(
    service: V3GovernanceService = Depends(get_v3_governance_service),
) -> dict[str, Any]:
    return service.get_charter()


@router.put("/admin/charter")
async def update_charter(
    payload: CharterUpdateRequest,
    caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE)),
    service: V3GovernanceService = Depends(get_v3_governance_service),
) -> dict[str, Any]:
    return service.update_charter(payload, caller)


@router.get("/complaints/targets")
async def list_complaint_targets(
    event_id: Optional[str] = Query(default=None),
    caller: CallerContext = Depends(get_v3_caller),
    service: V3GovernanceService = Depends(get_v3_governance_service),
) -> dict[str, Any]:
    return service.list_complaint_targets(caller, event_id=event_id)


@router.post("/complaints", status_code=201)
async def create_complaint(
    payload: ComplaintCreateRequest,
    caller: CallerContext = Depends(get_v3_caller),
    service: V3GovernanceService = Depends(get_v3_governance_service),
) -> dict[str, Any]:
    return service.create_complaint(payload, caller)


@router.get("/admin/complaints")
async def list_admin_complaints(
    status: Optional[str] = Query(default=None),
    target_role: Optional[str] = Query(default=None),
    event_id: Optional[str] = Query(default=None),
    limit: int = Query(default=100),
    caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE)),
    service: V3GovernanceService = Depends(get_v3_governance_service),
) -> dict[str, Any]:
    return service.list_admin_complaints(
        caller,
        status=status,
        target_role=target_role,
        event_id=event_id,
        limit=limit,
    )


@router.patch("/admin/complaints/{complaint_id}")
async def update_admin_complaint(
    complaint_id: int,
    payload: ComplaintUpdateRequest,
    caller: CallerContext = Depends(require_v3_roles(ADMIN_ROLE_VALUE)),
    service: V3GovernanceService = Depends(get_v3_governance_service),
) -> dict[str, Any]:
    return service.update_admin_complaint(complaint_id, payload, caller)


@router.get("/volunteers/{volunteer_id}/dossier")
async def get_volunteer_dossier(
    volunteer_id: str,
    event_id: Optional[str] = Query(default=None),
    caller: CallerContext = Depends(get_v3_caller),
    service: V3GovernanceService = Depends(get_v3_governance_service),
) -> dict[str, Any]:
    return service.get_volunteer_dossier(volunteer_id, caller, event_id=event_id)


@router.get("/volunteer/me/certificate")
async def get_my_certificate(
    caller: CallerContext = Depends(require_v3_roles("volunteer")),
    service: V3GovernanceService = Depends(get_v3_governance_service),
) -> dict[str, Any]:
    return service.get_my_certificate(caller)


@router.put("/volunteer/me/social-links")
async def update_my_social_links(
    payload: VolunteerSocialLinksUpdateRequest,
    caller: CallerContext = Depends(require_v3_roles("volunteer")),
    service: V3GovernanceService = Depends(get_v3_governance_service),
) -> dict[str, Any]:
    return service.update_my_social_links(payload, caller)
# ---------------------------------------------------------------------------
# Volunteer Skills (V5 Stretch)
# ---------------------------------------------------------------------------


@router.get("/skills/catalog")
async def get_skills_catalog(
    service: V3GovernanceService = Depends(get_v3_governance_service),
) -> dict[str, Any]:
    return service.get_skills_catalog()


@router.put("/volunteer/me/skills")
async def update_my_skills(
    payload: VolunteerSkillsUpdateRequest,
    caller: CallerContext = Depends(require_v3_roles("volunteer")),
    service: V3GovernanceService = Depends(get_v3_governance_service),
) -> dict[str, Any]:
    return service.update_my_skills(payload, caller)
