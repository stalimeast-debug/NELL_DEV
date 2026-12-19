"""Check-in service calculating worked hours (future branch: feat/be-checkin-views)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from app.config import DEFAULT_LATE_MINUTES
from app.domain.errors import (
    AssignmentNotFoundError,
    ShiftNotFoundError,
    ValidationDomainError,
)
from app.domain.models import CheckinResult, CheckinStatus
from app.repositories.port import StoragePort


class CheckinService:
    """Implements CheckinServicePort using StoragePort."""

    def __init__(self, repo: StoragePort) -> None:
        self._repo = repo

    def calculate_hours(
        self,
        shift_duration_hours: float,
        status: CheckinStatus,
        late_minutes: Optional[int],
    ) -> tuple[int, float]:
        if late_minutes is not None and late_minutes < 0:
            raise ValidationDomainError(
                "Late minutes cannot be negative.",
                {"field": "late_minutes", "value": late_minutes},
            )

        if status == CheckinStatus.PRESENT:
            return 0, round(shift_duration_hours, 2)
        if status == CheckinStatus.LATE:
            applied = late_minutes if late_minutes is not None else DEFAULT_LATE_MINUTES
            worked = max(0.0, round(shift_duration_hours - applied / 60.0, 2))
            return applied, worked
        return 0, 0.0

    def record_checkin(
        self,
        shift_id: str,
        volunteer_id: str,
        status: CheckinStatus,
        late_minutes: Optional[int] = None,
    ) -> CheckinResult:
        shift = self._repo.get_shift(shift_id)
        if shift is None:
            raise ShiftNotFoundError(
                f"Shift '{shift_id}' was not found.",
                {"shift_id": shift_id},
            )

        assignment = self._repo.get_assignment(shift.id, volunteer_id)
        if assignment is None:
            raise AssignmentNotFoundError(
                f"Volunteer '{volunteer_id}' is not assigned to shift '{shift.id}'.",
                {"shift_id": shift.id, "volunteer_id": volunteer_id},
            )

        applied_late, worked_hours = self.calculate_hours(
            shift.duration_hours, status, late_minutes
        )
        assignment.checkin_status = status
        assignment.late_minutes = applied_late
        assignment.worked_hours = worked_hours
        assignment.checked_in_at = (
            None if status == CheckinStatus.PENDING else datetime.now(timezone.utc)
        )
        self._repo.upsert_assignment(assignment)

        volunteer = self._repo.get_volunteer(volunteer_id)
        volunteer_name = volunteer.full_name if volunteer is not None else volunteer_id

        volunteer_total = round(
            sum(a.worked_hours for a in self._repo.list_assignments(volunteer_id=volunteer_id)),
            2,
        )
        event_total = round(
            sum(a.worked_hours for a in self._repo.list_assignments()),
            2,
        )

        return CheckinResult(
            assignment=assignment,
            volunteer_full_name=volunteer_name,
            volunteer_total_worked_hours=volunteer_total,
            event_total_worked_hours=event_total,
        )
