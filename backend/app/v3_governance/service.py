"""Business logic for V3 Wave 2 Governance (pure Python, zero FastAPI/Starlette imports)."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from typing import Any, Optional

from app.domain.errors import (
    ForbiddenError,
    NotFoundError,
    ValidationDomainError,
    VolunteerNotFoundError,
)
from app.repositories.event_scope import DEFAULT_EVENT_ID, get_active_event_id
from app.v3_accounts.errors import AccountNotFoundError
from app.v3_events.auth_compat import CallerContext
from app.v3_events.errors import EventAccessDeniedError, EventNotFoundError
from app.v3_governance.errors import (
    ComplaintNotFoundError,
    SelfModerationForbiddenError,
)
from app.v3_governance.schemas import (
    CharterUpdateRequest,
    ComplaintCreateRequest,
    ComplaintUpdateRequest,
    VolunteerSocialLinksUpdateRequest,
    VolunteerSkillsUpdateRequest,
)
from app.v3_governance.store import V3GovernanceStore
from app.v3_maps_profiles.social_links import validate_social_links

_VALID_COMPLAINT_STATUSES: frozenset[str] = frozenset({"open", "reviewing", "resolved"})
_VALID_COMPLAINT_ROLES: frozenset[str] = frozenset({"organizer", "coordinator", "admin"})
_MIN_COMPLAINT_BODY_LEN = 10
_MAX_COMPLAINT_BODY_LEN = 4000
_TIER_RANK: dict[str, int] = {"newcomer": 0, "active": 1, "mentor": 2}

# Canonical Volunteer Skills Catalog (V5 Stretch)
SKILLS_CATALOG: tuple[dict[str, str], ...] = (
    {"key": "first_aid", "label": "First Aid", "group": "Safety"},
    {"key": "translation", "label": "Translation", "group": "Communication"},
    {"key": "it_support", "label": "IT Support", "group": "Technical"},
    {"key": "photography", "label": "Photography", "group": "Media"},
    {"key": "logistics", "label": "Logistics", "group": "Operations"},
    {"key": "hospitality", "label": "Hospitality", "group": "Guest Care"},
    {"key": "driving", "label": "Driving", "group": "Transport"},
    {"key": "accessibility_support", "label": "Accessibility Support", "group": "Inclusion"},
    {"key": "crowd_guidance", "label": "Crowd Guidance", "group": "Operations"},
    {"key": "sound_stage", "label": "Sound & Stage", "group": "Technical"},
)
_SKILLS_CATALOG_BY_KEY: dict[str, str] = {
    item["key"]: item["label"] for item in SKILLS_CATALOG
}
_MAX_VOLUNTEER_SKILLS = 10
_MIN_SKILL_LABEL_LEN = 2
_MAX_SKILL_LABEL_LEN = 40
_RO_TRANSLATION_TABLE = str.maketrans(
    {
        "ș": "s",
        "ş": "s",
        "ț": "t",
        "ţ": "t",
        "ă": "a",
        "â": "a",
        "î": "i",
    }
)


def normalize_skill_key(raw: str) -> str:
    """Normalize a skill label/key into an ASCII snake_case token."""
    text = str(raw).strip().lower().translate(_RO_TRANSLATION_TABLE)
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_only = "".join(
        ch for ch in decomposed if unicodedata.category(ch) != "Mn"
    )
    collapsed = re.sub(r"[^a-z0-9]+", "_", ascii_only)
    return collapsed.strip("_")


def _validate_and_normalize_skills(raw_skills: list[str]) -> list[tuple[str, str]]:
    if len(raw_skills) > 50:
        raise ValidationDomainError(
            "Too many skill entries supplied.",
            {"field": "skills", "max_items": _MAX_VOLUNTEER_SKILLS},
        )
    deduped: list[tuple[str, str]] = []
    seen_keys: set[str] = set()
    for item in raw_skills:
        if not isinstance(item, str):
            raise ValidationDomainError(
                "Skill labels must be strings.",
                {"field": "skills"},
            )
        trimmed = item.strip()
        if len(trimmed) < _MIN_SKILL_LABEL_LEN or len(trimmed) > _MAX_SKILL_LABEL_LEN:
            raise ValidationDomainError(
                f"Each skill must be between {_MIN_SKILL_LABEL_LEN} and {_MAX_SKILL_LABEL_LEN} characters.",
                {
                    "field": "skills",
                    "min_length": _MIN_SKILL_LABEL_LEN,
                    "max_length": _MAX_SKILL_LABEL_LEN,
                },
            )
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in trimmed):
            raise ValidationDomainError(
                "Skill labels cannot contain control characters.",
                {"field": "skills"},
            )
        key = normalize_skill_key(trimmed)
        if not key:
            raise ValidationDomainError(
                "Skill must contain at least one letter or digit.",
                {"field": "skills"},
            )
        if key in seen_keys:
            continue
        seen_keys.add(key)
        canonical_label = _SKILLS_CATALOG_BY_KEY.get(key, trimmed)
        deduped.append((key, canonical_label))
    if len(deduped) > _MAX_VOLUNTEER_SKILLS:
        raise ValidationDomainError(
            f"At most {_MAX_VOLUNTEER_SKILLS} skills are allowed per volunteer.",
            {"field": "skills", "max_items": _MAX_VOLUNTEER_SKILLS},
        )
    return deduped


def compute_experience_tier(
    *,
    events_count: int,
    completed_shifts_count: int,
    total_verified_hours: float,
    persisted_tier: Optional[str] = None,
) -> str:
    """Compute neutral volunteer experience tier, preserving any higher persisted tier."""
    if events_count >= 3 or total_verified_hours >= 20.0:
        computed = "mentor"
    elif events_count >= 1 and completed_shifts_count >= 1:
        computed = "active"
    else:
        computed = "newcomer"

    if persisted_tier in _TIER_RANK and _TIER_RANK[persisted_tier] > _TIER_RANK[computed]:
        return persisted_tier
    return computed


def _parse_json_list(raw: str) -> list[str]:
    try:
        parsed = json.loads(raw or "[]")
        if isinstance(parsed, list):
            return [str(x) for x in parsed]
    except ValueError:
        pass
    return []


def _extract_volunteer_pii(vol_row: dict[str, Any]) -> Optional[dict[str, Any]]:
    if not vol_row.get("pii_present"):
        return None
    return {
        "email": vol_row.get("pii_email"),
        "all_emails": _parse_json_list(vol_row.get("pii_all_emails_json", "[]")),
        "phone": vol_row.get("pii_phone"),
        "age": vol_row.get("pii_age"),
    }


def _caller_identity_ids(caller: CallerContext) -> set[str]:
    return set(caller.account_candidate_ids()) | set(caller.staff_candidate_ids())


class V3GovernanceService:
    """Framework-free service implementing Charter and Anonymous Complaints."""

    def __init__(
        self,
        store: V3GovernanceStore,
        email_service: Optional[Any] = None,
    ) -> None:
        self._store = store
        self._email_service = email_service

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
            updated = self._store.update_complaint_in_tx(
                complaint_id,
                status=payload.status,
                update_resolution_note=update_resolution_note,
                resolution_note=resolution_note,
                reviewed_by_account_id=caller.account_id or caller.user_id,
            )

        # Optional email update to target account — strictly ZERO reporter_hash/reporter_id.
        if self._email_service is not None:
            target_account_id = updated.get("target_account_id")
            if target_account_id and self._store._table_exists("accounts"):
                with self._store.lock:
                    row = self._store._conn.execute(
                        "SELECT email_norm, display_name FROM accounts WHERE id = ? LIMIT 1",
                        (str(target_account_id),),
                    ).fetchone()
                if row is not None and row["email_norm"]:
                    note_line = (
                        f"\nResolution note: {updated['resolution_note']}"
                        if updated.get("resolution_note")
                        else ""
                    )
                    self._email_service.queue_email(
                        event_id=updated.get("event_id"),
                        recipient_email=str(row["email_norm"]),
                        recipient_name=str(row["display_name"] or ""),
                        category="complaint_status",
                        subject=(
                            f"[Governance] Complaint #{complaint_id} status updated: "
                            f"{updated['status']}"
                        ),
                        body=(
                            f"A governance complaint in category '{updated['category']}' "
                            f"has been updated to status '{updated['status']}'.{note_line}\n"
                        ),
                    )
        return updated

    # ------------------------------------------------------------------
    # Cross-Event Volunteer Dossier & Hours Certificate
    # ------------------------------------------------------------------

    def get_volunteer_dossier(
        self,
        volunteer_id: str,
        caller: CallerContext,
        *,
        event_id: Optional[str] = None,
    ) -> dict[str, Any]:
        active_event_id = (event_id or "").strip() or get_active_event_id()
        if active_event_id != DEFAULT_EVENT_ID and not self._store.event_exists(
            active_event_id
        ):
            raise EventNotFoundError(
                f"Event '{active_event_id}' was not found.",
                {"event_id": active_event_id},
            )

        if volunteer_id == "me":
            if caller.role != "volunteer":
                raise VolunteerNotFoundError(
                    "Volunteer profile not found for this account.",
                    {"volunteer_id": "me"},
                )
            vol_row = self._store.find_volunteer_for_caller(
                active_event_id,
                volunteer_id=caller.volunteer_id,
                account_ids=caller.account_candidate_ids(),
            )
            if vol_row is None:
                raise VolunteerNotFoundError(
                    "Volunteer profile not found for this account.",
                    {"volunteer_id": "me"},
                )
        elif caller.role == "organizer":
            if not self._store.is_event_organizer(
                active_event_id, caller.staff_candidate_ids()
            ):
                raise EventAccessDeniedError(
                    f"You do not have organizer access to event '{active_event_id}'.",
                    {"event_id": active_event_id},
                )
            vol_row = self._store.get_volunteer_row(
                volunteer_id, event_id=active_event_id
            )
            if vol_row is None:
                foreign_row = self._store.get_volunteer_row(volunteer_id)
                if foreign_row is not None:
                    raise EventAccessDeniedError(
                        f"Volunteer '{volunteer_id}' does not belong to event '{active_event_id}'.",
                        {"event_id": active_event_id, "volunteer_id": volunteer_id},
                    )
                raise VolunteerNotFoundError(
                    f"Volunteer '{volunteer_id}' was not found.",
                    {"volunteer_id": volunteer_id},
                )
        else:
            vol_row = self._store.get_volunteer_row(
                volunteer_id, event_id=active_event_id
            )
            if vol_row is None:
                raise VolunteerNotFoundError(
                    f"Volunteer '{volunteer_id}' was not found.",
                    {"volunteer_id": volunteer_id},
                )

        linked_account_id: Optional[str] = vol_row.get("account_id")
        if linked_account_id is None and volunteer_id == "me":
            for candidate_id in caller.account_candidate_ids():
                if self._store.get_account_public(candidate_id) is not None:
                    linked_account_id = candidate_id
                    break
        if linked_account_id:
            linked_rows = self._store.list_volunteers_by_account_id(linked_account_id)
            if not any(r["id"] == vol_row["id"] for r in linked_rows):
                linked_rows.append(vol_row)
            account = self._store.get_account_public(linked_account_id)
            avatar_url = account["avatar_url"] if account is not None else None
            persisted_tier = account["experience_tier"] if account is not None else None
            opted_in_trainings = self._store.list_opted_in_trainings(linked_account_id)
        else:
            linked_rows = [vol_row]
            avatar_url = None
            persisted_tier = None
            opted_in_trainings = []

        linked_vol_ids = [r["id"] for r in linked_rows]
        skills_map = self._store.get_volunteer_skills_map(linked_vol_ids)
        aggregated_skills_by_key: dict[str, str] = {}
        for vid in linked_vol_ids:
            for label in skills_map.get(vid, []):
                skey = normalize_skill_key(label)
                if skey and skey not in aggregated_skills_by_key:
                    aggregated_skills_by_key[skey] = label
        aggregated_skills = sorted(
            aggregated_skills_by_key.values(),
            key=lambda lbl: (lbl.lower(), lbl),
        )
        verified_assignments = self._store.list_verified_assignments_for_volunteers(
            linked_vol_ids
        )
        total_verified_hours = round(
            sum(a["worked_hours"] for a in verified_assignments), 2
        )
        completed_shifts_count = len(verified_assignments)
        events_count = len({r["event_id"] for r in linked_rows})
        experience_tier = compute_experience_tier(
            events_count=events_count,
            completed_shifts_count=completed_shifts_count,
            total_verified_hours=total_verified_hours,
            persisted_tier=persisted_tier,
        )

        dossier: dict[str, Any] = {
            "volunteer_id": vol_row["id"],
            "account_id": linked_account_id,
            "display_name": vol_row["full_name"],
            "avatar_url": avatar_url,
            "experience_tier": experience_tier,
            "total_verified_hours": total_verified_hours,
            "events_count": events_count,
            "completed_shifts_count": completed_shifts_count,
            "opted_in_trainings": opted_in_trainings,
            "skills": aggregated_skills,
            "scope": "peer",
        }

        if caller.role == "organizer":
            dossier["scope"] = "organizer"
            dossier["organizer_event_context"] = {
                "event_id": active_event_id,
                "notes": _parse_json_list(vol_row.get("notes_json", "[]")),
                "preferred_post": vol_row.get("preferred_post"),
                "shifts_in_event": self._store.list_shifts_for_volunteer_in_event(
                    vol_row["id"], active_event_id
                ),
                "pii": _extract_volunteer_pii(vol_row),
            }

        is_self = caller.role == "volunteer" and (
            volunteer_id == "me"
            or vol_row["id"] == caller.volunteer_id
            or (
                linked_account_id is not None
                and linked_account_id in caller.account_candidate_ids()
            )
        )
        if is_self or caller.role in ("organizer", "admin"):
            resolved_links: Optional[dict[str, str]] = (
                self._store.get_volunteer_social_links(vol_row["id"])
            )
            if resolved_links is None:
                for alt_vol_id in linked_vol_ids:
                    if alt_vol_id == vol_row["id"]:
                        continue
                    candidate = self._store.get_volunteer_social_links(alt_vol_id)
                    if candidate is not None:
                        resolved_links = candidate
                        break
            if resolved_links is None and linked_account_id is not None:
                resolved_links = self._store.get_account_social_links(linked_account_id)
            dossier["social_links"] = resolved_links if resolved_links is not None else {}

        return dossier

    def update_my_social_links(
        self,
        payload: VolunteerSocialLinksUpdateRequest,
        caller: CallerContext,
    ) -> dict[str, Any]:
        active_event_id = get_active_event_id()
        clean_links = validate_social_links(payload.social_links)
        vol_row = self._store.find_volunteer_for_caller(
            active_event_id,
            volunteer_id=caller.volunteer_id,
            account_ids=caller.account_candidate_ids(),
        )
        if vol_row is None:
            raise VolunteerNotFoundError(
                "Volunteer profile not found in the active event.",
                {"event_id": active_event_id},
            )
        with self._store.transaction():
            saved = self._store.upsert_volunteer_social_links_in_tx(
                vol_row["id"],
                json.dumps(clean_links, sort_keys=True),
            )
        return {
            "volunteer_id": vol_row["id"],
            "social_links": saved,
        }

    def get_my_certificate(self, caller: CallerContext) -> dict[str, Any]:
        rows_by_id: dict[str, dict[str, Any]] = {}
        account_candidates = caller.account_candidate_ids()

        for row in self._store.list_volunteers_by_account_ids(account_candidates):
            rows_by_id[row["id"]] = row

        linked_account_id: Optional[str] = None
        if caller.volunteer_id:
            vol_row = self._store.get_volunteer_row(caller.volunteer_id)
            if vol_row is not None:
                rows_by_id[vol_row["id"]] = vol_row
                if vol_row.get("account_id"):
                    linked_account_id = vol_row["account_id"]
                    for row in self._store.list_volunteers_by_account_id(linked_account_id):
                        rows_by_id[row["id"]] = row

        if linked_account_id is None:
            for row in rows_by_id.values():
                if row.get("account_id"):
                    linked_account_id = row["account_id"]
                    break

        if linked_account_id is None:
            for candidate in account_candidates:
                if self._store.get_account_public(candidate) is not None:
                    linked_account_id = candidate
                    break

        account = (
            self._store.get_account_public(linked_account_id)
            if linked_account_id
            else None
        )
        persisted_tier = account["experience_tier"] if account is not None else None
        all_rows = list(rows_by_id.values())
        all_vol_ids = [r["id"] for r in all_rows]

        verified_assignments = self._store.list_verified_assignments_for_volunteers(
            all_vol_ids
        )
        total_verified_hours = round(
            sum(a["worked_hours"] for a in verified_assignments), 2
        )
        completed_shifts_count = len(verified_assignments)

        events_map: dict[str, dict[str, Any]] = {}
        for a in verified_assignments:
            ev_id = a["event_id"]
            entry = events_map.get(ev_id)
            if entry is None:
                entry = {
                    "event_id": ev_id,
                    "event_title": a["event_title"],
                    "start_date": a["start_date"],
                    "end_date": a["end_date"],
                    "verified_hours": 0.0,
                    "shifts_completed": 0,
                }
                events_map[ev_id] = entry
            entry["verified_hours"] = round(
                entry["verified_hours"] + a["worked_hours"], 2
            )
            entry["shifts_completed"] += 1

        events_breakdown = list(events_map.values())
        events_count = len({r["event_id"] for r in all_rows}) or len(events_breakdown)
        experience_tier = compute_experience_tier(
            events_count=events_count,
            completed_shifts_count=completed_shifts_count,
            total_verified_hours=total_verified_hours,
            persisted_tier=persisted_tier,
        )

        raw_trainings = (
            self._store.list_opted_in_trainings(linked_account_id)
            if linked_account_id
            else []
        )
        certificate_trainings = [
            {
                "training_id": t["training_id"],
                "title": t["title"],
                "completed_at": t["completed_at"],
            }
            for t in raw_trainings
        ]

        if account is not None:
            volunteer_name = account["display_name"]
        elif all_rows:
            volunteer_name = all_rows[0]["full_name"]
        else:
            volunteer_name = caller.display_name

        id_seed = "|".join(
            [
                linked_account_id or caller.volunteer_id or caller.user_id,
                str(total_verified_hours),
                ",".join(sorted(events_map.keys())),
            ]
        )
        digest = hashlib.sha256(id_seed.encode("utf-8")).hexdigest()[:12].upper()

        return {
            "certificate_id": f"CERT-{digest}",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "account_id": linked_account_id,
            "volunteer_name": volunteer_name,
            "experience_tier": experience_tier,
            "total_verified_hours": total_verified_hours,
            "events_count": events_count,
            "completed_shifts_count": completed_shifts_count,
            "events": events_breakdown,
            "opted_in_trainings": certificate_trainings,
        }

    # ------------------------------------------------------------------
    # Volunteer Skills (V5 Stretch)
    # ------------------------------------------------------------------

    def get_skills_catalog(self) -> dict[str, Any]:
        """Return canonical non-PII volunteer operational skills catalog."""
        return {"items": [dict(item) for item in SKILLS_CATALOG]}

    def update_my_skills(
        self,
        payload: VolunteerSkillsUpdateRequest,
        caller: CallerContext,
    ) -> dict[str, Any]:
        """Replace caller volunteer's declared operational skills in active event."""
        active_event_id = get_active_event_id()
        vol_row = self._store.find_volunteer_for_caller(
            active_event_id,
            volunteer_id=caller.volunteer_id,
            account_ids=caller.account_candidate_ids(),
        )
        if vol_row is None or vol_row["event_id"] != active_event_id:
            raise NotFoundError(
                f"Volunteer profile was not found in event '{active_event_id}'.",
                {"event_id": active_event_id},
            )
        normalized = _validate_and_normalize_skills(payload.skills)
        now = datetime.now(timezone.utc).isoformat()
        with self._store.transaction():
            self._store.replace_volunteer_skills_in_tx(
                vol_row["id"],
                normalized,
                now,
            )
        saved_labels = self._store.get_volunteer_skills(vol_row["id"])
        return {
            "volunteer_id": vol_row["id"],
            "skills": saved_labels,
        }

    # ------------------------------------------------------------------
    # Wave 1 Carryover: Volunteer Account-Link & Skills Enrichment
    # ------------------------------------------------------------------

    def enrich_volunteers_payload(
        self,
        payload: dict[str, Any],
        *,
        skill_filter: Optional[str] = None,
    ) -> dict[str, Any]:
        """Attach non-PII account links and skills; apply optional exact skill filter."""
        items = payload.get("items")
        if not isinstance(items, list):
            return payload
        links = self._store.get_volunteer_account_links(get_active_event_id())
        vol_ids = [
            str(item.get("id", ""))
            for item in items
            if isinstance(item, dict) and item.get("id")
        ]
        skills_map = self._store.get_volunteer_skills_map(vol_ids)
        for item in items:
            if not isinstance(item, dict):
                continue
            vol_id = str(item.get("id", ""))
            acc_id, link_status = links.get(vol_id, (None, "unlinked"))
            item["account_id"] = acc_id
            item["account_link_status"] = link_status
            item["skills"] = list(skills_map.get(vol_id, []))

        if skill_filter is not None and skill_filter.strip():
            target_key = normalize_skill_key(skill_filter)
            if not target_key:
                payload["items"] = []
                payload["total"] = 0
                return payload
            filtered = [
                item
                for item in items
                if isinstance(item, dict)
                and any(
                    normalize_skill_key(label) == target_key
                    for label in (item.get("skills") or [])
                )
            ]
            payload["items"] = filtered
            payload["total"] = len(filtered)
        return payload

    def enrich_volunteer_detail(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Attach non-PII account link and skills to a volunteer detail dict."""
        if not isinstance(payload, dict):
            return payload
        links = self._store.get_volunteer_account_links(get_active_event_id())
        vol_id = str(payload.get("id", ""))
        acc_id, link_status = links.get(vol_id, (None, "unlinked"))
        payload["account_id"] = acc_id
        payload["account_link_status"] = link_status
        payload["skills"] = self._store.get_volunteer_skills(vol_id)
        return payload
