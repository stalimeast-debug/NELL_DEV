"""Business logic for V3 Events catalog, completeness, staff isolation, and enrollment.

Zero FastAPI/Starlette imports; throws DomainError subclasses only.
Strictly omits volunteer PII (`email`, `phone`, `age`, `is_minor`) from every response.
"""

from __future__ import annotations

import json
import re
import secrets
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import quote_plus

from app.domain.errors import (
    DomainError,
    ForbiddenError,
    NotFoundError,
    ValidationDomainError,
    VolunteerNotFoundError,
)
from app.domain.models import DayCode
from app.repositories.event_scope import DEFAULT_EVENT_ID, scope_entity_id
from app.v3_events.auth_compat import CallerContext
from app.v3_events.errors import (
    AlreadyEnrolledError,
    EventAccessDeniedError,
    EventNotFoundError,
    HasCheckinsError,
)
from app.v3_events.schemas import (
    EventCreateRequest,
    EventStaffMemberInput,
    EventUpdateRequest,
)
from app.v3_events.store import V3EventsStore
from app.v3_maps_profiles.social_links import validate_social_links

COMPLETENESS_CHECKS: tuple[str, ...] = (
    "description",
    "location",
    "dates",
    "assembly_point",
    "map_location",
    "assigned_coordinator",
    "shifts_defined",
    "all_shifts_covered",
)

_SLUG_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_EVENT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,63}$")
_WEEKDAY_TO_DAYCODE: tuple[str, ...] = (
    DayCode.MON.value,
    DayCode.TUE.value,
    DayCode.WED.value,
    DayCode.THU.value,
    DayCode.FRI.value,
    DayCode.SAT.value,
    DayCode.SUN.value,
)
_VALID_DAYCODES: frozenset[str] = frozenset(_WEEKDAY_TO_DAYCODE)


MAX_COVER_BYTES = 2 * 1024 * 1024
_COVER_EXTENSIONS: tuple[tuple[str, str], ...] = (
    ("jpg", "image/jpeg"),
    ("png", "image/png"),
    ("webp", "image/webp"),
)
_SAFE_FILE_ID_RE = re.compile(r"[^A-Za-z0-9_-]")


class InvalidInputError(DomainError):
    code = "INVALID_INPUT"
    http_status = 400


def _detect_image_type(content: bytes) -> tuple[str, str]:
    if content.startswith(b"\xff\xd8\xff"):
        return ("jpg", "image/jpeg")
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ("png", "image/png")
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return ("webp", "image/webp")
    raise InvalidInputError(
        "Unsupported image format. Upload a valid JPEG, PNG, or WebP image.",
        {"allowed_types": ["image/jpeg", "image/png", "image/webp"]},
    )


def _normalize_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.strip().lower()


def _slugify(value: str, fallback: str) -> str:
    norm = _normalize_text(value)
    slug = _SLUG_NON_ALNUM_RE.sub("-", norm).strip("-")
    return slug[:100] if slug else fallback


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_iso_date_safe(raw: Optional[str]) -> Optional[date]:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip())
    except ValueError:
        return None


def _event_date_weekdays(start_raw: Optional[str], end_raw: Optional[str]) -> set[str]:
    start_d = _parse_iso_date_safe(start_raw)
    end_d = _parse_iso_date_safe(end_raw)
    if start_d is None and end_d is None:
        return set()
    if start_d is not None and end_d is None:
        return {_WEEKDAY_TO_DAYCODE[start_d.weekday()]}
    if start_d is None and end_d is not None:
        return {_WEEKDAY_TO_DAYCODE[end_d.weekday()]}
    assert start_d is not None and end_d is not None
    if start_d > end_d:
        return set()
    span = min((end_d - start_d).days + 1, 7)
    return {_WEEKDAY_TO_DAYCODE[(start_d + timedelta(days=i)).weekday()] for i in range(span)}


