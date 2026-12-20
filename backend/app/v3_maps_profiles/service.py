"""Pure validation and URL helpers for V3 Wave 3 Venue & Post Maps and Staff Profiles.

Zero FastAPI/Starlette imports; raises existing DomainError subclasses only.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import quote_plus, urlparse

from app.domain.errors import ForbiddenError, ValidationDomainError
from app.v3_accounts.errors import AccountNotFoundError
from app.v3_events.auth_compat import CallerContext
from app.v3_events.errors import EventAccessDeniedError, EventNotFoundError
from app.v3_maps_profiles.schemas import (
    PostLocationUpdateRequest,
    StaffProfileUpdateRequest,
)
from app.v3_maps_profiles.social_links import validate_social_links
from app.v3_maps_profiles.store import V3MapsProfilesStore

MAX_AVATAR_URL_LEN = 512
MAX_POST_KEY_LEN = 64
MAX_POST_NAME_LEN = 120
MAX_DISPLAY_NAME_LEN = 120
MAX_DESCRIPTION_LEN = 1000
MAX_BIO_LEN = 1000
MAX_LOCATION_FIELD_LEN = 255


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _staff_alias_ids(account_id: str) -> tuple[str, ...]:
    if account_id == "acc_demo_organizer":
        return (account_id, "organizer")
    if account_id == "acc_demo_coordinator":
        return (account_id, "coordinator")
    if account_id in ("acc_demo_admin", "acc_bootstrap_admin"):
        return (account_id, "admin")
    return (account_id,)


def _validate_max_len(
    value: Optional[str],
    field: str,
    max_len: int,
) -> Optional[str]:
    cleaned = _clean_optional_str(value)
    if cleaned is not None and len(cleaned) > max_len:
        raise ValidationDomainError(
            f"{field} must not exceed {max_len} characters.",
            {"field": field, "max_length": max_len},
        )
    return cleaned


def _clean_optional_str(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def build_map_urls(
    maps_query: Optional[str],
    lat: Optional[float],
    lng: Optional[float],
    address: Optional[str] = None,
    location_name: Optional[str] = None,
) -> tuple[Optional[str], Optional[str]]:
    """Build free zero-key Google Maps embed and open URLs."""
    query_clean = _clean_optional_str(maps_query)
    address_clean = _clean_optional_str(address)
    location_clean = _clean_optional_str(location_name)

    query_expr: Optional[str] = None
    if query_clean:
        query_expr = quote_plus(query_clean)
    elif lat is not None and lng is not None:
        query_expr = f"{lat},{lng}"
    elif address_clean:
        query_expr = quote_plus(address_clean)
    elif location_clean:
        query_expr = quote_plus(location_clean)

    if not query_expr:
        return None, None
    return (
        f"https://maps.google.com/maps?q={query_expr}&z=15&output=embed",
        f"https://maps.google.com/maps?q={query_expr}",
    )


def validate_coordinates(
    lat: Optional[float],
    lng: Optional[float],
) -> tuple[Optional[float], Optional[float]]:
    """Validate optional (lat, lng) coordinate pair."""
    if lat is None and lng is None:
        return None, None
    if (lat is None) != (lng is None):
        raise ValidationDomainError(
            "Both lat and lng must be provided together.",
            {"fields": ["lat", "lng"]},
        )
    if isinstance(lat, bool) or isinstance(lng, bool):
        raise ValidationDomainError(
            "Coordinates must be valid numeric values.",
            {"fields": ["lat", "lng"]},
        )
    assert lat is not None and lng is not None
    lat_f = float(lat)
    lng_f = float(lng)
    if not math.isfinite(lat_f) or not math.isfinite(lng_f):
        raise ValidationDomainError(
            "Coordinates must be finite numbers.",
            {"fields": ["lat", "lng"]},
        )
    if lat_f < -90.0 or lat_f > 90.0:
        raise ValidationDomainError(
            "Latitude must be between -90 and 90 degrees.",
            {"field": "lat", "value": lat_f},
        )
    if lng_f < -180.0 or lng_f > 180.0:
        raise ValidationDomainError(
            "Longitude must be between -180 and 180 degrees.",
            {"field": "lng", "value": lng_f},
        )
    return lat_f, lng_f


def validate_avatar_url(raw: Optional[str]) -> Optional[str]:
    """Allow only safe http(s) URLs or single-slash relative paths; reject unsafe schemes."""
    cleaned = _clean_optional_str(raw)
    if cleaned is None:
        return None
    if len(cleaned) > MAX_AVATAR_URL_LEN:
        raise ValidationDomainError(
            f"avatar_url must not exceed {MAX_AVATAR_URL_LEN} characters.",
            {"field": "avatar_url"},
        )
    if any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise ValidationDomainError(
            "avatar_url must not contain whitespace or control characters.",
            {"field": "avatar_url"},
        )
    if cleaned.startswith("/"):
        if cleaned.startswith("//"):
            raise ValidationDomainError(
                "Protocol-relative avatar URLs are not allowed.",
                {"field": "avatar_url"},
            )
        return cleaned

    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https") or not parsed.netloc:
        raise ValidationDomainError(
            "avatar_url must use https://, http://, or a relative path starting with '/'.",
            {"field": "avatar_url", "scheme": scheme or None},
        )
    return cleaned


class V3MapsProfilesService:
    """Service layer for V3 Wave 3 Venue & Post Maps (REQ-V3-09) and Staff Profiles (REQ-V3-10)."""

    def __init__(self, store: V3MapsProfilesStore) -> None:
        self._store = store

    def get_event_map(self, event_id: str) -> dict[str, Any]:
        event = self._store.get_event_map_row(event_id)
        if event is None:
            raise EventNotFoundError(
                f"Event '{event_id}' was not found.",
                {"event_id": event_id},
            )

        location_name = _clean_optional_str(event["location_name"])
        address = _clean_optional_str(event["address"])
        assembly_point = _clean_optional_str(event["assembly_point"])
        maps_query = _clean_optional_str(event["maps_query"])
        lat = event["lat"]
        lng = event["lng"]
        venue_embed_url, venue_open_url = build_map_urls(
            maps_query,
            lat,
            lng,
            address=address,
            location_name=location_name,
        )
        venue = {
            "location_name": location_name,
            "address": address,
            "assembly_point": assembly_point,
            "lat": lat,
            "lng": lng,
            "maps_query": maps_query,
            "embed_url": venue_embed_url,
            "open_url": venue_open_url,
        }

        shift_posts = dict(self._store.list_shift_posts(event_id))
        saved_posts = {p["post_key"]: p for p in self._store.list_event_posts(event_id)}
        all_post_keys = sorted(set(shift_posts.keys()) | set(saved_posts.keys()))

        coord_ids = [
            str(p["coordinator_account_id"])
            for p in saved_posts.values()
            if p.get("coordinator_account_id")
        ]
        coord_names = self._store.get_display_names_by_ids(coord_ids)

        posts_out: list[dict[str, Any]] = []
        for post_key in all_post_keys:
            saved = saved_posts.get(post_key)
            if saved is not None:
                p_name = saved["post_name"]
                p_desc = saved["description"]
                p_assembly = saved["assembly_point"]
                p_lat = saved["lat"]
                p_lng = saved["lng"]
                p_query = saved["maps_query"]
                p_coord_id = saved["coordinator_account_id"]
            else:
                p_name = shift_posts[post_key]
                p_desc = None
                p_assembly = None
                p_lat = None
                p_lng = None
                p_query = None
                p_coord_id = None

            p_embed, p_open = build_map_urls(
                p_query,
                p_lat,
                p_lng,
                address=p_assembly,
            )
            posts_out.append(
                {
                    "post_key": post_key,
                    "post_name": p_name,
                    "description": p_desc,
                    "assembly_point": p_assembly,
                    "lat": p_lat,
                    "lng": p_lng,
                    "maps_query": p_query,
                    "embed_url": p_embed,
                    "open_url": p_open,
                    "coordinator_account_id": p_coord_id,
                    "coordinator_display_name": (
                        coord_names.get(p_coord_id) if p_coord_id else None
                    ),
                }
            )

        return {
            "event_id": event_id,
            "venue": venue,
            "posts": posts_out,
        }

    def upsert_post_location(
        self,
        event_id: str,
        post_key: str,
        payload: PostLocationUpdateRequest,
        caller: CallerContext,
    ) -> dict[str, Any]:
        event = self._store.get_event_map_row(event_id)
        if event is None:
            raise EventNotFoundError(
                f"Event '{event_id}' was not found.",
                {"event_id": event_id},
            )

        if not caller.is_admin:
            if not (
                caller.is_organizer
                and self._store.is_event_organizer(
                    event_id, caller.staff_candidate_ids()
                )
            ):
                raise EventAccessDeniedError(
                    f"You do not have organizer access to event '{event_id}'.",
                    {"event_id": event_id},
                )

        cleaned_post_key = post_key.strip()
        if not cleaned_post_key or len(cleaned_post_key) > MAX_POST_KEY_LEN:
            raise ValidationDomainError(
                f"post_key must be between 1 and {MAX_POST_KEY_LEN} characters.",
                {"field": "post_key"},
            )

        lat, lng = validate_coordinates(payload.lat, payload.lng)
        requested_post_name = _validate_max_len(
            payload.post_name, "post_name", MAX_POST_NAME_LEN
        )
        description = _validate_max_len(
            payload.description, "description", MAX_DESCRIPTION_LEN
        )
        assembly_point = _validate_max_len(
            payload.assembly_point, "assembly_point", MAX_LOCATION_FIELD_LEN
        )
        maps_query = _validate_max_len(
            payload.maps_query, "maps_query", MAX_LOCATION_FIELD_LEN
        )
        coordinator_account_id = _clean_optional_str(payload.coordinator_account_id)

        if coordinator_account_id is not None:
            coord_acc = self._store.get_account_role_and_name(coordinator_account_id)
            if coord_acc is None:
                raise AccountNotFoundError(
                    f"Account '{coordinator_account_id}' was not found.",
                    {"account_id": coordinator_account_id},
                )
            if coord_acc["role"] not in ("coordinator", "organizer"):
                raise ValidationDomainError(
                    "coordinator_account_id must reference a coordinator or organizer account.",
                    {
                        "field": "coordinator_account_id",
                        "role": coord_acc["role"],
                    },
                )

        with self._store.transaction():
            existing = self._store.get_event_post(event_id, cleaned_post_key)
            shift_posts = dict(self._store.list_shift_posts(event_id))
            resolved_post_name = (
                requested_post_name
                or (existing["post_name"] if existing is not None else None)
                or shift_posts.get(cleaned_post_key)
                or cleaned_post_key
            )
            saved = self._store.upsert_event_post(
                event_id=event_id,
                post_key=cleaned_post_key,
                post_name=resolved_post_name,
                description=description,
                assembly_point=assembly_point,
                lat=lat,
                lng=lng,
                maps_query=maps_query,
                coordinator_account_id=coordinator_account_id,
            )

        embed_url, open_url = build_map_urls(
            saved["maps_query"],
            saved["lat"],
            saved["lng"],
            address=saved["assembly_point"],
        )
        return {
            "event_id": saved["event_id"],
            "post_key": saved["post_key"],
            "post_name": saved["post_name"],
            "description": saved["description"],
            "assembly_point": saved["assembly_point"],
            "lat": saved["lat"],
            "lng": saved["lng"],
            "maps_query": saved["maps_query"],
            "embed_url": embed_url,
            "open_url": open_url,
            "coordinator_account_id": saved["coordinator_account_id"],
        }

    def _build_staff_profile(self, account: dict[str, Any]) -> dict[str, Any]:
        alias_ids = _staff_alias_ids(account["id"])
        curated_events = self._store.list_curated_events(alias_ids)
        post_keys: set[str] = set()
        for ev in curated_events:
            pk = ev.get("post_key")
            if pk:
                post_keys.add(str(pk))
        for pk in self._store.list_coordinator_post_keys(alias_ids):
            if pk:
                post_keys.add(str(pk))
        return {
            "account_id": account["id"],
            "display_name": account["display_name"],
            "role": account["role"],
            "avatar_url": account["avatar_url"],
            "bio": account["bio"],
            "social_links": dict(account.get("social_links") or {}),
            "curated_events": curated_events,
            "curated_posts": sorted(post_keys),
        }

    def get_staff_profile(self, account_id: str) -> dict[str, Any]:
        account = self._store.get_staff_account(account_id)
        if account is None:
            raise AccountNotFoundError(
                f"Staff profile '{account_id}' was not found.",
                {"account_id": account_id},
            )
        return self._build_staff_profile(account)

    def update_my_staff_profile(
        self,
        payload: StaffProfileUpdateRequest,
        caller: CallerContext,
    ) -> dict[str, Any]:
        if caller.role not in ("admin", "organizer", "coordinator"):
            raise ForbiddenError(
                "Only admins, organizers, and coordinators can update a staff profile.",
                {"role": caller.role},
            )

        account = self._store.find_staff_account_by_candidates(
            caller.staff_candidate_ids()
        )
        if account is None:
            raise AccountNotFoundError(
                "Staff account for caller was not found.",
                {"account_id": caller.account_id or caller.user_id},
            )

        fields_set = payload.model_fields_set
        updates: dict[str, Any] = {}

        if "display_name" in fields_set:
            if payload.display_name is None:
                raise ValidationDomainError(
                    "display_name cannot be null.",
                    {"field": "display_name"},
                )
            display_name = payload.display_name.strip()
            if not display_name:
                raise ValidationDomainError(
                    "display_name cannot be empty.",
                    {"field": "display_name"},
                )
            if len(display_name) > MAX_DISPLAY_NAME_LEN:
                raise ValidationDomainError(
                    f"display_name must not exceed {MAX_DISPLAY_NAME_LEN} characters.",
                    {"field": "display_name", "max_length": MAX_DISPLAY_NAME_LEN},
                )
            updates["display_name"] = display_name

        if "avatar_url" in fields_set:
            updates["avatar_url"] = validate_avatar_url(payload.avatar_url)

        if "bio" in fields_set:
            updates["bio"] = _validate_max_len(payload.bio, "bio", MAX_BIO_LEN)

        if "social_links" in fields_set:
            updates["social_links_json"] = json.dumps(
                validate_social_links(payload.social_links), sort_keys=True
            )

        if not updates:
            return self._build_staff_profile(account)

        updated = self._store.update_staff_profile(
            account["id"], updates, _utc_now_iso()
        )
        if updated is None:
            raise AccountNotFoundError(
                f"Staff account '{account['id']}' was not found.",
                {"account_id": account["id"]},
            )
        return self._build_staff_profile(updated)
