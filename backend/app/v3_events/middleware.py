"""ASGI middleware binding active event_id via ContextVar and enforcing event_staff isolation.

This is the sole module inside ``app.v3_events`` permitted to import Starlette/FastAPI
HTTP primitives. All other ``v3_events`` modules remain framework-free.
"""

from __future__ import annotations

from typing import Any, Callable, Optional
from urllib.parse import parse_qs

from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import API_PREFIX
from app.domain.errors import DomainError
from app.errors import error_response
from app.repositories.event_scope import DEFAULT_EVENT_ID, use_event_id
from app.services.ports import SecurityServicePort
from app.v3_events.auth_compat import resolve_caller_optional
from app.v3_events.store import V3EventsStore

_PUBLIC_OR_AUTH_EXACT_PATHS: frozenset[str] = frozenset(
    {
        f"{API_PREFIX}/public/schedule",
        f"{API_PREFIX}/export/schedule.csv",
        f"{API_PREFIX}/health",
    }
)


def _extract_header(scope: Scope, target_name: bytes) -> Optional[str]:
    for raw_key, raw_val in scope.get("headers", ()):
        if raw_key.lower() == target_name:
            value = raw_val.decode("latin-1").strip()
            return value or None
    return None


def _extract_bearer_token(scope: Scope) -> Optional[str]:
    header = _extract_header(scope, b"authorization")
    if not header:
        return None
    parts = header.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def _extract_event_id(scope: Scope) -> Optional[str]:
    raw_qs = scope.get("query_string", b"")
    if raw_qs:
        parsed = parse_qs(raw_qs.decode("latin-1"), keep_blank_values=False)
        values = parsed.get("event_id")
        if values:
            candidate = values[0].strip()
            if candidate:
                return candidate
    header_val = _extract_header(scope, b"x-event-id")
    if header_val:
        return header_val
    return None


def _is_middleware_excluded_path(path: str) -> bool:
    if not path.startswith(f"{API_PREFIX}/"):
        return True
    if path == f"{API_PREFIX}/admin" or path.startswith(f"{API_PREFIX}/admin/"):
        return True
    if path == f"{API_PREFIX}/events/log":
        return False
    if path == f"{API_PREFIX}/events" or path.startswith(f"{API_PREFIX}/events/"):
        return True
    # V3 Wave 2/3 global (non-event-scoped) prefixes
    if path == f"{API_PREFIX}/charter":
        return True
    if path == f"{API_PREFIX}/complaints" or path.startswith(f"{API_PREFIX}/complaints/"):
        return True
    if path == f"{API_PREFIX}/trainings" or path.startswith(f"{API_PREFIX}/trainings/"):
        return True
    if path.startswith(f"{API_PREFIX}/staff/"):
        return True
    if path.startswith(f"{API_PREFIX}/community/"):
        return True
    if path == f"{API_PREFIX}/volunteer/me/certificate":
        return True
    return False


def _is_staff_check_exempt_path(path: str) -> bool:
    if path in _PUBLIC_OR_AUTH_EXACT_PATHS:
        return True
    if path.startswith(f"{API_PREFIX}/auth/"):
        return True
    # Dossier performs its own organizer event_staff scoping in V3GovernanceService
    if path.startswith(f"{API_PREFIX}/volunteers/") and path.endswith("/dossier"):
        return True
    return False


class EventScopeMiddleware:
    """Pure ASGI middleware for transparent ``?event_id=`` / ``X-Event-Id`` scoping."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        get_store_dep: Callable[[], V3EventsStore],
        get_security_dep: Callable[[], SecurityServicePort],
    ) -> None:
        self.app = app
        self._get_store_dep = get_store_dep
        self._get_security_dep = get_security_dep

    def _resolve_dependencies(
        self,
        scope: Scope,
    ) -> tuple[V3EventsStore, SecurityServicePort]:
        fastapi_app: Any = scope.get("app")
        overrides: dict[Any, Callable[[], Any]] = (
            getattr(fastapi_app, "dependency_overrides", None) or {}
        )
        store_provider = overrides.get(self._get_store_dep, self._get_store_dep)
        security_provider = overrides.get(self._get_security_dep, self._get_security_dep)
        return store_provider(), security_provider()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if _is_middleware_excluded_path(path):
            await self.app(scope, receive, send)
            return

        raw_event_id = _extract_event_id(scope)
        resolved_event_id = raw_event_id or DEFAULT_EVENT_ID
        store, security = self._resolve_dependencies(scope)

        if raw_event_id is not None and resolved_event_id != DEFAULT_EVENT_ID:
            if not store.event_exists(resolved_event_id):
                resp = error_response(
                    404,
                    "EVENT_NOT_FOUND",
                    f"Event '{resolved_event_id}' was not found.",
                    {"event_id": resolved_event_id},
                )
                await resp(scope, receive, send)
                return

        method = str(scope.get("method", "GET")).upper()
        if method != "OPTIONS" and not _is_staff_check_exempt_path(path):
            token = _extract_bearer_token(scope)
            if token:
                try:
                    caller = resolve_caller_optional(token, security, store)
                except DomainError as exc:
                    resp = error_response(exc.http_status, exc.code, exc.message, exc.details)
                    await resp(scope, receive, send)
                    return

                if caller is not None and caller.role in ("organizer", "coordinator"):
                    if not store.is_event_staff(
                        resolved_event_id,
                        caller.staff_candidate_ids(),
                        staff_role=caller.role,
                    ):
                        resp = error_response(
                            403,
                            "EVENT_ACCESS_DENIED",
                            f"You do not have staff access to event '{resolved_event_id}'.",
                            {"event_id": resolved_event_id},
                        )
                        await resp(scope, receive, send)
                        return

        with use_event_id(resolved_event_id):
            await self.app(scope, receive, send)
