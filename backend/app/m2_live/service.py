"""Business logic for M2 Live operations (Quick Swap, Self-Service, Walk-in, Notifications).

Pure Python + domain/services/store (zero fastapi/starlette imports).
"""

from __future__ import annotations

import re
import secrets
import unicodedata
from datetime import date, datetime, timezone
from typing import Any, Callable, Optional

from app.domain.errors import (
    AlreadyAssignedError,
    AssignmentNotFoundError,
    NotAvailableError,
    NotFoundError,
    ShiftFullError,
    ShiftNotFoundError,
    ShiftOverlapError,
    ValidationDomainError,
    VolunteerNotFoundError,
)
from app.domain.models import (
    Assignment,
    AvailabilitySlot,
    AvailabilityStatus,
    CheckinStatus,
    CoverageStatus,
    Role,
    Shift,
    UserContext,
    Volunteer,
    VolunteerPII,
    day_order,
)
from app.m2_live.errors import (
    ActiveShiftConflictError,
    AmbiguousContactError,
    CheckinLockedError,
    HasCheckinsError,
)
from app.m2_live.schemas import AvailabilitySlotInput, WalkInApplyRequest
from app.m2_live.store import M2LiveStore
from app.repositories.event_scope import get_active_event_id
from app.services.parser.availability import (
    DEFAULT_EVENT_DAYS,
    merge_slots,
    parse_availability,
)
from app.services.parser.normalizers import (
    clean_spaces,
    format_minutes,
    normalize_email,
    normalize_phone,
    parse_time_to_min,
)
from app.services.ports import SchedulerServicePort
from app.services.serialization import (
    assignment_to_dict,
    coverage_to_dict,
    shift_to_dict,
    slot_to_dict,
    user_to_dict,
)

