"""String, contact, date, and time normalization helpers for CSV parsing.

Strictly standard library only.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from typing import Optional

from app.domain.models import DayCode

__all__ = [
    "format_minutes",
    "strip_accents",
    "clean_spaces",
    "make_key",
    "normalize_text",
    "normalize_email",
    "normalize_phone",
    "choose_best_name",
    "smart_title",
    "parse_time_to_min",
    "parse_time_range",
    "parse_timestamp",
    "parse_int",
    "DAY_PATTERNS",
    "find_days",
    "parse_day",
]

# Explicit Romanian mapping (both comma-below and legacy cedilla forms).
_RO_TRANSLATION = str.maketrans(
    {
        "ș": "s", "ş": "s", "Ș": "S", "Ş": "S",
        "ț": "t", "ţ": "t", "Ț": "T", "Ţ": "T",
        "ă": "a", "Ă": "A",
        "â": "a", "Â": "A",
        "î": "i", "Î": "I",
    }
)

_DASHES = re.compile(r"[\u2010\u2011\u2012\u2013\u2014\u2015\u2212]")


def format_minutes(total: int) -> str:
    """480 -> '08:00', 1440 -> '24:00'."""
    hours, minutes = divmod(int(total), 60)
    return f"{hours:02d}:{minutes:02d}"


def _is_latin(ch: str) -> bool:
    code = ord(ch)
    return code < 0x0250 or 0x1E00 <= code < 0x1F00


def strip_accents(text: str) -> str:
    """Remove Latin diacritics, keep non-Latin scripts (e.g. Cyrillic ``й``) intact.

    ``"Înregistrare" -> "Inregistrare"``, ``"sâmbătă" -> "sambata"``.
    """
    if not text:
        return ""
    text = text.translate(_RO_TRANSLATION)
    decomposed = unicodedata.normalize("NFKD", text)
    out: list[str] = []
    for ch in decomposed:
        if unicodedata.combining(ch) and out and _is_latin(out[-1]):
            continue
        out.append(ch)
    return unicodedata.normalize("NFC", "".join(out))


def clean_spaces(text: Optional[str]) -> str:
    """Collapse internal whitespace and strip the edges."""
    if not text:
        return ""
    return " ".join(text.split())


def make_key(text: Optional[str]) -> str:
    """Build a lookup key: no diacritics, lowercase, single spaces, hyphens kept.

    ``"Înregistrare" -> "inregistrare"``, ``"Info-point" -> "info-point"``.
    """
    return clean_spaces(strip_accents(text or "")).lower()


def normalize_text(text: Optional[str]) -> str:
    """Pre-normalization used by the availability parser.

    Lowercase, unify dashes, collapse spaces, strip Latin diacritics, keep Cyrillic.
    """
    if not text:
        return ""
    text = _DASHES.sub("-", text.lower())
    text = text.replace("ё", "е")
    return clean_spaces(strip_accents(text))


def normalize_email(raw: Optional[str]) -> Optional[str]:
    if raw is None:
        return None
    value = raw.strip().lower()
    return value or None


def normalize_phone(raw: Optional[str]) -> Optional[str]:
    """Normalize to E.164 with Moldovan defaults (+373XXXXXXXX)."""
    if raw is None:
        return None
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return None
    if digits.startswith("373") and len(digits) == 11:
        return f"+{digits}"
    if digits.startswith("0") and len(digits) == 9:
        return f"+373{digits[1:]}"
    if len(digits) == 8:
        return f"+373{digits}"
    return f"+{digits}"


def smart_title(name: str) -> str:
    """Title-case every word and every hyphen-separated part: 'ANA-MARIA POP' -> 'Ana-Maria Pop'."""
    words = []
    for word in clean_spaces(name).split(" "):
        parts = [p[:1].upper() + p[1:].lower() if p else p for p in word.split("-")]
        words.append("-".join(parts))
    return " ".join(words)


def _is_mixed_case(name: str) -> bool:
    return not name.isupper() and not name.islower()


def choose_best_name(names: list[str]) -> str:
    """Pick the best display name from the chronological list of variants.

    Prefers the most recent mixed-case variant ("Victoria Bivol" over "VICTORIA BIVOL");
    if every variant is single-case, the most recent one is title-cased.
    """
    cleaned = [clean_spaces(n) for n in names if n and clean_spaces(n)]
    if not cleaned:
        return ""
    mixed = [n for n in cleaned if _is_mixed_case(n)]
    if mixed:
        return mixed[-1]
    return smart_title(cleaned[-1])


_TIME_RE = re.compile(r"^\s*(\d{1,2})(?:\s*[:.h]\s*(\d{2}))?\s*$")
_TIME_RANGE_RE = re.compile(r"(\d{1,2}(?::\d{2})?)\s*-\s*(\d{1,2}(?::\d{2})?)")


def parse_time_to_min(hhmm: str) -> int:
    """'8:00' / '08:00' / '23:00' / '24:00' -> minutes since midnight. Raises ValueError."""
    if hhmm is None:
        raise ValueError("empty time")
    match = _TIME_RE.match(hhmm)
    if not match:
        raise ValueError(f"invalid time: {hhmm!r}")
    hours = int(match.group(1))
    minutes = int(match.group(2) or 0)
    if minutes > 59 or hours > 24 or (hours == 24 and minutes != 0):
        raise ValueError(f"invalid time: {hhmm!r}")
    return hours * 60 + minutes


def parse_time_range(raw: str) -> Optional[tuple[int, int]]:
    """Parse a shift interval like '09:00-13:00' or '9-13' into (start_min, end_min)."""
    if not raw:
        return None
    normalized = _DASHES.sub("-", raw.strip())
    match = _TIME_RANGE_RE.search(normalized)
    if not match:
        return None
    try:
        start_min = parse_time_to_min(match.group(1))
        end_min = parse_time_to_min(match.group(2))
    except ValueError:
        return None
    return (start_min, end_min)


_TS_FORMATS = (
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d %H:%M:%S",
    "%d.%m.%Y %H:%M",
    "%d.%m.%Y %H:%M:%S",
)


def parse_timestamp(raw: Optional[str]) -> Optional[datetime]:
    """Parse a form timestamp; never raises, returns None on failure."""
    if raw is None:
        return None
    value = raw.strip()
    if not value:
        return None
    for fmt in _TS_FORMATS:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def parse_int(raw: Optional[str]) -> Optional[int]:
    """Strict integer parse ('27' -> 27, '27.0' -> 27, 'abc' -> None)."""
    if raw is None:
        return None
    value = raw.strip()
    if not value:
        return None
    if re.fullmatch(r"[+-]?\d+", value):
        return int(value)
    if re.fullmatch(r"[+-]?\d+\.0+", value):
        return int(float(value))
    return None


# --- Day vocabulary (applied to text produced by ``normalize_text``) ----------------

DAY_PATTERNS: dict[DayCode, tuple[str, ...]] = {
    DayCode.MON: (r"\bluni\b", r"\bmon(?:day)?\b", r"понедельник\w*", r"\bпн\b\.?"),
    DayCode.TUE: (r"\bmarti\b", r"\btue(?:s|sday)?\b", r"вторник\w*", r"\bвт\b\.?"),
    DayCode.WED: (r"\bmiercuri\b", r"\bwed(?:nesday)?\b", r"\bсред[ауы]\b", r"\bср\b\.?"),
    DayCode.THU: (r"\bjoi\b", r"\bthu(?:rs|rsday)?\b", r"четверг\w*", r"\bчт\b\.?"),
    DayCode.FRI: (
        r"\bvineri\b", r"\bvin\b\.?", r"\bfri(?:day)?\b", r"пятниц\w*", r"\bпятн?\b\.?", r"\bпт\b\.?",
    ),
    DayCode.SAT: (
        r"\bsambata\b", r"\bsimbata\b", r"\bsambta\b", r"\bsamb\b\.?", r"\bsimb\b\.?",
        r"\bsat(?:urday)?\b", r"суббот\w*", r"\bсуб\b\.?", r"\bсб\b\.?",
    ),
    DayCode.SUN: (
        r"\bduminica\b", r"\bduminca\b", r"\bdum\b\.?",
        r"\bsun(?:day)?\b", r"воскресень\w*", r"\bвоскр\b\.?", r"\bвскр?\b\.?", r"\bвс\b\.?",
    ),
}

_DAY_REGEXES: dict[DayCode, re.Pattern[str]] = {
    day: re.compile("|".join(f"(?:{p})" for p in patterns))
    for day, patterns in DAY_PATTERNS.items()
}


def find_days(normalized: str) -> list[tuple[int, DayCode]]:
    """Return (position, day) for every day mention, ordered by position."""
    found: list[tuple[int, DayCode]] = []
    for day, regex in _DAY_REGEXES.items():
        for match in regex.finditer(normalized):
            found.append((match.start(), day))
    found.sort(key=lambda item: item[0])
    return found


def parse_day(raw: Optional[str]) -> Optional[DayCode]:
    """Map a day label (RO/EN/RU, any case, with/without diacritics) to DayCode."""
    text = normalize_text(raw)
    if not text:
        return None
    for member in DayCode:
        if text == member.value:
            return member
    days = {day for _, day in find_days(text)}
    if len(days) == 1:
        return days.pop()
    return None
