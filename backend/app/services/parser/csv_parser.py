"""Stateless M0 CSV parser implementing CsvParserPort (works strictly on bytes)."""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from typing import Optional

from app.domain.errors import InvalidCsvError
from app.domain.models import (
    AvailabilitySlot,
    AvailabilityStatus,
    DayCode,
    ImportWarning,
    Shift,
    ShiftsParseResult,
    Volunteer,
    VolunteerPII,
    VolunteersParseResult,
)

_TIME_RANGE_RE = re.compile(r"(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})")

_DAY_KEYWORDS: tuple[tuple[DayCode, tuple[str, ...]], ...] = (
    (DayCode.MON, ("luni", "monday", "mon")),
    (DayCode.TUE, ("marti", "tuesday", "tue")),
    (DayCode.WED, ("miercuri", "wednesday", "wed")),
    (DayCode.THU, ("joi", "thursday", "thu")),
    (DayCode.FRI, ("vineri", "friday", "fri")),
    (DayCode.SAT, ("sambata", "saturday", "sat")),
    (DayCode.SUN, ("duminica", "sunday", "sun")),
)


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).strip().lower()


def _slugify(text: str) -> str:
    normalized = _normalize(text)
    return re.sub(r"[^a-z0-9]+", "_", normalized).strip("_") or "general"


def _detect_days(text: str) -> list[DayCode]:
    found: list[DayCode] = []
    for day, keywords in _DAY_KEYWORDS:
        if any(re.search(rf"\b{kw}\b", text) or (len(kw) > 3 and kw in text) for kw in keywords):
            found.append(day)
    return found


def classify_availability(
    raw: Optional[str],
    event_days: tuple[DayCode, ...],
) -> tuple[AvailabilityStatus, list[AvailabilitySlot]]:
    """Classify a raw availability string into status and normalized day/time slots."""
    if raw is None or not raw.strip():
        return AvailabilityStatus.EMPTY, []

    text = _normalize(raw)
    event_set = set(event_days) or {DayCode.SAT, DayCode.SUN}

    if "ambele" in text or "both" in text:
        target_days = sorted(
            [d for d in (DayCode.SAT, DayCode.SUN) if d in event_set] or list(event_set),
            key=lambda d: list(DayCode).index(d),
        )
        return AvailabilityStatus.PARSED, [
            AvailabilitySlot(day=d, start_time="08:00", end_time="22:00")
            for d in target_days
        ]

    mentioned = _detect_days(text)
    if mentioned:
        in_event = [d for d in mentioned if d in event_set]
        if not in_event:
            return AvailabilityStatus.OUT_OF_EVENT, []

        if any(tok in text for tok in ("afternoon", "dupa-amiaza", "dupa amiaza")):
            start, end = "13:00", "22:00"
        elif any(tok in text for tok in ("morning", "dimineata")):
            start, end = "08:00", "13:00"
        else:
            start, end = "08:00", "22:00"

        return AvailabilityStatus.PARSED, [
            AvailabilitySlot(day=d, start_time=start, end_time=end) for d in in_event
        ]

    return AvailabilityStatus.UNKNOWN, []


def _read_csv_bytes(content: bytes, source: str) -> tuple[list[str], list[tuple[int, list[str]]], list[ImportWarning]]:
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

    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        raise InvalidCsvError("The uploaded CSV file does not contain a header row.")

    header = [cell.strip() for cell in rows[0]]
    if len(header) < 2:
        raise InvalidCsvError(
            "The CSV header row must contain at least 2 columns.",
            {"columns_found": len(header)},
        )

    warnings: list[ImportWarning] = []
    data_rows: list[tuple[int, list[str]]] = []
    for line_no, row in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in row):
            warnings.append(
                ImportWarning(
                    source=source,
                    row_number=line_no,
                    code="BLANK_ROW",
                    message=f"Skipped blank row {line_no}.",
                )
            )
            continue
        data_rows.append((line_no, row))

    return header, data_rows, warnings


def _find_col(header: list[str], *needles: str, exact: bool = False) -> Optional[int]:
    for idx, col in enumerate(header):
        lowered = _normalize(col)
        if exact:
            if lowered in needles:
                return idx
        elif any(needle in lowered for needle in needles):
            return idx
    return None


def _cell(row: list[str], idx: Optional[int]) -> str:
    if idx is None or idx >= len(row):
        return ""
    return row[idx].strip()


def _parse_int(raw: str, default: int = 0) -> int:
    try:
        return int(raw.strip())
    except ValueError:
        return default


