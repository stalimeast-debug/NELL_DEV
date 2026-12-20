"""Read-model view service (future branch: feat/be-checkin-views)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional, Protocol

from app.domain.errors import ForbiddenError, VolunteerNotFoundError
from app.domain.models import (
    Assignment,
    AvailabilityStatus,
    CheckinStatus,
    DayCode,
    Role,
    Shift,
    UserContext,
    day_order,
)
from app.repositories.event_scope import get_active_event_id
from app.repositories.port import StoragePort
from app.services.ports import SchedulerServicePort, SecurityServicePort
from app.services.serialization import (
    assignment_to_dict,
    coverage_to_dict,
    shift_to_dict,
)


class ConfirmationLookupPort(Protocol):
    """Optional confirmation metadata lookup implemented by V3TrainingsStore."""

    def get_confirmations_map(
        self,
        event_id: str,
    ) -> dict[tuple[str, str], tuple[str, Optional[str]]]: ...


class ScheduleViewService:
    """Builds JSON-ready volunteer and schedule views enforcing PII rules."""

    def __init__(
        self,
        repo: StoragePort,
        scheduler: SchedulerServicePort,
        security: SecurityServicePort,
        confirmation_lookup: Optional[ConfirmationLookupPort] = None,
    ) -> None:
        self._repo = repo
        self._scheduler = scheduler
        self._security = security
        self._confirmation_lookup = confirmation_lookup

    def _confirmations_map(self) -> dict[tuple[str, str], tuple[str, Optional[str]]]:
        if self._confirmation_lookup is None:
            return {}
        return self._confirmation_lookup.get_confirmations_map(get_active_event_id())

    def _volunteer_names(self) -> dict[str, str]:
        return {v.id: v.full_name for v in self._repo.list_volunteers()}

    def _build_shift_with_assignments(
        self,
        shift: Shift,
        assignments_by_shift: dict[str, list[Assignment]],
        volunteer_names: dict[str, str],
        confirmations: Optional[dict[tuple[str, str], tuple[str, Optional[str]]]] = None,
    ) -> dict[str, Any]:
        shift_assignments = assignments_by_shift.get(shift.id, [])
        coverage = self._scheduler.compute_coverage(shift, len(shift_assignments))
        absent_count = sum(1 for a in shift_assignments if a.checkin_status == CheckinStatus.ABSENT)
        active_count = len(shift_assignments) - absent_count
        data = shift_to_dict(shift)
        data.update(coverage_to_dict(coverage))
        data["absent_count"] = absent_count
        data["active_count"] = active_count
        data["is_understaffed_live"] = active_count < shift.min_volunteers
        conf_map = confirmations if confirmations is not None else {}
        enriched_assignments: list[dict[str, Any]] = []
        for a in shift_assignments:
            item = assignment_to_dict(a, volunteer_names.get(a.volunteer_id, a.volunteer_id))
            conf_status, conf_at = conf_map.get(
                (a.shift_id, a.volunteer_id),
                ("unconfirmed", None),
            )
            item["confirmation_status"] = conf_status
            item["confirmed_at"] = conf_at
            enriched_assignments.append(item)
        data["assignments"] = enriched_assignments
        return data

    def list_volunteers(
        self,
        actor: UserContext,
        search: Optional[str] = None,
        availability_status: Optional[AvailabilityStatus] = None,
        day: Optional[DayCode] = None,
    ) -> dict[str, Any]:
        include_pii_search = actor.role == Role.ORGANIZER
        volunteers = self._repo.list_volunteers(
            search=search,
            include_pii_in_search=include_pii_search,
            availability_status=availability_status,
            day=day,
        )
        active_shift_ids = {s.id for s in self._repo.list_shifts()}
        all_assignments = self._repo.list_assignments()
        shift_ids_map: dict[str, list[str]] = {}
        hours_map: dict[str, float] = {}
        for assignment in all_assignments:
            if assignment.shift_id in active_shift_ids:
                shift_ids_map.setdefault(assignment.volunteer_id, []).append(assignment.shift_id)
            hours_map[assignment.volunteer_id] = (
                hours_map.get(assignment.volunteer_id, 0.0) + assignment.worked_hours
            )

        items = [
            self._security.serialize_volunteer(
                volunteer=vol,
                role=actor.role,
                assigned_shift_ids=shift_ids_map.get(vol.id, []),
                total_worked_hours=round(hours_map.get(vol.id, 0.0), 2),
            )
            for vol in volunteers
        ]
        return {"total": len(items), "items": items}

    def get_volunteer_detail(
        self,
        actor: UserContext,
        volunteer_id: str,
    ) -> dict[str, Any]:
        if actor.role == Role.VOLUNTEER and actor.volunteer_id != volunteer_id:
            raise ForbiddenError(
                "Volunteers can only view their own profile.",
                {"volunteer_id": volunteer_id},
            )

        volunteer = self._repo.get_volunteer(volunteer_id)
        if volunteer is None:
            raise VolunteerNotFoundError(
                f"Volunteer '{volunteer_id}' was not found.",
                {"volunteer_id": volunteer_id},
            )

        active_shift_ids = {s.id for s in self._repo.list_shifts()}
        vol_assignments = self._repo.list_assignments(volunteer_id=volunteer.id)
        total_worked = round(sum(a.worked_hours for a in vol_assignments), 2)
        payload = self._security.serialize_volunteer(
            volunteer=volunteer,
            role=actor.role,
            assigned_shift_ids=[
                a.shift_id for a in vol_assignments if a.shift_id in active_shift_ids
            ],
            total_worked_hours=total_worked,
        )
        payload["assignments"] = [
            assignment_to_dict(a, volunteer.full_name) for a in vol_assignments
        ]
        return payload

    def list_shifts(
        self,
        day: Optional[DayCode] = None,
        post_key: Optional[str] = None,
        only_uncovered: bool = False,
    ) -> dict[str, Any]:
        shifts = self._repo.list_shifts(day=day, post_key=post_key)
        all_assignments = self._repo.list_assignments()
        assignments_by_shift: dict[str, list[Assignment]] = {}
        for assignment in all_assignments:
            assignments_by_shift.setdefault(assignment.shift_id, []).append(assignment)
        names = self._volunteer_names()
        confirmations = self._confirmations_map()

        items: list[dict[str, Any]] = []
        for shift in shifts:
            built = self._build_shift_with_assignments(
                shift, assignments_by_shift, names, confirmations
            )
            if only_uncovered and not built["is_uncovered"]:
                continue
            items.append(built)

        uncovered_count = sum(1 for item in items if item["is_uncovered"])
        return {
            "summary": {
                "total_shifts": len(items),
                "covered_shifts": len(items) - uncovered_count,
                "uncovered_shifts": uncovered_count,
            },
            "items": items,
        }

    def get_public_schedule(self) -> dict[str, Any]:
        shifts = self._repo.list_shifts()
        all_assignments = self._repo.list_assignments()
        shifts_by_id = {s.id: s for s in shifts}
        assignments_by_shift: dict[str, list[Assignment]] = {}
        for assignment in all_assignments:
            assignments_by_shift.setdefault(assignment.shift_id, []).append(assignment)
        names = self._volunteer_names()
        confirmations = self._confirmations_map()

        built_shifts = [
            self._build_shift_with_assignments(
                shift, assignments_by_shift, names, confirmations
            )
            for shift in shifts
        ]
        uncovered_count = sum(1 for s in built_shifts if s["is_uncovered"])
        active_assignments = [a for a in all_assignments if a.shift_id in shifts_by_id]
        total_planned = round(
            sum(shifts_by_id[a.shift_id].duration_hours for a in active_assignments),
            2,
        )
        total_worked = round(sum(a.worked_hours for a in all_assignments), 2)

        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "summary": {
                "total_shifts": len(built_shifts),
                "covered_shifts": len(built_shifts) - uncovered_count,
                "uncovered_shifts": uncovered_count,
                "unique_assigned_volunteers": len({a.volunteer_id for a in active_assignments}),
                "total_planned_hours": total_planned,
                "total_worked_hours": total_worked,
            },
            "shifts": built_shifts,
        }

    def get_volunteer_schedule(self, volunteer_id: Optional[str]) -> dict[str, Any]:
        if not volunteer_id:
            raise VolunteerNotFoundError(
                "This volunteer account is not linked to a volunteer profile."
            )

        volunteer = self._repo.get_volunteer(volunteer_id)
        if volunteer is None:
            raise VolunteerNotFoundError(
                f"Volunteer '{volunteer_id}' was not found.",
                {"volunteer_id": volunteer_id},
            )

        shifts_by_id = {s.id: s for s in self._repo.list_shifts()}
        vol_assignments = self._repo.list_assignments(volunteer_id=volunteer.id)

        paired: list[tuple[Shift, Assignment]] = [
            (shifts_by_id[a.shift_id], a) for a in vol_assignments if a.shift_id in shifts_by_id
        ]
        paired.sort(key=lambda pair: (day_order(pair[0].day), pair[0].start_time, pair[0].id))

        confirmations = self._confirmations_map()
        planned = 0.0
        worked = round(sum(a.worked_hours for a in vol_assignments), 2)
        my_shifts: list[dict[str, Any]] = []
        for shift, assignment in paired:
            planned += shift.duration_hours
            conf_status, conf_at = confirmations.get(
                (assignment.shift_id, assignment.volunteer_id),
                ("unconfirmed", None),
            )
            entry = shift_to_dict(shift)
            entry.update(
                {
                    "checkin_status": assignment.checkin_status.value,
                    "late_minutes": assignment.late_minutes,
                    "worked_hours": assignment.worked_hours,
                    "checked_in_at": (
                        assignment.checked_in_at.isoformat()
                        if assignment.checked_in_at is not None
                        else None
                    ),
                    "confirmation_status": conf_status,
                    "confirmed_at": conf_at,
                }
            )
            my_shifts.append(entry)

        return {
            "volunteer_id": volunteer.id,
            "full_name": volunteer.full_name,
            "total_planned_hours": round(planned, 2),
            "total_worked_hours": round(worked, 2),
            "shifts": my_shifts,
        }
