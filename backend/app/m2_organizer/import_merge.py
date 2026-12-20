"""Two-step replace/merge CSV import (Preview -> Resolve -> Apply) for M2 Organizer.

Pure Python + CsvParser/normalizers/store (zero fastapi/starlette imports).
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Literal, Optional

from app.domain.models import (
    AvailabilitySlot,
    AvailabilityStatus,
    CheckinStatus,
    DAY_LABELS,
    DayCode,
    Shift,
    Volunteer,
    VolunteerPII,
    day_order,
)
from app.m2_organizer.errors import (
    PreviewExpiredError,
    PreviewNotFoundError,
    StalePreviewError,
)
from app.m2_organizer.store import M2OrganizerStore
from app.services.parser.availability import DEFAULT_EVENT_DAYS, parse_availability
from app.services.parser.csv_parser import (
    VOLUNTEER_COLUMNS,
    _DisjointSet,
    _get,
    _map_columns,
    _read_csv_bytes,
)
from app.services.parser.normalizers import (
    choose_best_name,
    clean_spaces,
    make_key,
    normalize_email,
    normalize_phone,
    parse_int,
    parse_timestamp,
)
from app.services.ports import CsvParserPort

PREVIEW_TTL_MINUTES = 30
MAX_PREVIEW_CONFLICTS = 200
_MIN_AGE = 1
_MAX_AGE = 120


def _unique_non_empty(values: list[Optional[str]]) -> list[str]:
    seen: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.append(value)
    return seen


def _serialize_shift_snap(shift: Shift) -> dict[str, Any]:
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


def _deserialize_shift_snap(data: dict[str, Any]) -> Shift:
    return Shift(
        id=str(data["id"]),
        day=DayCode(data["day"]),
        start_time=str(data["start_time"]),
        end_time=str(data["end_time"]),
        duration_hours=float(data["duration_hours"]),
        post_key=str(data["post_key"]),
        post_name=str(data["post_name"]),
        min_volunteers=int(data["min_volunteers"]),
        max_volunteers=int(data["max_volunteers"]),
    )


def _slots_to_list(slots: list[AvailabilitySlot]) -> list[dict[str, str]]:
    return [
        {"day": s.day.value, "start_time": s.start_time, "end_time": s.end_time}
        for s in slots
    ]


def _slots_from_list(raw_slots: list[dict[str, Any]]) -> list[AvailabilitySlot]:
    return [
        AvailabilitySlot(
            day=DayCode(s["day"]),
            start_time=str(s["start_time"]),
            end_time=str(s["end_time"]),
        )
        for s in raw_slots
    ]


def _serialize_volunteer_snap(vol: Volunteer) -> dict[str, Any]:
    pii = vol.pii
    return {
        "full_name": vol.full_name,
        "availability_raw": vol.availability_raw,
        "availability_status": vol.availability_status.value,
        "availability_slots": _slots_to_list(vol.availability_slots),
        "preferred_post": vol.preferred_post,
        "merged_count": int(vol.merged_count),
        "notes": list(vol.notes),
        "pii": (
            {
                "email": pii.email,
                "all_emails": list(pii.all_emails),
                "phone": pii.phone,
                "age": pii.age,
            }
            if pii is not None
            else None
        ),
    }


def _deserialize_volunteer_snap(vol_id: str, data: dict[str, Any]) -> Volunteer:
    raw_pii = data.get("pii")
    pii: Optional[VolunteerPII] = None
    if raw_pii is not None:
        pii = VolunteerPII(
            email=raw_pii.get("email"),
            all_emails=tuple(raw_pii.get("all_emails") or ()),
            phone=raw_pii.get("phone"),
            age=raw_pii.get("age"),
        )
    return Volunteer(
        id=vol_id,
        full_name=str(data["full_name"]),
        availability_raw=data.get("availability_raw"),
        availability_status=AvailabilityStatus(data["availability_status"]),
        availability_slots=_slots_from_list(data.get("availability_slots") or []),
        preferred_post=data.get("preferred_post"),
        merged_count=int(data.get("merged_count", 1)),
        notes=list(data.get("notes") or []),
        pii=pii,
    )


def _diff_shifts(existing: Shift, incoming: Shift) -> list[str]:
    changed: list[str] = []
    for attr in (
        "day",
        "start_time",
        "end_time",
        "duration_hours",
        "post_key",
        "post_name",
        "min_volunteers",
        "max_volunteers",
    ):
        if getattr(existing, attr) != getattr(incoming, attr):
            changed.append(attr)
    return changed


def _diff_volunteers(
    existing: Volunteer,
    incoming: Volunteer,
    availability_source: str,
) -> list[str]:
    changed: list[str] = []
    if existing.full_name != incoming.full_name:
        changed.append("full_name")
    if existing.preferred_post != incoming.preferred_post:
        changed.append("preferred_post")
    if existing.availability_raw != incoming.availability_raw:
        changed.append("availability_raw")
    if existing.availability_status != incoming.availability_status:
        changed.append("availability_status")
    if sorted(
        (s.day.value, s.start_time, s.end_time) for s in existing.availability_slots
    ) != sorted(
        (s.day.value, s.start_time, s.end_time) for s in incoming.availability_slots
    ):
        changed.append("availability_slots")
    if availability_source == "manual" and "availability_slots" not in changed:
        changed.append("availability_source:manual")
    if existing.notes != incoming.notes:
        changed.append("notes")
    e_pii = existing.pii or VolunteerPII()
    i_pii = incoming.pii or VolunteerPII()
    if e_pii.email != i_pii.email:
        changed.append("email")
    if set(e_pii.all_emails) != set(i_pii.all_emails):
        changed.append("all_emails")
    if e_pii.phone != i_pii.phone:
        changed.append("phone")
    if e_pii.age != i_pii.age:
        changed.append("age")
    return changed


def _parse_volunteer_groups_with_rows(
    content: bytes,
    event_days: tuple[DayCode, ...],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build deterministic Union-Find groups retaining constituent rows for split_group_ids."""
    headers, rows = _read_csv_bytes(content)
    columns = _map_columns(headers, VOLUNTEER_COLUMNS)
    active_days = tuple(event_days) if event_days else DEFAULT_EVENT_DAYS

    parsed_rows: list[dict[str, Any]] = []
    for row in rows:
        if not any(row.values.values()):
            continue
        raw_ts = _get(row, columns, "timestamp")
        ts = parse_timestamp(raw_ts)
        raw_age = _get(row, columns, "age")
        age = parse_int(raw_age)
        if age is not None and not (_MIN_AGE <= age <= _MAX_AGE):
            age = None
        name = clean_spaces(_get(row, columns, "full_name"))
        email = normalize_email(_get(row, columns, "email"))
        phone = normalize_phone(_get(row, columns, "phone"))
        avail_raw = clean_spaces(_get(row, columns, "availability")) or None
        status, slots = parse_availability(avail_raw, active_days)
        pref = clean_spaces(_get(row, columns, "preferred_post")) or None
        note = clean_spaces(_get(row, columns, "notes"))
        parsed_rows.append(
            {
                "index": len(parsed_rows),
                "row_number": row.row_number,
                "timestamp": ts.isoformat() if ts is not None else None,
                "full_name": name,
                "email": email,
                "phone": phone,
                "age": age,
                "availability_raw": avail_raw,
                "availability_status": status.value,
                "availability_slots": _slots_to_list(slots),
                "preferred_post": pref,
                "notes": [note] if note else [],
            }
        )

    dsu = _DisjointSet(len(parsed_rows))
    by_email: dict[str, int] = {}
    by_phone: dict[str, int] = {}
    email_hits: set[int] = set()
    phone_hits: set[int] = set()

    for r in parsed_rows:
        idx = r["index"]
        if r["email"]:
            if r["email"] in by_email:
                dsu.union(idx, by_email[r["email"]])
                email_hits.add(dsu.find(idx))
            else:
                by_email[r["email"]] = idx
        if r["phone"]:
            if r["phone"] in by_phone:
                dsu.union(idx, by_phone[r["phone"]])
                phone_hits.add(dsu.find(idx))
            else:
                by_phone[r["phone"]] = idx

    grouped: dict[int, list[dict[str, Any]]] = {}
    for r in parsed_rows:
        grouped.setdefault(dsu.find(r["index"]), []).append(r)

    def _group_sort_key(group_rows: list[dict[str, Any]]) -> tuple[str, int]:
        timestamps = [r["timestamp"] for r in group_rows if r["timestamp"] is not None]
        first_ts = min(timestamps) if timestamps else ""
        first_idx = min(r["index"] for r in group_rows)
        return (first_ts, first_idx)

    ordered_groups = sorted(grouped.values(), key=_group_sort_key)
    group_entries: list[dict[str, Any]] = []
    merged_groups_public: list[dict[str, Any]] = []

    for g_idx, g_rows in enumerate(ordered_groups, start=1):
        ordered_rows = sorted(
            g_rows,
            key=lambda r: (r["timestamp"] or "", r["index"]),
        )
        group_id = f"grp_{g_idx:03d}"
        names = [r["full_name"] for r in ordered_rows if r["full_name"]]
        best_name = choose_best_name(names)
        emails = _unique_non_empty([r["email"] for r in ordered_rows])
        latest_email = emails[-1] if emails else None
        phones = _unique_non_empty([r["phone"] for r in ordered_rows])
        latest_phone = phones[-1] if phones else None
        ages = [r["age"] for r in ordered_rows if r["age"] is not None]
        latest_age = ages[-1] if ages else None
        prefs = [r["preferred_post"] for r in ordered_rows if r["preferred_post"]]
        latest_pref = prefs[-1] if prefs else None
        avails = [r["availability_raw"] for r in ordered_rows if r["availability_raw"]]
        latest_avail = avails[-1] if avails else None
        status, slots = parse_availability(latest_avail, active_days)
        notes = _unique_non_empty(
            [n for r in ordered_rows for n in r["notes"]]
        )

        pii_dict = (
            {
                "email": latest_email,
                "all_emails": emails,
                "phone": latest_phone,
                "age": latest_age,
            }
            if (latest_email or emails or latest_phone or latest_age is not None)
            else None
        )
        merged_snap = {
            "full_name": best_name,
            "availability_raw": latest_avail,
            "availability_status": status.value,
            "availability_slots": _slots_to_list(slots),
            "preferred_post": latest_pref,
            "merged_count": len(ordered_rows),
            "notes": notes,
            "pii": pii_dict,
        }

        reasons: list[str] = []
        distinct_emails = {r["email"] for r in ordered_rows if r["email"]}
        distinct_phones = {r["phone"] for r in ordered_rows if r["phone"]}
        if len(ordered_rows) > 1:
            if len([r for r in ordered_rows if r["email"]]) > len(distinct_emails):
                reasons.append("email")
            if len([r for r in ordered_rows if r["phone"]]) > len(distinct_phones):
                reasons.append("phone")
            if not reasons:
                reasons.append("transitive")

        entry = {
            "group_id": group_id,
            "merged": merged_snap,
            "rows": ordered_rows,
            "match_reasons": reasons,
        }
        group_entries.append(entry)

        if len(ordered_rows) > 1:
            merged_groups_public.append(
                {
                    "group_id": group_id,
                    "merged_full_name": best_name,
                    "row_count": len(ordered_rows),
                    "match_reasons": reasons,
                    "rows": [
                        {
                            "row_number": r["row_number"],
                            "full_name": r["full_name"],
                            "email": r["email"],
                            "phone": r["phone"],
                            "availability_raw": r["availability_raw"],
                        }
                        for r in ordered_rows
                    ],
                }
            )

    return group_entries, merged_groups_public