def _build_venue_map(event: dict[str, Any]) -> dict[str, Any]:
    maps_query = (event.get("maps_query") or "").strip()
    lat = event.get("lat")
    lng = event.get("lng")
    address = (event.get("address") or "").strip()
    location_name = (event.get("location_name") or "").strip()

    query_expr: Optional[str] = None
    if maps_query:
        query_expr = quote_plus(maps_query)
    elif lat is not None and lng is not None:
        query_expr = f"{lat},{lng}"
    elif address:
        query_expr = quote_plus(address)
    elif location_name:
        query_expr = quote_plus(location_name)

    embed_url = (
        f"https://maps.google.com/maps?q={query_expr}&z=15&output=embed"
        if query_expr
        else None
    )
    open_url = f"https://maps.google.com/maps?q={query_expr}" if query_expr else None

    return {
        "location_name": location_name,
        "address": address,
        "lat": lat,
        "lng": lng,
        "maps_query": maps_query,
        "assembly_point": (event.get("assembly_point") or "").strip(),
        "embed_url": embed_url,
        "open_url": open_url,
    }


def compute_event_completeness(
    event: dict[str, Any],
    metrics: dict[str, Any],
) -> tuple[list[str], int]:
    """Compute deterministic ``(missing_fields, completeness_percent)`` across 8 checks."""
    missing: list[str] = []

    if not (event.get("description") or "").strip():
        missing.append("description")

    if not (event.get("location_name") or "").strip() and not (
        event.get("address") or ""
    ).strip():
        missing.append("location")

    start_d = _parse_iso_date_safe(event.get("start_date"))
    end_d = _parse_iso_date_safe(event.get("end_date"))
    if start_d is None or end_d is None or start_d > end_d:
        missing.append("dates")

    if not (event.get("assembly_point") or "").strip():
        missing.append("assembly_point")

    has_maps_query = bool((event.get("maps_query") or "").strip())
    has_coords = event.get("lat") is not None and event.get("lng") is not None
    if not has_maps_query and not has_coords:
        missing.append("map_location")

    if not metrics.get("has_coordinator", False):
        missing.append("assigned_coordinator")

    if int(metrics.get("shifts_count", 0)) < 1:
        missing.append("shifts_defined")

    if not metrics.get("all_shifts_covered", False):
        missing.append("all_shifts_covered")

    total_checks = len(COMPLETENESS_CHECKS)
    completed = total_checks - len(missing)
    percent = round(completed / total_checks * 100)
    return missing, int(percent)


