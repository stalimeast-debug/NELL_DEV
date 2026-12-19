"""Shift scheduling and coverage service (future branch: feat/be-scheduler)."""

from __future__ import annotations

from typing import Optional

from app.domain.errors import (
    AlreadyAssignedError,
    AssignmentNotFoundError,
    NotAvailableError,
    ShiftFullError,
    ShiftNotFoundError,
    ShiftOverlapError,
    VolunteerNotFoundError,
)
from app.domain.models import (
    Assignment,
    AssignmentMutationResult,
    AutoAssignSummary,
    CandidateInfo,
    CheckinStatus,
    CoverageInfo,
    CoverageStatus,
    Shift,
    day_order,
)
from app.repositories.port import StoragePort


class SchedulerService:
    """Implements SchedulerServicePort using StoragePort."""

    def __init__(self, repo: StoragePort) -> None:
        self._repo = repo

    def compute_coverage(self, shift: Shift, assigned_count: int) -> CoverageInfo:
        if assigned_count < shift.min_volunteers:
            status = CoverageStatus.UNCOVERED
        elif assigned_count >= shift.max_volunteers:
            status = CoverageStatus.FULL
        else:
            status = CoverageStatus.COVERED
        is_uncovered = assigned_count < shift.min_volunteers
        percent = (
            100
            if shift.min_volunteers == 0
            else min(100, round(assigned_count / shift.min_volunteers * 100))
        )
        return CoverageInfo(
            assigned_count=assigned_count,
            coverage_status=status,
            is_uncovered=is_uncovered,
            coverage_percent=percent,
        )

    def _find_overlapping_shift(
        self,
        volunteer_id: str,
        target_shift: Shift,
        shifts_by_id: dict[str, Shift],
        assignments: list[Assignment],
    ) -> Optional[Shift]:
        for assignment in assignments:
            if assignment.volunteer_id != volunteer_id or assignment.shift_id == target_shift.id:
                continue
            existing_shift = shifts_by_id[assignment.shift_id]
            if existing_shift.overlaps(target_shift):
                return existing_shift
        return None

    def list_candidates(self, shift_id: str) -> list[CandidateInfo]:
        shift = self._repo.get_shift(shift_id)
        if shift is None:
            raise ShiftNotFoundError(
                f"Shift '{shift_id}' was not found.",
                {"shift_id": shift_id},
            )

        shifts_by_id = {s.id: s for s in self._repo.list_shifts()}
        all_assignments = self._repo.list_assignments()
        already_assigned = {
            a.volunteer_id for a in all_assignments if a.shift_id == shift.id
        }
        counts: dict[str, int] = {}
        for assignment in all_assignments:
            counts[assignment.volunteer_id] = counts.get(assignment.volunteer_id, 0) + 1

        candidates: list[CandidateInfo] = []
        for vol in self._repo.list_volunteers():
            if vol.id in already_assigned:
                continue
            if not vol.is_available_for(shift):
                continue
            if self._find_overlapping_shift(vol.id, shift, shifts_by_id, all_assignments) is not None:
                continue
            candidates.append(
                CandidateInfo(
                    id=vol.id,
                    full_name=vol.full_name,
                    preferred_post=vol.preferred_post,
                    matches_preferred_post=vol.preferred_post == shift.post_name,
                    current_shifts_count=counts.get(vol.id, 0),
                )
            )
        candidates.sort(key=lambda c: c.id)
        return candidates

    def assign(self, shift_id: str, volunteer_id: str) -> AssignmentMutationResult:
        shift = self._repo.get_shift(shift_id)
        if shift is None:
            raise ShiftNotFoundError(
                f"Shift '{shift_id}' was not found.",
                {"shift_id": shift_id},
            )

        volunteer = self._repo.get_volunteer(volunteer_id)
        if volunteer is None:
            raise VolunteerNotFoundError(
                f"Volunteer '{volunteer_id}' was not found.",
                {"volunteer_id": volunteer_id},
            )

        shift_assignments = self._repo.list_assignments(shift_id=shift.id)
        if any(a.volunteer_id == volunteer.id for a in shift_assignments):
            raise AlreadyAssignedError(
                f"{volunteer.full_name} is already assigned to shift {shift.id}.",
                {"shift_id": shift.id, "volunteer_id": volunteer.id},
            )

        if len(shift_assignments) >= shift.max_volunteers:
            raise ShiftFullError(
                f"Shift {shift.id} already reached its maximum capacity ({len(shift_assignments)} of {shift.max_volunteers} volunteers).",
                {"shift_id": shift.id, "max_volunteers": shift.max_volunteers},
            )

        if not volunteer.is_available_for(shift):
            raise NotAvailableError(
                f"{volunteer.full_name} is not available for shift {shift.id} ({shift.start_time}-{shift.end_time}).",
                {"shift_id": shift.id, "volunteer_id": volunteer.id},
            )

        shifts_by_id = {s.id: s for s in self._repo.list_shifts()}
        vol_assignments = self._repo.list_assignments(volunteer_id=volunteer.id)
        conflicting = self._find_overlapping_shift(
            volunteer.id, shift, shifts_by_id, vol_assignments
        )
        if conflicting is not None:
            raise ShiftOverlapError(
                f"{volunteer.full_name} is already assigned to overlapping shift {conflicting.id} ({conflicting.start_time}-{conflicting.end_time}).",
                {
                    "shift_id": shift.id,
                    "conflicting_shift_id": conflicting.id,
                    "volunteer_id": volunteer.id,
                },
            )

        assignment = Assignment(
            shift_id=shift.id,
            volunteer_id=volunteer.id,
            checkin_status=CheckinStatus.PENDING,
            late_minutes=0,
            worked_hours=0.0,
            checked_in_at=None,
        )
        self._repo.upsert_assignment(assignment)
        coverage = self.compute_coverage(shift, len(shift_assignments) + 1)
        return AssignmentMutationResult(
            assignment=assignment,
            volunteer_full_name=volunteer.full_name,
            shift_coverage=coverage,
        )

    def unassign(self, shift_id: str, volunteer_id: str) -> CoverageInfo:
        shift = self._repo.get_shift(shift_id)
        if shift is None:
            raise ShiftNotFoundError(
                f"Shift '{shift_id}' was not found.",
                {"shift_id": shift_id},
            )

        deleted = self._repo.delete_assignment(shift.id, volunteer_id)
        if not deleted:
            raise AssignmentNotFoundError(
                f"Volunteer '{volunteer_id}' is not assigned to shift '{shift.id}'.",
                {"shift_id": shift.id, "volunteer_id": volunteer_id},
            )

        remaining = len(self._repo.list_assignments(shift_id=shift.id))
        return self.compute_coverage(shift, remaining)

    def auto_assign(self, reset_existing: bool = True) -> AutoAssignSummary:
        if reset_existing:
            self._repo.replace_assignments([])

        shifts = sorted(
            self._repo.list_shifts(),
            key=lambda s: (day_order(s.day), s.start_time, s.id),
        )
        shifts_by_id = {s.id: s for s in shifts}
        volunteers = self._repo.list_volunteers()
        all_assignments = self._repo.list_assignments()
        created_count = 0

        for shift in shifts:
            target = min(shift.min_volunteers, shift.max_volunteers)
            while sum(1 for a in all_assignments if a.shift_id == shift.id) < target:
                already = {a.volunteer_id for a in all_assignments if a.shift_id == shift.id}
                counts: dict[str, int] = {}
                for assignment in all_assignments:
                    counts[assignment.volunteer_id] = counts.get(assignment.volunteer_id, 0) + 1

                eligible = [
                    vol
                    for vol in volunteers
                    if vol.id not in already
                    and vol.is_available_for(shift)
                    and self._find_overlapping_shift(vol.id, shift, shifts_by_id, all_assignments)
                    is None
                ]
                if not eligible:
                    break

                eligible.sort(
                    key=lambda v: (
                        0 if v.preferred_post == shift.post_name else 1,
                        counts.get(v.id, 0),
                        v.id,
                    )
                )
                chosen = eligible[0]
                new_assignment = Assignment(
                    shift_id=shift.id,
                    volunteer_id=chosen.id,
                    checkin_status=CheckinStatus.PENDING,
                    late_minutes=0,
                    worked_hours=0.0,
                    checked_in_at=None,
                )
                self._repo.upsert_assignment(new_assignment)
                all_assignments.append(new_assignment)
                created_count += 1

        uncovered_ids = [
            s.id
            for s in shifts
            if self.compute_coverage(
                s, sum(1 for a in all_assignments if a.shift_id == s.id)
            ).is_uncovered
        ]
        assigned_vol_ids = {a.volunteer_id for a in all_assignments}
        unassigned_count = sum(1 for v in volunteers if v.id not in assigned_vol_ids)

        return AutoAssignSummary(
            assigned_total=created_count,
            uncovered_shifts_count=len(uncovered_ids),
            uncovered_shift_ids=uncovered_ids,
            unassigned_volunteers_count=unassigned_count,
        )
