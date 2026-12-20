"""Frozen inter-module service contracts (Protocols)."""

from __future__ import annotations

from typing import Any, Optional, Protocol

from app.domain.models import (
    AssignmentMutationResult,
    AutoAssignSummary,
    AvailabilityStatus,
    CandidateInfo,
    CheckinResult,
    CheckinStatus,
    CoverageInfo,
    DayCode,
    ImportReport,
    Role,
    Shift,
    ShiftsImportResult,
    ShiftsParseResult,
    UserContext,
    Volunteer,
    VolunteersParseResult,
)


class CsvParserPort(Protocol):
    def parse_shifts(self, content: bytes) -> ShiftsParseResult: ...

    def parse_volunteers(
        self,
        content: bytes,
        event_days: tuple[DayCode, ...],
    ) -> VolunteersParseResult: ...


class ImportServicePort(Protocol):
    def import_shifts(self, content: bytes) -> ShiftsImportResult: ...

    def import_volunteers(self, content: bytes) -> ImportReport: ...


class SchedulerServicePort(Protocol):
    def compute_coverage(self, shift: Shift, assigned_count: int) -> CoverageInfo: ...

    def list_candidates(self, shift_id: str) -> list[CandidateInfo]: ...

    def assign(self, shift_id: str, volunteer_id: str) -> AssignmentMutationResult: ...

    def unassign(
        self,
        shift_id: str,
        volunteer_id: str,
        reason: Optional[str] = None,
    ) -> CoverageInfo: ...

    def auto_assign(self, reset_existing: bool = True) -> AutoAssignSummary: ...


class CheckinServicePort(Protocol):
    def calculate_hours(
        self,
        shift_duration_hours: float,
        status: CheckinStatus,
        late_minutes: Optional[int],
    ) -> tuple[int, float]: ...

    def record_checkin(
        self,
        shift_id: str,
        volunteer_id: str,
        status: CheckinStatus,
        late_minutes: Optional[int] = None,
    ) -> CheckinResult: ...


class ScheduleViewServicePort(Protocol):
    def list_volunteers(
        self,
        actor: UserContext,
        search: Optional[str] = None,
        availability_status: Optional[AvailabilityStatus] = None,
        day: Optional[DayCode] = None,
    ) -> dict[str, Any]: ...

    def get_volunteer_detail(
        self,
        actor: UserContext,
        volunteer_id: str,
    ) -> dict[str, Any]: ...

    def list_shifts(
        self,
        day: Optional[DayCode] = None,
        post_key: Optional[str] = None,
        only_uncovered: bool = False,
    ) -> dict[str, Any]: ...

    def get_public_schedule(
        self,
        *,
        include_roster: bool = False,
        event_id: Optional[str] = None,
        all_events: bool = False,
    ) -> dict[str, Any]: ...

    def get_volunteer_schedule(self, volunteer_id: Optional[str]) -> dict[str, Any]: ...


class SecurityServicePort(Protocol):
    def login(
        self,
        username: str,
        password: str,
        volunteer_id: Optional[str] = None,
    ) -> tuple[str, UserContext]: ...

    def resolve_user(self, token: Optional[str]) -> UserContext: ...

    def logout(self, token: str) -> None: ...

    def assert_role(self, user: UserContext, *allowed: Role) -> None: ...

    def serialize_volunteer(
        self,
        volunteer: Volunteer,
        role: Role,
        assigned_shift_ids: list[str],
        total_worked_hours: float,
    ) -> dict[str, Any]: ...
