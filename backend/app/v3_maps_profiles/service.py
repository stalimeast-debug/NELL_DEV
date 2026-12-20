"""Pure validation and URL helpers for V3 Wave 3 Venue & Post Maps and Staff Profiles.

Zero FastAPI/Starlette imports; raises existing DomainError subclasses only.
"""

from __future__ import annotations

import math
from typing import Optional
from urllib.parse import quote_plus, urlparse

from app.domain.errors import ValidationDomainError

MAX_AVATAR_URL_LEN = 512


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
