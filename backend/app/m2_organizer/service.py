"""Business logic for M2 Organizer CRUD, manual merge, event reset, and Claimable Profile.

Pure Python + domain/services/store (zero fastapi/starlette imports).
"""

from __future__ import annotations

import secrets
from typing import Any, Callable, Literal, Optional

from app.domain.errors import (
    InvalidCredentialsError,
    ShiftNotFoundError,
    ValidationDomainError,
    VolunteerNotFoundError,
)
from app.domain.models import (
    Assignment,
    AvailabilitySlot,
    AvailabilityStatus,
    CheckinStatus,
    DayCode,
    Role,
    Shift,
    UserContext,
    Volunteer,
    VolunteerPII,
    day_order,
)
from app.m2_organizer.errors import (
    ActiveShiftConflictError,
    ConfirmationRequiredError,
    DuplicateContactError,
    HasCheckinsError,
    MergeOverlapConflictError,
    ShiftExistsError,
    ShiftUpdateConflictError,
)
from app.m2_organizer.schemas import (
    AvailabilitySlotInput,
    ShiftCreateRequest,
    ShiftUpdateRequest,
    VolunteerCreateRequest,
    VolunteerPIIInput,
    VolunteerUpdateRequest,
)
from app.m2_organizer.store import M2OrganizerStore
from app.services.parser.availability import parse_availability
from app.services.parser.normalizers import (
    clean_spaces,
    format_minutes,
    make_key,
    normalize_email,
    normalize_phone,
    parse_time_to_min,
)
from app.services.ports import (
    CheckinServicePort,
    SchedulerServicePort,
    SecurityServicePort,
)
from app.services.serialization import (
    assignment_to_dict,
    coverage_to_dict,
    shift_to_dict,
    user_to_dict,
)

MAX_AVAILABILITY_SLOTS = 28
MIN_AGE = 1
MAX_AGE = 120
_UNIFORM_LOGIN_ERROR = (
    "Invalid credentials. Please check your contact details and try again."
)


def _unique_non_empty(values: list[Optional[str]]) -> list[str]:
    seen: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.append(value)
    return seen


def _validate_time_window(start_time: str, end_time: str) -> tuple[str, str, float]:
    try:
        start_min = parse_time_to_min(start_time)
    except ValueError as exc:
        raise ValidationDomainError(
            f"Invalid start_time '{start_time}'. Expected HH:MM.",
            {"field": "start_time", "value": start_time},
        ) from exc
    try:
        end_min = parse_time_to_min(end_time)
    except ValueError as exc:
        raise ValidationDomainError(
            f"Invalid end_time '{end_time}'. Expected HH:MM.",
            {"field": "end_time", "value": end_time},
        ) from exc
    if start_min >= end_min:
        raise ValidationDomainError(
            "Shift start_time must be earlier than end_time.",
            {"start_time": format_minutes(start_min), "end_time": format_minutes(end_min)},
        )
    duration = round((end_min - start_min) / 60.0, 2)
    return format_minutes(start_min), format_minutes(end_min), duration


def _validate_slots(inputs: list[AvailabilitySlotInput]) -> list[AvailabilitySlot]:
    if len(inputs) > MAX_AVAILABILITY_SLOTS:
        raise ValidationDomainError(
            f"Too many availability slots (max {MAX_AVAILABILITY_SLOTS}).",
            {"max_slots": MAX_AVAILABILITY_SLOTS, "received": len(inputs)},
        )
    slots: list[AvailabilitySlot] = []
    for idx, item in enumerate(inputs):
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
        slot = AvailabilitySlot(
            day=item.day,
            start_time=format_minutes(start_min),
            end_time=format_minutes(end_min),
        )
        if slot not in slots:
            slots.append(slot)
    slots.sort(key=lambda s: (day_order(s.day), s.start_time, s.end_time))
    return slots


def _validate_age(age: Optional[int]) -> Optional[int]:
    if age is None:
        return None
    if not (MIN_AGE <= age <= MAX_AGE):
        raise ValidationDomainError(
            f"Age must be between {MIN_AGE} and {MAX_AGE}.",
            {"field": "age", "value": age},
        )
    return age


