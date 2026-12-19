"""Statistics aggregation and safe CSV export generation for M2 Organizer.

Pure Python stdlib (zero fastapi/starlette imports).
"""

from __future__ import annotations

import csv
import io
import re
from typing import Any

from app.domain.models import (
    Assignment,
    AvailabilityStatus,
    CheckinStatus,
    DAY_LABELS,
    Shift,
    day_order,
)
from app.m2_organizer.store import M2OrganizerStore
from app.services.ports import SchedulerServicePort

_NUMERIC_SIGNED_RE = re.compile(r"^[+-]\d+(?:\.\d+)?$")
_TIMESHEET_HEADERS = (
    "volunteer_id",
    "full_name",
    "email",
    "phone",
    "age",
    "shift_id",
    "day",
    "start_time",
    "end_time",
    "post_name",
    "checkin_status",
    "late_minutes",
    "worked_hours",
)
_SCHEDULE_HEADERS = (
    "shift_id",
    "day",
    "day_label",
    "start_time",
    "end_time",
    "post_name",
    "assigned_count",
    "min_volunteers",
    "max_volunteers",
    "active_count",
    "coverage_status",
    "volunteers",
)


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize CSV formula injection while keeping numeric phone numbers readable."""
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    first = text[0]
    if first in ("=", "@", "\t", "\r"):
        return f"'{text}"
    if first in ("+", "-") and not _NUMERIC_SIGNED_RE.match(text):
        return f"'{text}"
    return text


class ExportStatsService:
    """Computes organizer statistics and generates UTF-8-BOM CSV reports."""

    def __init__(
        self,
        store: M2OrganizerStore,
        scheduler: SchedulerServicePort,
    ) -> None:
        self._store = store
        self._scheduler = scheduler

    def get_stats_overview(self) -> dict[str, Any]:
        with self._store.lock:
            shifts = self._store.list_shifts(include_archived=False)
            volunteers = self._store.list_volunteers(include_archived=False)
            all_assignments = self._store.list_assignments()

        shifts_by_id = {s.id: s for s in shifts}
        assignments_by_shift: dict[str, list[Assignment]] = {}
        active_counts_by_vol: dict[str, int] = {}
        for assignment in all_assignments:
            if assignment.shift_id in shifts_by_id:
                assignments_by_shift.setdefault(assignment.shift_id, []).append(assignment)
                active_counts_by_vol[assignment.volunteer_id] = (
                    active_counts_by_vol.get(assignment.volunteer_id, 0) + 1
                )

        covered_shifts = 0
        uncovered_shifts = 0
        understaffed_live_shifts = 0
        by_post: dict[str, dict[str, Any]] = {}

        for shift in shifts:
            shift_asgns = assignments_by_shift.get(shift.id, [])
            cov = self._scheduler.compute_coverage(shift, len(shift_asgns))
            absent_count = sum(1 for a in shift_asgns if a.checkin_status == CheckinStatus.ABSENT)
            active_count = len(shift_asgns) - absent_count
            is_understaffed_live = active_count < shift.min_volunteers

            if cov.is_uncovered:
                uncovered_shifts += 1
            else:
                covered_shifts += 1
            if is_understaffed_live:
                understaffed_live_shifts += 1

            bucket = by_post.get(shift.post_key)
            if bucket is None:
                bucket = {
                    "post_key": shift.post_key,
                    "post_name": shift.post_name,
                    "total_shifts": 0,
                    "covered_shifts": 0,
                    "uncovered_shifts": 0,
                    "understaffed_live_shifts": 0,
                    "assigned_count": 0,
                    "active_count": 0,
                    "min_required": 0,
                    "max_capacity": 0,
                    "worked_hours": 0.0,
                }
                by_post[shift.post_key] = bucket

            bucket["total_shifts"] += 1
            if cov.is_uncovered:
                bucket["uncovered_shifts"] += 1
            else:
                bucket["covered_shifts"] += 1
            if is_understaffed_live:
                bucket["understaffed_live_shifts"] += 1
            bucket["assigned_count"] += len(shift_asgns)
            bucket["active_count"] += active_count
            bucket["min_required"] += shift.min_volunteers
            bucket["max_capacity"] += shift.max_volunteers
            bucket["worked_hours"] = round(
                bucket["worked_hours"] + sum(a.worked_hours for a in shift_asgns),
                2,
            )

        action_required_statuses = {
            AvailabilityStatus.UNKNOWN,
            AvailabilityStatus.EMPTY,
            AvailabilityStatus.OUT_OF_EVENT,
        }
        action_required_volunteers = sum(
            1 for v in volunteers if v.availability_status in action_required_statuses
        )
        unassigned_volunteers = sum(
            1 for v in volunteers if active_counts_by_vol.get(v.id, 0) == 0
        )
        overloaded_volunteers = sum(
            1 for v in volunteers if active_counts_by_vol.get(v.id, 0) >= 3
        )

        attendance_breakdown = {
            CheckinStatus.PENDING.value: 0,
            CheckinStatus.PRESENT.value: 0,
            CheckinStatus.LATE.value: 0,
            CheckinStatus.ABSENT.value: 0,
        }
        total_planned_hours = 0.0
        total_worked_hours = 0.0
        for assignment in all_assignments:
            attendance_breakdown[assignment.checkin_status.value] = (
                attendance_breakdown.get(assignment.checkin_status.value, 0) + 1
            )
            total_worked_hours += assignment.worked_hours
            shift_obj = shifts_by_id.get(assignment.shift_id)
            if shift_obj is not None:
                total_planned_hours += shift_obj.duration_hours

        return {
            "total_shifts": len(shifts),
            "covered_shifts": covered_shifts,
            "uncovered_shifts": uncovered_shifts,
            "understaffed_live_shifts": understaffed_live_shifts,
            "total_volunteers": len(volunteers),
            "action_required_volunteers": action_required_volunteers,
            "unassigned_volunteers": unassigned_volunteers,
            "overloaded_volunteers": overloaded_volunteers,
            "attendance_breakdown": attendance_breakdown,
            "total_planned_hours": round(total_planned_hours, 2),
            "total_worked_hours": round(total_worked_hours, 2),
            "coverage_by_post": [by_post[key] for key in sorted(by_post.keys())],
        }

    def export_timesheet_csv(self) -> bytes:
        with self._store.lock:
            shifts_by_id = {
                s.id: s for s in self._store.list_shifts(include_archived=True)
            }
            vols_by_id = {
                v.id: v for v in self._store.list_volunteers(include_archived=True)
            }
            assignments = self._store.list_assignments()

        def _sort_key(a: Assignment) -> tuple[str, int, str, str]:
            s = shifts_by_id.get(a.shift_id)
            if s is None:
                return (a.volunteer_id, 99, "", a.shift_id)
            return (a.volunteer_id, day_order(s.day), s.start_time, s.id)

        buf = io.StringIO(newline="")
        buf.write("\ufeff")
        writer = csv.writer(buf, lineterminator="\r\n")
        writer.writerow(_TIMESHEET_HEADERS)

        for a in sorted(assignments, key=_sort_key):
            vol = vols_by_id.get(a.volunteer_id)
            shift = shifts_by_id.get(a.shift_id)
            pii = vol.pii if vol is not None else None
            row = [
                a.volunteer_id,
                vol.full_name if vol is not None else a.volunteer_id,
                pii.email if pii is not None else "",
                pii.phone if pii is not None else "",
                pii.age if pii is not None and pii.age is not None else "",
                a.shift_id,
                shift.day.value if shift is not None else "",
                shift.start_time if shift is not None else "",
                shift.end_time if shift is not None else "",
                shift.post_name if shift is not None else "",
                a.checkin_status.value,
                a.late_minutes,
                round(a.worked_hours, 2),
            ]
            writer.writerow([sanitize_csv_cell(cell) for cell in row])

        return buf.getvalue().encode("utf-8")

    def export_schedule_csv(self) -> bytes:
        with self._store.lock:
            shifts = self._store.list_shifts(include_archived=False)
            vol_names = {
                v.id: v.full_name
                for v in self._store.list_volunteers(include_archived=True)
            }
            assignments = self._store.list_assignments()

        assignments_by_shift: dict[str, list[Assignment]] = {}
        for a in assignments:
            assignments_by_shift.setdefault(a.shift_id, []).append(a)

        shifts_sorted: list[Shift] = sorted(
            shifts, key=lambda s: (day_order(s.day), s.start_time, s.id)
        )

        buf = io.StringIO(newline="")
        buf.write("\ufeff")
        writer = csv.writer(buf, lineterminator="\r\n")
        writer.writerow(_SCHEDULE_HEADERS)

        for shift in shifts_sorted:
            shift_asgns = assignments_by_shift.get(shift.id, [])
            cov = self._scheduler.compute_coverage(shift, len(shift_asgns))
            absent_count = sum(1 for a in shift_asgns if a.checkin_status == CheckinStatus.ABSENT)
            active_count = len(shift_asgns) - absent_count
            names = "; ".join(
                sanitize_csv_cell(vol_names.get(a.volunteer_id, a.volunteer_id))
                for a in shift_asgns
            )
            row = [
                shift.id,
                shift.day.value,
                DAY_LABELS[shift.day],
                shift.start_time,
                shift.end_time,
                shift.post_name,
                cov.assigned_count,
                shift.min_volunteers,
                shift.max_volunteers,
                active_count,
                cov.coverage_status.value,
                names,
            ]
            writer.writerow([sanitize_csv_cell(cell) for cell in row])

        return buf.getvalue().encode("utf-8")
