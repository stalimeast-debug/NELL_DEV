"""Centralized dependency injection container — single wiring point for repo & services."""

from __future__ import annotations

from typing import Callable, Optional

from fastapi import Depends, Request

from app.domain.models import Role, UserContext
from app.repositories.in_memory_repo import InMemoryRepository
from app.repositories.port import StoragePort
from app.services.checkin import CheckinService
from app.services.import_service import ImportService
from app.services.parser.csv_parser import CsvParser
from app.services.ports import (
    CheckinServicePort,
    ImportServicePort,
    ScheduleViewServicePort,
    SchedulerServicePort,
    SecurityServicePort,
)
from app.services.schedule_view import ScheduleViewService
from app.services.scheduler import SchedulerService
from app.services.security import SecurityService

# To switch to SQLiteRepository later:
#   from app.repositories.sqlite_repo import SQLiteRepository
#   _repo: StoragePort = SQLiteRepository("data/app.db")
_repo = InMemoryRepository()
_security = SecurityService(_repo)
_scheduler = SchedulerService(_repo)
_checkin = CheckinService(_repo)
_import_service = ImportService(_repo, CsvParser())
_schedule_view = ScheduleViewService(_repo, _scheduler, _security)


def get_repository() -> StoragePort:
    """Exposed strictly for unit tests and the M0.1 regression shim (never routers)."""
    return _repo


def get_security_service() -> SecurityServicePort:
    return _security


def get_import_service() -> ImportServicePort:
    return _import_service


def get_scheduler_service() -> SchedulerServicePort:
    return _scheduler


def get_checkin_service() -> CheckinServicePort:
    return _checkin


def get_schedule_view_service() -> ScheduleViewServicePort:
    return _schedule_view


def reset_state() -> None:
    """Reset in-memory fixtures while preserving active sessions."""
    _repo.reset_to_fixtures()


def get_bearer_token(request: Request) -> Optional[str]:
    header = request.headers.get("Authorization")
    if not header:
        return None
    parts = header.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def get_current_user(
    token: Optional[str] = Depends(get_bearer_token),
    security: SecurityServicePort = Depends(get_security_service),
) -> UserContext:
    return security.resolve_user(token)


def require_roles(*allowed_roles: Role) -> Callable[..., UserContext]:
    def _dependency(
        user: UserContext = Depends(get_current_user),
        security: SecurityServicePort = Depends(get_security_service),
    ) -> UserContext:
        security.assert_role(user, *allowed_roles)
        return user

    return _dependency