def _build_pii_from_input(
    incoming: Optional[VolunteerPIIInput],
    existing: Optional[VolunteerPII] = None,
) -> Optional[VolunteerPII]:
    if incoming is None:
        return existing
    fields_set = incoming.model_fields_set

    email = existing.email if existing is not None else None
    phone = existing.phone if existing is not None else None
    age = existing.age if existing is not None else None
    all_emails_list = list(existing.all_emails) if existing is not None else []

    if "email" in fields_set:
        email = normalize_email(incoming.email)
    if "all_emails" in fields_set:
        raw_list = incoming.all_emails or []
        all_emails_list = _unique_non_empty([normalize_email(e) for e in raw_list])
    if email:
        if email not in all_emails_list:
            all_emails_list.append(email)
    elif all_emails_list and "email" not in fields_set:
        email = all_emails_list[0]
    if "phone" in fields_set:
        phone = normalize_phone(incoming.phone)
    if "age" in fields_set:
        age = _validate_age(incoming.age)

    if email is None and not all_emails_list and phone is None and age is None:
        return None
    return VolunteerPII(
        email=email,
        all_emails=tuple(all_emails_list),
        phone=phone,
        age=age,
    )


def _format_raw_slots(slots: list[AvailabilitySlot]) -> Optional[str]:
    if not slots:
        return None
    return ", ".join(f"{s.day.value} {s.start_time}-{s.end_time}" for s in slots)


