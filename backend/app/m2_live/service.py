"""Business logic for M2 Live operations (Quick Swap, Self-Service, Walk-in, Notifications).

Pure Python + domain/services/store (zero fastapi/starlette imports).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Optional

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
    CheckinStatus,
    Shift,
    UserContext,
    Volunteer,
    day_order,
)
from app.m2_live.errors import CheckinLockedError
from app.m2_live.store import M2LiveStore
from app.services.parser.normalizers import clean_spaces
from app.services.ports import SchedulerServicePort
from app.services.serialization import (
    assignment_to_dict,
    coverage_to_dict,
    shift_to_dict,
)

_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def _normalize_post(text: Optional[str]) -> str:
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = (
        stripped.lower()
        .replace("ș", "s")
        .replace("ş", "s")
        .replace("ț", "t")
        .replace("ţ", "t")
    )
    return _NON_ALNUM_RE.sub("_", cleaned).strip("_")


def _matches_preferred_post(volunteer: Volunteer, shift: Shift) -> bool:
    pref = _normalize_post(volunteer.preferred_post)
    if not pref:
        return False
    return pref in (_normalize_post(shift.post_name), _normalize_post(shift.post_key))


def _find_overlapping_shift(
    volunteer_id: str,
    target_shift: Shift,
    shifts_by_id: dict[str, Shift],
    assignments: list[Assignment],
) -> Optional[Shift]:
    for assignment in assignments:
        if assignment.volunteer_id != volunteer_id or assignment.shift_id == target_shift.id:
            continue
        other = shifts_by_id.get(assignment.shift_id)
        if other is not None and other.overlaps(target_shift):
            return other
    return None


class M2LiveService:
    """Implements M2 Live operational workflows using a shared SQLite WAL connection."""

    def __init__(
        self,
        store: M2LiveStore,
        scheduler: SchedulerServicePort,
    ) -> None:
        self._store = store
        self._scheduler = scheduler

    # ------------------------------------------------------------------
    # Workstream 1: Quick Swap & PII-free Swap Candidates
    # ------------------------------------------------------------------

    def list_swap_candidates(self, shift_id: str) -> dict[str, Any]:
        with self._store.lock:
            shift = self._store.get_shift(shift_id)
            if shift is None:
                raise ShiftNotFoundError(
                    f"Shift '{shift_id}' was not found.",
                    {"shift_id": shift_id},
                )
            shifts_by_id = {s.id: s for s in self._store.list_shifts()}
            volunteers = self._store.list_volunteers()
            all_assignments = self._store.list_assignments()

            already_assigned = {
                a.volunteer_id for a in all_assignments if a.shift_id == shift.id
            }
            counts: dict[str, int] = {}
            for assignment in all_assignments:
                if assignment.shift_id in shifts_by_id:
                    counts[assignment.volunteer_id] = (
                        counts.get(assignment.volunteer_id, 0) + 1
                    )

            candidates: list[dict[str, Any]] = []
            for vol in volunteers:
                if vol.id in already_assigned:
                    continue
                if not vol.is_available_for(shift):
                    continue
                if (
                    _find_overlapping_shift(
                        vol.id, shift, shifts_by_id, all_assignments
                    )
                    is not None
                ):
                    continue
                # Strictly PII-free for every role (including organizer).
                candidates.append(
                    {
                        "id": vol.id,
                        "full_name": vol.full_name,
                        "preferred_post": vol.preferred_post,
                        "matches_preferred_post": _matches_preferred_post(vol, shift),
                        "current_shifts_count": counts.get(vol.id, 0),
                    }
                )

            candidates.sort(
                key=lambda item: (
                    not item["matches_preferred_post"],
                    item["current_shifts_count"],
                    item["id"],
                )
            )
            return {"shift_id": shift.id, "items": candidates}

    def swap_volunteer(
        self,
        *,
        shift_id: str,
        out_volunteer_id: str,
        in_volunteer_id: str,
        reason: Optional[str],
        actor: UserContext,
    ) -> dict[str, Any]:
        clean_reason = clean_spaces(reason) if reason else None
        with self._store.transaction():
            shift = self._store.get_shift(shift_id)
            if shift is None:
                raise ShiftNotFoundError(
                    f"Shift '{shift_id}' was not found.",
                    {"shift_id": shift_id},
                )

            out_assignment = self._store.get_assignment(shift.id, out_volunteer_id)
            if out_assignment is None:
                raise AssignmentNotFoundError(
                    f"Volunteer '{out_volunteer_id}' is not assigned to shift '{shift.id}'.",
                    {"shift_id": shift.id, "volunteer_id": out_volunteer_id},
                )

            in_volunteer = self._store.get_volunteer(in_volunteer_id)
            if in_volunteer is None:
                raise VolunteerNotFoundError(
                    f"Volunteer '{in_volunteer_id}' was not found.",
                    {"volunteer_id": in_volunteer_id},
                )

            if self._store.get_assignment(shift.id, in_volunteer_id) is not None:
                raise AlreadyAssignedError(
                    f"{in_volunteer.full_name} is already assigned to shift {shift.id}.",
                    {"shift_id": shift.id, "volunteer_id": in_volunteer_id},
                )

            if not in_volunteer.is_available_for(shift):
                raise NotAvailableError(
                    f"{in_volunteer.full_name} is not available for shift {shift.id} "
                    f"({shift.start_time}-{shift.end_time}).",
                    {"shift_id": shift.id, "volunteer_id": in_volunteer_id},
                )

            shifts_by_id = {s.id: s for s in self._store.list_shifts()}
            in_assignments = self._store.list_assignments(volunteer_id=in_volunteer_id)
            conflicting = _find_overlapping_shift(
                in_volunteer_id, shift, shifts_by_id, in_assignments
            )
            if conflicting is not None:
                raise ShiftOverlapError(
                    f"{in_volunteer.full_name} is already assigned to overlapping shift "
                    f"{conflicting.id} ({conflicting.start_time}-{conflicting.end_time}).",
                    {
                        "shift_id": shift.id,
                        "conflicting_shift_id": conflicting.id,
                        "volunteer_id": in_volunteer_id,
                    },
                )

            prior_status = out_assignment.checkin_status.value
            out_volunteer = self._store.get_volunteer(out_volunteer_id)
            out_name = out_volunteer.full_name if out_volunteer is not None else out_volunteer_id

            self._store.delete_assignment(shift.id, out_volunteer_id)
            self._store.insert_assignment(
                Assignment(
                    shift_id=shift.id,
                    volunteer_id=in_volunteer.id,
                    checkin_status=CheckinStatus.PENDING,
                    late_minutes=0,
                    worked_hours=0.0,
                    checked_in_at=None,
                )
            )
            remaining_count = len(self._store.list_assignments(shift_id=shift.id))
            coverage = self._scheduler.compute_coverage(shift, remaining_count)

            reason_suffix = f" Reason: {clean_reason}" if clean_reason else ""
            summary = (
                f"Quick swap on shift {shift.id} ({shift.post_name} "
                f"{shift.start_time}-{shift.end_time}): {out_name} (was {prior_status}) "
                f"replaced by {in_volunteer.full_name}.{reason_suffix}"
            )
            metadata: dict[str, Any] = {
                "prior_checkin_status": prior_status,
                "out_volunteer_name": out_name,
                "in_volunteer_name": in_volunteer.full_name,
            }
            if clean_reason:
                metadata["reason"] = clean_reason

            event_log_id = self._store.insert_event_log(
                event_type="quick_swap",
                shift_id=shift.id,
                actor_role=actor.role.value,
                actor_id=actor.id,
                subject_volunteer_id=out_volunteer_id,
                related_volunteer_id=in_volunteer.id,
                summary=summary,
                metadata=metadata,
            )
            self._store.insert_notification(
                recipient_role="organizer",
                recipient_volunteer_id=None,
                event_log_id=event_log_id,
                title=f"Quick swap on {shift.id}",
                message=summary,
            )
            self._store.insert_notification(
                recipient_role="volunteer",
                recipient_volunteer_id=out_volunteer_id,
                event_log_id=event_log_id,
                title=f"Removed from shift {shift.id}",
                message=(
                    f"You were replaced on shift {shift.id} ({shift.post_name} "
                    f"{shift.start_time}-{shift.end_time}).{reason_suffix}"
                ),
            )
            self._store.insert_notification(
                recipient_role="volunteer",
                recipient_volunteer_id=in_volunteer.id,
                event_log_id=event_log_id,
                title=f"Assigned to shift {shift.id}",
                message=(
                    f"You were assigned to shift {shift.id} ({shift.post_name} "
                    f"{shift.start_time}-{shift.end_time}) via quick swap."
                ),
            )

            return {
                "shift_id": shift.id,
                "removed_volunteer_id": out_volunteer_id,
                "assigned_volunteer_id": in_volunteer.id,
                "assigned_volunteer_name": in_volunteer.full_name,
                "shift_coverage": coverage_to_dict(coverage),
                "event_log_id": event_log_id,
            }

    # ------------------------------------------------------------------
    # Workstream 2: Volunteer Self-Signup & Self-Release
    # ------------------------------------------------------------------

    def _require_actor_volunteer(self, actor: UserContext) -> Volunteer:
        if not actor.volunteer_id:
            raise VolunteerNotFoundError(
                "This volunteer account is not linked to a volunteer profile."
            )
        volunteer = self._store.get_volunteer(actor.volunteer_id)
        if volunteer is None:
            raise VolunteerNotFoundError(
                f"Volunteer '{actor.volunteer_id}' was not found.",
                {"volunteer_id": actor.volunteer_id},
            )
        return volunteer

    def list_open_shifts(self, actor: UserContext) -> dict[str, Any]:
        with self._store.lock:
            volunteer = self._require_actor_volunteer(actor)
            shifts = self._store.list_shifts()
            shifts_by_id = {s.id: s for s in shifts}
            all_assignments = self._store.list_assignments()

            counts_by_shift: dict[str, int] = {}
            vol_assignments: list[Assignment] = []
            vol_shift_ids: set[str] = set()
            for a in all_assignments:
                if a.shift_id in shifts_by_id:
                    counts_by_shift[a.shift_id] = counts_by_shift.get(a.shift_id, 0) + 1
                if a.volunteer_id == volunteer.id:
                    vol_assignments.append(a)
                    vol_shift_ids.add(a.shift_id)

            open_items: list[tuple[tuple[bool, int, str, str], dict[str, Any]]] = []
            for shift in shifts:
                assigned_count = counts_by_shift.get(shift.id, 0)
                if assigned_count >= shift.max_volunteers:
                    continue
                if shift.id in vol_shift_ids:
                    continue
                if not volunteer.is_available_for(shift):
                    continue
                if (
                    _find_overlapping_shift(
                        volunteer.id, shift, shifts_by_id, vol_assignments
                    )
                    is not None
                ):
                    continue
                cov = self._scheduler.compute_coverage(shift, assigned_count)
                entry = shift_to_dict(shift)
                entry.update(coverage_to_dict(cov))
                sort_key = (not cov.is_uncovered, day_order(shift.day), shift.start_time, shift.id)
                open_items.append((sort_key, entry))

            open_items.sort(key=lambda pair: pair[0])
            return {
                "volunteer_id": volunteer.id,
                "items": [entry for _, entry in open_items],
            }

    def signup_for_shift(self, shift_id: str, actor: UserContext) -> dict[str, Any]:
        with self._store.transaction():
            volunteer = self._require_actor_volunteer(actor)
            shift = self._store.get_shift(shift_id)
            if shift is None:
                raise ShiftNotFoundError(
                    f"Shift '{shift_id}' was not found.",
                    {"shift_id": shift_id},
                )

            shift_assignments = self._store.list_assignments(shift_id=shift.id)
            if any(a.volunteer_id == volunteer.id for a in shift_assignments):
                raise AlreadyAssignedError(
                    f"{volunteer.full_name} is already assigned to shift {shift.id}.",
                    {"shift_id": shift.id, "volunteer_id": volunteer.id},
                )
            if len(shift_assignments) >= shift.max_volunteers:
                raise ShiftFullError(
                    f"Shift {shift.id} already reached its maximum capacity "
                    f"({len(shift_assignments)} of {shift.max_volunteers} volunteers).",
                    {"shift_id": shift.id, "max_volunteers": shift.max_volunteers},
                )
            if not volunteer.is_available_for(shift):
                raise NotAvailableError(
                    f"{volunteer.full_name} is not available for shift {shift.id} "
                    f"({shift.start_time}-{shift.end_time}).",
                    {"shift_id": shift.id, "volunteer_id": volunteer.id},
                )

            shifts_by_id = {s.id: s for s in self._store.list_shifts()}
            vol_assignments = self._store.list_assignments(volunteer_id=volunteer.id)
            conflicting = _find_overlapping_shift(
                volunteer.id, shift, shifts_by_id, vol_assignments
            )
            if conflicting is not None:
                raise ShiftOverlapError(
                    f"{volunteer.full_name} is already assigned to overlapping shift "
                    f"{conflicting.id} ({conflicting.start_time}-{conflicting.end_time}).",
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
            self._store.insert_assignment(assignment)
            coverage = self._scheduler.compute_coverage(shift, len(shift_assignments) + 1)

            summary = (
                f"{volunteer.full_name} signed up for shift {shift.id} "
                f"({shift.post_name} {shift.start_time}-{shift.end_time})."
            )
            event_log_id = self._store.insert_event_log(
                event_type="volunteer_signup",
                shift_id=shift.id,
                actor_role=actor.role.value,
                actor_id=actor.id,
                subject_volunteer_id=volunteer.id,
                related_volunteer_id=None,
                summary=summary,
                metadata={
                    "volunteer_name": volunteer.full_name,
                    "coverage_status": coverage.coverage_status.value,
                },
            )
            self._store.insert_notification(
                recipient_role="organizer",
                recipient_volunteer_id=None,
                event_log_id=event_log_id,
                title=f"Volunteer signed up for {shift.id}",
                message=summary,
            )

            return {
                "assignment": assignment_to_dict(assignment, volunteer.full_name),
                "shift_coverage": coverage_to_dict(coverage),
                "event_log_id": event_log_id,
            }

    def drop_shift(
        self,
        shift_id: str,
        reason: Optional[str],
        actor: UserContext,
    ) -> dict[str, Any]:
        clean_reason = clean_spaces(reason) if reason else None
        with self._store.transaction():
            volunteer = self._require_actor_volunteer(actor)
            shift = self._store.get_shift(shift_id)
            if shift is None:
                raise ShiftNotFoundError(
                    f"Shift '{shift_id}' was not found.",
                    {"shift_id": shift_id},
                )

            assignment = self._store.get_assignment(shift.id, volunteer.id)
            if assignment is None:
                raise AssignmentNotFoundError(
                    f"Volunteer '{volunteer.id}' is not assigned to shift '{shift.id}'.",
                    {"shift_id": shift.id, "volunteer_id": volunteer.id},
                )

            if assignment.checkin_status != CheckinStatus.PENDING:
                raise CheckinLockedError(
                    f"Cannot release shift {shift.id} after check-in status is "
                    f"'{assignment.checkin_status.value}'.",
                    {
                        "shift_id": shift.id,
                        "checkin_status": assignment.checkin_status.value,
                    },
                )

            self._store.delete_assignment(shift.id, volunteer.id)
            remaining = len(self._store.list_assignments(shift_id=shift.id))
            coverage = self._scheduler.compute_coverage(shift, remaining)

            reason_suffix = f" Reason: {clean_reason}" if clean_reason else ""
            uncovered_tag = " Shift is now uncovered!" if coverage.is_uncovered else ""
            summary = (
                f"{volunteer.full_name} dropped shift {shift.id} "
                f"({shift.post_name} {shift.start_time}-{shift.end_time})."
                f"{uncovered_tag}{reason_suffix}"
            )
            metadata: dict[str, Any] = {
                "volunteer_name": volunteer.full_name,
                "became_uncovered": coverage.is_uncovered,
                "coverage_status": coverage.coverage_status.value,
            }
            if clean_reason:
                metadata["reason"] = clean_reason

            event_log_id = self._store.insert_event_log(
                event_type="volunteer_drop",
                shift_id=shift.id,
                actor_role=actor.role.value,
                actor_id=actor.id,
                subject_volunteer_id=volunteer.id,
                related_volunteer_id=None,
                summary=summary,
                metadata=metadata,
            )
            title = (
                f"Uncovered alert: {shift.id} dropped"
                if coverage.is_uncovered
                else f"Shift {shift.id} released"
            )
            self._store.insert_notification(
                recipient_role="organizer",
                recipient_volunteer_id=None,
                event_log_id=event_log_id,
                title=title,
                message=summary,
            )

            return {
                "shift_id": shift.id,
                "volunteer_id": volunteer.id,
                "shift_coverage": coverage_to_dict(coverage),
                "event_log_id": event_log_id,
            }
