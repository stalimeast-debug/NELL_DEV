"""Business logic for V3 Wave 2 Trainings (pure Python, zero FastAPI/Starlette imports)."""

from __future__ import annotations

import json
import secrets
from datetime import date, datetime, timezone
from typing import Any, Optional

from app.domain.errors import (
    AssignmentNotFoundError,
    ForbiddenError,
    ShiftNotFoundError,
    ValidationDomainError,
    VolunteerNotFoundError,
)
from app.domain.models import CheckinStatus
from app.m2_live.store import M2LiveStore
from app.repositories.event_scope import get_active_event_id
from app.v3_events.auth_compat import CallerContext
from app.v3_trainings.errors import (
    ConfirmationLockedError,
    TrainingNotFoundError,
)
from app.v3_trainings.schemas import (
    ShiftConfirmRequest,
    ShiftReminderRequest,
    TrainingCompleteRequest,
    TrainingCreateRequest,
    TrainingReviewRequest,
    TrainingUpdateRequest,
    validate_training_content,
)
from app.v3_trainings.store import V3TrainingsStore

_MIN_DURATION_MIN = 1
_MAX_DURATION_MIN = 600
_VALID_TRAINING_STATUSES: frozenset[str] = frozenset(
    {"draft", "pending_approval", "published", "rejected"}
)


def _caller_identity_ids(caller: CallerContext) -> set[str]:
    return set(caller.account_candidate_ids()) | set(caller.staff_candidate_ids())


def _caller_key(caller: CallerContext) -> str:
    return caller.account_id or caller.user_id