class CsvParser:
    """Stateless M0 implementation of CsvParserPort."""

    def parse_shifts(self, content: bytes) -> ShiftsParseResult:
        header, data_rows, warnings = _read_csv_bytes(content, source="shifts")

        id_col = _find_col(header, "id", exact=True)
        if id_col is None:
            warnings.append(
                ImportWarning(
                    source="shifts",
                    row_number=None,
                    code="MISSING_ID_COLUMN",
                    message="No 'ID' column found in shifts CSV; using current in-memory shift count.",
                )
            )
            return ShiftsParseResult(shifts=[], event_days=(), warnings=warnings)

        day_col = _find_col(header, "zi", "day")
        time_col = _find_col(header, "interval", "ora", "time")
        post_col = _find_col(header, "post")
        min_col = _find_col(header, "min")
        max_col = _find_col(header, "max")

        shifts: list[Shift] = []
        seen_days: list[DayCode] = []

        for line_no, row in data_rows:
            shift_id = _cell(row, id_col)
            if not shift_id:
                continue

            raw_day = _cell(row, day_col)
            detected = _detect_days(_normalize(raw_day)) if raw_day else []
            if detected:
                day = detected[0]
                if day not in seen_days:
                    seen_days.append(day)
            else:
                day = DayCode.SAT
                if day_col is not None and raw_day:
                    warnings.append(
                        ImportWarning(
                            source="shifts",
                            row_number=line_no,
                            code="UNKNOWN_DAY",
                            message=f"Row {line_no}: unrecognized day '{raw_day}', defaulted to Saturday.",
                        )
                    )

            raw_time = _cell(row, time_col)
            match = _TIME_RANGE_RE.search(raw_time) if raw_time else None
            if match:
                sh, sm, eh, em = (int(g) for g in match.groups())
                start_time = f"{sh:02d}:{sm:02d}"
                end_time = f"{eh:02d}:{em:02d}"
                duration = max(0.0, round(((eh * 60 + em) - (sh * 60 + sm)) / 60.0, 2))
            else:
                start_time = "00:00"
                end_time = "00:00"
                duration = 0.0
                if time_col is not None:
                    warnings.append(
                        ImportWarning(
                            source="shifts",
                            row_number=line_no,
                            code="INVALID_TIME",
                            message=f"Row {line_no}: could not parse time interval '{raw_time}'.",
                        )
                    )

            post_name = _cell(row, post_col) or "General"
            post_key = _slugify(post_name)
            min_vol = _parse_int(_cell(row, min_col), default=0)
            max_vol = _parse_int(_cell(row, max_col), default=min_vol)

            shifts.append(
                Shift(
                    id=shift_id,
                    day=day,
                    start_time=start_time,
                    end_time=end_time,
                    duration_hours=duration,
                    post_key=post_key,
                    post_name=post_name,
                    min_volunteers=min_vol,
                    max_volunteers=max_vol,
                )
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
        header, data_rows, warnings = _read_csv_bytes(content, source="volunteers")

        email_col = _find_col(header, "email", "e-mail")
        name_col = _find_col(header, "nume", "name")
        avail_col = _find_col(header, "disponib", "availability")
        post_col = _find_col(header, "post")
        phone_col = _find_col(header, "telefon", "phone")

        raw_rows = len(data_rows)
        breakdown: dict[AvailabilityStatus, int] = {
            AvailabilityStatus.PARSED: 0,
            AvailabilityStatus.UNKNOWN: 0,
            AvailabilityStatus.OUT_OF_EVENT: 0,
            AvailabilityStatus.EMPTY: 0,
        }
        if avail_col is None:
            breakdown[AvailabilityStatus.EMPTY] = raw_rows
            warnings.append(
                ImportWarning(
                    source="volunteers",
                    row_number=None,
                    code="MISSING_AVAILABILITY_COLUMN",
                    message="No availability column found in volunteers CSV; counted all rows as 'empty'.",
                )
            )

        dedupe_counts: dict[str, int] = {}
        volunteers_by_key: dict[str, Volunteer] = {}

        for row_idx, (_, row) in enumerate(data_rows):
            email_val = _cell(row, email_col) or None
            name_val = _cell(row, name_col) or f"Volunteer {row_idx + 1}"
            phone_val = _cell(row, phone_col) or None
            post_val = _cell(row, post_col) or None
            raw_avail = _cell(row, avail_col) or None

            if avail_col is not None:
                status, slots = classify_availability(raw_avail, event_days)
                breakdown[status] += 1
            else:
                status, slots = AvailabilityStatus.EMPTY, []

            if email_col is not None:
                key = (email_val or "").lower() or f"__empty_email_{row_idx}"
            elif name_col is not None:
                key = name_val.lower() or f"__empty_name_{row_idx}"
            else:
                key = f"__row_{row_idx}"

            if key in dedupe_counts:
                dedupe_counts[key] += 1
                existing = volunteers_by_key[key]
                existing.merged_count += 1
                continue

            dedupe_counts[key] = 1
            vol_id = f"imp_{len(volunteers_by_key) + 1:03d}"
            volunteers_by_key[key] = Volunteer(
                id=vol_id,
                full_name=name_val,
                availability_raw=raw_avail,
                availability_status=status,
                availability_slots=slots,
                preferred_post=post_val,
                merged_count=1,
                notes=[],
                pii=VolunteerPII(
                    email=email_val,
                    all_emails=(email_val,) if email_val else (),
                    phone=phone_val,
                    age=None,
                ),
            )

        volunteers = list(volunteers_by_key.values())
        merged_groups = sum(1 for count in dedupe_counts.values() if count > 1)
        duplicate_rows_removed = raw_rows - len(volunteers)

        return VolunteersParseResult(
            volunteers=volunteers,
            raw_rows=raw_rows,
            merged_duplicate_groups=merged_groups,
            duplicate_rows_removed=duplicate_rows_removed,
            availability_breakdown=breakdown,
            warnings=warnings,
        )
