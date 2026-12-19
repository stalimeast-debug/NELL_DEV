"""Deterministic rule-based parser for the free-text ``Disponibilitate`` field.

Strictly standard library only — no LLM or external calls.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from app.domain.models import AvailabilitySlot, AvailabilityStatus, DayCode, day_order
from .normalizers import find_days, format_minutes, normalize_text, parse_time_to_min

__all__ = [
    "EVENT_DAY_START",
    "EVENT_DAY_END",
    "MORNING",
    "AFTERNOON",
    "EVENING",
    "ALL_DAY",
    "DEFAULT_EVENT_DAYS",
    "parse_availability",
    "merge_slots",
]

# --- Time windows (minutes since midnight) -------------------------------------------
EVENT_DAY_START = 480  # 08:00
EVENT_DAY_END = 1380  # 23:00
MORNING = (480, 720)  # 08:00-12:00
AFTERNOON = (720, 1200)  # 12:00-20:00
EVENING = (960, 1380)  # 16:00-23:00
ALL_DAY = (EVENT_DAY_START, EVENT_DAY_END)  # 08:00-23:00

DEFAULT_EVENT_DAYS: tuple[DayCode, ...] = (DayCode.SAT, DayCode.SUN)

Window = tuple[int, int]
MinuteSlot = tuple[DayCode, int, int]

# --- Vocabulary (matched against ``normalize_text`` output) ---------------------------
# Order matters: ALL_DAY first so that "весь день" is not read as "день" (afternoon).
_WINDOW_VOCAB: tuple[tuple[re.Pattern[str], Window], ...] = (
    (re.compile(r"\btoata ziua\b|\ball day\b|\bwhole day\b|\bfull day\b|весь день|целый день"), ALL_DAY),
    (re.compile(r"\bdupa[- ]?amiaz[ai]\b|\bdupa[- ]?pranz\b|\bafternoon\b|\bднем\b|\bдень\b|после обеда"), AFTERNOON),
    (re.compile(r"\bseara\b|\bevening\b|\bвечер\w*"), EVENING),
    (re.compile(r"\bdimineat\w*|\bmorning\b|\bутр(?:о|ом|а)\b"), MORNING),
)

# Day-only markers meaning "every event day" (they imply ALL_DAY if no time is given).
_ALL_EVENT_DAYS_RE = re.compile(
    r"\bambele zile\b|\btoate zilele\b|\borice zi\b|\bfiecare zi\b|\bweekend\w*|\boricand\b"
    r"|\banytime\b|\bboth days\b|\ball days\b|\bevery ?day\b|\bany day\b|\bin ambele\b"
    r"|выходн\w*|в любое время|оба дня|все дни|каждый день|в любой день"
)

_UNKNOWN_RE = re.compile(
    r"\bdepinde\b|\binca nu stiu\b|\bnu stiu\b|\bnu sunt sigur\w*|\bpoate\b|\bnot sure\b"
    r"|\bmaybe\b|\btbd\b|\bunknown\b|\bне знаю\b|\bне уверен\w*|\bзависит\b|\?"
)

_NEGATION_RE = re.compile(
    r"(?<!\w)(?:nu pot|nu sunt disponibil\w*|fara|exceptand|except|cannot|can'?t|can not"
    r"|не могу|кроме|nu|not|не)(?!\w)([^;,]*)?"
)
_NEGATION_TAIL_STOP = re.compile(r"\s(?:dar|insa|but|но|а)\s")

_FILLER_WORDS = frozenset(
    {
        "doar", "numai", "si", "sau", "dar", "insa", "cam", "aprox", "aproximativ",
        "cca", "ora", "ore", "orele", "la", "de", "pe", "in", "cu", "deloc",
        "only", "just", "and", "or", "but", "around", "about", "approx", "at", "on", "the", "from", "to",
        "только", "и", "или", "но", "а", "в", "на", "с", "до", "после", "примерно", "около", "часов", "часа",
    }
)

_H = r"(\d{1,2})(?:(?:\s*[:.]\s*|\s*h\s*)(\d{2})|\s*h\b)?"
_RANGE_RES: tuple[re.Pattern[str], ...] = (
    re.compile(rf"\bde la\s+{_H}\s+(?:pana\s+)?la\s+{_H}"),
    re.compile(rf"\bintre\s+{_H}\s+si\s+{_H}"),
    re.compile(rf"\bfrom\s+{_H}\s+(?:to|till|until)\s+{_H}"),
    re.compile(rf"(?<!\w)с\s+{_H}\s+до\s+{_H}"),
    re.compile(rf"(?<![\d:.]){_H}\s*-\s*{_H}(?![\d:.])"),
)
_OPEN_START_RE = re.compile(rf"(?:\bdupa|\bafter|(?<!\w)после|\bde la|\bfrom|(?<!\w)с)\s+(?:ora\s+)?{_H}(?![\d:.])")
_OPEN_END_RE = re.compile(rf"(?:\bpana(?:\s+la)?|\buntil|\btill|\bbefore|\binainte de|(?<!\w)до)\s+(?:ora\s+)?{_H}(?![\d:.])")
_INVALID_CLOCK_RE = re.compile(r"\b(?:2[5-9]|[3-9]\d):\d{2}\b|\b\d{1,2}:[6-9]\d\b|\b24:(?:0[1-9]|[1-5]\d)\b")

_SEGMENT_SPLIT_RE = re.compile(r"[;,/]")
_CONJ_SPLIT_RE = re.compile(r"(\s+(?:si|and|и)\s+|\s*\+\s*)")


@dataclass
class _Segment:
    days: list[DayCode] = field(default_factory=list)
    windows: list[Window] = field(default_factory=list)
    remainder: str = ""
    had_invalid_time: bool = False


def _to_min(hours: str, minutes: Optional[str]) -> Optional[int]:
    h = int(hours)
    m = int(minutes) if minutes else 0
    if h > 24 or m > 59 or (h == 24 and m):
        return None
    return h * 60 + m


def _blank(text: str, start: int, end: int) -> str:
    return text[:start] + " " * (end - start) + text[end:]


def _extract_windows_with_remainder(text: str) -> tuple[list[Window], str, bool]:
    """Extract time windows (explicit ranges > open intervals > vocabulary).

    Returns ``(windows, leftover_text, had_invalid_time)``.
    """
    windows: list[Window] = []
    work = text
    had_invalid_time = False

    # 1) explicit ranges
    for regex in _RANGE_RES:
        for match in regex.finditer(work):
            start = _to_min(match.group(1), match.group(2))
            end = _to_min(match.group(3), match.group(4))
            work = _blank(work, *match.span())
            if start is None or end is None or end <= start:
                had_invalid_time = True
                continue
            windows.append((start, end))
    if _INVALID_CLOCK_RE.search(work):
        had_invalid_time = True
    if windows or had_invalid_time:
        return windows, work, had_invalid_time

    # 2) open intervals ("după ora 14", "până la 12")
    for match in _OPEN_START_RE.finditer(work):
        start = _to_min(match.group(1), match.group(2))
        if start is None or start >= EVENT_DAY_END:
            had_invalid_time = True
        else:
            windows.append((start, EVENT_DAY_END))
        work = _blank(work, *match.span())
    for match in _OPEN_END_RE.finditer(work):
        end = _to_min(match.group(1), match.group(2))
        if end is None or end <= EVENT_DAY_START:
            had_invalid_time = True
        else:
            windows.append((EVENT_DAY_START, end))
        work = _blank(work, *match.span())
    if _INVALID_CLOCK_RE.search(work):
        had_invalid_time = True
    if windows or had_invalid_time:
        return windows, work, had_invalid_time

    # 3) vocabulary windows
    for regex, window in _WINDOW_VOCAB:
        hit = False
        for match in regex.finditer(work):
            work = _blank(work, *match.span())
            hit = True
        if hit:
            windows.append(window)
    return windows, work, had_invalid_time


def _extract_windows(text: str) -> list[Window]:
    return _extract_windows_with_remainder(text)[0]


def _has_unknown_words(remainder: str) -> bool:
    for token in re.findall(r"[a-zа-яё]+", remainder):
        if len(token) >= 2 and token not in _FILLER_WORDS:
            return True
    return False


def _subtract_exclusions(
    slots: list[MinuteSlot], exclusions: dict[DayCode, list[Window]]
) -> list[MinuteSlot]:
    if not exclusions:
        return slots
    result: list[MinuteSlot] = []
    for day, slot_start, slot_end in slots:
        pieces: list[Window] = [(slot_start, slot_end)]
        for ex_start, ex_end in exclusions.get(day, ()):
            next_pieces: list[Window] = []
            for p_start, p_end in pieces:
                if ex_end <= p_start or ex_start >= p_end:
                    next_pieces.append((p_start, p_end))
                else:
                    if ex_start > p_start:
                        next_pieces.append((p_start, ex_start))
                    if ex_end < p_end:
                        next_pieces.append((ex_end, p_end))
            pieces = next_pieces
            if not pieces:
                break
        for p_start, p_end in pieces:
            result.append((day, p_start, p_end))
    return result


def _extract_days(text: str, event_days: tuple[DayCode, ...]) -> list[DayCode]:
    days: list[DayCode] = []
    for _, day in find_days(text):
        if day not in days:
            days.append(day)
    if _ALL_EVENT_DAYS_RE.search(text):
        for day in event_days:
            if day not in days:
                days.append(day)
    return days


def _merge_minute_slots(slots: list[MinuteSlot]) -> list[MinuteSlot]:
    """Merge overlapping / touching minute intervals per day and sort by (day, start, end)."""
    ordered = sorted(slots, key=lambda s: (day_order(s[0]), s[1], s[2]))
    merged: list[MinuteSlot] = []
    for day, start_min, end_min in ordered:
        if merged and merged[-1][0] == day and start_min <= merged[-1][2]:
            last_day, last_start, last_end = merged[-1]
            if end_min > last_end:
                merged[-1] = (last_day, last_start, end_min)
        else:
            merged.append((day, start_min, end_min))
    return merged


def merge_slots(slots: list[AvailabilitySlot]) -> list[AvailabilitySlot]:
    """Merge overlapping / touching intervals per day and sort by (day, start, end)."""
    minute_slots: list[MinuteSlot] = [
        (s.day, parse_time_to_min(s.start_time), parse_time_to_min(s.end_time))
        for s in slots
    ]
    return [
        AvailabilitySlot(
            day=day,
            start_time=format_minutes(start_min),
            end_time=format_minutes(end_min),
        )
        for day, start_min, end_min in _merge_minute_slots(minute_slots)
    ]


def _split_chunks(text: str, event_days: tuple[DayCode, ...]) -> list[str]:
    """Split on `;`, `,`, `/` and on conjunctions separating independent day+time clauses."""
    result: list[str] = []
    for chunk in _SEGMENT_SPLIT_RE.split(text):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = _CONJ_SPLIT_RE.split(chunk)
        acc = parts[0]
        for idx in range(1, len(parts), 2):
            sep, part = parts[idx], parts[idx + 1]
            if _extract_windows(acc) and _extract_days(part, event_days):
                if acc.strip():
                    result.append(acc.strip())
                acc = part
            else:
                acc = acc + sep + part
        if acc.strip():
            result.append(acc.strip())
    return result


def parse_availability(
    raw_text: Optional[str],
    event_days: tuple[DayCode, ...] = DEFAULT_EVENT_DAYS,
) -> tuple[AvailabilityStatus, list[AvailabilitySlot]]:
    """Parse free-text availability into ``(status, merged AvailabilitySlot list)``."""
    # 1) empty
    if raw_text is None or not raw_text.strip():
        return AvailabilityStatus.EMPTY, []

    event_days = tuple(event_days)
    # 2) pre-normalization
    text = normalize_text(raw_text)

    # 3) explicit uncertainty
    if _UNKNOWN_RE.search(text):
        return AvailabilityStatus.UNKNOWN, []

    # 4) day / window negation processed per comma/semicolon chunk.
    excluded_windows: dict[DayCode, list[Window]] = {}
    excluded_full_days: set[DayCode] = set()
    negated = False

    def record_exclusion(days: list[DayCode], windows: list[Window]) -> None:
        if windows:
            for d in days:
                excluded_windows.setdefault(d, []).extend(windows)
        else:
            for d in days:
                excluded_full_days.add(d)
                excluded_windows.setdefault(d, []).append((0, 1440))

    processed_chunks: list[str] = []
    for chunk_text in re.split(r"[;,]", text):
        work_chunk = chunk_text
        while True:
            match = _NEGATION_RE.search(work_chunk)
            if match is None:
                break
            negated = True
            tail = match.group(1) or ""
            stop = _NEGATION_TAIL_STOP.search(f" {tail} ")
            if stop:
                tail = tail[: max(stop.start() - 1, 0)]
            tail_days = [day for _, day in find_days(tail)]
            if tail_days:
                record_exclusion(tail_days, _extract_windows(tail))
                neg_end = match.start(1) + len(tail)
                work_chunk = _blank(work_chunk, match.start(), neg_end)
            else:
                before = work_chunk[: match.start()]
                before_days = [day for _, day in find_days(before)]
                if before_days:
                    record_exclusion(before_days, _extract_windows(before))
                    neg_end = match.start(1) + len(tail)
                    work_chunk = _blank(work_chunk, 0, neg_end)
                else:
                    return AvailabilityStatus.UNKNOWN, []
        processed_chunks.append(work_chunk)
    text = ", ".join(processed_chunks)

    default_days = [d for d in event_days if d not in excluded_full_days]

    # 5) split compound expressions into segments
    segments: list[_Segment] = []
    for chunk in _split_chunks(text, event_days):
        windows, remainder, had_invalid_time = _extract_windows_with_remainder(chunk)
        if had_invalid_time:
            return AvailabilityStatus.UNKNOWN, []
        segments.append(
            _Segment(
                days=_extract_days(chunk, event_days),
                windows=windows,
                remainder=remainder,
                had_invalid_time=had_invalid_time,
            )
        )

    # 6) resolve day/time context between neighboring segments
    raw_slots: list[MinuteSlot] = []
    last_days: Optional[list[DayCode]] = None

    def emit(days: list[DayCode], windows: list[Window]) -> None:
        for day in days:
            for start, end in windows:
                raw_slots.append((day, start, end))

    i = 0
    while i < len(segments):
        seg = segments[i]
        nxt = segments[i + 1] if i + 1 < len(segments) else None
        if seg.days and not seg.windows and nxt and nxt.windows and not nxt.days:
            emit(seg.days, nxt.windows)
            last_days = seg.days
            i += 2
            continue
        if seg.windows and not seg.days and nxt and nxt.days and not nxt.windows:
            emit(nxt.days, seg.windows)
            last_days = nxt.days
            i += 2
            continue
        if seg.days and seg.windows:
            emit(seg.days, seg.windows)
            last_days = seg.days
        elif seg.days:
            emit(seg.days, [ALL_DAY])
            last_days = seg.days
        elif seg.windows:
            if last_days and _has_unknown_words(seg.remainder):
                return AvailabilityStatus.UNKNOWN, []
            emit(last_days if last_days else default_days, seg.windows)
        i += 1

    if not raw_slots and negated:
        emit(default_days, [ALL_DAY])

    raw_slots = _subtract_exclusions(raw_slots, excluded_windows)
    if not raw_slots:
        return AvailabilityStatus.UNKNOWN, []

    # 7) event-day filtering
    in_event = [s for s in raw_slots if s[0] in event_days]
    if not in_event:
        return AvailabilityStatus.OUT_OF_EVENT, []

    merged = _merge_minute_slots(in_event)
    return AvailabilityStatus.PARSED, [
        AvailabilitySlot(
            day=day,
            start_time=format_minutes(start_min),
            end_time=format_minutes(end_min),
        )
        for day, start_min, end_min in merged
    ]