class V3TrainingsService:
    """Framework-free service for anonymous voluntary trainings, reminders, and confirmations."""

    def __init__(
        self,
        store: V3TrainingsStore,
        m2_live_store: M2LiveStore,
        events_store: Optional[Any] = None,
        email_service: Optional[Any] = None,
    ) -> None:
        self._store = store
        self._m2_live_store = m2_live_store
        self._events_store = events_store
        self._email_service = email_service

    def _serialize_summary(
        self,
        row: dict[str, Any],
        *,
        completion_count: int,
        caller_completion_map: dict[str, bool],
    ) -> dict[str, Any]:
        tid = row["id"]
        caller_completed = tid in caller_completion_map
        caller_show_badge = caller_completion_map.get(tid, False)
        return {
            "id": tid,
            "title": row["title"],
            "description": row["description"],
            "category": row["category"],
            "duration_minutes": row["duration_minutes"],
            "status": row["status"],
            "author_account_id": row["author_account_id"],
            "author_role": row["author_role"],
            "review_note": row["review_note"],
            "completion_count": completion_count,
            "caller_completed": caller_completed,
            "caller_show_badge": caller_show_badge,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _serialize_detail(
        self,
        row: dict[str, Any],
        caller: Optional[CallerContext],
    ) -> dict[str, Any]:
        tid = row["id"]
        completion_count = self._store.get_completion_count(tid)
        caller_map: dict[str, bool] = {}
        if caller is not None:
            caller_map = self._store.get_caller_completions([tid], _caller_key(caller))
        detail = self._serialize_summary(
            row,
            completion_count=completion_count,
            caller_completion_map=caller_map,
        )
        detail["content"] = json.loads(row["content_json"])
        return detail

    @staticmethod
    def _is_visible_to_caller(row: dict[str, Any], caller: Optional[CallerContext]) -> bool:
        if row["status"] == "published":
            return True
        if caller is None:
            return False
        if caller.is_admin:
            return True
        if caller.role == "organizer" and row["author_account_id"] in _caller_identity_ids(caller):
            return True
        return False

    # ------------------------------------------------------------------
    # Trainings CRUD & Moderation
    # ------------------------------------------------------------------

    def list_trainings(
        self,
        caller: Optional[CallerContext],
        *,
        status: Optional[str] = None,
        category: Optional[str] = None,
        search: Optional[str] = None,
    ) -> dict[str, Any]:
        normalized_status = (status or "").strip() or None
        if normalized_status is not None and normalized_status not in _VALID_TRAINING_STATUSES:
            raise ValidationDomainError(
                "Invalid training status filter.",
                {"field": "status", "allowed": sorted(_VALID_TRAINING_STATUSES)},
            )
        normalized_category = (category or "").strip().lower() or None
        normalized_search = (search or "").strip().lower() or None

        all_rows = self._store.list_trainings()
        visible: list[dict[str, Any]] = []
        for row in all_rows:
            if not self._is_visible_to_caller(row, caller):
                continue
            if normalized_status is not None and row["status"] != normalized_status:
                continue
            if normalized_category is not None and row["category"].lower() != normalized_category:
                continue
            if normalized_search is not None:
                haystack = " ".join(
                    [
                        row["title"],
                        row["description"] or "",
                        row["category"],
                    ]
                ).lower()
                if normalized_search not in haystack:
                    continue
            visible.append(row)

        counts = self._store.get_completion_counts()
        caller_map: dict[str, bool] = {}
        if caller is not None and visible:
            caller_map = self._store.get_caller_completions(
                [r["id"] for r in visible],
                _caller_key(caller),
            )

        items = [
            self._serialize_summary(
                row,
                completion_count=counts.get(row["id"], 0),
                caller_completion_map=caller_map,
            )
            for row in visible
        ]
        return {"total": len(items), "items": items}

    def get_training(
        self,
        training_id: str,
        caller: Optional[CallerContext],
    ) -> dict[str, Any]:
        row = self._store.get_training(training_id)
        if row is None or not self._is_visible_to_caller(row, caller):
            raise TrainingNotFoundError(
                f"Training '{training_id}' was not found.",
                {"training_id": training_id},
            )
        return self._serialize_detail(row, caller)

    def create_training(
        self,
        payload: TrainingCreateRequest,
        caller: CallerContext,
    ) -> dict[str, Any]:
        title = payload.title.strip()
        category = payload.category.strip()
        if not title:
            raise ValidationDomainError(
                "Training title cannot be empty.",
                {"field": "title"},
            )
        if not category:
            raise ValidationDomainError(
                "Training category cannot be empty.",
                {"field": "category"},
            )
        if (
            isinstance(payload.duration_minutes, bool)
            or not (_MIN_DURATION_MIN <= payload.duration_minutes <= _MAX_DURATION_MIN)
        ):
            raise ValidationDomainError(
                f"duration_minutes must be between {_MIN_DURATION_MIN} and {_MAX_DURATION_MIN}.",
                {"field": "duration_minutes"},
            )
        description: Optional[str] = None
        if payload.description is not None:
            description = payload.description.strip() or None

        validated_content = validate_training_content(payload.content)
        author_id = _caller_key(caller)
        if caller.is_admin:
            status = "published"
            reviewed_by: Optional[str] = author_id
        else:
            status = "pending_approval" if payload.submit_for_review else "draft"
            reviewed_by = None

        training_id = f"trn_{secrets.token_hex(6)}"
        with self._store.transaction():
            created = self._store.insert_training_in_tx(
                training_id=training_id,
                title=title,
                description=description,
                category=category,
                duration_minutes=payload.duration_minutes,
                content_json=json.dumps(validated_content, ensure_ascii=False),
                status=status,
                author_account_id=author_id,
                author_role=caller.role,
                reviewed_by_account_id=reviewed_by,
            )
        return self._serialize_detail(created, caller)

    def update_training(
        self,
        training_id: str,
        payload: TrainingUpdateRequest,
        caller: CallerContext,
    ) -> dict[str, Any]:
        fields = payload.model_fields_set
        with self._store.transaction():
            existing = self._store.get_training(training_id)
            if existing is None:
                raise TrainingNotFoundError(
                    f"Training '{training_id}' was not found.",
                    {"training_id": training_id},
                )
            if not caller.is_admin and existing["author_account_id"] not in _caller_identity_ids(caller):
                raise ForbiddenError(
                    "Only the authoring organizer or an admin may edit this training.",
                    {"training_id": training_id},
                )

            updates: dict[str, Any] = {}
            if "title" in fields and payload.title is not None:
                clean_title = payload.title.strip()
                if not clean_title:
                    raise ValidationDomainError(
                        "Training title cannot be empty.",
                        {"field": "title"},
                    )
                updates["title"] = clean_title
            if "description" in fields:
                updates["description"] = (
                    None
                    if payload.description is None
                    else (payload.description.strip() or None)
                )
            if "category" in fields and payload.category is not None:
                clean_cat = payload.category.strip()
                if not clean_cat:
                    raise ValidationDomainError(
                        "Training category cannot be empty.",
                        {"field": "category"},
                    )
                updates["category"] = clean_cat
            if "duration_minutes" in fields and payload.duration_minutes is not None:
                if (
                    isinstance(payload.duration_minutes, bool)
                    or not (_MIN_DURATION_MIN <= payload.duration_minutes <= _MAX_DURATION_MIN)
                ):
                    raise ValidationDomainError(
                        f"duration_minutes must be between {_MIN_DURATION_MIN} and {_MAX_DURATION_MIN}.",
                        {"field": "duration_minutes"},
                    )
                updates["duration_minutes"] = int(payload.duration_minutes)
            if "content" in fields and payload.content is not None:
                validated_content = validate_training_content(payload.content)
                updates["content_json"] = json.dumps(validated_content, ensure_ascii=False)
            if "submit_for_review" in fields and payload.submit_for_review is not None and not caller.is_admin:
                if payload.submit_for_review and existing["status"] in ("draft", "rejected"):
                    updates["status"] = "pending_approval"
                elif not payload.submit_for_review and existing["status"] == "pending_approval":
                    updates["status"] = "draft"

            updated = self._store.update_training_in_tx(training_id, updates)
        return self._serialize_detail(updated, caller)

    def review_training(
        self,
        training_id: str,
        payload: TrainingReviewRequest,
        caller: CallerContext,
    ) -> dict[str, Any]:
        review_note = (
            None
            if payload.review_note is None
            else (payload.review_note.strip() or None)
        )
        with self._store.transaction():
            existing = self._store.get_training(training_id)
            if existing is None:
                raise TrainingNotFoundError(
                    f"Training '{training_id}' was not found.",
                    {"training_id": training_id},
                )
            updated = self._store.update_training_in_tx(
                training_id,
                {
                    "status": payload.decision,
                    "review_note": review_note,
                    "reviewed_by_account_id": _caller_key(caller),
                },
            )
        return self._serialize_detail(updated, caller)

    def complete_training(
        self,
        training_id: str,
        payload: TrainingCompleteRequest,
        caller: CallerContext,
    ) -> dict[str, Any]:
        with self._store.transaction():
            existing = self._store.get_training(training_id)
            if existing is None or existing["status"] != "published":
                raise TrainingNotFoundError(
                    f"Training '{training_id}' was not found.",
                    {"training_id": training_id},
                )

            content = json.loads(existing["content_json"])
            quiz_items: list[dict[str, Any]] = content.get("quiz") or []
            quiz_total = len(quiz_items)
            quiz_score: Optional[int] = None
            if quiz_total > 0 and payload.quiz_answers is not None:
                score = 0
                for q in quiz_items:
                    submitted = payload.quiz_answers.get(q["id"])
                    if (
                        submitted is not None
                        and not isinstance(submitted, bool)
                        and submitted == q["correct_index"]
                    ):
                        score += 1
                quiz_score = score

            caller_key_val = _caller_key(caller)
            completion_hash = self._store.compute_completion_hash(
                training_id, caller_key_val
            )
            stored_account_id: Optional[str] = (
                caller_key_val if payload.show_badge else None
            )
            completion_count = self._store.upsert_completion_in_tx(
                training_id=training_id,
                completion_hash=completion_hash,
                account_id=stored_account_id,
                show_badge=bool(payload.show_badge),
            )

        return {
            "training_id": training_id,
            "completed": True,
            "show_badge": bool(payload.show_badge),
            "quiz_score": quiz_score,
            "quiz_total": quiz_total,
            "completion_count": completion_count,
        }

    # ------------------------------------------------------------------
    # 72h Confirmation / 24h Reminders & Volunteer Confirmation Tracking
    # ------------------------------------------------------------------

    def send_shift_reminders(
        self,
        shift_id: str,
        payload: ShiftReminderRequest,
    ) -> dict[str, Any]:
        active_event_id = get_active_event_id()
        now = datetime.now(timezone.utc).isoformat()
        with self._store.transaction():
            shift = self._m2_live_store.get_shift(shift_id)
            if shift is None:
                raise ShiftNotFoundError(
                    f"Shift '{shift_id}' was not found.",
                    {"shift_id": shift_id},
                )
            assignments = self._m2_live_store.list_assignments(shift_id=shift.id)
            self._store.mark_shift_reminders_sent_in_tx(
                event_id=active_event_id,
                shift_id=shift.id,
                kind=payload.kind,
                sent_at=now,
            )
            if payload.kind == "confirmation_72h":
                notif_category = "confirmation"
                notif_title = f"Please confirm shift {shift.id}"
                notif_message = (
                    f"Please confirm your attendance for shift {shift.id} "
                    f"({shift.post_name}, {shift.day.value} {shift.start_time}-{shift.end_time})."
                )
                digest_subject = (
                    f"[Confirmation needed] Shift {shift.id} — "
                    f"{shift.post_name} ({shift.day.value} {shift.start_time}-{shift.end_time})"
                )
                digest_body = (
                    f"Hello volunteers,\n\n"
                    f"Please confirm your attendance for shift {shift.id} "
                    f"at {shift.post_name} on {shift.day.value} "
                    f"from {shift.start_time} to {shift.end_time} using the Event Shifts app.\n\n"
                    f"Thank you for volunteering!"
                )
            else:
                notif_category = "shift"
                notif_title = f"Reminder: shift {shift.id} coming up"
                notif_message = (
                    f"Friendly reminder: shift {shift.id} "
                    f"({shift.post_name}, {shift.day.value} {shift.start_time}-{shift.end_time}) "
                    f"starts within 24 hours. Please arrive 10 minutes early."
                )
                digest_subject = (
                    f"[24h Reminder] Shift {shift.id} — "
                    f"{shift.post_name} ({shift.day.value} {shift.start_time}-{shift.end_time})"
                )
                digest_body = (
                    f"Hello volunteers,\n\n"
                    f"This is a 24-hour reminder for shift {shift.id} "
                    f"at {shift.post_name} on {shift.day.value} "
                    f"from {shift.start_time} to {shift.end_time}. "
                    f"Please arrive 10 minutes early for check-in.\n\n"
                    f"Thank you!"
                )

            for assignment in assignments:
                self._m2_live_store.insert_notification(
                    recipient_role="volunteer",
                    recipient_volunteer_id=assignment.volunteer_id,
                    event_log_id=None,
                    title=notif_title,
                    message=notif_message,
                    category=notif_category,
                    shift_id=shift.id,
                )

        if self._email_service is not None:
            email_category = (
                "reminder_72h" if payload.kind == "confirmation_72h" else "reminder_24h"
            )
            for assignment in assignments:
                email, full_name = self._store.get_volunteer_contact(
                    active_event_id,
                    assignment.volunteer_id,
                )
                if email:
                    self._email_service.queue_email(
                        event_id=active_event_id,
                        recipient_email=email,
                        recipient_name=full_name,
                        category=email_category,
                        subject=digest_subject,
                        body=digest_body,
                    )

        # Strictly PII-free digest (zero emails, phones, names, or ages).
        return {
            "shift_id": shift.id,
            "kind": payload.kind,
            "sent_count": len(assignments),
            "mailto_digest": {
                "subject": digest_subject,
                "body": digest_body,
                "recipients_count": len(assignments),
            },
        }

    def confirm_volunteer_shift(
        self,
        shift_id: str,
        payload: ShiftConfirmRequest,
        caller: CallerContext,
    ) -> dict[str, Any]:
        active_event_id = get_active_event_id()
        now = datetime.now(timezone.utc).isoformat()
        with self._store.transaction():
            volunteer_id = self._store.find_volunteer_id_for_caller(
                active_event_id,
                volunteer_id=caller.volunteer_id,
                account_ids=caller.account_candidate_ids(),
            )
            if not volunteer_id:
                raise VolunteerNotFoundError(
                    "This volunteer account is not linked to a volunteer profile in this event."
                )

            shift = self._m2_live_store.get_shift(shift_id)
            if shift is None:
                raise ShiftNotFoundError(
                    f"Shift '{shift_id}' was not found.",
                    {"shift_id": shift_id},
                )

            assignment = self._m2_live_store.get_assignment(shift.id, volunteer_id)
            if assignment is None:
                raise AssignmentNotFoundError(
                    f"Volunteer '{volunteer_id}' is not assigned to shift '{shift.id}'.",
                    {"shift_id": shift.id, "volunteer_id": volunteer_id},
                )

            if assignment.checkin_status != CheckinStatus.PENDING:
                raise ConfirmationLockedError(
                    f"Cannot change confirmation status after check-in status is "
                    f"'{assignment.checkin_status.value}'.",
                    {
                        "shift_id": shift.id,
                        "checkin_status": assignment.checkin_status.value,
                    },
                )

            if self._events_store is not None:
                ev = self._events_store.get_event(active_event_id)
                if ev is not None and ev.get("end_date") and str(ev["end_date"]) < date.today().isoformat():
                    raise ConfirmationLockedError(
                        f"Cannot change confirmation status because the event has already ended ({ev['end_date']}).",
                        {"shift_id": shift.id, "end_date": str(ev["end_date"])},
                    )

            clean_reason = (payload.reason or "").strip() or None
            reason_suffix = f" Reason: {clean_reason}" if clean_reason else ""
            slot_released = False
            alert_emitted = False

            if payload.status == "declined" and payload.release_slot:
                self._store.delete_assignment_in_tx(
                    event_id=active_event_id,
                    shift_id=shift.id,
                    volunteer_id=volunteer_id,
                )
                slot_released = True
                alert_emitted = True
                event_log_id = self._m2_live_store.insert_event_log(
                    event_type="shift_decline_release",
                    shift_id=shift.id,
                    actor_role="volunteer",
                    actor_id=caller.user_id,
                    subject_volunteer_id=volunteer_id,
                    related_volunteer_id=None,
                    summary=(
                        f"Volunteer declined and released shift {shift.id} "
                        f"({shift.post_name}, {shift.day.value} {shift.start_time}-{shift.end_time})."
                        f"{reason_suffix}"
                    ),
                    metadata={
                        "reason": clean_reason,
                        "release_slot": True,
                    },
                )
                alert_title = f"Volunteer declined and released shift {shift.id}"
                alert_message = (
                    f"A volunteer declined shift {shift.id} "
                    f"({shift.post_name}, {shift.day.value} {shift.start_time}-{shift.end_time}) "
                    f"and reopened the slot.{reason_suffix}"
                )
                for role_name in ("organizer", "coordinator"):
                    self._m2_live_store.insert_notification(
                        recipient_role=role_name,
                        recipient_volunteer_id=None,
                        event_log_id=event_log_id,
                        title=alert_title,
                        message=alert_message,
                        category="staffing_alert",
                        shift_id=shift.id,
                    )
            else:
                self._store.update_assignment_confirmation_in_tx(
                    event_id=active_event_id,
                    shift_id=shift.id,
                    volunteer_id=volunteer_id,
                    status=payload.status,
                    confirmed_at=now,
                )
                if payload.status == "declined":
                    alert_emitted = True
                    alert_title = f"Volunteer declined shift {shift.id}"
                    alert_message = (
                        f"A volunteer declined shift {shift.id} "
                        f"({shift.post_name}, {shift.day.value} {shift.start_time}-{shift.end_time}). "
                        f"Consider using Quick Swap to arrange coverage.{reason_suffix}"
                    )
                    for role_name in ("organizer", "coordinator"):
                        self._m2_live_store.insert_notification(
                            recipient_role=role_name,
                            recipient_volunteer_id=None,
                            event_log_id=None,
                            title=alert_title,
                            message=alert_message,
                            category="staffing_alert",
                            shift_id=shift.id,
                        )

        return {
            "shift_id": shift.id,
            "volunteer_id": volunteer_id,
            "confirmation_status": payload.status,
            "confirmed_at": now,
            "alert_emitted": alert_emitted,
            "slot_released": slot_released,
        }
