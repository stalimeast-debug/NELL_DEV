"""Production CSV parser implementing CsvParserPort (bytes input, stdlib only)."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable, Optional

from app.domain.errors import InvalidCsvError
from app.domain.models import (
    AvailabilityStatus,
    DayCode,
    ImportWarning,
    Shift,
    ShiftsParseResult,
    Volunteer,
    VolunteerPII,
    VolunteersParseResult,
)
from .availability import DEFAULT_EVENT_DAYS, parse_availability
from .normalizers import (
    choose_best_name,
    clean_spaces,
    format_minutes,
    make_key,
    normalize_email,
    normalize_phone,
    parse_day,
    parse_int,
    parse_time_range,
    parse_time_to_min,
    parse_timestamp,
)

__all__ = ["CsvParser", "MIN_AGE", "MAX_AGE"]

SHIFTS_SOURCE = "shifts"
VOLUNTEERS_SOURCE = "volunteers"

MIN_AGE = 1
MAX_AGE = 120

# Canonical column -> accepted header keys (compared via ``make_key``).
SHIFT_COLUMNS: dict[str, tuple[str, ...]] = {
    "id": ("id", "cod", "shift id", "shift_id"),
    "day": ("zi", "ziua", "day", "день"),
    "start": ("inceput", "start", "ora inceput", "start time", "start_time", "начало"),
    "end": ("sfarsit", "end", "ora sfarsit", "end time", "end_time", "конец"),
    "interval": ("interval", "time", "ora", "ore", "time range", "interval orar"),
    "post": ("post", "position", "role", "station", "пост"),
    "min": ("minim", "min", "minimum", "min volunteers", "min_volunteers"),
    "max": ("maxim", "max", "maximum", "max volunteers", "max_volunteers"),
}

VOLUNTEER_COLUMNS: dict[str, tuple[str, ...]] = {
    "timestamp": ("marca temporala", "timestamp", "submitted at", "data", "date"),
    "full_name": ("nume complet", "nume", "full name", "full_name", "name"),
    "email": ("email", "e-mail", "adresa de email", "mail"),
    "phone": ("telefon", "phone", "telephone", "numar de telefon", "tel", "mobile"),
    "age": ("varsta", "age"),
    "availability": ("disponibilitate", "availability"),
    "preferred_post": ("post preferat", "preferred post", "preferred_post", "post"),
    "tshirt_size": ("marime tricou", "tshirt size", "t-shirt size", "t-shirt", "tricou"),
    "notes": ("observatii", "notes", "comments", "note"),
}

_AVAILABILITY_WARNING_CODES: dict[AvailabilityStatus, tuple[str, str]] = {
    AvailabilityStatus.EMPTY: ("EMPTY_AVAILABILITY", "Availability is empty"),
    AvailabilityStatus.UNKNOWN: ("UNKNOWN_AVAILABILITY", "Availability text could not be interpreted"),
    AvailabilityStatus.OUT_OF_EVENT: (
        "OUT_OF_EVENT_AVAILABILITY",
        "Availability only covers days outside the event",
    ),
}


@dataclass
class _CsvRow:
    row_number: int  # 1-based physical line number in the file (header = 1)
    values: dict[str, str]  # stripped header -> stripped value
    extra_cells: int = 0


@dataclass
class _VolunteerRow:
    index: int
    row_number: int
    timestamp: Optional[datetime]
    name: str
    email: Optional[str]
    phone: Optional[str]
    age: Optional[int]
    availability: str
    preferred_post: str
    note: str


class _DisjointSet:
    def __init__(self, size: int) -> None:
        self.parent = list(range(size))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            if rb < ra:
                ra, rb = rb, ra
            self.parent[rb] = ra


def _read_csv_bytes(content: bytes) -> tuple[list[str], list[_CsvRow]]:
    """Decode UTF-8-SIG CSV bytes and parse through ``csv.DictReader``."""
    if not content or not content.strip():
        raise InvalidCsvError(
            "The uploaded CSV file is empty. Please upload a file with a header and data rows."
        )
    if b"\x00" in content:
        raise InvalidCsvError(
            "The uploaded file appears to be binary and is not a valid CSV file."
        )
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InvalidCsvError(
            "The uploaded file could not be decoded as UTF-8 CSV text."
        ) from exc

    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames is None:
        raise InvalidCsvError("The uploaded CSV file does not contain a header row.")

    headers = [(name or "").strip() for name in reader.fieldnames]
    non_empty_headers = [h for h in headers if h]
    if len(non_empty_headers) < 2:
        raise InvalidCsvError(
            "The CSV header row must contain at least 2 columns.",
            {"columns_found": len(non_empty_headers)},
        )

    reader.fieldnames = headers
    rows: list[_CsvRow] = []
    for raw in reader:
        values: dict[str, str] = {}
        extra = 0
        for key, value in raw.items():
            if key is None:
                extra = len(value) if isinstance(value, list) else 1
                continue
            values[key] = value.strip() if isinstance(value, str) else ""
        rows.append(_CsvRow(row_number=reader.line_num, values=values, extra_cells=extra))
    return headers, rows


def _map_columns(headers: list[str], spec: dict[str, tuple[str, ...]]) -> dict[str, Optional[str]]:
    by_key = {make_key(h): h for h in headers if h}
    return {
        canonical: next((by_key[a] for a in aliases if a in by_key), None)
        for canonical, aliases in spec.items()
    }


def _get(row: _CsvRow, columns: dict[str, Optional[str]], name: str) -> str:
    header = columns.get(name)
    return row.values.get(header, "") if header else ""


def _latest_non_empty(values: Iterable[Optional[Any]]) -> Optional[Any]:
    result = None
    for value in values:
        if value not in (None, ""):
            result = value
    return result


def _unique_in_order(values: Iterable[Optional[str]]) -> list[str]:
    seen: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.append(value)
    return seen


def _group_rows(rows: list[_VolunteerRow]) -> list[list[_VolunteerRow]]:
    """Union-Find deduplication on non-empty email OR non-empty phone. Never on name."""
    dsu = _DisjointSet(len(rows))
    by_email: dict[str, int] = {}
    by_phone: dict[str, int] = {}
    for row in rows:
        if row.email:
            if row.email in by_email:
                dsu.union(row.index, by_email[row.email])
            else:
                by_email[row.email] = row.index
        if row.phone:
            if row.phone in by_phone:
                dsu.union(row.index, by_phone[row.phone])
            else:
                by_phone[row.phone] = row.index
    groups: dict[int, list[_VolunteerRow]] = {}
    for row in rows:
        groups.setdefault(dsu.find(row.index), []).append(row)
    return list(groups.values())


def _merge_group(
    group: list[_VolunteerRow],
    event_days: tuple[DayCode, ...],
) -> tuple[Volunteer, dict[str, Any]]:
    rows = sorted(group, key=lambda r: (r.timestamp or datetime.min, r.index))
    availability_raw = _latest_non_empty(r.availability for r in rows)
    source_row = next((r for r in reversed(rows) if r.availability), rows[-1])
    status, slots = parse_availability(availability_raw, event_days)
    preferred_post = _latest_non_empty(r.preferred_post for r in rows)

    volunteer = Volunteer(
        id="",  # assigned after global deterministic sort
        full_name=choose_best_name([r.name for r in rows]),
        availability_raw=availability_raw,
        availability_status=status,
        availability_slots=slots,
        preferred_post=preferred_post,
        merged_count=len(rows),
        notes=_unique_in_order(r.note for r in rows),
        pii=VolunteerPII(
            email=_latest_non_empty(r.email for r in rows),
            all_emails=tuple(_unique_in_order(r.email for r in rows)),
            phone=_latest_non_empty(r.phone for r in rows),
            age=_latest_non_empty(r.age for r in rows),
        ),
    )
    meta = {
        "first_ts": min((r.timestamp for r in rows if r.timestamp is not None), default=None),
        "first_index": min(r.index for r in rows),
        "source_row_number": source_row.row_number,
        "row_numbers": [r.row_number for r in rows],
        "distinct_availability": _unique_in_order(r.availability for r in rows),
    }
    return volunteer, meta


class CsvParser:
    """Production implementation of CsvParserPort."""

    def parse_shifts(self, content: bytes) -> ShiftsParseResult:
        headers, rows = _read_csv_bytes(content)
        columns = _map_columns(headers, SHIFT_COLUMNS)

        missing: list[str] = []
        for req in ("id", "day", "post"):
            if columns[req] is None:
                missing.append(req)
        has_start_end = columns["start"] is not None and columns["end"] is not None
        has_interval = columns["interval"] is not None
        if not has_start_end and not has_interval:
            missing.append("start/end (or interval)")

        if missing:
            raise InvalidCsvError(
                f"Shifts CSV is missing required column(s): {', '.join(missing)}.",
                {"missing_columns": missing, "headers": headers},
            )

        warnings: list[ImportWarning] = []
        has_min_col = columns["min"] is not None
        has_max_col = columns["max"] is not None
        if not has_min_col:
            warnings.append(
                ImportWarning(
                    source=SHIFTS_SOURCE,
                    row_number=None,
                    code="MISSING_MIN_COLUMN",
                    message="No 'Minim'/'Min' column found in shifts CSV; defaulted min_volunteers to 0.",
                )
            )
        if not has_max_col:
            warnings.append(
                ImportWarning(
                    source=SHIFTS_SOURCE,
                    row_number=None,
                    code="MISSING_MAX_COLUMN",
                    message="No 'Maxim'/'Max' column found in shifts CSV; defaulted max_volunteers to min_volunteers.",
                )
            )

        shifts: list[Shift] = []
        seen_ids: set[str] = set()
        seen_days: list[DayCode] = []

        for row in rows:
            if not any(row.values.values()):
                continue
            try:
                shift_id = _get(row, columns, "id")
                if not shift_id:
                    raise ValueError("empty ID")
                if shift_id in seen_ids:
                    raise ValueError(f"duplicate shift ID {shift_id!r}")

                day_label = clean_spaces(_get(row, columns, "day"))
                day = parse_day(day_label)
                if day is None:
                    raise ValueError(f"unrecognized day {day_label!r}")

                if has_start_end:
                    start_min = parse_time_to_min(_get(row, columns, "start"))
                    end_min = parse_time_to_min(_get(row, columns, "end"))
                else:
                    raw_interval = _get(row, columns, "interval")
                    parsed_range = parse_time_range(raw_interval)
                    if parsed_range is None:
                        raise ValueError(f"invalid interval {raw_interval!r}")
                    start_min, end_min = parsed_range

                if start_min >= end_min:
                    raise ValueError(
                        f"start {format_minutes(start_min)} >= end {format_minutes(end_min)}"
                    )

                if has_min_col:
                    min_v = parse_int(_get(row, columns, "min"))
                    if min_v is None:
                        raise ValueError("Minim must be an integer")
                else:
                    min_v = 0

                if has_max_col:
                    max_v = parse_int(_get(row, columns, "max"))
                    if max_v is None:
                        raise ValueError("Maxim must be an integer")
                else:
                    max_v = min_v

                if not (0 <= min_v <= max_v):
                    raise ValueError(f"invalid staffing min={min_v} max={max_v}")

                post_name = clean_spaces(_get(row, columns, "post"))
                if not post_name:
                    raise ValueError("empty Post")

                shift = Shift(
                    id=shift_id,
                    day=day,
                    start_time=format_minutes(start_min),
                    end_time=format_minutes(end_min),
                    duration_hours=round((end_min - start_min) / 60.0, 2),
                    post_key=make_key(post_name),
                    post_name=post_name,
                    min_volunteers=min_v,
                    max_volunteers=max_v,
                )
            except ValueError as exc:
                warnings.append(
                    ImportWarning(
                        source=SHIFTS_SOURCE,
                        row_number=row.row_number,
                        code="INVALID_ROW",
                        message=f"Shift row {row.row_number} skipped: {exc}",
                    )
                )
                continue

            seen_ids.add(shift_id)
            if day not in seen_days:
                seen_days.append(day)
            shifts.append(shift)

        if not shifts:
            raise InvalidCsvError(
                "The shifts CSV file does not contain any valid shift rows.",
                {"warnings_count": len(warnings)},
            )

        return ShiftsParseResult(
            shifts=shifts,
            event_days=tuple(seen_days),
            warnings=warnings,
        )

    def parse_volunteers(
        self,
        content: bytes,
        event_days: tuple[DayCode, ...],
    ) -> VolunteersParseResult:
        headers, rows = _read_csv_bytes(content)
        columns = _map_columns(headers, VOLUNTEER_COLUMNS)

        missing: list[str] = []
        for req in ("full_name", "availability"):
            if columns[req] is None:
                missing.append(req)
        if columns["email"] is None and columns["phone"] is None:
            missing.append("email (or phone)")

        if missing:
            raise InvalidCsvError(
                f"Volunteers CSV is missing required column(s): {', '.join(missing)}.",
                {"missing_columns": missing, "headers": headers},
            )

        active_event_days = tuple(event_days) if event_days else DEFAULT_EVENT_DAYS
        warnings: list[ImportWarning] = []
        parsed_rows: list[_VolunteerRow] = []

        for row in rows:
            if not any(row.values.values()):
                warnings.append(
                    ImportWarning(
                        source=VOLUNTEERS_SOURCE,
                        row_number=row.row_number,
                        code="EMPTY_ROW",
                        message=f"Empty row {row.row_number} skipped.",
                    )
                )
                continue
            if row.extra_cells:
                warnings.append(
                    ImportWarning(
                        source=VOLUNTEERS_SOURCE,
                        row_number=row.row_number,
                        code="EXTRA_CELLS",
                        message=f"Row {row.row_number} has {row.extra_cells} cell(s) beyond the header; ignored.",
                    )
                )

            raw_ts = _get(row, columns, "timestamp")
            timestamp = parse_timestamp(raw_ts)
            if timestamp is None and columns["timestamp"] is not None:
                warnings.append(
                    ImportWarning(
                        source=VOLUNTEERS_SOURCE,
                        row_number=row.row_number,
                        code="INVALID_TIMESTAMP",
                        message=f"Unparseable timestamp {raw_ts!r}; row ordered by CSV position.",
                    )
                )

            raw_age = _get(row, columns, "age")
            age = parse_int(raw_age)
            if raw_age and age is None:
                warnings.append(
                    ImportWarning(
                        source=VOLUNTEERS_SOURCE,
                        row_number=row.row_number,
                        code="INVALID_AGE",
                        message=f"Age {raw_age!r} is not a valid integer.",
                    )
                )
            elif age is not None and not (MIN_AGE <= age <= MAX_AGE):
                warnings.append(
                    ImportWarning(
                        source=VOLUNTEERS_SOURCE,
                        row_number=row.row_number,
                        code="INVALID_AGE",
                        message=f"Age {age} is out of valid range ({MIN_AGE}..{MAX_AGE}).",
                    )
                )
                age = None

            name = clean_spaces(_get(row, columns, "full_name"))
            if not name:
                warnings.append(
                    ImportWarning(
                        source=VOLUNTEERS_SOURCE,
                        row_number=row.row_number,
                        code="MISSING_NAME",
                        message=f"Row {row.row_number} has an empty full name.",
                    )
                )

            email = normalize_email(_get(row, columns, "email"))
            phone = normalize_phone(_get(row, columns, "phone"))
            if email is None and phone is None:
                warnings.append(
                    ImportWarning(
                        source=VOLUNTEERS_SOURCE,
                        row_number=row.row_number,
                        code="MISSING_CONTACT",
                        message=(
                            f"Row {row.row_number} for {name or '<no name>'!r} has neither email "
                            "nor phone; kept separate and cannot be deduplicated."
                        ),
                    )
                )

            parsed_rows.append(
                _VolunteerRow(
                    index=len(parsed_rows),
                    row_number=row.row_number,
                    timestamp=timestamp,
                    name=name,
                    email=email,
                    phone=phone,
                    age=age,
                    availability=clean_spaces(_get(row, columns, "availability")),
                    preferred_post=clean_spaces(_get(row, columns, "preferred_post")),
                    note=clean_spaces(_get(row, columns, "notes")),
                )
            )

        raw_count = len(parsed_rows)
        groups = _group_rows(parsed_rows)
        merged = [_merge_group(group, active_event_days) for group in groups]
        merged.sort(key=lambda item: (item[1]["first_ts"] or datetime.min, item[1]["first_index"]))

        volunteers: list[Volunteer] = []
        breakdown: dict[AvailabilityStatus, int] = {
            AvailabilityStatus.PARSED: 0,
            AvailabilityStatus.UNKNOWN: 0,
            AvailabilityStatus.OUT_OF_EVENT: 0,
            AvailabilityStatus.EMPTY: 0,
        }

        for number, (volunteer, meta) in enumerate(merged, start=1):
            volunteer.id = f"v_{number:03d}"
            volunteers.append(volunteer)
            status = volunteer.availability_status
            breakdown[status] += 1
            label = f"{volunteer.id} ({volunteer.full_name})"

            if status in _AVAILABILITY_WARNING_CODES:
                code, text = _AVAILABILITY_WARNING_CODES[status]
                detail = f": {volunteer.availability_raw!r}" if volunteer.availability_raw else ""
                warnings.append(
                    ImportWarning(
                        source=VOLUNTEERS_SOURCE,
                        row_number=meta["source_row_number"],
                        code=code,
                        message=f"{label}: {text}{detail}",
                    )
                )
            if len(meta["distinct_availability"]) > 1:
                warnings.append(
                    ImportWarning(
                        source=VOLUNTEERS_SOURCE,
                        row_number=meta["source_row_number"],
                        code="AVAILABILITY_OVERRIDDEN",
                        message=(
                            f"{label}: rows {meta['row_numbers']} disagree on availability "
                            f"{meta['distinct_availability']}; latest kept {volunteer.availability_raw!r}"
                        ),
                    )
                )

            pii = volunteer.pii or VolunteerPII()
            if pii.email is None and pii.phone is not None:
                warnings.append(
                    ImportWarning(
                        source=VOLUNTEERS_SOURCE,
                        row_number=meta["source_row_number"],
                        code="MISSING_EMAIL",
                        message=f"{label}: no email after merge.",
                    )
                )
            elif pii.phone is None and pii.email is not None:
                warnings.append(
                    ImportWarning(
                        source=VOLUNTEERS_SOURCE,
                        row_number=meta["source_row_number"],
                        code="MISSING_PHONE",
                        message=f"{label}: no phone after merge.",
                    )
                )

        # Namesakes: same normalized name, different contacts -> kept separate on purpose.
        by_name: dict[str, list[Volunteer]] = {}
        for volunteer in volunteers:
            if volunteer.full_name:
                by_name.setdefault(make_key(volunteer.full_name), []).append(volunteer)
        for same in by_name.values():
            if len(same) > 1:
                warnings.append(
                    ImportWarning(
                        source=VOLUNTEERS_SOURCE,
                        row_number=None,
                        code="POSSIBLE_NAMESAKE",
                        message=(
                            f"{same[0].full_name!r}: {len(same)} distinct volunteers "
                            f"({', '.join(v.id for v in same)}) share the name but not "
                            "email/phone; kept separate."
                        ),
                    )
                )

        merged_groups = sum(1 for v in volunteers if v.merged_count > 1)
        return VolunteersParseResult(
            volunteers=volunteers,
            raw_rows=raw_count,
            merged_duplicate_groups=merged_groups,
            duplicate_rows_removed=raw_count - len(volunteers),
            availability_breakdown=breakdown,
            warnings=warnings,
        )
