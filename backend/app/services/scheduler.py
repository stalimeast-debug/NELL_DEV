"""Production deterministic shift scheduler & auto-assignment service (feat/be-scheduler)."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from typing import Any, Optional

from app.domain.errors import (
    AlreadyAssignedError,
    AssignmentNotFoundError,
    NotAvailableError,
    ShiftFullError,
    ShiftNotFoundError,
    ShiftOverlapError,
    ValidationDomainError,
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
    Volunteer,
)
from app.m2_live.errors import CheckinLockedError
from app.repositories.event_scope import get_active_event_id
from app.repositories.port import StoragePort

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


class SchedulerService:
    """Deterministic MRV + 1-step swap + balanced top-up SchedulerServicePort."""

    def __init__(
        self,
        repo: StoragePort,
        confirmation_store: Optional[Any] = None,
        live_store: Optional[Any] = None,
        email_service: Optional[Any] = None,
    ) -> None:
        self._repo = repo
        self._confirmation_store = confirmation_store
        self._live_store = live_store
        self._email_service = email_service

    def _emit_invitation(self, shift: Shift, volunteer: Volunteer) -> None:
        event_id = get_active_event_id()
        title = f"Invited to shift {shift.id}"
        message = (
            f"You have been invited to shift {shift.id} "
            f"({shift.post_name}, {shift.day.value} {shift.start_time}-{shift.end_time}). "
            f"Please confirm or decline in My Schedule."
        )
        if self._live_store is not None:
            with self._live_store.transaction():
                self._live_store.insert_notification(
                    recipient_role="volunteer",
                    recipient_volunteer_id=volunteer.id,
                    event_log_id=None,
                    title=title,
                    message=message,
                    category="shift_invitation",
                    shift_id=shift.id,
                )
        if self._email_service is not None and volunteer.pii and volunteer.pii.email:
            self._email_service.queue_email(
                event_id=event_id,
                recipient_email=volunteer.pii.email,
                recipient_name=volunteer.full_name,
                category="shift_invitation",
                subject=f"[Invitation] Shift {shift.id} — {shift.post_name}",
                body=f"Hello {volunteer.full_name},\n\n{message}\n",
            )

    def compute_coverage(self, shift: Shift, assigned_count: int) -> CoverageInfo:
        is_uncovered = assigned_count < shift.min_volunteers
        if is_uncovered:
            status = CoverageStatus.UNCOVERED
        elif assigned_count >= shift.max_volunteers:
            status = CoverageStatus.FULL
        else:
            status = CoverageStatus.COVERED
        percent = (
            100
            if shift.min_volunteers <= 0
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
            existing_shift = shifts_by_id.get(assignment.shift_id)
            if existing_shift is not None and existing_shift.overlaps(target_shift):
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
                    matches_preferred_post=_matches_preferred_post(vol, shift),
                    current_shifts_count=counts.get(vol.id, 0),
                )
            )
        candidates.sort(
            key=lambda c: (
                -int(c.matches_preferred_post),
                c.current_shifts_count,
                c.full_name.lower(),
                c.id,
            )
        )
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
        if self._confirmation_store is not None:
            self._confirmation_store.set_assignment_confirmation(
                event_id=get_active_event_id(),
                shift_id=shift.id,
                volunteer_id=volunteer.id,
                status="invited",
                confirmed_at=None,
            )
        self._emit_invitation(shift, volunteer)
        coverage = self.compute_coverage(shift, len(shift_assignments) + 1)
        return AssignmentMutationResult(
            assignment=assignment,
            volunteer_full_name=volunteer.full_name,
            shift_coverage=coverage,
        )

    def unassign(
        self,
        shift_id: str,
        volunteer_id: str,
        reason: Optional[str] = None,
    ) -> CoverageInfo:
        clean_reason: Optional[str] = None
        if reason is not None:
            clean_reason = reason.strip()
            if len(clean_reason) < 5:
                raise ValidationDomainError(
                    "Removal reason must be at least 5 characters long.",
                    {"field": "reason", "min_length": 5},
                )

        shift = self._repo.get_shift(shift_id)
        if shift is None:
            raise ShiftNotFoundError(
                f"Shift '{shift_id}' was not found.",
                {"shift_id": shift_id},
            )

        existing = self._repo.get_assignment(shift.id, volunteer_id)
        if existing is None:
            raise AssignmentNotFoundError(
                f"Volunteer '{volunteer_id}' is not assigned to shift '{shift.id}'.",
                {"shift_id": shift.id, "volunteer_id": volunteer_id},
            )

        if existing.checkin_status in (CheckinStatus.PRESENT, CheckinStatus.LATE):
            raise CheckinLockedError(
                f"Cannot remove volunteer '{volunteer_id}' from shift '{shift.id}' "
                f"after check-in status is '{existing.checkin_status.value}'.",
                {
                    "shift_id": shift.id,
                    "volunteer_id": volunteer_id,
                    "checkin_status": existing.checkin_status.value,
                },
            )

        volunteer = self._repo.get_volunteer(volunteer_id)
        deleted = self._repo.delete_assignment(shift.id, volunteer_id)
        if not deleted:
            raise AssignmentNotFoundError(
                f"Volunteer '{volunteer_id}' is not assigned to shift '{shift.id}'.",
                {"shift_id": shift.id, "volunteer_id": volunteer_id},
            )

        remaining = len(self._repo.list_assignments(shift_id=shift.id))
        coverage = self.compute_coverage(shift, remaining)
        vol_name = volunteer.full_name if volunteer is not None else volunteer_id
        reason_suffix = f" Reason: {clean_reason}" if clean_reason else ""

        if self._live_store is not None:
            with self._live_store.transaction():
                event_log_id = self._live_store.insert_event_log(
                    event_type="shift_unassign",
                    shift_id=shift.id,
                    actor_role="organizer",
                    actor_id="organizer",
                    subject_volunteer_id=volunteer_id,
                    related_volunteer_id=None,
                    summary=(
                        f"Organizer removed {vol_name} from shift {shift.id} "
                        f"({shift.post_name}, {shift.day.value} {shift.start_time}-{shift.end_time})."
                        f"{reason_suffix}"
                    ),
                    metadata={
                        "volunteer_name": vol_name,
                        "reason": clean_reason,
                    },
                )
                self._live_store.insert_notification(
                    recipient_role="volunteer",
                    recipient_volunteer_id=volunteer_id,
                    event_log_id=event_log_id,
                    title=f"Removed from shift {shift.id}",
                    message=(
                        f"You were removed from shift {shift.id} "
                        f"({shift.post_name}, {shift.day.value} {shift.start_time}-{shift.end_time})."
                        f"{reason_suffix}"
                    ),
                    category="shift_removed",
                    shift_id=shift.id,
                )

        if self._email_service is not None and volunteer is not None and volunteer.pii and volunteer.pii.email:
            self._email_service.queue_email(
                event_id=get_active_event_id(),
                recipient_email=volunteer.pii.email,
                recipient_name=vol_name,
                category="shift_removed",
                subject=f"[Removed] Shift {shift.id} — {shift.post_name}",
                body=(
                    f"Hello {vol_name},\n\n"
                    f"You were removed from shift {shift.id} "
                    f"({shift.post_name}, {shift.day.value} {shift.start_time}-{shift.end_time})."
                    f"{reason_suffix}\n"
                ),
            )
        return coverage

    def auto_assign(self, reset_existing: bool = True) -> AutoAssignSummary:
        shifts = sorted(self._repo.list_shifts(), key=lambda s: s.id)
        volunteers = sorted(self._repo.list_volunteers(), key=lambda v: v.id)
        shifts_by_id = {s.id: s for s in shifts}

        existing_map: dict[tuple[str, str], Assignment] = {}
        for existing in self._repo.list_assignments():
            if not reset_existing or existing.checkin_status != CheckinStatus.PENDING:
                key = (existing.shift_id, existing.volunteer_id)
                if key not in existing_map:
                    existing_map[key] = existing
        locked_pairs = set(existing_map.keys())

        shift_vols: dict[str, set[str]] = {s.id: set() for s in shifts}
        vol_shifts: dict[str, set[str]] = {v.id: set() for v in volunteers}
        vol_hours: dict[str, float] = {v.id: 0.0 for v in volunteers}

        for s_id, v_id in sorted(locked_pairs):
            if s_id in shift_vols:
                shift_vols[s_id].add(v_id)
            if v_id in vol_shifts and s_id in shifts_by_id:
                vol_shifts[v_id].add(s_id)
                vol_hours[v_id] += shifts_by_id[s_id].duration_hours

        avail_map: dict[str, list[str]] = {
            s.id: [v.id for v in volunteers if v.is_available_for(s)]
            for s in shifts
        }
        pref_match: dict[tuple[str, str], bool] = {
            (s.id, v.id): _matches_preferred_post(v, s)
            for s in shifts
            for v in volunteers
        }
        overlap_map: dict[str, set[str]] = {
            s.id: {other.id for other in shifts if other.id != s.id and s.overlaps(other)}
            for s in shifts
        }

        def eligible_now(shift_id: str) -> list[str]:
            assigned_here = shift_vols[shift_id]
            overlaps = overlap_map[shift_id]
            return [
                v_id
                for v_id in avail_map[shift_id]
                if v_id not in assigned_here and not (vol_shifts[v_id] & overlaps)
            ]

        def add_pair(shift_id: str, vol_id: str) -> None:
            shift_vols[shift_id].add(vol_id)
            vol_shifts[vol_id].add(shift_id)
            vol_hours[vol_id] += shifts_by_id[shift_id].duration_hours

        def remove_pair(shift_id: str, vol_id: str) -> None:
            shift_vols[shift_id].remove(vol_id)
            vol_shifts[vol_id].remove(shift_id)
            vol_hours[vol_id] -= shifts_by_id[shift_id].duration_hours

        # Phase 1 — Dynamic MRV closure of minimum staffing with LCV tie-breaking.
        # Prioritize feasible shifts (len(elig) >= deficit) over mathematically
        # infeasible shifts so an impossible deficit cannot starve a coverable shift.
        while True:
            best_shift: Optional[Shift] = None
            best_shift_key: Optional[tuple[int, int, int, str]] = None
            best_elig: list[str] = []
            uncovered_ids: list[str] = []

            for shift in shifts:
                target = min(shift.min_volunteers, shift.max_volunteers)
                assigned_count = len(shift_vols[shift.id])
                if assigned_count >= target:
                    continue
                uncovered_ids.append(shift.id)
                elig = eligible_now(shift.id)
                if not elig:
                    continue
                deficit = target - assigned_count
                slack = len(elig) - deficit
                infeasible = 0 if slack >= 0 else 1
                key = (infeasible, slack, len(elig), shift.id)
                if best_shift_key is None or key < best_shift_key:
                    best_shift_key = key
                    best_shift = shift
                    best_elig = elig

            if best_shift is None:
                break

            overlaps_here = overlap_map[best_shift.id]
            other_uncovered = [u_id for u_id in uncovered_ids if u_id != best_shift.id]
            other_uncov_elig: dict[str, set[str]] = {
                u_id: set(eligible_now(u_id)) for u_id in other_uncovered
            }

            def phase1_vol_key(v_id: str) -> tuple[int, int, float, int, int, str]:
                overlap_uncov = 0
                other_uncov = 0
                for u_id in other_uncovered:
                    if v_id in other_uncov_elig[u_id]:
                        if u_id in overlaps_here:
                            overlap_uncov += 1
                        else:
                            other_uncov += 1
                return (
                    0 if pref_match[(best_shift.id, v_id)] else 1,
                    len(vol_shifts[v_id]),
                    round(vol_hours[v_id], 6),
                    overlap_uncov,
                    other_uncov,
                    v_id,
                )

            chosen_id = min(best_elig, key=phase1_vol_key)
            add_pair(best_shift.id, chosen_id)

        # Phase 1.5 — 1-step augmenting swap for any remaining uncovered shifts.
        while True:
            swapped = False
            for u_shift in shifts:
                u_target = min(u_shift.min_volunteers, u_shift.max_volunteers)
                if len(shift_vols[u_shift.id]) >= u_target:
                    continue
                candidates = [
                    v_id for v_id in avail_map[u_shift.id] if v_id not in shift_vols[u_shift.id]
                ]
                candidates.sort(
                    key=lambda v_id: (
                        0 if pref_match[(u_shift.id, v_id)] else 1,
                        len(vol_shifts[v_id]),
                        v_id,
                    )
                )
                for v_id in candidates:
                    blockers = sorted(vol_shifts[v_id] & overlap_map[u_shift.id])
                    if len(blockers) != 1:
                        continue
                    s_id = blockers[0]
                    if (s_id, v_id) in locked_pairs:
                        continue
                    s_shift = shifts_by_id[s_id]
                    if len(shift_vols[s_id]) > s_shift.min_volunteers:
                        remove_pair(s_id, v_id)
                        add_pair(u_shift.id, v_id)
                        swapped = True
                        break
                    replacements = eligible_now(s_id)
                    if replacements:
                        w_id = min(
                            replacements,
                            key=lambda cand: (
                                0 if pref_match[(s_id, cand)] else 1,
                                len(vol_shifts[cand]),
                                round(vol_hours[cand], 6),
                                cand,
                            ),
                        )
                        remove_pair(s_id, v_id)
                        add_pair(u_shift.id, v_id)
                        add_pair(s_id, w_id)
                        swapped = True
                        break
                if swapped:
                    break
            if not swapped:
                break

        # Phase 2 — Balanced top-up from min_volunteers up to max_volunteers.
        while True:
            best_shift = None
            best_fill_key: Optional[tuple[float, int, str]] = None
            best_elig = []

            for shift in shifts:
                if shift.max_volunteers <= 0:
                    continue
                assigned_count = len(shift_vols[shift.id])
                if assigned_count >= shift.max_volunteers:
                    continue
                elig = eligible_now(shift.id)
                if not elig:
                    continue
                fill_key = (assigned_count / shift.max_volunteers, assigned_count, shift.id)
                if best_fill_key is None or fill_key < best_fill_key:
                    best_fill_key = fill_key
                    best_shift = shift
                    best_elig = elig

            if best_shift is None:
                break

            chosen_id = min(
                best_elig,
                key=lambda v_id: (
                    0 if len(vol_shifts[v_id]) == 0 else 1,
                    0 if pref_match[(best_shift.id, v_id)] else 1,
                    len(vol_shifts[v_id]),
                    round(vol_hours[v_id], 6),
                    v_id,
                ),
            )
            add_pair(best_shift.id, chosen_id)

        # Build final assignments preserving locked check-in records verbatim.
        final_pairs: set[tuple[str, str]] = set(locked_pairs)
        for s_id, v_ids in shift_vols.items():
            for v_id in v_ids:
                final_pairs.add((s_id, v_id))

        final_assignments: list[Assignment] = []
        for s_id, v_id in sorted(final_pairs):
            if (s_id, v_id) in existing_map:
                final_assignments.append(existing_map[(s_id, v_id)])
            else:
                final_assignments.append(
                    Assignment(
                        shift_id=s_id,
                        volunteer_id=v_id,
                        checkin_status=CheckinStatus.PENDING,
                        late_minutes=0,
                        worked_hours=0.0,
                        checked_in_at=None,
                    )
                )

        active_event_id = get_active_event_id()
        prev_confirmations: dict[tuple[str, str], tuple[str, Optional[str]]] = (
            self._confirmation_store.get_confirmations_map(active_event_id)
            if self._confirmation_store is not None
            else {}
        )
        vols_by_id = {v.id: v for v in volunteers}
        now_iso = datetime.now(timezone.utc).isoformat()

        self._repo.replace_assignments(final_assignments)

        new_invitations: list[tuple[Shift, Volunteer]] = []
        if self._confirmation_store is not None:
            with self._confirmation_store.transaction():
                for assignment in final_assignments:
                    key = (assignment.shift_id, assignment.volunteer_id)
                    if key in existing_map:
                        if assignment.checkin_status != CheckinStatus.PENDING:
                            prev_at = prev_confirmations.get(key, ("confirmed", None))[1]
                            confirmed_at = prev_at or (
                                assignment.checked_in_at.isoformat()
                                if assignment.checked_in_at is not None
                                else now_iso
                            )
                            self._confirmation_store.update_assignment_confirmation_in_tx(
                                event_id=active_event_id,
                                shift_id=assignment.shift_id,
                                volunteer_id=assignment.volunteer_id,
                                status="confirmed",
                                confirmed_at=confirmed_at,
                            )
                        elif key in prev_confirmations:
                            prev_status, prev_at = prev_confirmations[key]
                            self._confirmation_store.update_assignment_confirmation_in_tx(
                                event_id=active_event_id,
                                shift_id=assignment.shift_id,
                                volunteer_id=assignment.volunteer_id,
                                status=prev_status,
                                confirmed_at=prev_at,
                            )
                    else:
                        self._confirmation_store.update_assignment_confirmation_in_tx(
                            event_id=active_event_id,
                            shift_id=assignment.shift_id,
                            volunteer_id=assignment.volunteer_id,
                            status="invited",
                            confirmed_at=None,
                        )
                        shift_obj = shifts_by_id.get(assignment.shift_id)
                        vol_obj = vols_by_id.get(assignment.volunteer_id)
                        if shift_obj is not None and vol_obj is not None:
                            new_invitations.append((shift_obj, vol_obj))
        else:
            for assignment in final_assignments:
                key = (assignment.shift_id, assignment.volunteer_id)
                if key not in existing_map:
                    shift_obj = shifts_by_id.get(assignment.shift_id)
                    vol_obj = vols_by_id.get(assignment.volunteer_id)
                    if shift_obj is not None and vol_obj is not None:
                        new_invitations.append((shift_obj, vol_obj))

        if new_invitations:
            if self._live_store is not None:
                with self._live_store.transaction():
                    for shift_obj, vol_obj in new_invitations:
                        self._live_store.insert_notification(
                            recipient_role="volunteer",
                            recipient_volunteer_id=vol_obj.id,
                            event_log_id=None,
                            title=f"Invited to shift {shift_obj.id}",
                            message=(
                                f"You have been invited to shift {shift_obj.id} "
                                f"({shift_obj.post_name}, {shift_obj.day.value} "
                                f"{shift_obj.start_time}-{shift_obj.end_time}). "
                                f"Please confirm or decline in My Schedule."
                            ),
                            category="shift_invitation",
                            shift_id=shift_obj.id,
                        )
            if self._email_service is not None:
                for shift_obj, vol_obj in new_invitations:
                    if vol_obj.pii and vol_obj.pii.email:
                        self._email_service.queue_email(
                            event_id=active_event_id,
                            recipient_email=vol_obj.pii.email,
                            recipient_name=vol_obj.full_name,
                            category="shift_invitation",
                            subject=f"[Invitation] Shift {shift_obj.id} — {shift_obj.post_name}",
                            body=(
                                f"Hello {vol_obj.full_name},\n\n"
                                f"You have been invited to shift {shift_obj.id} "
                                f"({shift_obj.post_name}, {shift_obj.day.value} "
                                f"{shift_obj.start_time}-{shift_obj.end_time}). "
                                f"Please confirm or decline in My Schedule.\n"
                            ),
                        )

        uncovered_ids = sorted(
            s.id
            for s in shifts
            if self.compute_coverage(s, len(shift_vols[s.id])).is_uncovered
        )
        unassigned_count = sum(1 for v in volunteers if len(vol_shifts[v.id]) == 0)

        return AutoAssignSummary(
            assigned_total=len(final_assignments),
            uncovered_shifts_count=len(uncovered_ids),
            uncovered_shift_ids=uncovered_ids,
            unassigned_volunteers_count=unassigned_count,
        )