MAX_AVAILABILITY_SLOTS = 28
MIN_AGE = 1
MAX_AGE = 120
VALID_NOTIFICATION_CATEGORIES: frozenset[str] = frozenset(
    {
        "shift",
        "shift_invitation",
        "shift_removed",
        "confirmation",
        "staffing_alert",
        "swap",
        "training",
        "governance",
        "system",
    }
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
        on_volunteers_changed: Optional[Callable[[], Any]] = None,
        confirmation_store: Optional[Any] = None,
        events_store: Optional[Any] = None,
    ) -> None:
        self._store = store
        self._scheduler = scheduler
        self._on_volunteers_changed = on_volunteers_changed
        self._confirmation_store = confirmation_store
        self._events_store = events_store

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
                category="swap",
                shift_id=shift.id,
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
                category="swap",
                shift_id=shift.id,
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
                category="swap",
                shift_id=shift.id,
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
            if self._confirmation_store is not None:
                self._confirmation_store.update_assignment_confirmation_in_tx(
                    event_id=get_active_event_id(),
                    shift_id=shift.id,
                    volunteer_id=volunteer.id,
                    status="confirmed",
                    confirmed_at=datetime.now(timezone.utc).isoformat(),
                )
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
            if coverage.coverage_status == CoverageStatus.FULL:
                for role_name in ("organizer", "coordinator"):
                    self._store.insert_notification(
                        recipient_role=role_name,
                        recipient_volunteer_id=None,
                        event_log_id=event_log_id,
                        title=f"Shift {shift.id} is now full",
                        message=f"{summary} Capacity reached.",
                        category="staffing_alert",
                        shift_id=shift.id,
                    )
            else:
                self._store.insert_notification(
                    recipient_role="organizer",
                    recipient_volunteer_id=None,
                    event_log_id=event_log_id,
                    title=f"Volunteer signed up for {shift.id}",
                    message=summary,
                    category="shift",
                    shift_id=shift.id,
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

            if self._events_store is not None:
                ev = self._events_store.get_event(get_active_event_id())
                if ev is not None and ev.get("end_date") and str(ev["end_date"]) < date.today().isoformat():
                    raise CheckinLockedError(
                        f"Cannot release shift {shift.id} because the event has already ended ({ev['end_date']}).",
                        {"shift_id": shift.id, "end_date": str(ev["end_date"])},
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
            if coverage.is_uncovered:
                for role_name in ("organizer", "coordinator"):
                    self._store.insert_notification(
                        recipient_role=role_name,
                        recipient_volunteer_id=None,
                        event_log_id=event_log_id,
                        title=f"Uncovered alert: {shift.id} dropped",
                        message=summary,
                        category="staffing_alert",
                        shift_id=shift.id,
                    )
            else:
                self._store.insert_notification(
                    recipient_role="organizer",
                    recipient_volunteer_id=None,
                    event_log_id=event_log_id,
                    title=f"Shift {shift.id} released",
                    message=summary,
                    category="shift",
                    shift_id=shift.id,
                )

            return {
                "shift_id": shift.id,
                "volunteer_id": volunteer.id,
                "shift_coverage": coverage_to_dict(coverage),
                "event_log_id": event_log_id,
            }

    # ------------------------------------------------------------------
    # Workstream 3: Availability Self-Update, Walk-in Apply, Withdrawal
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_slots(slots_input: list[AvailabilitySlotInput]) -> list[AvailabilitySlot]:
        if len(slots_input) > MAX_AVAILABILITY_SLOTS:
            raise ValidationDomainError(
                f"Too many availability slots (max {MAX_AVAILABILITY_SLOTS}).",
                {"max_slots": MAX_AVAILABILITY_SLOTS, "received": len(slots_input)},
            )
        parsed: list[AvailabilitySlot] = []
        for idx, item in enumerate(slots_input):
            try:
                start_min = parse_time_to_min(item.start_time)
                end_min = parse_time_to_min(item.end_time)
            except ValueError as exc:
                raise ValidationDomainError(
                    f"Availability slot #{idx + 1} has an invalid time format (expected HH:MM).",
                    {"index": idx},
                ) from exc
            if start_min >= end_min:
                raise ValidationDomainError(
                    f"Availability slot #{idx + 1} start_time must be earlier than end_time.",
                    {"index": idx, "start_time": item.start_time, "end_time": item.end_time},
                )
            parsed.append(
                AvailabilitySlot(
                    day=item.day,
                    start_time=format_minutes(start_min),
                    end_time=format_minutes(end_min),
                )
            )
        return merge_slots(parsed)

    @staticmethod
    def _unique_non_empty(values: list[Optional[str]]) -> list[str]:
        seen: list[str] = []
        for v in values:
            if v and v not in seen:
                seen.append(v)
        return seen

    def update_my_availability(
        self,
        slots_input: list[AvailabilitySlotInput],
        actor: UserContext,
    ) -> dict[str, Any]:
        slots = self._validate_slots(slots_input)

        with self._store.transaction():
            volunteer = self._require_actor_volunteer(actor)
            shifts_by_id = {s.id: s for s in self._store.list_shifts()}
            vol_assignments = self._store.list_assignments(volunteer_id=volunteer.id)

            conflicting_shift_ids: list[str] = []
            for assignment in vol_assignments:
                shift = shifts_by_id.get(assignment.shift_id)
                if shift is None:
                    continue
                if not any(slot.covers(shift) for slot in slots):
                    conflicting_shift_ids.append(shift.id)

            if conflicting_shift_ids:
                conflicting_shift_ids.sort()
                raise ActiveShiftConflictError(
                    "New availability does not cover currently assigned shift(s): "
                    f"{', '.join(conflicting_shift_ids)}. Drop those shift(s) first.",
                    {
                        "volunteer_id": volunteer.id,
                        "conflicting_shift_ids": conflicting_shift_ids,
                    },
                )

            next_status = AvailabilityStatus.PARSED if slots else AvailabilityStatus.EMPTY
            raw_summary = (
                ", ".join(f"{s.day.value} {s.start_time}-{s.end_time}" for s in slots)
                if slots
                else None
            )
            self._store.update_volunteer_availability(
                volunteer.id,
                next_status,
                raw_summary,
                slots,
            )
            event_log_id = self._store.insert_event_log(
                event_type="availability_updated",
                shift_id=None,
                actor_role=actor.role.value,
                actor_id=actor.id,
                subject_volunteer_id=volunteer.id,
                related_volunteer_id=None,
                summary=(
                    f"{volunteer.full_name} updated availability "
                    f"({len(slots)} slot(s), status={next_status.value})."
                ),
                metadata={
                    "volunteer_name": volunteer.full_name,
                    "slots_count": len(slots),
                    "availability_status": next_status.value,
                },
            )

            return {
                "volunteer_id": volunteer.id,
                "availability_status": next_status.value,
                "availability_slots": [slot_to_dict(s) for s in slots],
                "event_log_id": event_log_id,
            }

    def apply_walk_in(self, payload: WalkInApplyRequest) -> dict[str, Any]:
        full_name = clean_spaces(payload.full_name)
        if not full_name:
            raise ValidationDomainError(
                "full_name cannot be empty.",
                {"field": "full_name"},
            )
        age = payload.age
        if age is not None and not (MIN_AGE <= age <= MAX_AGE):
            raise ValidationDomainError(
                f"age must be between {MIN_AGE} and {MAX_AGE}.",
                {"field": "age", "value": age},
            )

        email = normalize_email(payload.email)
        phone = normalize_phone(payload.phone)
        preferred_post = (
            clean_spaces(payload.preferred_post) or None
            if payload.preferred_post is not None
            else None
        )
        if isinstance(payload.notes, str):
            clean_notes = [clean_spaces(payload.notes)] if clean_spaces(payload.notes) else []
        elif isinstance(payload.notes, list):
            clean_notes = [clean_spaces(n) for n in payload.notes if clean_spaces(n)]
        else:
            clean_notes = []

        validated_slots: Optional[list[AvailabilitySlot]] = None
        if payload.availability_slots is not None:
            validated_slots = self._validate_slots(payload.availability_slots)

        with self._store.transaction():
            event_days = self._store.get_event_days() or DEFAULT_EVENT_DAYS
            if validated_slots is not None:
                slots = validated_slots
                status = AvailabilityStatus.PARSED if slots else AvailabilityStatus.EMPTY
                avail_raw = (
                    clean_spaces(payload.availability_raw)
                    if payload.availability_raw
                    else (
                        ", ".join(f"{s.day.value} {s.start_time}-{s.end_time}" for s in slots)
                        if slots
                        else None
                    )
                )
            elif payload.availability_raw and clean_spaces(payload.availability_raw):
                avail_raw = clean_spaces(payload.availability_raw)
                status, slots = parse_availability(avail_raw, event_days)
            else:
                avail_raw = None
                status = AvailabilityStatus.EMPTY
                slots = []

            existing_vols = self._store.list_volunteers()
            matches: list[Volunteer] = []
            if email or phone:
                for vol in existing_vols:
                    if vol.pii is None:
                        continue
                    vol_emails = {
                        e
                        for e in (
                            normalize_email(vol.pii.email),
                            *(normalize_email(x) for x in vol.pii.all_emails),
                        )
                        if e
                    }
                    vol_phone = normalize_phone(vol.pii.phone)
                    email_hit = bool(email and email in vol_emails)
                    phone_hit = bool(phone and vol_phone and phone == vol_phone)
                    if email_hit or phone_hit:
                        matches.append(vol)

            if len(matches) > 1:
                raise AmbiguousContactError(
                    "Multiple existing profiles match the provided contact details. "
                    "Please contact an organizer to confirm your profile."
                )

            if len(matches) == 1:
                claimed_existing = True
                target = matches[0]
                merged_notes = self._unique_non_empty([*target.notes, *clean_notes])
                e_pii = target.pii
                all_emails = self._unique_non_empty(
                    [
                        *(e_pii.all_emails if e_pii else ()),
                        e_pii.email if e_pii else None,
                        email,
                    ]
                )
                target.pii = (
                    VolunteerPII(
                        email=(e_pii.email if e_pii and e_pii.email else email),
                        all_emails=tuple(all_emails),
                        phone=(e_pii.phone if e_pii and e_pii.phone else phone),
                        age=(
                            e_pii.age
                            if e_pii and e_pii.age is not None
                            else age
                        ),
                    )
                    if (all_emails or phone or (e_pii and e_pii.phone) or age is not None or (e_pii and e_pii.age is not None))
                    else None
                )
                target.notes = merged_notes
                if not target.preferred_post and preferred_post:
                    target.preferred_post = preferred_post
                set_manual = False
                if not target.availability_slots and slots:
                    target.availability_slots = slots
                    target.availability_status = status
                    target.availability_raw = avail_raw
                    set_manual = True
                self._store.update_volunteer_profile(
                    target, set_manual_availability=set_manual
                )
                event_type = "profile_claimed"
                summary = f"Existing profile claimed: {target.full_name} ({target.id})."
                notif_title = "Volunteer profile claimed"
            else:
                claimed_existing = False
                new_id = self._store.next_volunteer_id()
                pii = (
                    VolunteerPII(
                        email=email,
                        all_emails=(email,) if email else (),
                        phone=phone,
                        age=age,
                    )
                    if (email or phone or age is not None)
                    else None
                )
                target = Volunteer(
                    id=new_id,
                    full_name=full_name,
                    availability_raw=avail_raw,
                    availability_status=status,
                    availability_slots=slots,
                    preferred_post=preferred_post,
                    merged_count=1,
                    notes=clean_notes,
                    pii=pii,
                )
                self._store.insert_walk_in_volunteer(target)
                event_type = "walk_in_applied"
                summary = f"New walk-in volunteer applied: {target.full_name} ({target.id})."
                notif_title = "New walk-in volunteer"

            if self._on_volunteers_changed is not None:
                self._on_volunteers_changed()

            token = secrets.token_urlsafe(24)
            user = UserContext(
                id=f"volunteer:{target.id}",
                display_name=target.full_name,
                role=Role.VOLUNTEER,
                volunteer_id=target.id,
            )
            self._store.save_session(token, user)

            # Strictly ZERO email/phone/age in event_log or notifications.
            event_log_id = self._store.insert_event_log(
                event_type=event_type,
                shift_id=None,
                actor_role=Role.VOLUNTEER.value,
                actor_id=user.id,
                subject_volunteer_id=target.id,
                related_volunteer_id=None,
                summary=summary,
                metadata={
                    "volunteer_id": target.id,
                    "volunteer_name": target.full_name,
                    "claimed_existing": claimed_existing,
                },
            )
            self._store.insert_notification(
                recipient_role="organizer",
                recipient_volunteer_id=None,
                event_log_id=event_log_id,
                title=notif_title,
                message=summary,
            )

            return {
                "token": token,
                "user": user_to_dict(user),
                "volunteer_id": target.id,
                "claimed_existing": claimed_existing,
            }

    def withdraw_my_application(self, actor: UserContext) -> dict[str, Any]:
        with self._store.transaction():
            volunteer = self._require_actor_volunteer(actor)
            vol_assignments = self._store.list_assignments(volunteer_id=volunteer.id)
            checked_in = [
                a for a in vol_assignments if a.checkin_status != CheckinStatus.PENDING
            ]
            if checked_in:
                raise HasCheckinsError(
                    "Cannot withdraw application after check-in history exists.",
                    {
                        "volunteer_id": volunteer.id,
                        "checked_in_count": len(checked_in),
                    },
                )

            self._store.withdraw_volunteer(volunteer.id)
            summary = (
                f"Volunteer {volunteer.full_name} ({volunteer.id}) withdrew their application."
            )
            event_log_id = self._store.insert_event_log(
                event_type="application_withdrawn",
                shift_id=None,
                actor_role=actor.role.value,
                actor_id=actor.id,
                subject_volunteer_id=volunteer.id,
                related_volunteer_id=None,
                summary=summary,
                metadata={
                    "volunteer_id": volunteer.id,
                    "volunteer_name": volunteer.full_name,
                    "archived": self._store.has_volunteers_archived,
                },
            )
            self._store.insert_notification(
                recipient_role="organizer",
                recipient_volunteer_id=None,
                event_log_id=event_log_id,
                title="Volunteer application withdrawn",
                message=summary,
            )
            return {
                "volunteer_id": volunteer.id,
                "withdrawn": True,
                "archived": self._store.has_volunteers_archived,
                "event_log_id": event_log_id,
            }

    # ------------------------------------------------------------------
    # Workstream 4: Offline In-App Notifications & Event Log API
    # ------------------------------------------------------------------

    def list_notifications(
        self,
        actor: UserContext,
        *,
        unread_only: bool = False,
        limit: int = 50,
        event_id: Optional[str] = None,
        category: Optional[str] = None,
        all_events: bool = False,
    ) -> dict[str, Any]:
        normalized_category = (category or "").strip() or None
        if (
            normalized_category is not None
            and normalized_category not in VALID_NOTIFICATION_CATEGORIES
        ):
            raise ValidationDomainError(
                "Invalid notification category filter.",
                {
                    "field": "category",
                    "allowed": sorted(VALID_NOTIFICATION_CATEGORIES),
                },
            )
        normalized_event_id = (event_id or "").strip() or None
        capped_limit = max(1, min(100, int(limit)))
        unread_count, items = self._store.list_notifications(
            actor_role=actor.role.value,
            volunteer_id=actor.volunteer_id,
            unread_only=unread_only,
            limit=capped_limit,
            event_id=normalized_event_id,
            category=normalized_category,
            actor_account_id=actor.account_id,
            all_events=all_events,
        )
        return {"unread_count": unread_count, "items": items}

    def mark_notification_read(
        self,
        notification_id: int,
        actor: UserContext,
    ) -> dict[str, Any]:
        with self._store.transaction():
            updated = self._store.mark_notification_read(
                notification_id=notification_id,
                actor_role=actor.role.value,
                volunteer_id=actor.volunteer_id,
                actor_account_id=actor.account_id,
            )
            if updated is None:
                raise NotFoundError(
                    f"Notification '{notification_id}' was not found.",
                    {"notification_id": notification_id},
                )
            return updated

    def mark_all_notifications_read(self, actor: UserContext) -> dict[str, Any]:
        with self._store.transaction():
            updated_count = self._store.mark_all_notifications_read(
                actor_role=actor.role.value,
                volunteer_id=actor.volunteer_id,
                actor_account_id=actor.account_id,
            )
            return {"updated_count": updated_count}

    def list_event_log(
        self,
        *,
        event_type: Optional[str] = None,
        shift_id: Optional[str] = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        capped_limit = max(1, min(200, int(limit)))
        items = self._store.list_event_log(
            event_type=event_type,
            shift_id=shift_id,
            limit=capped_limit,
        )
        return {"total": len(items), "items": items}
