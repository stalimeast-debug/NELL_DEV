"""Business logic for V3 Wave 2 Governance (pure Python, zero FastAPI/Starlette imports)."""

from __future__ import annotations

from typing import Any, Optional

from app.domain.errors import ForbiddenError, ValidationDomainError
from app.v3_accounts.errors import AccountNotFoundError
from app.v3_events.auth_compat import CallerContext
from app.v3_events.errors import EventNotFoundError
from app.v3_governance.errors import (
    ComplaintNotFoundError,
    SelfModerationForbiddenError,
)
from app.v3_governance.schemas import (
    CharterUpdateRequest,
    ComplaintCreateRequest,
    ComplaintUpdateRequest,
)
from app.v3_governance.store import V3GovernanceStore

_VALID_COMPLAINT_STATUSES: frozenset[str] = frozenset({"open", "reviewing", "resolved"})
_VALID_COMPLAINT_ROLES: frozenset[str] = frozenset({"organizer", "coordinator", "admin"})
_MIN_COMPLAINT_BODY_LEN = 10
_MAX_COMPLAINT_BODY_LEN = 4000


def _caller_identity_ids(caller: CallerContext) -> set[str]:
    return set(caller.account_candidate_ids()) | set(caller.staff_candidate_ids())


class V3GovernanceService:
    """Framework-free service implementing Charter and Anonymous Complaints."""

    def __init__(self, store: V3GovernanceStore) -> None:
        self._store = store

    # ------------------------------------------------------------------
    # Charter
    # ------------------------------------------------------------------

    def get_charter(self) -> dict[str, Any]:
        return self._store.get_charter()

    def update_charter(
        self,
        payload: CharterUpdateRequest,
        caller: CallerContext,
    ) -> dict[str, Any]:
        title = payload.title.strip()
        content_md = payload.content_md.strip()
        if not title:
            raise ValidationDomainError(
                "Charter title cannot be empty.",
                {"field": "title"},
            )
        if not content_md:
            raise ValidationDomainError(
                "Charter content cannot be empty.",
                {"field": "content_md"},
            )
        actor_id = caller.account_id or caller.user_id
        with self._store.transaction():
            return self._store.update_charter_in_tx(
                title=title,
                content_md=content_md,
                updated_by_account_id=actor_id,
            )

    # ------------------------------------------------------------------
    # Anonymous Complaints
    # ------------------------------------------------------------------

    def list_complaint_targets(
        self,
        caller: CallerContext,
        *,
        event_id: Optional[str] = None,
    ) -> dict[str, Any]:
        normalized_event_id = (event_id or "").strip() or None
        if normalized_event_id is not None and not self._store.event_exists(
            normalized_event_id
        ):
            raise EventNotFoundError(
                f"Event '{normalized_event_id}' was not found.",
                {"event_id": normalized_event_id},
            )

        exclude_ids = _caller_identity_ids(caller)
        items = self._store.list_staff_targets(
            event_id=normalized_event_id,
            exclude_ids=exclude_ids,
        )
        # Admin targets are exposed strictly to organizers only.
        if caller.role == "organizer":
            items.extend(self._store.list_active_admin_targets(exclude_ids))
        return {"items": items}

    def create_complaint(
        self,
        payload: ComplaintCreateRequest,
        caller: CallerContext,
    ) -> dict[str, Any]:
        if payload.target_role == "admin" and caller.role != "organizer":
            raise ForbiddenError(
                "Only organizers may submit complaints targeting an administrator.",
                {"target_role": "admin", "current_role": caller.role},
            )

        body = payload.body.strip()
        if len(body) < _MIN_COMPLAINT_BODY_LEN or len(body) > _MAX_COMPLAINT_BODY_LEN:
            raise ValidationDomainError(
                f"Complaint body must be between {_MIN_COMPLAINT_BODY_LEN} and {_MAX_COMPLAINT_BODY_LEN} characters.",
                {
                    "field": "body",
                    "min_length": _MIN_COMPLAINT_BODY_LEN,
                    "max_length": _MAX_COMPLAINT_BODY_LEN,
                },
            )

        target_account_id = payload.target_account_id.strip()
        if not target_account_id:
            raise ValidationDomainError(
                "target_account_id cannot be empty.",
                {"field": "target_account_id"},
            )

        target_account = self._store.get_account_public(target_account_id)
        if target_account is None:
            raise AccountNotFoundError(
                f"Account '{target_account_id}' was not found.",
                {"account_id": target_account_id},
            )

        if target_account["role"] != payload.target_role:
            raise ValidationDomainError(
                "Target account role does not match target_role.",
                {
                    "target_role": payload.target_role,
                    "account_role": target_account["role"],
                },
            )

        normalized_event_id = (payload.event_id or "").strip() or None
        if normalized_event_id is not None and not self._store.event_exists(
            normalized_event_id
        ):
            raise EventNotFoundError(
                f"Event '{normalized_event_id}' was not found.",
                {"event_id": normalized_event_id},
            )

        is_append_only = payload.target_role == "admin"
        caller_key = caller.account_id or caller.user_id
        reporter_hash = self._store.hash_reporter(caller_key)

        with self._store.transaction():
            return self._store.insert_complaint_in_tx(
                event_id=normalized_event_id,
                target_role=payload.target_role,
                target_account_id=target_account_id,
                category=payload.category,
                body=body,
                reporter_hash=reporter_hash,
                is_append_only=is_append_only,
            )

    def list_admin_complaints(
        self,
        caller: CallerContext,
        *,
        status: Optional[str] = None,
        target_role: Optional[str] = None,
        event_id: Optional[str] = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        normalized_status = (status or "").strip() or None
        if normalized_status is not None and normalized_status not in _VALID_COMPLAINT_STATUSES:
            raise ValidationDomainError(
                "Invalid complaint status filter.",
                {"field": "status", "allowed": sorted(_VALID_COMPLAINT_STATUSES)},
            )

        normalized_role = (target_role or "").strip() or None
        if normalized_role is not None and normalized_role not in _VALID_COMPLAINT_ROLES:
            raise ValidationDomainError(
                "Invalid target_role filter.",
                {"field": "target_role", "allowed": sorted(_VALID_COMPLAINT_ROLES)},
            )

        normalized_event_id = (event_id or "").strip() or None
        clamped_limit = max(1, min(int(limit), 200))

        total, items = self._store.list_complaints(
            exclude_target_ids=_caller_identity_ids(caller),
            status=normalized_status,
            target_role=normalized_role,
            event_id=normalized_event_id,
            limit=clamped_limit,
        )
        return {"total": total, "items": items}

    def update_admin_complaint(
        self,
        complaint_id: int,
        payload: ComplaintUpdateRequest,
        caller: CallerContext,
    ) -> dict[str, Any]:
        caller_ids = _caller_identity_ids(caller)
        update_resolution_note = "resolution_note" in payload.model_fields_set
        resolution_note: Optional[str] = None
        if update_resolution_note and payload.resolution_note is not None:
            resolution_note = payload.resolution_note.strip() or None

        with self._store.transaction():
            existing = self._store.get_complaint(complaint_id)
            if existing is None:
                raise ComplaintNotFoundError(
                    f"Complaint {complaint_id} was not found.",
                    {"complaint_id": complaint_id},
                )
            if existing["target_account_id"] in caller_ids:
                raise SelfModerationForbiddenError(
                    "Administrators cannot view or moderate complaints targeting themselves.",
                    {"complaint_id": complaint_id},
                )
            return self._store.update_complaint_in_tx(
                complaint_id,
                status=payload.status,
                update_resolution_note=update_resolution_note,
                resolution_note=resolution_note,
                reviewed_by_account_id=caller.account_id or caller.user_id,
            )
