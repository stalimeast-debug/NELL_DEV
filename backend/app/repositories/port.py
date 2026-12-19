"""Frozen storage repository contract (Protocol).

Implementations must return copies (or immutable objects) so callers cannot
mutate stored state without calling upsert/replace methods.
"""

from __future__ import annotations

from typing import Optional, Protocol

from app.domain.models import (
    Assignment,
    AvailabilityStatus,
    DayCode,
    Shift,
    UserContext,
    Volunteer,
)


class StoragePort(Protocol):
    # Shifts
    def replace_shifts(self, shifts: list[Shift]) -> None: ...

    def list_shifts(
        self,
        day: Optional[DayCode] = None,
        post_key: Optional[str] = None,
    ) -> list[Shift]: ...

    def get_shift(self, shift_id: str) -> Optional[Shift]: ...

    def get_event_days(self) -> tuple[DayCode, ...]: ...

    # Volunteers
    def replace_volunteers(self, volunteers: list[Volunteer]) -> None: ...

    def list_volunteers(
        self,
        search: Optional[str] = None,
        include_pii_in_search: bool = False,
        availability_status: Optional[AvailabilityStatus] = None,
        day: Optional[DayCode] = None,
    ) -> list[Volunteer]: ...

    def get_volunteer(self, volunteer_id: str) -> Optional[Volunteer]: ...

    # Assignments
    def list_assignments(
        self,
        shift_id: Optional[str] = None,
        volunteer_id: Optional[str] = None,
    ) -> list[Assignment]: ...

    def get_assignment(
        self,
        shift_id: str,
        volunteer_id: str,
    ) -> Optional[Assignment]: ...

    def upsert_assignment(self, assignment: Assignment) -> None: ...

    def replace_assignments(self, assignments: list[Assignment]) -> None: ...

    def delete_assignment(self, shift_id: str, volunteer_id: str) -> bool: ...

    # Sessions
    def save_session(self, token: str, user: UserContext) -> None: ...

    def get_session(self, token: str) -> Optional[UserContext]: ...

    def delete_session(self, token: str) -> None: ...