class M2OrganizerService:
    """Implements Organizer CRUD, merge, reset, and Claimable Profile workflows."""

    def __init__(
        self,
        store: M2OrganizerStore,
        security: SecurityServicePort,
        scheduler: SchedulerServicePort,
        checkin: CheckinServicePort,
        on_volunteers_changed: Optional[Callable[[], Any]] = None,
    ) -> None:
        self._store = store
        self._security = security
        self._scheduler = scheduler
        self._checkin = checkin
        self._on_volunteers_changed = on_volunteers_changed

    def _serialize_shift(
        self,
        shift: Shift,
        assignments: list[Assignment],
        volunteer_names: dict[str, str],
        *,
        source: Optional[str] = None,
    ) -> dict[str, Any]:
        coverage = self._scheduler.compute_coverage(shift, len(assignments))
        absent_count = sum(1 for a in assignments if a.checkin_status == CheckinStatus.ABSENT)
        active_count = len(assignments) - absent_count
        data = shift_to_dict(shift)
        data.update(coverage_to_dict(coverage))
        data["absent_count"] = absent_count
        data["active_count"] = active_count
        data["is_understaffed_live"] = active_count < shift.min_volunteers
        if source is not None:
            data["source"] = source
        data["assignments"] = [
            assignment_to_dict(a, volunteer_names.get(a.volunteer_id, a.volunteer_id))
            for a in assignments
        ]
        return data

    def _find_contact_duplicate(
        self,
        pii: Optional[VolunteerPII],
        *,
        exclude_volunteer_id: Optional[str] = None,
    ) -> Optional[tuple[str, str]]:
        if pii is None:
            return None
        target_emails = {
            e for e in (normalize_email(pii.email), *(normalize_email(x) for x in pii.all_emails)) if e
        }
        target_phone = normalize_phone(pii.phone)
        if not target_emails and not target_phone:
            return None

        for vol in self._store.list_volunteers(include_archived=False):
            if exclude_volunteer_id and vol.id == exclude_volunteer_id:
                continue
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
            if target_emails and (target_emails & vol_emails):
                return (vol.id, "email")
            vol_phone = normalize_phone(vol.pii.phone)
            if target_phone and vol_phone and target_phone == vol_phone:
                return (vol.id, "phone")
        return None

    # ------------------------------------------------------------------
    # Shift CRUD
    # ------------------------------------------------------------------

    def create_shift(self, payload: ShiftCreateRequest) -> dict[str, Any]:
        shift_id = clean_spaces(payload.id)
        if not shift_id:
            raise ValidationDomainError(
                "Shift id cannot be empty.",
                {"field": "id"},
            )
        post_name = clean_spaces(payload.post_name)
        if not post_name:
            raise ValidationDomainError(
                "Shift post_name cannot be empty.",
                {"field": "post_name"},
            )
        if payload.min_volunteers > payload.max_volunteers:
            raise ValidationDomainError(
                "min_volunteers cannot be greater than max_volunteers.",
                {
                    "min_volunteers": payload.min_volunteers,
                    "max_volunteers": payload.max_volunteers,
                },
            )
        start_time, end_time, duration = _validate_time_window(
            payload.start_time, payload.end_time
        )
        post_key = clean_spaces(payload.post_key) if payload.post_key else make_key(post_name)
        if not post_key:
            post_key = make_key(post_name)

        shift = Shift(
            id=shift_id,
            day=payload.day,
            start_time=start_time,
            end_time=end_time,
            duration_hours=duration,
            post_key=post_key,
            post_name=post_name,
            min_volunteers=payload.min_volunteers,
            max_volunteers=payload.max_volunteers,
        )

        with self._store.transaction():
            existing = self._store.get_shift_record(shift_id)
            if existing is not None:
                raise ShiftExistsError(
                    f"Shift '{shift_id}' already exists.",
                    {"shift_id": shift_id},
                )
            self._store.insert_shift(shift, source="manual", archived=0)

        return self._serialize_shift(shift, [], {}, source="manual")

    def update_shift(
        self,
        shift_id: str,
        payload: ShiftUpdateRequest,
        *,
        recalculate_hours: bool = False,
        force_unassign_conflicting: bool = False,
    ) -> dict[str, Any]:
        recalc = bool(payload.recalculate_hours or recalculate_hours)
        force = bool(payload.force_unassign_conflicting or force_unassign_conflicting)
        fields_set = payload.model_fields_set

        with self._store.transaction():
            record = self._store.get_shift_record(shift_id)
            if record is None or record[1] != 0:
                raise ShiftNotFoundError(
                    f"Shift '{shift_id}' was not found.",
                    {"shift_id": shift_id},
                )
            old_shift, _, source = record

            new_day = payload.day if "day" in fields_set and payload.day is not None else old_shift.day
            raw_start = (
                payload.start_time
                if "start_time" in fields_set and payload.start_time is not None
                else old_shift.start_time
            )
            raw_end = (
                payload.end_time
                if "end_time" in fields_set and payload.end_time is not None
                else old_shift.end_time
            )
            new_start, new_end, new_duration = _validate_time_window(raw_start, raw_end)

            if "post_name" in fields_set and payload.post_name is not None:
                new_post_name = clean_spaces(payload.post_name)
                if not new_post_name:
                    raise ValidationDomainError("Shift post_name cannot be empty.", {"field": "post_name"})
            else:
                new_post_name = old_shift.post_name

            if "post_key" in fields_set and payload.post_key is not None and clean_spaces(payload.post_key):
                new_post_key = clean_spaces(payload.post_key)
            elif "post_name" in fields_set and payload.post_name is not None:
                new_post_key = make_key(new_post_name)
            else:
                new_post_key = old_shift.post_key

            new_min = (
                payload.min_volunteers
                if "min_volunteers" in fields_set and payload.min_volunteers is not None
                else old_shift.min_volunteers
            )
            new_max = (
                payload.max_volunteers
                if "max_volunteers" in fields_set and payload.max_volunteers is not None
                else old_shift.max_volunteers
            )
            if new_min > new_max:
                raise ValidationDomainError(
                    "min_volunteers cannot be greater than max_volunteers.",
                    {"min_volunteers": new_min, "max_volunteers": new_max},
                )

            updated = Shift(
                id=old_shift.id,
                day=new_day,
                start_time=new_start,
                end_time=new_end,
                duration_hours=new_duration,
                post_key=new_post_key,
                post_name=new_post_name,
                min_volunteers=new_min,
                max_volunteers=new_max,
            )

            assignments = self._store.list_assignments(shift_id=shift_id)
            checked_in = [a for a in assignments if a.checkin_status != CheckinStatus.PENDING]
            time_changed = (
                updated.day != old_shift.day
                or updated.start_time != old_shift.start_time
                or updated.end_time != old_shift.end_time
                or updated.duration_hours != old_shift.duration_hours
            )

            if time_changed and checked_in and not recalc:
                raise HasCheckinsError(
                    f"Shift '{shift_id}' already has checked-in volunteers. "
                    "Pass recalculate_hours=true to update time/duration.",
                    {
                        "shift_id": shift_id,
                        "checked_in_volunteer_ids": sorted(a.volunteer_id for a in checked_in),
                    },
                )

            if len(checked_in) > new_max:
                raise HasCheckinsError(
                    f"Cannot lower max_volunteers to {new_max} because {len(checked_in)} "
                    "volunteers are already checked in.",
                    {
                        "shift_id": shift_id,
                        "checked_in_count": len(checked_in),
                        "max_volunteers": new_max,
                    },
                )

            active_shifts_by_id = {s.id: s for s in self._store.list_shifts(include_archived=False)}
            active_shifts_by_id[updated.id] = updated
            active_vols_by_id = {v.id: v for v in self._store.list_volunteers(include_archived=False)}
            all_assignments = self._store.list_assignments()
            other_shifts_by_vol: dict[str, list[Shift]] = {}
            for a in all_assignments:
                if a.shift_id == shift_id:
                    continue
                other = active_shifts_by_id.get(a.shift_id)
                if other is not None:
                    other_shifts_by_vol.setdefault(a.volunteer_id, []).append(other)

            conflicting_ids: set[str] = set()
            conflicting_pending: set[str] = set()
            for a in assignments:
                vol = active_vols_by_id.get(a.volunteer_id)
                if vol is None:
                    continue
                loses_availability = not vol.is_available_for(updated)
                gains_overlap = any(
                    other.overlaps(updated) for other in other_shifts_by_vol.get(vol.id, [])
                )
                if loses_availability or gains_overlap:
                    conflicting_ids.add(vol.id)
                    if a.checkin_status == CheckinStatus.PENDING:
                        conflicting_pending.add(vol.id)

            # Check capacity overflow beyond max_volunteers.
            remaining_after_conflict = [
                a for a in assignments if a.volunteer_id not in conflicting_pending
            ]
            if len(remaining_after_conflict) > new_max:
                excess = len(remaining_after_conflict) - new_max
                removable_pending = [
                    a for a in reversed(remaining_after_conflict)
                    if a.checkin_status == CheckinStatus.PENDING
                ]
                for extra in removable_pending[:excess]:
                    conflicting_ids.add(extra.volunteer_id)
                    conflicting_pending.add(extra.volunteer_id)

            if conflicting_ids and not force:
                raise ShiftUpdateConflictError(
                    f"Updating shift '{shift_id}' conflicts with {len(conflicting_ids)} assigned volunteer(s).",
                    {
                        "shift_id": shift_id,
                        "conflicting_volunteer_ids": sorted(conflicting_ids),
                    },
                )

            unassigned_ids: list[str] = []
            if force and conflicting_pending:
                for vid in sorted(conflicting_pending):
                    if self._store.delete_assignment(shift_id, vid):
                        unassigned_ids.append(vid)

            self._store.update_shift(updated, source=source)

            if time_changed and recalc and checked_in:
                for a in checked_in:
                    applied_late, worked_hours = self._checkin.calculate_hours(
                        updated.duration_hours,
                        a.checkin_status,
                        a.late_minutes if a.checkin_status == CheckinStatus.LATE else None,
                    )
                    a.late_minutes = applied_late
                    a.worked_hours = worked_hours
                    self._store.upsert_assignment(a)

            final_assignments = self._store.list_assignments(shift_id=shift_id)
            names = {v.id: v.full_name for v in self._store.list_volunteers(include_archived=True)}

        result = self._serialize_shift(updated, final_assignments, names, source=source)
        result["unassigned_volunteer_ids"] = unassigned_ids
        return result

    def delete_shift(
        self,
        shift_id: str,
        *,
        archive_if_checked_in: bool = False,
    ) -> dict[str, Any]:
        with self._store.transaction():
            record = self._store.get_shift_record(shift_id)
            if record is None or record[1] != 0:
                raise ShiftNotFoundError(
                    f"Shift '{shift_id}' was not found.",
                    {"shift_id": shift_id},
                )
            assignments = self._store.list_assignments(shift_id=shift_id)
            checked_in = [a for a in assignments if a.checkin_status != CheckinStatus.PENDING]
            if checked_in:
                if not archive_if_checked_in:
                    raise HasCheckinsError(
                        f"Shift '{shift_id}' has {len(checked_in)} checked-in volunteer(s). "
                        "Use archive_if_checked_in=true to archive without losing worked hours.",
                        {"shift_id": shift_id, "checked_in_count": len(checked_in)},
                    )
                self._store.delete_pending_assignments_for_shift(shift_id)
                self._store.archive_shift(shift_id)
                return {
                    "shift_id": shift_id,
                    "deleted": False,
                    "archived": True,
                    "preserved_checkins": len(checked_in),
                }

            self._store.delete_assignments_for_shift(shift_id)
            self._store.delete_shift(shift_id)
            return {
                "shift_id": shift_id,
                "deleted": True,
                "archived": False,
                "preserved_checkins": 0,
            }

    # ------------------------------------------------------------------
    # Volunteer CRUD & Manual Merge
    # ------------------------------------------------------------------

    def create_volunteer(
        self,
        payload: VolunteerCreateRequest,
        *,
        allow_duplicate: bool = False,
    ) -> dict[str, Any]:
        allow_dup = bool(payload.allow_duplicate or allow_duplicate)
        full_name = clean_spaces(payload.full_name)
        if not full_name:
            raise ValidationDomainError("Volunteer full_name cannot be empty.", {"field": "full_name"})

        preferred_post = (
            clean_spaces(payload.preferred_post) or None
            if payload.preferred_post is not None
            else None
        )
        notes = [clean_spaces(n) for n in payload.notes if clean_spaces(n)]
        slots = _validate_slots(payload.availability_slots)
        pii = _build_pii_from_input(payload.pii)

        with self._store.transaction():
            dup = self._find_contact_duplicate(pii)
            if dup is not None and not allow_dup:
                existing_id, matched_on = dup
                raise DuplicateContactError(
                    f"A volunteer with matching {matched_on} already exists ({existing_id}).",
                    {"existing_volunteer_id": existing_id, "matched_on": matched_on},
                )

            if slots:
                availability_status = AvailabilityStatus.PARSED
                availability_raw = (
                    clean_spaces(payload.availability_raw) or _format_raw_slots(slots)
                )
            elif payload.availability_raw and clean_spaces(payload.availability_raw):
                event_days = self._store.get_event_days() or (DayCode.SAT, DayCode.SUN)
                availability_raw = clean_spaces(payload.availability_raw)
                availability_status, slots = parse_availability(availability_raw, event_days)
            else:
                availability_status = AvailabilityStatus.EMPTY
                availability_raw = None

            vol_id = self._store.next_volunteer_id()
            volunteer = Volunteer(
                id=vol_id,
                full_name=full_name,
                availability_raw=availability_raw,
                availability_status=availability_status,
                availability_slots=slots,
                preferred_post=preferred_post,
                merged_count=1,
                notes=notes,
                pii=pii,
            )
            self._store.insert_volunteer(
                volunteer,
                source="manual",
                availability_source="manual",
                archived=0,
            )
            if self._on_volunteers_changed is not None:
                self._on_volunteers_changed()

        data = self._security.serialize_volunteer(volunteer, Role.ORGANIZER, [], 0.0)
        data["assignments"] = []
        data["source"] = "manual"
        data["availability_source"] = "manual"
        return data

    def update_volunteer(
        self,
        volunteer_id: str,
        payload: VolunteerUpdateRequest,
        *,
        force_unassign_conflicting: bool = False,
    ) -> dict[str, Any]:
        force = bool(payload.force_unassign_conflicting or force_unassign_conflicting)
        fields_set = payload.model_fields_set

        with self._store.transaction():
            vol = self._store.get_volunteer(volunteer_id, include_archived=False)
            if vol is None:
                raise VolunteerNotFoundError(
                    f"Volunteer '{volunteer_id}' was not found.",
                    {"volunteer_id": volunteer_id},
                )

            if "full_name" in fields_set and payload.full_name is not None:
                new_name = clean_spaces(payload.full_name)
                if not new_name:
                    raise ValidationDomainError("Volunteer full_name cannot be empty.", {"field": "full_name"})
                vol.full_name = new_name

            if "preferred_post" in fields_set:
                vol.preferred_post = (
                    clean_spaces(payload.preferred_post) or None
                    if payload.preferred_post is not None
                    else None
                )

            if "notes" in fields_set and payload.notes is not None:
                vol.notes = [clean_spaces(n) for n in payload.notes if clean_spaces(n)]

            if "pii" in fields_set:
                if payload.pii is None:
                    vol.pii = None
                else:
                    vol.pii = _build_pii_from_input(payload.pii, existing=vol.pii)

            availability_source: Optional[str] = None
            if "availability_slots" in fields_set and payload.availability_slots is not None:
                new_slots = _validate_slots(payload.availability_slots)
                active_shifts_by_id = {
                    s.id: s for s in self._store.list_shifts(include_archived=False)
                }
                vol_assignments = self._store.list_assignments(volunteer_id=volunteer_id)
                uncovered: list[Assignment] = []
                for assignment in vol_assignments:
                    shift = active_shifts_by_id.get(assignment.shift_id)
                    if shift is None:
                        continue
                    if not any(slot.covers(shift) for slot in new_slots):
                        uncovered.append(assignment)

                if uncovered:
                    uncovered_ids = sorted(a.shift_id for a in uncovered)
                    if not force:
                        raise ActiveShiftConflictError(
                            f"New availability does not cover assigned shift(s): {', '.join(uncovered_ids)}.",
                            {"volunteer_id": volunteer_id, "shift_ids": uncovered_ids},
                        )
                    checked_in_uncovered = sorted(
                        a.shift_id for a in uncovered if a.checkin_status != CheckinStatus.PENDING
                    )
                    if checked_in_uncovered:
                        raise HasCheckinsError(
                            "Cannot remove availability covering already checked-in shift(s).",
                            {
                                "volunteer_id": volunteer_id,
                                "shift_ids": checked_in_uncovered,
                            },
                        )
                    for a in uncovered:
                        self._store.delete_assignment(a.shift_id, volunteer_id)

                vol.availability_slots = new_slots
                vol.availability_status = (
                    AvailabilityStatus.PARSED if new_slots else AvailabilityStatus.EMPTY
                )
                availability_source = "manual"
                if "availability_raw" in fields_set:
                    vol.availability_raw = (
                        clean_spaces(payload.availability_raw) or None
                        if payload.availability_raw is not None
                        else None
                    )
                elif new_slots and not vol.availability_raw:
                    vol.availability_raw = _format_raw_slots(new_slots)
            elif "availability_raw" in fields_set:
                vol.availability_raw = (
                    clean_spaces(payload.availability_raw) or None
                    if payload.availability_raw is not None
                    else None
                )

            self._store.update_volunteer(vol, availability_source=availability_source)
            if "pii" in fields_set and self._on_volunteers_changed is not None:
                self._on_volunteers_changed()

            active_shift_ids = {s.id for s in self._store.list_shifts(include_archived=False)}
            all_vol_assignments = self._store.list_assignments(volunteer_id=volunteer_id)
            active_assigned_ids = [
                a.shift_id for a in all_vol_assignments if a.shift_id in active_shift_ids
            ]
            total_worked = round(sum(a.worked_hours for a in all_vol_assignments), 2)

        detail = self._security.serialize_volunteer(
            vol, Role.ORGANIZER, active_assigned_ids, total_worked
        )
        detail["assignments"] = [assignment_to_dict(a, vol.full_name) for a in all_vol_assignments]
        return detail

    def delete_volunteer(
        self,
        volunteer_id: str,
        *,
        archive_if_checked_in: bool = False,
    ) -> dict[str, Any]:
        with self._store.transaction():
            vol = self._store.get_volunteer(volunteer_id, include_archived=False)
            if vol is None:
                raise VolunteerNotFoundError(
                    f"Volunteer '{volunteer_id}' was not found.",
                    {"volunteer_id": volunteer_id},
                )
            assignments = self._store.list_assignments(volunteer_id=volunteer_id)
            checked_in = [a for a in assignments if a.checkin_status != CheckinStatus.PENDING]
            if checked_in:
                if not archive_if_checked_in:
                    raise HasCheckinsError(
                        f"Volunteer '{volunteer_id}' has {len(checked_in)} checked-in shift(s). "
                        "Use archive_if_checked_in=true to archive without losing worked hours.",
                        {"volunteer_id": volunteer_id, "checked_in_count": len(checked_in)},
                    )
                self._store.delete_pending_assignments_for_volunteer(volunteer_id)
                self._store.delete_sessions_for_volunteer(volunteer_id)
                self._store.archive_volunteer(volunteer_id)
                return {
                    "volunteer_id": volunteer_id,
                    "deleted": False,
                    "archived": True,
                    "preserved_checkins": len(checked_in),
                }

            self._store.delete_sessions_for_volunteer(volunteer_id)
            self._store.delete_volunteer(volunteer_id)
            return {
                "volunteer_id": volunteer_id,
                "deleted": True,
                "archived": False,
                "preserved_checkins": 0,
            }

    def merge_volunteers(self, primary_id: str, secondary_id: str) -> dict[str, Any]:
        if primary_id == secondary_id:
            raise ValidationDomainError(
                "primary_id and secondary_id must be different volunteers.",
                {"primary_id": primary_id, "secondary_id": secondary_id},
            )

        with self._store.transaction():
            primary = self._store.get_volunteer(primary_id, include_archived=False)
            if primary is None:
                raise VolunteerNotFoundError(
                    f"Primary volunteer '{primary_id}' was not found.",
                    {"volunteer_id": primary_id},
                )
            secondary = self._store.get_volunteer(secondary_id, include_archived=False)
            if secondary is None:
                raise VolunteerNotFoundError(
                    f"Secondary volunteer '{secondary_id}' was not found.",
                    {"volunteer_id": secondary_id},
                )

            pri_assignments = self._store.list_assignments(volunteer_id=primary_id)
            sec_assignments = self._store.list_assignments(volunteer_id=secondary_id)
            active_shifts = {s.id: s for s in self._store.list_shifts(include_archived=False)}

            conflicts: list[dict[str, str]] = []
            for a_pri in pri_assignments:
                for a_sec in sec_assignments:
                    if a_pri.shift_id == a_sec.shift_id:
                        conflicts.append(
                            {
                                "primary_shift_id": a_pri.shift_id,
                                "secondary_shift_id": a_sec.shift_id,
                                "reason": "same_shift",
                            }
                        )
                        continue
                    s_pri = active_shifts.get(a_pri.shift_id)
                    s_sec = active_shifts.get(a_sec.shift_id)
                    if s_pri is not None and s_sec is not None and s_pri.overlaps(s_sec):
                        conflicts.append(
                            {
                                "primary_shift_id": a_pri.shift_id,
                                "secondary_shift_id": a_sec.shift_id,
                                "reason": "overlap",
                            }
                        )
            if conflicts:
                raise MergeOverlapConflictError(
                    f"Cannot merge '{secondary_id}' into '{primary_id}' due to conflicting shift assignments.",
                    {
                        "primary_id": primary_id,
                        "secondary_id": secondary_id,
                        "conflicts": conflicts,
                    },
                )

            primary.notes = _unique_non_empty([*primary.notes, *secondary.notes])
            primary.merged_count = int(primary.merged_count) + int(secondary.merged_count)
            if not primary.preferred_post and secondary.preferred_post:
                primary.preferred_post = secondary.preferred_post
            if not primary.availability_raw and secondary.availability_raw:
                primary.availability_raw = secondary.availability_raw

            merged_slots = list(primary.availability_slots)
            for slot in secondary.availability_slots:
                if slot not in merged_slots:
                    merged_slots.append(slot)
            merged_slots.sort(key=lambda s: (day_order(s.day), s.start_time, s.end_time))
            primary.availability_slots = merged_slots
            if merged_slots:
                primary.availability_status = AvailabilityStatus.PARSED
            elif primary.availability_status == AvailabilityStatus.EMPTY:
                primary.availability_status = secondary.availability_status

            pri_pii = primary.pii
            sec_pii = secondary.pii
            if pri_pii is not None or sec_pii is not None:
                merged_emails = _unique_non_empty(
                    [
                        *(pri_pii.all_emails if pri_pii else ()),
                        pri_pii.email if pri_pii else None,
                        *(sec_pii.all_emails if sec_pii else ()),
                        sec_pii.email if sec_pii else None,
                    ]
                )
                primary.pii = VolunteerPII(
                    email=(pri_pii.email if pri_pii and pri_pii.email else (sec_pii.email if sec_pii else None)),
                    all_emails=tuple(merged_emails),
                    phone=(pri_pii.phone if pri_pii and pri_pii.phone else (sec_pii.phone if sec_pii else None)),
                    age=(pri_pii.age if pri_pii and pri_pii.age is not None else (sec_pii.age if sec_pii else None)),
                )

            transferred = self._store.transfer_assignments(secondary_id, primary_id)
            self._store.delete_sessions_for_volunteer(secondary_id)
            self._store.delete_volunteer(secondary_id)
            self._store.update_volunteer(primary)

            all_pri_assignments = self._store.list_assignments(volunteer_id=primary_id)
            active_assigned_ids = [
                a.shift_id for a in all_pri_assignments if a.shift_id in active_shifts
            ]
            total_worked = round(sum(a.worked_hours for a in all_pri_assignments), 2)

        detail = self._security.serialize_volunteer(
            primary, Role.ORGANIZER, active_assigned_ids, total_worked
        )
        detail["assignments"] = [
            assignment_to_dict(a, primary.full_name) for a in all_pri_assignments
        ]
        return {
            "primary": detail,
            "merged_secondary_id": secondary_id,
            "transferred_assignments": transferred,
        }

    # ------------------------------------------------------------------
    # Confirmed Event Reset
    # ------------------------------------------------------------------

    def reset_event(
        self,
        *,
        confirm: bool,
        mode: Literal["empty", "fixtures"] = "empty",
    ) -> dict[str, Any]:
        if not confirm:
            raise ConfirmationRequiredError(
                "Event reset requires explicit confirmation (confirm=true).",
                {"field": "confirm"},
            )
        with self._store.transaction():
            if mode == "fixtures":
                self._store.reset_to_fixtures_in_tx()
            else:
                self._store.clear_event_data_in_tx()
            shifts_count = len(self._store.list_shifts(include_archived=False))
            volunteers_count = len(self._store.list_volunteers(include_archived=False))
        return {
            "reset": True,
            "mode": mode,
            "shifts_count": shifts_count,
            "volunteers_count": volunteers_count,
        }

    # ------------------------------------------------------------------
    # Claimable Profile Authentication (Workstream 3)
    # ------------------------------------------------------------------

    def volunteer_login(self, identifier: str) -> dict[str, Any]:
        raw = (identifier or "").strip()
        if not raw:
            raise InvalidCredentialsError(_UNIFORM_LOGIN_ERROR)

        matches: list[Volunteer] = []
        active_vols = self._store.list_volunteers(include_archived=False)
        if "@" in raw:
            needle_email = normalize_email(raw)
            if needle_email:
                for vol in active_vols:
                    if vol.pii is None:
                        continue
                    emails = {
                        e
                        for e in (
                            normalize_email(vol.pii.email),
                            *(normalize_email(x) for x in vol.pii.all_emails),
                        )
                        if e
                    }
                    if needle_email in emails:
                        matches.append(vol)
        else:
            needle_phone = normalize_phone(raw)
            if needle_phone:
                for vol in active_vols:
                    if vol.pii is None:
                        continue
                    vol_phone = normalize_phone(vol.pii.phone)
                    if vol_phone and vol_phone == needle_phone:
                        matches.append(vol)

        if len(matches) != 1:
            raise InvalidCredentialsError(_UNIFORM_LOGIN_ERROR)

        matched = matches[0]
        token = secrets.token_urlsafe(24)
        user = UserContext(
            id=f"volunteer:{matched.id}",
            display_name=matched.full_name,
            role=Role.VOLUNTEER,
            volunteer_id=matched.id,
        )
        with self._store.transaction():
            self._store.save_session(token, user)
        return {"token": token, "user": user_to_dict(user)}

    def list_demo_volunteers(self, limit: int = 25) -> dict[str, Any]:
        safe_limit = max(1, min(25, int(limit)))
        return {"items": self._store.list_demo_volunteers(limit=safe_limit)}
