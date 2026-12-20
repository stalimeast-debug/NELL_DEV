"""Centralized dependency injection container — single wiring point for repo & services."""

from __future__ import annotations

import atexit
import os
from pathlib import Path
from typing import Any, Callable, Optional

from fastapi import Depends, Request

from app.config import get_app_mode, is_demo_mode
from app.domain.errors import ForbiddenError
from app.domain.models import Role, UserContext
from app.repositories.port import StoragePort
from app.repositories.sqlite_repo import SQLiteRepository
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
# M2 Organizer
from app.m2_organizer.export_stats import ExportStatsService
from app.m2_organizer.import_merge import ImportMergeService
from app.m2_organizer.service import M2OrganizerService
from app.m2_organizer.store import M2OrganizerStore
# M2 Live
from app.m2_live.service import M2LiveService
from app.m2_live.store import M2LiveStore
# V3 Accounts
from app.v3_accounts.service import V3AccountsService
from app.v3_accounts.store import V3AccountsStore
# V3 Events
from app.v3_events.auth_compat import (
    CallerContext,
    assert_caller_roles,
    resolve_caller,
    resolve_caller_optional,
)
from app.v3_events.service import V3EventsService
from app.v3_events.store import V3EventsStore
# V3 W2 Governance
from app.v3_governance.service import V3GovernanceService
from app.v3_governance.store import V3GovernanceStore
# V3 W2 Trainings & Reminders
from app.v3_trainings.service import V3TrainingsService
from app.v3_trainings.store import V3TrainingsStore
# V3 W3 Maps & Profiles
from app.v3_maps_profiles.service import V3MapsProfilesService
from app.v3_maps_profiles.store import V3MapsProfilesStore
# V3 W3 Community
from app.v3_community.service import V3CommunityService
from app.v3_community.store import V3CommunityStore
# V4 Email Outbox & SMTP
from app.v4_email.service import EmailService
from app.v4_email.store import V4EmailStore


def _resolve_db_path() -> str | Path:
    """Resolve SQLite database path from VOLUNTEER_DB_PATH or default backend/data/event.db."""
    configured = os.environ.get("VOLUNTEER_DB_PATH", "").strip()
    if configured:
        return configured
    return Path(__file__).resolve().parents[1] / "data" / "event.db"


_demo_mode = is_demo_mode()
_repo: SQLiteRepository = SQLiteRepository(
    db_path=_resolve_db_path(),
    seed_fixtures_if_empty=_demo_mode,
)
# V4 Email Outbox & SMTP (store/service initialized before services with email hooks)
_v4_email_store = V4EmailStore(_repo)
_v4_email_service = EmailService(_v4_email_store)
# V3 Accounts
_v3_accounts_store = V3AccountsStore(_repo, seed_demo_accounts=_demo_mode)
_v3_accounts_service = V3AccountsService(
    _v3_accounts_store,
    email_service=_v4_email_service,
)
_security = SecurityService(
    _repo,
    account_lookup=_v3_accounts_store,
    allow_demo_accounts=_demo_mode,
)
# V3 Events (store initialized before ScheduleViewService for cross-event lookups)
_v3_events_store = V3EventsStore(_repo, seed_demo_staff=_demo_mode)
# V3 W2 Trainings & Reminders (store needed before Scheduler & ScheduleViewService)
_v3_trainings_store = V3TrainingsStore(_repo)
# M2 Live (store needed before SchedulerService for invitation/removal notifications)
_m2_live_store = M2LiveStore(_repo)
_scheduler = SchedulerService(
    _repo,
    confirmation_store=_v3_trainings_store,
    live_store=_m2_live_store,
    email_service=_v4_email_service,
)
_checkin = CheckinService(_repo)
_import_service = ImportService(
    _repo,
    CsvParser(),
    on_volunteers_imported=_v3_accounts_service.reconcile_imported_volunteers,
)
_schedule_view = ScheduleViewService(
    _repo,
    _scheduler,
    _security,
    confirmation_lookup=_v3_trainings_store,
    event_lookup=_v3_events_store,
)
# M2 Organizer
_m2_organizer_store = M2OrganizerStore(_repo)
_m2_organizer_service = M2OrganizerService(
    _m2_organizer_store,
    _security,
    _scheduler,
    _checkin,
    on_volunteers_changed=_v3_accounts_service.reconcile_active_event_volunteers,
)
_m2_export_stats = ExportStatsService(_m2_organizer_store, _scheduler)
_m2_import_merge = ImportMergeService(
    _m2_organizer_store,
    CsvParser(),
    on_volunteers_changed=_v3_accounts_service.reconcile_active_event_volunteers,
)
# M2 Live
_m2_live_service = M2LiveService(
    _m2_live_store,
    _scheduler,
    on_volunteers_changed=_v3_accounts_service.reconcile_active_event_volunteers,
    confirmation_store=_v3_trainings_store,
    events_store=_v3_events_store,
)
# V3 Events
_v3_events_service = V3EventsService(_v3_events_store)
# V3 W2 Governance
_v3_governance_store = V3GovernanceStore(_repo)
_v3_governance_service = V3GovernanceService(
    _v3_governance_store,
    email_service=_v4_email_service,
)
# V3 W2 Trainings & Reminders
_v3_trainings_service = V3TrainingsService(
    _v3_trainings_store,
    _m2_live_store,
    events_store=_v3_events_store,
    email_service=_v4_email_service,
)
# V3 W3 Maps & Profiles
_v3_maps_profiles_store = V3MapsProfilesStore(_repo)
_v3_maps_profiles_service = V3MapsProfilesService(_v3_maps_profiles_store)
# V3 W3 Community
_v3_community_store = V3CommunityStore(_repo)
_v3_community_service = V3CommunityService(
    _v3_community_store,
    _m2_live_store,
    _m2_live_service,
)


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


