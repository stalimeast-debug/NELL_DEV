"""Pure dict serializers converting domain models/DTOs into /api/v1 JSON shapes."""

from __future__ import annotations

from typing import Any

from app.domain.models import (
    Assignment,
    AssignmentMutationResult,
    AutoAssignSummary,
    AvailabilitySlot,
    AvailabilityStatus,
    CheckinResult,
    CoverageInfo,
    DAY_LABELS,
    ImportReport,
    Shift,
    ShiftsImportResult,
    UserContext,
)


def slot_to_dict(slot: AvailabilitySlot) -> dict[str, str]:
    return {
        "day": slot.day.value,
        "start_time": slot.start_time,
        "end_time": slot.end_time,
    }


def shift_to_dict(shift: Shift) -> dict[str, Any]:
    return {
        "id": shift.id,
        "day": shift.day.value,
        "day_label": DAY_LABELS[shift.day],
        "start_time": shift.start_time,
        "end_time": shift.end_time,
        "duration_hours": shift.duration_hours,
        "post_key": shift.post_key,
        "post_name": shift.post_name,
        "min_volunteers": shift.min_volunteers,
        "max_volunteers": shift.max_volunteers,
    }


def coverage_to_dict(coverage: CoverageInfo) -> dict[str, Any]:
    return {
        "assigned_count": coverage.assigned_count,
        "coverage_status": coverage.coverage_status.value,
        "is_uncovered": coverage.is_uncovered,
        "coverage_percent": coverage.coverage_percent,
    }


def assignment_to_dict(assignment: Assignment, volunteer_name: str) -> dict[str, Any]:
    return {
        "shift_id": assignment.shift_id,
        "volunteer_id": assignment.volunteer_id,
        "volunteer_name": volunteer_name,
        "checkin_status": assignment.checkin_status.value,
        "late_minutes": assignment.late_minutes,
        "worked_hours": assignment.worked_hours,
        "checked_in_at": (
            assignment.checked_in_at.isoformat()
            if assignment.checked_in_at is not None
            else None
        ),
    }


def user_to_dict(user: UserContext) -> dict[str, Any]:
    return {
        "username": user.id,
        "role": user.role.value,
        "display_name": user.display_name,
        "volunteer_id": user.volunteer_id,
    }


def shifts_import_to_dict(result: ShiftsImportResult) -> dict[str, Any]:
    return {
        "shifts_count": result.shifts_count,
        "event_days": [DAY_LABELS[d] for d in result.event_days],
        "warnings": [w.message for w in result.warnings],
    }


def import_report_to_dict(report: ImportReport) -> dict[str, Any]:
    breakdown = report.availability_breakdown
    return {
        "shifts_count": report.shifts_count,
        "raw_volunteer_rows": report.raw_volunteer_rows,
        "unique_volunteers": report.unique_volunteers,
        "merged_duplicate_groups": report.merged_duplicate_groups,
        "duplicate_rows_removed": report.duplicate_rows_removed,
        "availability_breakdown": {
            AvailabilityStatus.PARSED.value: breakdown.get(AvailabilityStatus.PARSED, 0),
            AvailabilityStatus.UNKNOWN.value: breakdown.get(AvailabilityStatus.UNKNOWN, 0),
            AvailabilityStatus.OUT_OF_EVENT.value: breakdown.get(AvailabilityStatus.OUT_OF_EVENT, 0),
            AvailabilityStatus.EMPTY.value: breakdown.get(AvailabilityStatus.EMPTY, 0),
        },
        "warnings": [w.message for w in report.warnings],
    }


def auto_assign_to_dict(summary: AutoAssignSummary) -> dict[str, Any]:
    return {
        "assigned_total": summary.assigned_total,
        "uncovered_shifts_count": summary.uncovered_shifts_count,
        "uncovered_shift_ids": list(summary.uncovered_shift_ids),
        "unassigned_volunteers_count": summary.unassigned_volunteers_count,
    }


def assignment_mutation_to_dict(result: AssignmentMutationResult) -> dict[str, Any]:
    return {
        "assignment": assignment_to_dict(result.assignment, result.volunteer_full_name),
        "shift_coverage": coverage_to_dict(result.shift_coverage),
    }


def checkin_result_to_dict(result: CheckinResult) -> dict[str, Any]:
    return {
        "assignment": assignment_to_dict(result.assignment, result.volunteer_full_name),
        "volunteer_total_worked_hours": result.volunteer_total_worked_hours,
        "event_total_worked_hours": result.event_total_worked_hours,
    }
