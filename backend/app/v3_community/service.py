"""Business logic for V3 Wave 3 Community: P2P Shift Swap Board.

Pure Python — zero FastAPI/Starlette imports.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
import hashlib
import random
from typing import Any, Optional

from app.domain.errors import (
    AlreadyAssignedError,
    AssignmentNotFoundError,
    ForbiddenError,
    ShiftNotFoundError,
    ValidationDomainError,
    VolunteerNotFoundError,
)
from app.domain.models import CheckinStatus, Role, UserContext
from app.m2_live.errors import CheckinLockedError
from app.m2_live.service import M2LiveService
from app.m2_live.store import M2LiveStore
from app.repositories.event_scope import get_active_event_id, use_event_id
from app.v3_community.errors import (
    SwapRequestClosedError,
    SwapRequestExistsError,
    SwapRequestNotFoundError,
)
from app.v3_community.schemas import PuzzleCompleteRequest
from app.v3_community.store import V3CommunityStore
from app.v3_events.auth_compat import CallerContext

MAX_SWAP_REASON_LENGTH = 300
PUZZLE_SIZE = 5
WAYPOINT_INDICES: tuple[int, ...] = (0, 5, 10, 14, 19, 24)
WAYPOINT_LABELS: tuple[str, ...] = (
    "Registration",
    "Info Desk",
    "Stage",
    "Water Point",
    "First Aid",
    "Logistics",
)


def _base_snake_path(size: int) -> list[tuple[int, int]]:
    path: list[tuple[int, int]] = []
    for r in range(size):
        cols = range(size) if r % 2 == 0 else range(size - 1, -1, -1)
        for c in cols:
            path.append((r, c))
    return path


def generate_daily_hamiltonian_path(puzzle_date: str) -> list[tuple[int, int]]:
    """Generate a deterministic, strictly orthogonal Hamiltonian path on a 5x5 grid."""
    digest = hashlib.sha256(puzzle_date.encode("utf-8")).digest()
    rng = random.Random(int.from_bytes(digest, "big"))
    path = _base_snake_path(PUZZLE_SIZE)
    max_idx = PUZZLE_SIZE - 1

    if rng.choice((False, True)):
        path = [(r, max_idx - c) for r, c in path]
    if rng.choice((False, True)):
        path = [(max_idx - r, c) for r, c in path]
    if rng.choice((False, True)):
        path = [(c, r) for r, c in path]
    rotations = rng.randrange(4)
    for _ in range(rotations):
        path = [(c, max_idx - r) for r, c in path]
    if rng.choice((False, True)):
        path.reverse()
    return path


def generate_daily_waypoints(puzzle_date: str) -> list[dict[str, Any]]:
    """Pick 6 deterministic ordered waypoints along the daily Hamiltonian path."""
    path = generate_daily_hamiltonian_path(puzzle_date)
    return [
        {
            "order": order,
            "row": path[idx][0],
            "col": path[idx][1],
            "label": label,
        }
        for order, (idx, label) in enumerate(zip(WAYPOINT_INDICES, WAYPOINT_LABELS), start=1)
    ]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_reason(reason: Optional[str]) -> Optional[str]:
    if reason is None:
        return None
    cleaned = reason.strip()
    if not cleaned:
        return None
    if len(cleaned) > MAX_SWAP_REASON_LENGTH:
        raise ValidationDomainError(
            f"Reason must be at most {MAX_SWAP_REASON_LENGTH} characters.",
            {"field": "reason", "max_length": MAX_SWAP_REASON_LENGTH},
        )
    return cleaned


class V3CommunityService:
    """Framework-free service for peer-to-peer shift swap requests."""

    def __init__(
        self,
        store: V3CommunityStore,
        live_store: M2LiveStore,
        live_service: M2LiveService,
    ) -> None:
        self._store = store
        self._live_store = live_store
        self._live_service = live_service

    def list_swap_requests(
        self,
        caller: CallerContext,
        *,
        event_id: Optional[str] = None,
    ) -> dict[str, Any]:
        target_event_id = (event_id or "").strip() or get_active_event_id()
        with self._store.lock:
            caller_vol_id = self._store.resolve_caller_volunteer_in_event(
                target_event_id,
                volunteer_id=caller.volunteer_id,
                account_ids=caller.account_candidate_ids(),
            )
            rows = self._store.list_open_swap_requests(target_event_id)
            items = [
                {
                    "id": row["id"],
                    "event_id": row["event_id"],
                    "shift_id": row["shift_id"],
                    "shift_day": row["shift_day"],
                    "start_time": row["start_time"],
                    "end_time": row["end_time"],
                    "post_name": row["post_name"],
                    "out_volunteer_id": row["out_volunteer_id"],
                    "out_volunteer_name": row["out_volunteer_name"],
                    "reason": row["reason"],
                    "status": "open",
                    "is_mine": (
                        caller_vol_id is not None
                        and row["out_volunteer_id"] == caller_vol_id
                    ),
                    "created_at": row["created_at"],
                }
                for row in rows
            ]
            return {"total": len(items), "items": items}

    def create_swap_request(
        self,
        shift_id: str,
        reason: Optional[str],
        caller: CallerContext,
    ) -> dict[str, Any]:
        active_event_id = get_active_event_id()
        clean_reason = _normalize_reason(reason)
        now = _utc_now_iso()

        with self._store.transaction():
            caller_vol_id = self._store.resolve_caller_volunteer_in_event(
                active_event_id,
                volunteer_id=caller.volunteer_id,
                account_ids=caller.account_candidate_ids(),
            )
            if not caller_vol_id:
                raise VolunteerNotFoundError(
                    "This volunteer account is not linked to a volunteer profile in this event."
                )

            shift = self._live_store.get_shift(shift_id)
            if shift is None:
                raise ShiftNotFoundError(
                    f"Shift '{shift_id}' was not found.",
                    {"shift_id": shift_id},
                )

            assignment = self._live_store.get_assignment(shift.id, caller_vol_id)
            if assignment is None:
                raise AssignmentNotFoundError(
                    f"Volunteer '{caller_vol_id}' is not assigned to shift '{shift.id}'.",
                    {"shift_id": shift.id, "volunteer_id": caller_vol_id},
                )

            if assignment.checkin_status != CheckinStatus.PENDING:
                raise CheckinLockedError(
                    f"Cannot request swap for shift {shift.id} after check-in status is "
                    f"'{assignment.checkin_status.value}'.",
                    {
                        "shift_id": shift.id,
                        "checkin_status": assignment.checkin_status.value,
                    },
                )

            if self._store.has_open_swap_request(active_event_id, shift.id, caller_vol_id):
                raise SwapRequestExistsError(
                    f"An open swap request already exists for shift '{shift.id}'.",
                    {"event_id": active_event_id, "shift_id": shift.id},
                )

            created = self._store.insert_swap_request_in_tx(
                event_id=active_event_id,
                shift_id=shift.id,
                out_volunteer_id=caller_vol_id,
                reason=clean_reason,
                created_at=now,
            )

            out_vol = self._live_store.get_volunteer(caller_vol_id)
            out_name = out_vol.full_name if out_vol is not None else caller_vol_id
            reason_suffix = f" Reason: {clean_reason}" if clean_reason else ""
            title = f"Swap requested on {shift.id}"
            message = (
                f"{out_name} is looking for a replacement on shift {shift.id} "
                f"({shift.post_name}, {shift.day.value} {shift.start_time}-{shift.end_time})."
                f"{reason_suffix}"
            )
            for role_name in ("organizer", "coordinator"):
                self._live_store.insert_notification(
                    recipient_role=role_name,
                    recipient_volunteer_id=None,
                    event_log_id=None,
                    title=title,
                    message=message,
                    category="swap",
                    shift_id=shift.id,
                )

            return created

    def cancel_swap_request(
        self,
        request_id: int,
        caller: CallerContext,
    ) -> dict[str, Any]:
        now = _utc_now_iso()
        with self._store.transaction():
            req = self._store.get_swap_request(request_id)
            if req is None:
                raise SwapRequestNotFoundError(
                    f"Swap request '{request_id}' was not found.",
                    {"request_id": request_id},
                )

            caller_vol_id = self._store.resolve_caller_volunteer_in_event(
                req["event_id"],
                volunteer_id=caller.volunteer_id,
                account_ids=caller.account_candidate_ids(),
            )
            if not caller_vol_id or caller_vol_id != req["out_volunteer_id"]:
                raise ForbiddenError(
                    "You can only cancel your own swap request.",
                    {"request_id": request_id},
                )

            if req["status"] != "open":
                raise SwapRequestClosedError(
                    f"Swap request '{request_id}' is already '{req['status']}'.",
                    {"request_id": request_id, "status": req["status"]},
                )

            return self._store.cancel_swap_request_in_tx(request_id, resolved_at=now)

    def accept_swap_request(
        self,
        request_id: int,
        caller: CallerContext,
    ) -> dict[str, Any]:
        now = _utc_now_iso()
        with self._store.transaction():
            req = self._store.get_swap_request(request_id)
            if req is None:
                raise SwapRequestNotFoundError(
                    f"Swap request '{request_id}' was not found.",
                    {"request_id": request_id},
                )

            if req["status"] != "open":
                raise SwapRequestClosedError(
                    f"Swap request '{request_id}' is already '{req['status']}'.",
                    {"request_id": request_id, "status": req["status"]},
                )

            caller_vol_id = self._store.resolve_caller_volunteer_in_event(
                req["event_id"],
                volunteer_id=caller.volunteer_id,
                account_ids=caller.account_candidate_ids(),
            )
            if not caller_vol_id:
                raise VolunteerNotFoundError(
                    "This volunteer account is not linked to a volunteer profile in this event."
                )

            if req["out_volunteer_id"] == caller_vol_id:
                raise AlreadyAssignedError(
                    "You cannot accept your own swap request.",
                    {"request_id": request_id, "shift_id": req["shift_id"]},
                )

            with use_event_id(req["event_id"]):
                actor = UserContext(
                    id=caller.user_id,
                    display_name=caller.display_name,
                    role=Role.VOLUNTEER,
                    volunteer_id=caller_vol_id,
                    account_id=caller.account_id,
                )
                swap_res = self._live_service.swap_volunteer(
                    shift_id=req["shift_id"],
                    out_volunteer_id=req["out_volunteer_id"],
                    in_volunteer_id=caller_vol_id,
                    reason=req["reason"],
                    actor=actor,
                )
                self._live_store.insert_notification(
                    recipient_role="coordinator",
                    recipient_volunteer_id=None,
                    event_log_id=swap_res["event_log_id"],
                    title=f"Peer swap accepted on {swap_res['shift_id']}",
                    message=(
                        f"A peer swap request on shift {swap_res['shift_id']} was accepted by "
                        f"{swap_res['assigned_volunteer_name']}."
                    ),
                    category="swap",
                    shift_id=swap_res["shift_id"],
                )

            self._store.accept_swap_request_in_tx(
                request_id,
                accepted_by_volunteer_id=caller_vol_id,
                event_log_id=swap_res["event_log_id"],
                resolved_at=now,
            )

            return {
                "request_id": req["id"],
                "status": "accepted",
                "shift_id": swap_res["shift_id"],
                "removed_volunteer_id": swap_res["removed_volunteer_id"],
                "assigned_volunteer_id": swap_res["assigned_volunteer_id"],
                "assigned_volunteer_name": swap_res["assigned_volunteer_name"],
                "shift_coverage": swap_res["shift_coverage"],
                "event_log_id": swap_res["event_log_id"],
            }

    # ------------------------------------------------------------------
    # Daily Route Puzzle (LinkedIn Zip-style, 5x5 deterministic grid)
    # ------------------------------------------------------------------

    def get_daily_puzzle(self, caller: CallerContext) -> dict[str, Any]:
        puzzle_date = datetime.now(timezone.utc).date().isoformat()
        account_key = caller.account_id or caller.user_id
        waypoints = generate_daily_waypoints(puzzle_date)
        completion = self._store.get_puzzle_completion(account_key, puzzle_date)
        return {
            "puzzle_date": puzzle_date,
            "size": PUZZLE_SIZE,
            "waypoints": waypoints,
            "completed": completion is not None,
            "best_moves": completion["moves_count"] if completion is not None else None,
            "best_duration_sec": completion["duration_sec"] if completion is not None else None,
        }

    def complete_daily_puzzle(
        self,
        payload: PuzzleCompleteRequest,
        caller: CallerContext,
    ) -> dict[str, Any]:
        clean_date = payload.puzzle_date.strip()
        try:
            parsed_date = date.fromisoformat(clean_date)
        except ValueError as exc:
            raise ValidationDomainError(
                "puzzle_date must be a valid ISO date (YYYY-MM-DD).",
                {"field": "puzzle_date", "value": payload.puzzle_date},
            ) from exc
        if parsed_date.isoformat() != clean_date:
            raise ValidationDomainError(
                "puzzle_date must use canonical YYYY-MM-DD format.",
                {"field": "puzzle_date", "value": payload.puzzle_date},
            )

        if payload.moves_count < 1:
            raise ValidationDomainError(
                "moves_count must be at least 1.",
                {"field": "moves_count", "value": payload.moves_count},
            )
        if payload.duration_sec < 0:
            raise ValidationDomainError(
                "duration_sec cannot be negative.",
                {"field": "duration_sec", "value": payload.duration_sec},
            )

        account_key = caller.account_id or caller.user_id
        now = _utc_now_iso()
        row = self._store.upsert_puzzle_completion(
            account_id=account_key,
            puzzle_date=clean_date,
            moves_count=payload.moves_count,
            duration_sec=payload.duration_sec,
            completed_at=now,
        )
        return {
            "puzzle_date": row["puzzle_date"],
            "completed": True,
            "moves_count": row["moves_count"],
            "duration_sec": row["duration_sec"],
            "completed_at": row["completed_at"],
        }