# M2 Organizer
def get_m2_organizer_service() -> M2OrganizerService:
    return _m2_organizer_service


def get_m2_export_stats_service() -> ExportStatsService:
    return _m2_export_stats


def get_m2_import_merge_service() -> ImportMergeService:
    return _m2_import_merge


# M2 Live
def get_m2_live_service() -> M2LiveService:
    return _m2_live_service


# V3 Accounts
def get_v3_accounts_service() -> V3AccountsService:
    return _v3_accounts_service


# V3 Events
def get_v3_events_store() -> V3EventsStore:
    return _v3_events_store


def get_v3_events_service() -> V3EventsService:
    return _v3_events_service


# V3 W2 Governance
def get_v3_governance_service() -> V3GovernanceService:
    return _v3_governance_service


# V3 W2 Trainings & Reminders
def get_v3_trainings_service() -> V3TrainingsService:
    return _v3_trainings_service


# V3 W3 Maps & Profiles
def get_v3_maps_profiles_service() -> V3MapsProfilesService:
    return _v3_maps_profiles_service


# V3 W3 Community
def get_v3_community_service() -> V3CommunityService:
    return _v3_community_service


# V4 Email Outbox & SMTP
def get_v4_email_service() -> EmailService:
    return _v4_email_service


def get_system_mode_info() -> dict[str, Any]:
    """Return runtime mode metadata without exposing secrets or file paths."""
    return {
        "mode": get_app_mode(),
        "demo_enabled": is_demo_mode(),
        "db_kind": (
            "sqlite_memory" if str(_resolve_db_path()) == ":memory:" else "sqlite_file"
        ),
    }


def reset_state() -> None:
    """Reset persisted fixtures while preserving active sessions."""
    if not is_demo_mode():
        raise ForbiddenError("Demo fixture reset is disabled when APP_MODE=clean.")
    _repo.reset_to_fixtures()


def close_repository() -> None:
    """Close the active SQLite repository connection cleanly on shutdown."""
    _repo.close()


atexit.register(close_repository)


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


# V3 Events
def get_v3_caller(
    token: Optional[str] = Depends(get_bearer_token),
    security: SecurityServicePort = Depends(get_security_service),
    events_store: V3EventsStore = Depends(get_v3_events_store),
) -> CallerContext:
    return resolve_caller(token, security, events_store)


def get_optional_v3_caller(
    token: Optional[str] = Depends(get_bearer_token),
    security: SecurityServicePort = Depends(get_security_service),
    events_store: V3EventsStore = Depends(get_v3_events_store),
) -> Optional[CallerContext]:
    return resolve_caller_optional(token, security, events_store)


def require_v3_roles(*allowed_roles: str) -> Callable[..., CallerContext]:
    def _dependency(
        caller: CallerContext = Depends(get_v3_caller),
    ) -> CallerContext:
        assert_caller_roles(caller, *allowed_roles)
        return caller

    return _dependency
