"""Shared strict https:// social media links validator & JSON serializer.

Pure Python stdlib only — zero FastAPI, Starlette, Pydantic, or SQLite imports.
Single source of truth for events, accounts, staff/admin profiles, and volunteers.
"""

from __future__ import annotations

import json
from typing import Any, Optional
from urllib.parse import urlparse

ALLOWED_SOCIAL_KEYS: frozenset[str] = frozenset(
    {"website", "instagram", "facebook", "linkedin", "telegram"}
)
MAX_SOCIAL_URL_LEN = 300


def _validate_single_url(key: str, url: str) -> str:
    if len(url) > MAX_SOCIAL_URL_LEN:
        raise ValueError(
            f"Social link '{key}' exceeds {MAX_SOCIAL_URL_LEN} characters."
        )
    if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in url):
        raise ValueError(
            f"Social link '{key}' must not contain whitespace or control characters."
        )
    parsed = urlparse(url)
    if parsed.scheme.lower() != "https" or not parsed.netloc or not parsed.hostname:
        raise ValueError(
            f"Social link '{key}' must be a valid https:// URL with a non-empty hostname."
        )
    return url


def validate_social_links(raw: Optional[dict[str, Any]]) -> dict[str, str]:
    """Validate and canonicalize an allowlisted mapping of https:// social links."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError("social_links must be a JSON object.")

    cleaned: dict[str, str] = {}
    for key, value in raw.items():
        if not isinstance(key, str) or key not in ALLOWED_SOCIAL_KEYS:
            allowed = ", ".join(sorted(ALLOWED_SOCIAL_KEYS))
            raise ValueError(
                f"Unsupported social link key '{key}'. Allowed keys: {allowed}."
            )
        if value is None:
            continue
        if not isinstance(value, str):
            raise ValueError(f"Social link '{key}' must be a string URL.")
        url = value.strip()
        if not url:
            continue
        cleaned[key] = _validate_single_url(key, url)

    return {k: cleaned[k] for k in sorted(cleaned)}


def parse_social_links_json(raw: Optional[str]) -> dict[str, str]:
    """Safely parse persisted JSON into a canonical allowlisted https:// dict."""
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    if not isinstance(parsed, dict):
        return {}

    result: dict[str, str] = {}
    for key, value in parsed.items():
        if not isinstance(key, str) or key not in ALLOWED_SOCIAL_KEYS:
            continue
        if not isinstance(value, str):
            continue
        url = value.strip()
        if not url:
            continue
        try:
            result[key] = _validate_single_url(key, url)
        except ValueError:
            continue

    return {k: result[k] for k in sorted(result)}
