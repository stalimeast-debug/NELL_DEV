"""Request/execution-scoped active event ID via stdlib ContextVar.

Pure Python standard library only — zero web-framework or database imports.
Defaults transparently to ``evt_default`` so all existing M0/M1/M2 callers and
tests operate unchanged without altering StoragePort method signatures.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator, Optional, overload

DEFAULT_EVENT_ID = "evt_default"

_active_event_id: ContextVar[str] = ContextVar(
    "active_event_id",
    default=DEFAULT_EVENT_ID,
)


def get_active_event_id() -> str:
    """Return the active event ID for the current execution context."""
    value = (_active_event_id.get() or "").strip()
    return value or DEFAULT_EVENT_ID


@contextmanager
def use_event_id(event_id: str) -> Iterator[str]:
    """Bind ``event_id`` for the duration of the block, restoring the prior value on exit."""
    resolved = (event_id or "").strip() or DEFAULT_EVENT_ID
    token = _active_event_id.set(resolved)
    try:
        yield resolved
    finally:
        _active_event_id.reset(token)


@overload
def scope_entity_id(entity_id: str, event_id: Optional[str] = None) -> str: ...


@overload
def scope_entity_id(entity_id: None, event_id: Optional[str] = None) -> None: ...


def scope_entity_id(
    entity_id: Optional[str],
    event_id: Optional[str] = None,
) -> Optional[str]:
    """Prefix an entity PK with ``f'{event_id}:'`` on non-default events.

    On ``evt_default`` (or when ``entity_id`` is ``None``), returns ``entity_id``
    unchanged to preserve 100% backward compatibility with M0/M1/M2 IDs.
    """
    if entity_id is None:
        return None
    resolved_event = (event_id or "").strip() or get_active_event_id()
    if resolved_event == DEFAULT_EVENT_ID:
        return entity_id
    prefix = f"{resolved_event}:"
    if entity_id.startswith(prefix):
        return entity_id
    return f"{prefix}{entity_id}"


def display_code_for_id(
    entity_id: str,
    event_id: Optional[str] = None,
) -> str:
    """Return the human-readable code by stripping the active non-default event prefix."""
    resolved_event = (event_id or "").strip() or get_active_event_id()
    if resolved_event == DEFAULT_EVENT_ID:
        return entity_id
    prefix = f"{resolved_event}:"
    if entity_id.startswith(prefix):
        return entity_id[len(prefix) :]
    return entity_id