class V3EventsService:
    """Implements V3 Wave 1 event catalog, CRUD, completeness, staff, and enrollment."""

    def __init__(self, store: V3EventsStore) -> None:
        self._store = store

    # ------------------------------------------------------------------
    # EventContextPort methods (shared with middleware & future waves)
    # ------------------------------------------------------------------

    def resolve_event_id(self, event_id: Optional[str]) -> str:
        resolved = (event_id or "").strip() or DEFAULT_EVENT_ID
        if resolved != DEFAULT_EVENT_ID and not self._store.event_exists(resolved):
            raise EventNotFoundError(
                f"Event '{resolved}' was not found.",
                {"event_id": resolved},
            )
        return resolved

    def require_event_access(
        self,
        caller: CallerContext,
        event_id: str,
        *,
        allow_coordinator: bool = False,
    ) -> None:
        if caller.is_admin:
            return
        allowed_staff_roles = {"organizer"}
        if allow_coordinator:
            allowed_staff_roles.add("coordinator")
        if caller.role not in allowed_staff_roles:
            raise ForbiddenError(
                "You do not have permission to access this event as staff.",
                {"event_id": event_id, "current_role": caller.role},
            )
        if not self._store.is_event_staff(
            event_id,
            caller.staff_candidate_ids(),
            staff_role=caller.role,
        ):
            raise EventAccessDeniedError(
                f"You do not have staff access to event '{event_id}'.",
                {"event_id": event_id},
            )

    def require_organizer_pii_scope(
        self,
        caller: CallerContext,
        event_id: str,
    ) -> bool:
        if not caller.is_organizer:
            return False
        return self._store.is_event_staff(
            event_id,
            caller.staff_candidate_ids(),
            staff_role="organizer",
        )

    # ------------------------------------------------------------------
    # Serialization helpers (strictly zero volunteer PII)
    # ------------------------------------------------------------------

    def _serialize_event_item(
        self,
        event: dict[str, Any],
        metrics: dict[str, Any],
        *,
        is_enrolled: bool,
    ) -> dict[str, Any]:
        missing_fields, completeness_percent = compute_event_completeness(event, metrics)
        return {
            **event,
            "missing_fields": missing_fields,
            "completeness_percent": completeness_percent,
            "is_enrolled": is_enrolled,
            "shifts_count": int(metrics["shifts_count"]),
            "volunteers_count": int(metrics["volunteers_count"]),
        }

    def _serialize_event_detail(
        self,
        event: dict[str, Any],
        *,
        caller: Optional[CallerContext],
    ) -> dict[str, Any]:
        event_id = event["id"]
        metrics = self._store.get_event_operational_metrics(event_id)
        is_enrolled = False
        if caller is not None and caller.is_volunteer:
            enrolled_row = self._store.find_enrolled_volunteer_row(
                event_id,
                volunteer_id=caller.volunteer_id,
                account_ids=caller.account_candidate_ids(),
                include_archived=False,
            )
            is_enrolled = enrolled_row is not None
        base = self._serialize_event_item(event, metrics, is_enrolled=is_enrolled)
        base["staff"] = self._store.get_event_staff(event_id)
        base["venue_map"] = _build_venue_map(event)
        return base

    # ------------------------------------------------------------------
    # 1. GET /api/v1/events
    # ------------------------------------------------------------------

    def list_events(
        self,
        *,
        caller: Optional[CallerContext],
        search: Optional[str] = None,
        location: Optional[str] = None,
        day: Optional[str] = None,
        category: Optional[str] = None,
        beginner_friendly: Optional[bool] = None,
        status: Optional[str] = None,
        post: Optional[str] = None,
    ) -> dict[str, Any]:
        events = self._store.list_events()

        is_admin = caller is not None and caller.is_admin
        is_staff = caller is not None and caller.role in ("organizer", "coordinator")
        staff_event_ids = (
            self._store.list_staff_event_ids(caller.staff_candidate_ids())
            if is_staff and caller is not None
            else set()
        )
        enrolled_event_ids = (
            self._store.list_enrolled_event_ids(
                volunteer_id=caller.volunteer_id,
                account_ids=caller.account_candidate_ids(),
            )
            if caller is not None and caller.is_volunteer
            else set()
        )

        search_norm = _normalize_text(search) if search else ""
        location_norm = _normalize_text(location) if location else ""
        category_norm = _normalize_text(category) if category else ""
        post_norm = _normalize_text(post).replace("_", " ").strip() if post else ""
        day_raw = day.strip().lower() if day else ""
        day_iso = _parse_iso_date_safe(day_raw) if day_raw else None
        status_filter = status.strip().lower() if status else None

        items: list[dict[str, Any]] = []
        for event in events:
            ev_status = event["status"]
            # Visibility rules: non-staff callers see strictly "published" events.
            if is_admin:
                visible = True
            elif is_staff:
                visible = ev_status == "published" or event["id"] in staff_event_ids
            else:
                visible = ev_status == "published"

            if not visible:
                continue

            if status_filter is not None and ev_status != status_filter:
                continue

            if beginner_friendly is not None and bool(event["beginner_friendly"]) != beginner_friendly:
                continue

            if category_norm and _normalize_text(event["category"]) != category_norm:
                continue

            if location_norm:
                loc_haystack = (
                    f"{_normalize_text(event['location_name'])} "
                    f"{_normalize_text(event['address'])}"
                )
                if location_norm not in loc_haystack:
                    continue

            if search_norm:
                haystack = " ".join(
                    _normalize_text(str(event.get(field) or ""))
                    for field in (
                        "title",
                        "description",
                        "location_name",
                        "address",
                        "category",
                    )
                )
                if search_norm not in haystack:
                    continue

            if post_norm:
                shift_posts = self._store.get_event_shift_posts(event["id"])
                matched_post = any(
                    post_norm in _normalize_text(pname).replace("_", " ")
                    or post_norm in _normalize_text(pkey).replace("_", " ")
                    for pname, pkey in shift_posts
                )
                if not matched_post:
                    continue

            metrics = self._store.get_event_operational_metrics(event["id"])

            if day_raw:
                if day_raw in _VALID_DAYCODES:
                    event_days = set(metrics["shift_days"]) | _event_date_weekdays(
                        event.get("start_date"), event.get("end_date")
                    )
                    if day_raw not in event_days:
                        continue
                elif day_iso is not None:
                    start_d = _parse_iso_date_safe(event.get("start_date"))
                    end_d = _parse_iso_date_safe(event.get("end_date"))
                    if start_d is not None and end_d is not None:
                        if not (start_d <= day_iso <= end_d):
                            continue
                    elif start_d is not None:
                        if start_d != day_iso:
                            continue
                    else:
                        continue
                else:
                    continue

            items.append(
                self._serialize_event_item(
                    event,
                    metrics,
                    is_enrolled=event["id"] in enrolled_event_ids,
                )
            )

        return {"total": len(items), "items": items}

    # ------------------------------------------------------------------
    # 2. GET /api/v1/events/{event_id}
    # ------------------------------------------------------------------

    def get_event_detail(
        self,
        event_id: str,
        *,
        caller: Optional[CallerContext],
    ) -> dict[str, Any]:
        event = self._store.get_event(event_id)
        if event is None:
            raise EventNotFoundError(
                f"Event '{event_id}' was not found.",
                {"event_id": event_id},
            )
        if event["status"] != "published":
            if caller is None or caller.is_volunteer:
                raise EventNotFoundError(
                    f"Event '{event_id}' was not found.",
                    {"event_id": event_id},
                )
            if not caller.is_admin and not self._store.is_event_staff(
                event_id,
                caller.staff_candidate_ids(),
                staff_role=caller.role,
            ):
                raise EventAccessDeniedError(
                    f"You do not have staff access to event '{event_id}'.",
                    {"event_id": event_id},
                )
        return self._serialize_event_detail(event, caller=caller)

    # ------------------------------------------------------------------
    # 3. POST /api/v1/events
    # ------------------------------------------------------------------

    def create_event(
        self,
        payload: EventCreateRequest,
        *,
        caller: CallerContext,
    ) -> dict[str, Any]:
        with self._store.transaction():
            if payload.id is not None:
                event_id = payload.id.strip()
                if not _EVENT_ID_RE.match(event_id):
                    raise ValidationDomainError(
                        "Invalid event ID format. Use letters, digits, '_' or '-'.",
                        {"field": "id", "value": event_id},
                    )
                if self._store.event_exists(event_id):
                    raise ValidationDomainError(
                        f"Event '{event_id}' already exists.",
                        {"field": "id", "event_id": event_id},
                    )
            else:
                event_id = f"evt_{secrets.token_hex(4)}"
                while self._store.event_exists(event_id):
                    event_id = f"evt_{secrets.token_hex(4)}"

            base_slug = _slugify(payload.slug or payload.title, event_id.lower())
            slug = base_slug
            suffix = 2
            while self._store.slug_exists(slug):
                slug = f"{base_slug}-{suffix}"
                suffix += 1

            # Organizers always create events in "draft" status until admin approves.
            if caller.is_admin:
                status = payload.status or "draft"
            else:
                status = "draft"

            now = _utc_now_iso()
            creator_account_id = caller.account_id or caller.user_id
            event_record = {
                "id": event_id,
                "slug": slug,
                "title": payload.title,
                "description": (payload.description or "").strip(),
                "category": (payload.category or "").strip() or "general",
                "location_name": (payload.location_name or "").strip(),
                "address": (payload.address or "").strip(),
                "lat": payload.lat,
                "lng": payload.lng,
                "maps_query": (payload.maps_query or "").strip(),
                "assembly_point": (payload.assembly_point or "").strip(),
                "start_date": payload.start_date,
                "end_date": payload.end_date,
                "beginner_friendly": bool(payload.beginner_friendly),
                "status": status,
                "cover_image_url": payload.cover_image_url or "",
                "social_links_json": json.dumps(
                    validate_social_links(payload.social_links), sort_keys=True
                ),
                "created_by_account_id": creator_account_id,
                "created_at": now,
                "updated_at": now,
            }
            self._store.insert_event(event_record)

            if caller.is_organizer:
                self._store.add_event_staff_in_tx(
                    event_id,
                    creator_account_id,
                    "organizer",
                    None,
                )

        created = self._store.get_event(event_id)
        assert created is not None
        return self._serialize_event_detail(created, caller=caller)

    # ------------------------------------------------------------------
    # 4. PATCH /api/v1/events/{event_id}
    # ------------------------------------------------------------------

    def update_event(
        self,
        event_id: str,
        payload: EventUpdateRequest,
        *,
        caller: CallerContext,
    ) -> dict[str, Any]:
        with self._store.transaction():
            event = self._store.get_event(event_id)
            if event is None:
                raise EventNotFoundError(
                    f"Event '{event_id}' was not found.",
                    {"event_id": event_id},
                )
            self.require_event_access(caller, event_id, allow_coordinator=False)

            fields_set = payload.model_fields_set
            updates: dict[str, Any] = {}
            if "title" in fields_set and payload.title is not None:
                updates["title"] = payload.title.strip()

            for str_field in (
                "description",
                "category",
                "location_name",
                "address",
                "maps_query",
                "assembly_point",
            ):
                if str_field in fields_set:
                    raw_val = getattr(payload, str_field)
                    cleaned = "" if raw_val is None else raw_val.strip()
                    if str_field == "category" and not cleaned:
                        cleaned = "general"
                    updates[str_field] = cleaned

            for nullable_field in ("lat", "lng", "start_date", "end_date"):
                if nullable_field in fields_set:
                    updates[nullable_field] = getattr(payload, nullable_field)

            if "beginner_friendly" in fields_set and payload.beginner_friendly is not None:
                updates["beginner_friendly"] = bool(payload.beginner_friendly)

            if "cover_image_url" in fields_set:
                updates["cover_image_url"] = payload.cover_image_url or ""

            if "social_links" in fields_set:
                updates["social_links_json"] = json.dumps(
                    validate_social_links(payload.social_links), sort_keys=True
                )

            if "status" in fields_set and payload.status is not None:
                if not caller.is_admin and payload.status == "published":
                    raise ForbiddenError(
                        "Only platform administrators can publish events.",
                        {"event_id": event_id, "requested_status": payload.status},
                    )
                updates["status"] = payload.status

            if updates:
                updates["updated_at"] = _utc_now_iso()
                self._store.update_event(event_id, updates)

        updated = self._store.get_event(event_id)
        assert updated is not None
        return self._serialize_event_detail(updated, caller=caller)

    # ------------------------------------------------------------------
    # 5. DELETE /api/v1/events/{event_id}
    # ------------------------------------------------------------------

    def delete_event(
        self,
        event_id: str,
        *,
        caller: CallerContext,
    ) -> dict[str, Any]:
        with self._store.transaction():
            event = self._store.get_event(event_id)
            if event is None:
                raise EventNotFoundError(
                    f"Event '{event_id}' was not found.",
                    {"event_id": event_id},
                )
            self.require_event_access(caller, event_id, allow_coordinator=False)

            preserved_checkins = self._store.count_event_checkins(event_id)
            if preserved_checkins > 0 or event_id == DEFAULT_EVENT_ID:
                self._store.update_event(
                    event_id,
                    {"status": "archived", "updated_at": _utc_now_iso()},
                )
                return {
                    "event_id": event_id,
                    "deleted": False,
                    "archived": True,
                    "status": "archived",
                    "preserved_checkins": preserved_checkins,
                }

            self._store.delete_event_cascade_in_tx(event_id)
            self._remove_cover_files(event_id)
            return {
                "event_id": event_id,
                "deleted": True,
                "archived": False,
                "status": "deleted",
                "preserved_checkins": 0,
            }

    # ------------------------------------------------------------------
    # Event cover upload / serve / delete helpers
    # ------------------------------------------------------------------

    def _safe_cover_stem(self, event_id: str) -> str:
        return _SAFE_FILE_ID_RE.sub("_", event_id)

    def _cover_events_dir(self):
        return self._store.resolve_uploads_dir() / "events"

    def _remove_cover_files(self, event_id: str) -> None:
        events_dir = self._cover_events_dir()
        safe_id = self._safe_cover_stem(event_id)
        for ext, _mime in _COVER_EXTENSIONS:
            candidate = events_dir / f"{safe_id}.{ext}"
            if candidate.exists():
                candidate.unlink(missing_ok=True)

    def upload_event_cover(
        self,
        event_id: str,
        content: bytes,
        *,
        caller: CallerContext,
    ) -> dict[str, Any]:
        event = self._store.get_event(event_id)
        if event is None:
            raise EventNotFoundError(
                f"Event '{event_id}' was not found.",
                {"event_id": event_id},
            )
        self.require_event_access(caller, event_id, allow_coordinator=False)

        if not content:
            raise InvalidInputError(
                "Uploaded cover image is empty.",
                {"field": "file"},
            )
        if len(content) > MAX_COVER_BYTES:
            raise InvalidInputError(
                "Cover image exceeds the 2 MB maximum size limit.",
                {"field": "file", "max_bytes": MAX_COVER_BYTES, "size_bytes": len(content)},
            )
        ext, _media_type = _detect_image_type(content)
        events_dir = self._cover_events_dir()
        events_dir.mkdir(parents=True, exist_ok=True)
        self._remove_cover_files(event_id)
        target_path = events_dir / f"{self._safe_cover_stem(event_id)}.{ext}"
        target_path.write_bytes(content)

        cover_url = f"/api/v1/events/{event_id}/cover?v={int(time.time())}"
        with self._store.transaction():
            self._store.update_event(
                event_id,
                {"cover_image_url": cover_url, "updated_at": _utc_now_iso()},
            )
        updated = self._store.get_event(event_id)
        assert updated is not None
        return self._serialize_event_detail(updated, caller=caller)

    def get_event_cover(self, event_id: str) -> tuple[bytes, str]:
        event = self._store.get_event(event_id)
        if event is None:
            raise EventNotFoundError(
                f"Event '{event_id}' was not found.",
                {"event_id": event_id},
            )
        events_dir = self._cover_events_dir()
        safe_id = self._safe_cover_stem(event_id)
        for ext, media_type in _COVER_EXTENSIONS:
            candidate = events_dir / f"{safe_id}.{ext}"
            if candidate.is_file():
                return (candidate.read_bytes(), media_type)
        raise NotFoundError(
            f"Event '{event_id}' does not have an uploaded cover image.",
            {"event_id": event_id},
        )

    def delete_event_cover(
        self,
        event_id: str,
        *,
        caller: CallerContext,
    ) -> dict[str, Any]:
        event = self._store.get_event(event_id)
        if event is None:
            raise EventNotFoundError(
                f"Event '{event_id}' was not found.",
                {"event_id": event_id},
            )
        self.require_event_access(caller, event_id, allow_coordinator=False)
        self._remove_cover_files(event_id)
        with self._store.transaction():
            self._store.update_event(
                event_id,
                {"cover_image_url": "", "updated_at": _utc_now_iso()},
            )
        updated = self._store.get_event(event_id)
        assert updated is not None
        return self._serialize_event_detail(updated, caller=caller)

    # ------------------------------------------------------------------
    # 6. POST /api/v1/admin/events/{event_id}/approve
    # ------------------------------------------------------------------

    def approve_event(
        self,
        event_id: str,
        status: str,
        *,
        caller: CallerContext,
    ) -> dict[str, Any]:
        with self._store.transaction():
            event = self._store.get_event(event_id)
            if event is None:
                raise EventNotFoundError(
                    f"Event '{event_id}' was not found.",
                    {"event_id": event_id},
                )
            self._store.update_event(
                event_id,
                {"status": status, "updated_at": _utc_now_iso()},
            )
        updated = self._store.get_event(event_id)
        assert updated is not None
        return self._serialize_event_detail(updated, caller=caller)

    # ------------------------------------------------------------------
    # 7. PUT /api/v1/events/{event_id}/staff
    # ------------------------------------------------------------------

    def replace_staff(
        self,
        event_id: str,
        staff_inputs: list[EventStaffMemberInput],
        *,
        caller: Optional[CallerContext] = None,
    ) -> dict[str, Any]:
        with self._store.transaction():
            event = self._store.get_event(event_id)
            if event is None:
                raise EventNotFoundError(
                    f"Event '{event_id}' was not found.",
                    {"event_id": event_id},
                )
            deduped: dict[tuple[str, str], dict[str, Any]] = {}
            for item in staff_inputs:
                key = (item.account_id, item.staff_role)
                deduped[key] = {
                    "account_id": item.account_id,
                    "staff_role": item.staff_role,
                    "post_key": item.post_key,
                }
            self._store.replace_event_staff_in_tx(event_id, list(deduped.values()))

        event_after = self._store.get_event(event_id)
        assert event_after is not None
        detail = self._serialize_event_detail(event_after, caller=caller)
        detail["event_id"] = event_id
        return detail

    # ------------------------------------------------------------------
    # 8. POST /api/v1/events/{event_id}/enroll
    # ------------------------------------------------------------------

    def enroll_volunteer(
        self,
        event_id: str,
        *,
        caller: CallerContext,
    ) -> dict[str, Any]:
        with self._store.transaction():
            event = self._store.get_event(event_id)
            if event is None or event["status"] != "published":
                raise EventNotFoundError(
                    f"Published event '{event_id}' was not found.",
                    {"event_id": event_id},
                )

            existing = self._store.find_enrolled_volunteer_row(
                event_id,
                volunteer_id=caller.volunteer_id,
                account_ids=caller.account_candidate_ids(),
                include_archived=True,
            )
            if existing is not None and existing["archived"] == 0:
                raise AlreadyEnrolledError(
                    f"You are already enrolled in event '{event_id}'.",
                    {"event_id": event_id, "volunteer_id": existing["id"]},
                )

            acc_key = caller.account_id or caller.user_id
            if event_id == DEFAULT_EVENT_ID and caller.volunteer_id:
                base_vid = caller.volunteer_id.split(":", 1)[-1]
                target_vol_id = scope_entity_id(base_vid, event_id)
            else:
                target_vol_id = scope_entity_id(f"enr_{acc_key}", event_id)

            enrolled_id = self._store.enroll_volunteer_in_tx(
                event_id,
                target_volunteer_id=target_vol_id,
                full_name=caller.display_name,
                account_id=caller.account_id or caller.user_id,
                reactivate_existing_id=existing["id"] if existing is not None else None,
            )

        return {
            "event_id": event_id,
            "volunteer_id": enrolled_id,
            "enrolled": True,
            "is_enrolled": True,
        }

    # ------------------------------------------------------------------
    # 9. DELETE /api/v1/events/{event_id}/enroll
    # ------------------------------------------------------------------

    def unenroll_volunteer(
        self,
        event_id: str,
        *,
        caller: CallerContext,
    ) -> dict[str, Any]:
        with self._store.transaction():
            event = self._store.get_event(event_id)
            if event is None:
                raise EventNotFoundError(
                    f"Event '{event_id}' was not found.",
                    {"event_id": event_id},
                )

            existing = self._store.find_enrolled_volunteer_row(
                event_id,
                volunteer_id=caller.volunteer_id,
                account_ids=caller.account_candidate_ids(),
                include_archived=False,
            )
            if existing is None:
                raise VolunteerNotFoundError(
                    f"You are not enrolled in event '{event_id}'.",
                    {"event_id": event_id},
                )

            checkins_count = self._store.count_volunteer_checkins_in_event(
                event_id,
                existing["id"],
            )
            if checkins_count > 0:
                raise HasCheckinsError(
                    "Cannot unenroll from this event because check-in history already exists.",
                    {
                        "event_id": event_id,
                        "volunteer_id": existing["id"],
                        "checkins_count": checkins_count,
                    },
                )

            self._store.unenroll_volunteer_in_tx(event_id, existing["id"])

        return {
            "event_id": event_id,
            "volunteer_id": existing["id"],
            "enrolled": False,
            "is_enrolled": False,
            "unenrolled": True,
        }
