"""In-memory implementation of StoragePort returning defensive copies."""

from __future__ import annotations

import copy
import unicodedata
from typing import Optional

from app.domain.models import (
    Assignment,
    AvailabilityStatus,
    DayCode,
    Shift,
    UserContext,
    Volunteer,
    day_order,
)
from app.repositories.mock_fixtures import build_fixtures


def _normalize_search(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.strip().lower()


class InMemoryRepository:
    """In-memory StoragePort backing M0 and isolated unit tests."""

    def __init__(self) -> None:
        self._shifts: list[Shift] = []
        self._volunteers: list[Volunteer] = []
        self._assignments: list[Assignment] = []
        # Active sessions survive reset_to_fixtures().
        self._sessions: dict[str, UserContext] = {}
        self.reset_to_fixtures()

    def reset_to_fixtures(self) -> None:
        shifts, volunteers, assignments = build_fixtures()
        self._shifts = copy.deepcopy(shifts)
        self._volunteers = copy.deepcopy(volunteers)
        self._assignments = copy.deepcopy(assignments)

    # Shifts
    def replace_shifts(self, shifts: list[Shift]) -> None:
        self._shifts = copy.deepcopy(shifts)

    def list_shifts(
        self,
        day: Optional[DayCode] = None,
        post_key: Optional[str] = None,
    ) -> list[Shift]:
        result = [
            s
            for s in self._shifts
            if (day is None or s.day == day)
            and (post_key is None or s.post_key == post_key)
        ]
        result.sort(key=lambda s: (day_order(s.day), s.start_time, s.id))
        return copy.deepcopy(result)

    def get_shift(self, shift_id: str) -> Optional[Shift]:
        for shift in self._shifts:
            if shift.id == shift_id:
                return copy.deepcopy(shift)
        return None

    def get_event_days(self) -> tuple[DayCode, ...]:
        days = {shift.day for shift in self._shifts}
        return tuple(sorted(days, key=day_order))

    # Volunteers
    def replace_volunteers(self, volunteers: list[Volunteer]) -> None:
        self._volunteers = copy.deepcopy(volunteers)

    def list_volunteers(
        self,
        search: Optional[str] = None,
        include_pii_in_search: bool = False,
        availability_status: Optional[AvailabilityStatus] = None,
        day: Optional[DayCode] = None,
    ) -> list[Volunteer]:
        needle = _normalize_search(search) if search else ""
        result: list[Volunteer] = []

        for vol in self._volunteers:
            if availability_status is not None and vol.availability_status != availability_status:
                continue
            if day is not None and not any(slot.day == day for slot in vol.availability_slots):
                continue
            if needle:
                if not self._matches_search(vol, needle, include_pii_in_search):
                    continue
            result.append(vol)

        result.sort(key=lambda v: v.id)
        return copy.deepcopy(result)

    @staticmethod
    def _matches_search(
        vol: Volunteer,
        needle: str,
        include_pii_in_search: bool,
    ) -> bool:
        if needle in _normalize_search(vol.full_name):
            return True
        if include_pii_in_search and vol.pii is not None:
            if vol.pii.email and needle in _normalize_search(vol.pii.email):
                return True
            if any(needle in _normalize_search(email) for email in vol.pii.all_emails):
                return True
            if vol.pii.phone and needle in _normalize_search(vol.pii.phone):
                return True
        return False

    def get_volunteer(self, volunteer_id: str) -> Optional[Volunteer]:
        for vol in self._volunteers:
            if vol.id == volunteer_id:
                return copy.deepcopy(vol)
        return None

    # Assignments
    def list_assignments(
        self,
        shift_id: Optional[str] = None,
        volunteer_id: Optional[str] = None,
    ) -> list[Assignment]:
        result = [
            a
            for a in self._assignments
            if (shift_id is None or a.shift_id == shift_id)
            and (volunteer_id is None or a.volunteer_id == volunteer_id)
        ]
        return copy.deepcopy(result)

    def get_assignment(
        self,
        shift_id: str,
        volunteer_id: str,
    ) -> Optional[Assignment]:
        for assignment in self._assignments:
            if assignment.shift_id == shift_id and assignment.volunteer_id == volunteer_id:
                return copy.deepcopy(assignment)
        return None

    def upsert_assignment(self, assignment: Assignment) -> None:
        stored = copy.deepcopy(assignment)
        for idx, existing in enumerate(self._assignments):
            if (
                existing.shift_id == stored.shift_id
                and existing.volunteer_id == stored.volunteer_id
            ):
                self._assignments[idx] = stored
                return
        self._assignments.append(stored)

    def replace_assignments(self, assignments: list[Assignment]) -> None:
        self._assignments = copy.deepcopy(assignments)

    def delete_assignment(self, shift_id: str, volunteer_id: str) -> bool:
        for idx, existing in enumerate(self._assignments):
            if existing.shift_id == shift_id and existing.volunteer_id == volunteer_id:
                self._assignments.pop(idx)
                return True
        return False

    # Sessions
    def save_session(self, token: str, user: UserContext) -> None:
        self._sessions[token] = copy.deepcopy(user)

    def get_session(self, token: str) -> Optional[UserContext]:
        user = self._sessions.get(token)
        return copy.deepcopy(user) if user is not None else None

    def delete_session(self, token: str) -> None:
        self._sessions.pop(token, None)