class ImportMergeService:
    """Two-step Preview -> Resolve -> Apply CSV import engine under RLock."""

    def __init__(
        self,
        store: M2OrganizerStore,
        parser: CsvParserPort,
        on_volunteers_changed: Optional[Callable[[], Any]] = None,
    ) -> None:
        self._store = store
        self._parser = parser
        self._on_volunteers_changed = on_volunteers_changed

    # ------------------------------------------------------------------
    # Shifts Preview / Apply
    # ------------------------------------------------------------------

    def _compute_shifts_diff(
        self,
        incoming_shifts: list[Shift],
        mode: str,
    ) -> dict[str, Any]:
        existing_records = self._store.list_shift_records(include_archived=True)
        all_assignments = self._store.list_assignments()
        checked_in_shift_ids = {
            a.shift_id for a in all_assignments if a.checkin_status != CheckinStatus.PENDING
        }

        additions: list[dict[str, Any]] = []
        conflicts: list[dict[str, Any]] = []
        unchanged_count = 0
        incoming_ids: set[str] = set()

        for inc in incoming_shifts:
            incoming_ids.add(inc.id)
            rec = existing_records.get(inc.id)
            if rec is None:
                additions.append(_serialize_shift_snap(inc))
                continue
            existing_shift, archived, source = rec
            changed_fields = _diff_shifts(existing_shift, inc)
            if archived != 0:
                changed_fields.append("archived")
            if not changed_fields:
                unchanged_count += 1
                continue
            conflicts.append(
                {
                    "conflict_id": inc.id,
                    "shift_id": inc.id,
                    "changed_fields": changed_fields,
                    "has_checkins": inc.id in checked_in_shift_ids,
                    "existing_source": source,
                    "existing_archived": bool(archived),
                    "existing": _serialize_shift_snap(existing_shift),
                    "incoming": _serialize_shift_snap(inc),
                    "default_resolution": "overwrite" if mode == "replace" else "skip",
                }
            )

        removals_count = (
            sum(
                1
                for sid, (_s, archived, _src) in existing_records.items()
                if archived == 0 and sid not in incoming_ids
            )
            if mode == "replace"
            else 0
        )

        conflicts_total = len(conflicts)
        conflicts_truncated = conflicts_total > MAX_PREVIEW_CONFLICTS
        return {
            "summary": {
                "incoming_total": len(incoming_shifts),
                "additions_count": len(additions),
                "conflicts_count": conflicts_total,
                "unchanged_count": unchanged_count,
                "removals_count": removals_count,
            },
            "additions": additions,
            "conflicts": conflicts[:MAX_PREVIEW_CONFLICTS],
            "conflicts_total": conflicts_total,
            "conflicts_truncated": conflicts_truncated,
        }

    def preview_shifts(
        self,
        content: bytes,
        mode: Literal["replace", "merge"] = "merge",
    ) -> dict[str, Any]:
        parsed = self._parser.parse_shifts(content)
        warnings = [w.message for w in parsed.warnings]

        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(minutes=PREVIEW_TTL_MINUTES)).isoformat()
        preview_id = f"prev_s_{secrets.token_urlsafe(12)}"

        with self._store.lock:
            db_version = self._store.compute_db_version()
            diff = self._compute_shifts_diff(parsed.shifts, mode)
            stored_payload = {
                "mode": mode,
                "shifts": [_serialize_shift_snap(s) for s in parsed.shifts],
                "warnings": warnings,
            }
            with self._store.transaction():
                self._store.save_preview(
                    preview_id=preview_id,
                    kind="shifts",
                    db_version=db_version,
                    payload=stored_payload,
                    created_at=now.isoformat(),
                    expires_at=expires_at,
                )

        return {
            "preview_id": preview_id,
            "mode": mode,
            "expires_at": expires_at,
            "summary": diff["summary"],
            "additions": diff["additions"],
            "conflicts": diff["conflicts"],
            "conflicts_total": diff["conflicts_total"],
            "conflicts_truncated": diff["conflicts_truncated"],
            "warnings": warnings,
        }

    def apply_shifts(
        self,
        preview_id: str,
        resolutions: dict[str, str],
    ) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._store.transaction():
            stored = self._store.get_preview(preview_id, kind="shifts")
            if stored is None:
                raise PreviewNotFoundError(
                    f"Import preview '{preview_id}' was not found.",
                    {"preview_id": preview_id},
                )
            if stored["expires_at"] <= now_iso:
                self._store.delete_preview(preview_id)
                raise PreviewExpiredError(
                    f"Import preview '{preview_id}' has expired. Please upload the CSV again.",
                    {"preview_id": preview_id},
                )

            payload = stored["payload"]
            mode: str = payload["mode"]
            incoming_shifts = [_deserialize_shift_snap(s) for s in payload["shifts"]]
            warnings: list[str] = list(payload.get("warnings") or [])

            current_version = self._store.compute_db_version()
            if current_version != stored["db_version"]:
                refreshed = self._compute_shifts_diff(incoming_shifts, mode)
                raise StalePreviewError(
                    "Database changed after this preview was created. Please review the refreshed summary.",
                    {
                        "preview_id": preview_id,
                        "refreshed_summary": refreshed["summary"],
                    },
                )

            existing_records = self._store.list_shift_records(include_archived=True)
            applied = 0
            skipped = 0
            incoming_ids = {s.id for s in incoming_shifts}

            # First apply additions & resolved conflicts.
            for inc in incoming_shifts:
                rec = existing_records.get(inc.id)
                if rec is None:
                    self._store.insert_shift(inc, source="csv", archived=0)
                    applied += 1
                    continue

                existing_shift, archived, _source = rec
                changed_fields = _diff_shifts(existing_shift, inc)
                if archived != 0:
                    changed_fields.append("archived")
                if not changed_fields:
                    skipped += 1
                    continue

                default_action = "overwrite" if mode == "replace" else "skip"
                action = resolutions.get(inc.id, default_action)
                if action == "skip":
                    skipped += 1
                    continue

                self._store.update_shift(inc, source="csv", archived=0)
                self._cleanup_conflicting_pending_for_shift(inc)
                applied += 1

            # In replace mode, remove/archive active shifts omitted from CSV (unless explicitly skipped).
            if mode == "replace":
                for sid, (_shift_obj, archived, _src) in existing_records.items():
                    if archived != 0 or sid in incoming_ids:
                        continue
                    if resolutions.get(sid) == "skip":
                        continue
                    asgns = self._store.list_assignments(shift_id=sid)
                    has_checkins = any(a.checkin_status != CheckinStatus.PENDING for a in asgns)
                    if has_checkins:
                        self._store.delete_pending_assignments_for_shift(sid)
                        self._store.archive_shift(sid)
                    else:
                        self._store.delete_assignments_for_shift(sid)
                        self._store.delete_shift(sid)

            self._store.delete_preview(preview_id)
            shifts_count = len(self._store.list_shifts(include_archived=False))

        return {
            "shifts_count": shifts_count,
            "applied": applied,
            "skipped": skipped,
            "warnings": warnings,
        }

    def _cleanup_conflicting_pending_for_shift(self, updated_shift: Shift) -> None:
        vols_by_id = {v.id: v for v in self._store.list_volunteers(include_archived=False)}
        active_shifts = {s.id: s for s in self._store.list_shifts(include_archived=False)}
        all_assignments = self._store.list_assignments()

        other_by_vol: dict[str, list[Shift]] = {}
        for a in all_assignments:
            if a.shift_id == updated_shift.id:
                continue
            s = active_shifts.get(a.shift_id)
            if s is not None:
                other_by_vol.setdefault(a.volunteer_id, []).append(s)

        shift_asgns = [a for a in all_assignments if a.shift_id == updated_shift.id]
        kept_count = 0
        # First pass: drop pending assignments failing availability or overlap.
        surviving: list[Any] = []
        for a in shift_asgns:
            vol = vols_by_id.get(a.volunteer_id)
            if a.checkin_status == CheckinStatus.PENDING and vol is not None:
                if not vol.is_available_for(updated_shift) or any(
                    other.overlaps(updated_shift) for other in other_by_vol.get(vol.id, [])
                ):
                    self._store.delete_assignment(updated_shift.id, a.volunteer_id)
                    continue
            surviving.append(a)
        kept_count = len(surviving)
        if kept_count > updated_shift.max_volunteers:
            excess = kept_count - updated_shift.max_volunteers
            pending_tail = [
                a for a in reversed(surviving) if a.checkin_status == CheckinStatus.PENDING
            ]
            for a in pending_tail[:excess]:
                self._store.delete_assignment(updated_shift.id, a.volunteer_id)

    # ------------------------------------------------------------------
    # Volunteers Preview / Apply
    # ------------------------------------------------------------------

    def _match_existing_volunteers(
        self,
        incoming_vol: Volunteer,
        by_email: dict[str, list[str]],
        by_phone: dict[str, list[str]],
    ) -> tuple[list[str], list[str]]:
        matched_ids: list[str] = []
        reasons: list[str] = []
        if incoming_vol.pii is not None:
            emails = _unique_non_empty(
                [
                    normalize_email(incoming_vol.pii.email),
                    *(normalize_email(e) for e in incoming_vol.pii.all_emails),
                ]
            )
            for email in emails:
                for vid in by_email.get(email, []):
                    if vid not in matched_ids:
                        matched_ids.append(vid)
                    if "email" not in reasons:
                        reasons.append("email")
            phone = normalize_phone(incoming_vol.pii.phone)
            if phone:
                for vid in by_phone.get(phone, []):
                    if vid not in matched_ids:
                        matched_ids.append(vid)
                    if "phone" not in reasons:
                        reasons.append("phone")
        return matched_ids, reasons

    def _build_existing_contact_indexes(
        self,
        records: list[tuple[Volunteer, int, str, str]],
    ) -> tuple[dict[str, tuple[Volunteer, str]], dict[str, list[str]], dict[str, list[str]]]:
        by_id: dict[str, tuple[Volunteer, str]] = {}
        by_email: dict[str, list[str]] = {}
        by_phone: dict[str, list[str]] = {}
        for vol, archived, _source, avail_source in records:
            if archived != 0:
                continue
            by_id[vol.id] = (vol, avail_source)
            if vol.pii is not None:
                emails = _unique_non_empty(
                    [
                        normalize_email(vol.pii.email),
                        *(normalize_email(e) for e in vol.pii.all_emails),
                    ]
                )
                for email in emails:
                    by_email.setdefault(email, []).append(vol.id)
                phone = normalize_phone(vol.pii.phone)
                if phone:
                    by_phone.setdefault(phone, []).append(vol.id)
        return by_id, by_email, by_phone

    def _compute_volunteers_diff(
        self,
        group_entries: list[dict[str, Any]],
        mode: str,
    ) -> dict[str, Any]:
        records = self._store.list_volunteer_records(include_archived=False)
        by_id, by_email, by_phone = self._build_existing_contact_indexes(records)
        all_assignments = self._store.list_assignments()
        checked_in_vols = {
            a.volunteer_id for a in all_assignments if a.checkin_status != CheckinStatus.PENDING
        }

        additions: list[dict[str, Any]] = []
        conflicts: list[dict[str, Any]] = []
        unchanged_count = 0
        seen_conflict_existing: dict[str, int] = {}

        for entry in group_entries:
            group_id = entry["group_id"]
            incoming = _deserialize_volunteer_snap(group_id, entry["merged"])
            matched_ids, match_reasons = self._match_existing_volunteers(
                incoming, by_email, by_phone
            )
            if not matched_ids:
                additions.append(
                    {
                        "group_id": group_id,
                        "full_name": incoming.full_name,
                        "availability_raw": incoming.availability_raw,
                        "availability_status": incoming.availability_status.value,
                        "preferred_post": incoming.preferred_post,
                        "merged_count": incoming.merged_count,
                    }
                )
                continue

            existing_id = matched_ids[0]
            existing_vol, avail_source = by_id[existing_id]
            changed_fields = _diff_volunteers(existing_vol, incoming, avail_source)
            if not changed_fields and len(matched_ids) == 1:
                unchanged_count += 1
                continue

            seen_conflict_existing[existing_id] = seen_conflict_existing.get(existing_id, 0) + 1
            conflict_id = (
                existing_id
                if seen_conflict_existing[existing_id] == 1
                else f"{existing_id}__{group_id}"
            )
            conflicts.append(
                {
                    "conflict_id": conflict_id,
                    "group_id": group_id,
                    "existing_volunteer_id": existing_id,
                    "matched_volunteer_ids": matched_ids,
                    "match_reasons": match_reasons,
                    "changed_fields": changed_fields,
                    "existing_availability_source": avail_source,
                    "has_checkins": existing_id in checked_in_vols,
                    "existing": {
                        "id": existing_vol.id,
                        "full_name": existing_vol.full_name,
                        "availability_raw": existing_vol.availability_raw,
                        "availability_status": existing_vol.availability_status.value,
                        "preferred_post": existing_vol.preferred_post,
                    },
                    "incoming": {
                        "full_name": incoming.full_name,
                        "availability_raw": incoming.availability_raw,
                        "availability_status": incoming.availability_status.value,
                        "preferred_post": incoming.preferred_post,
                        "merged_count": incoming.merged_count,
                    },
                    "default_resolution": "overwrite" if mode == "replace" else "skip",
                }
            )

        conflicts_total = len(conflicts)
        conflicts_truncated = conflicts_total > MAX_PREVIEW_CONFLICTS
        return {
            "summary": {
                "incoming_groups": len(group_entries),
                "additions_count": len(additions),
                "conflicts_count": conflicts_total,
                "unchanged_count": unchanged_count,
            },
            "additions": additions,
            "conflicts": conflicts[:MAX_PREVIEW_CONFLICTS],
            "conflicts_total": conflicts_total,
            "conflicts_truncated": conflicts_truncated,
        }

    def preview_volunteers(
        self,
        content: bytes,
        mode: Literal["replace", "merge"] = "merge",
    ) -> dict[str, Any]:
        event_days = self._store.get_event_days() or DEFAULT_EVENT_DAYS
        # Validate and collect parser warnings via the production CsvParserPort.
        parsed = self._parser.parse_volunteers(content, event_days)
        warnings = [w.message for w in parsed.warnings]
        group_entries, merged_groups_public = _parse_volunteer_groups_with_rows(
            content, event_days
        )

        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(minutes=PREVIEW_TTL_MINUTES)).isoformat()
        preview_id = f"prev_v_{secrets.token_urlsafe(12)}"

        with self._store.lock:
            db_version = self._store.compute_db_version()
            diff = self._compute_volunteers_diff(group_entries, mode)
            stored_payload = {
                "mode": mode,
                "groups": group_entries,
                "warnings": warnings,
            }
            with self._store.transaction():
                self._store.save_preview(
                    preview_id=preview_id,
                    kind="volunteers",
                    db_version=db_version,
                    payload=stored_payload,
                    created_at=now.isoformat(),
                    expires_at=expires_at,
                )

        return {
            "preview_id": preview_id,
            "mode": mode,
            "expires_at": expires_at,
            "summary": diff["summary"],
            "additions": diff["additions"],
            "conflicts": diff["conflicts"],
            "conflicts_total": diff["conflicts_total"],
            "conflicts_truncated": diff["conflicts_truncated"],
            "merged_groups": merged_groups_public,
            "warnings": warnings,
        }

    def _merge_volunteer_fields(
        self,
        existing: Volunteer,
        incoming: Volunteer,
        existing_avail_source: str,
    ) -> tuple[Volunteer, str]:
        merged_notes = _unique_non_empty([*existing.notes, *incoming.notes])
        preferred_post = existing.preferred_post or incoming.preferred_post

        # Preserve manual availability strictly during merge_fields.
        if existing_avail_source == "manual":
            avail_raw = existing.availability_raw
            avail_status = existing.availability_status
            avail_slots = list(existing.availability_slots)
            next_avail_source = "manual"
        elif incoming.availability_raw or incoming.availability_slots:
            avail_raw = incoming.availability_raw
            avail_status = incoming.availability_status
            avail_slots = list(incoming.availability_slots)
            next_avail_source = "csv"
        else:
            avail_raw = existing.availability_raw
            avail_status = existing.availability_status
            avail_slots = list(existing.availability_slots)
            next_avail_source = existing_avail_source

        e_pii = existing.pii
        i_pii = incoming.pii
        merged_pii: Optional[VolunteerPII] = None
        if e_pii is not None or i_pii is not None:
            all_emails = _unique_non_empty(
                [
                    *(e_pii.all_emails if e_pii else ()),
                    e_pii.email if e_pii else None,
                    *(i_pii.all_emails if i_pii else ()),
                    i_pii.email if i_pii else None,
                ]
            )
            merged_pii = VolunteerPII(
                email=(e_pii.email if e_pii and e_pii.email else (i_pii.email if i_pii else None)),
                all_emails=tuple(all_emails),
                phone=(e_pii.phone if e_pii and e_pii.phone else (i_pii.phone if i_pii else None)),
                age=(e_pii.age if e_pii and e_pii.age is not None else (i_pii.age if i_pii else None)),
            )

        updated = Volunteer(
            id=existing.id,
            full_name=existing.full_name or incoming.full_name,
            availability_raw=avail_raw,
            availability_status=avail_status,
            availability_slots=avail_slots,
            preferred_post=preferred_post,
            merged_count=max(existing.merged_count, incoming.merged_count),
            notes=merged_notes,
            pii=merged_pii,
        )
        return updated, next_avail_source

    def apply_volunteers(
        self,
        preview_id: str,
        resolutions: dict[str, str],
        split_group_ids: list[str],
    ) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).isoformat()
        split_set = set(split_group_ids or [])

        with self._store.transaction():
            stored = self._store.get_preview(preview_id, kind="volunteers")
            if stored is None:
                raise PreviewNotFoundError(
                    f"Import preview '{preview_id}' was not found.",
                    {"preview_id": preview_id},
                )
            if stored["expires_at"] <= now_iso:
                self._store.delete_preview(preview_id)
                raise PreviewExpiredError(
                    f"Import preview '{preview_id}' has expired. Please upload the CSV again.",
                    {"preview_id": preview_id},
                )

            payload = stored["payload"]
            mode: str = payload["mode"]
            group_entries: list[dict[str, Any]] = payload["groups"]
            warnings: list[str] = list(payload.get("warnings") or [])

            current_version = self._store.compute_db_version()
            if current_version != stored["db_version"]:
                refreshed = self._compute_volunteers_diff(group_entries, mode)
                raise StalePreviewError(
                    "Database changed after this preview was created. Please review the refreshed summary.",
                    {
                        "preview_id": preview_id,
                        "refreshed_summary": refreshed["summary"],
                    },
                )

            records = self._store.list_volunteer_records(include_archived=False)
            by_id, by_email, by_phone = self._build_existing_contact_indexes(records)

            applied = 0
            skipped = 0
            created = 0
            updated = 0
            touched_ids: set[str] = set()
            seen_conflict_existing: dict[str, int] = {}

            def _insert_new(vol_template: Volunteer) -> str:
                nonlocal applied, created
                new_id = self._store.next_volunteer_id()
                new_vol = Volunteer(
                    id=new_id,
                    full_name=vol_template.full_name,
                    availability_raw=vol_template.availability_raw,
                    availability_status=vol_template.availability_status,
                    availability_slots=list(vol_template.availability_slots),
                    preferred_post=vol_template.preferred_post,
                    merged_count=vol_template.merged_count,
                    notes=list(vol_template.notes),
                    pii=vol_template.pii,
                )
                self._store.insert_volunteer(
                    new_vol,
                    source="csv",
                    availability_source="csv",
                    archived=0,
                )
                touched_ids.add(new_id)
                applied += 1
                created += 1
                return new_id

            for entry in group_entries:
                group_id = entry["group_id"]
                if group_id in split_set:
                    # Un-merge constituent rows into separate volunteer entries.
                    for r in entry["rows"]:
                        email = r.get("email")
                        phone = r.get("phone")
                        pii = (
                            VolunteerPII(
                                email=email,
                                all_emails=(email,) if email else (),
                                phone=phone,
                                age=r.get("age"),
                            )
                            if (email or phone or r.get("age") is not None)
                            else None
                        )
                        row_vol = Volunteer(
                            id="",
                            full_name=r["full_name"],
                            availability_raw=r.get("availability_raw"),
                            availability_status=AvailabilityStatus(r["availability_status"]),
                            availability_slots=_slots_from_list(r.get("availability_slots") or []),
                            preferred_post=r.get("preferred_post"),
                            merged_count=1,
                            notes=list(r.get("notes") or []),
                            pii=pii,
                        )
                        # In merge mode, only match existing volunteer on exact email (or name+phone)
                        # so split family-phone rows stay distinct.
                        matched_id: Optional[str] = None
                        if mode == "merge":
                            if email and by_email.get(email):
                                matched_id = by_email[email][0]
                            elif phone and by_phone.get(phone):
                                for cand_id in by_phone[phone]:
                                    cand_vol, _ = by_id[cand_id]
                                    if make_key(cand_vol.full_name) == make_key(row_vol.full_name):
                                        matched_id = cand_id
                                        break
                        if matched_id is None:
                            _insert_new(row_vol)
                            continue
                        action = resolutions.get(matched_id, "create_new")
                        if action == "skip":
                            touched_ids.add(matched_id)
                            skipped += 1
                        elif action == "overwrite":
                            existing_vol, _avail_src = by_id[matched_id]
                            row_vol.id = matched_id
                            self._store.update_volunteer(
                                row_vol, source="csv", availability_source="csv", archived=0
                            )
                            by_id[matched_id] = (row_vol, "csv")
                            touched_ids.add(matched_id)
                            applied += 1
                            updated += 1
                        elif action == "merge_fields":
                            existing_vol, avail_src = by_id[matched_id]
                            merged_vol, next_src = self._merge_volunteer_fields(
                                existing_vol, row_vol, avail_src
                            )
                            self._store.update_volunteer(
                                merged_vol, availability_source=next_src, archived=0
                            )
                            by_id[matched_id] = (merged_vol, next_src)
                            touched_ids.add(matched_id)
                            applied += 1
                            updated += 1
                        else:
                            _insert_new(row_vol)
                    continue

                incoming_vol = _deserialize_volunteer_snap("", entry["merged"])
                matched_ids, _match_reasons = self._match_existing_volunteers(
                    incoming_vol, by_email, by_phone
                )
                if not matched_ids:
                    _insert_new(incoming_vol)
                    continue

                existing_id = matched_ids[0]
                existing_vol, avail_source = by_id[existing_id]
                changed_fields = _diff_volunteers(existing_vol, incoming_vol, avail_source)
                if not changed_fields and len(matched_ids) == 1:
                    touched_ids.add(existing_id)
                    skipped += 1
                    continue

                seen_conflict_existing[existing_id] = (
                    seen_conflict_existing.get(existing_id, 0) + 1
                )
                conflict_id = (
                    existing_id
                    if seen_conflict_existing[existing_id] == 1
                    else f"{existing_id}__{group_id}"
                )
                default_action = "overwrite" if mode == "replace" else "skip"
                action = (
                    resolutions.get(conflict_id)
                    or resolutions.get(existing_id)
                    or default_action
                )

                if action == "skip":
                    touched_ids.add(existing_id)
                    skipped += 1
                elif action == "create_new":
                    _insert_new(incoming_vol)
                elif action == "overwrite":
                    incoming_vol.id = existing_id
                    self._store.update_volunteer(
                        incoming_vol, source="csv", availability_source="csv", archived=0
                    )
                    by_id[existing_id] = (incoming_vol, "csv")
                    touched_ids.add(existing_id)
                    applied += 1
                    updated += 1
                elif action == "merge_fields":
                    merged_vol, next_src = self._merge_volunteer_fields(
                        existing_vol, incoming_vol, avail_source
                    )
                    self._store.update_volunteer(
                        merged_vol, availability_source=next_src, archived=0
                    )
                    by_id[existing_id] = (merged_vol, next_src)
                    touched_ids.add(existing_id)
                    applied += 1
                    updated += 1

            # In replace mode, remove/archive untouched active volunteers.
            if mode == "replace":
                for vol, archived, _src, _asrc in records:
                    if archived != 0 or vol.id in touched_ids:
                        continue
                    asgns = self._store.list_assignments(volunteer_id=vol.id)
                    has_checkins = any(a.checkin_status != CheckinStatus.PENDING for a in asgns)
                    if has_checkins:
                        self._store.delete_pending_assignments_for_volunteer(vol.id)
                        self._store.delete_sessions_for_volunteer(vol.id)
                        self._store.archive_volunteer(vol.id)
                    else:
                        self._store.delete_sessions_for_volunteer(vol.id)
                        self._store.delete_volunteer(vol.id)

            if self._on_volunteers_changed is not None:
                self._on_volunteers_changed()

            self._store.delete_preview(preview_id)
            volunteers_count = len(self._store.list_volunteers(include_archived=False))

        return {
            "volunteers_count": volunteers_count,
            "applied": applied,
            "skipped": skipped,
            "created": created,
            "updated": updated,
            "warnings": warnings,
        }
