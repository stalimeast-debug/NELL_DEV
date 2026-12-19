"""Representative in-memory M0 fixtures expressed using domain models.

Synthetic data — real data/*.csv files were not present in the repository.
Does not import the CSV parser so fixtures remain self-contained.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from app.config import DEFAULT_LATE_MINUTES
from app.domain.models import (
    Assignment,
    AvailabilitySlot,
    AvailabilityStatus,
    CheckinStatus,
    DayCode,
    Shift,
    Volunteer,
    VolunteerPII,
)

POST_NAMES: dict[str, str] = {
    "inregistrare": "Înregistrare",
    "logistica": "Logistică",
    "info_point": "Info-point",
    "demontare": "Demontare",
}

FIXED_CHECKIN_AT = datetime(2026, 12, 19, 17, 15, tzinfo=timezone.utc)

_FIXTURE_AVAILABILITY: dict[Optional[str], tuple[AvailabilityStatus, list[AvailabilitySlot]]] = {
    "ambele zile": (
        AvailabilityStatus.PARSED,
        [
            AvailabilitySlot(day=DayCode.SAT, start_time="08:00", end_time="22:00"),
            AvailabilitySlot(day=DayCode.SUN, start_time="08:00", end_time="22:00"),
        ],
    ),
    "sâmbătă": (
        AvailabilityStatus.PARSED,
        [AvailabilitySlot(day=DayCode.SAT, start_time="08:00", end_time="22:00")],
    ),
    "duminică": (
        AvailabilityStatus.PARSED,
        [AvailabilitySlot(day=DayCode.SUN, start_time="08:00", end_time="22:00")],
    ),
    "Saturday afternoon": (
        AvailabilityStatus.PARSED,
        [AvailabilitySlot(day=DayCode.SAT, start_time="13:00", end_time="22:00")],
    ),
    "duminică dimineața": (
        AvailabilityStatus.PARSED,
        [AvailabilitySlot(day=DayCode.SUN, start_time="08:00", end_time="13:00")],
    ),
    "depinde": (AvailabilityStatus.UNKNOWN, []),
    "vineri seara": (AvailabilityStatus.OUT_OF_EVENT, []),
    None: (AvailabilityStatus.EMPTY, []),
}


def _shift(
    shift_id: str,
    day: DayCode,
    start_time: str,
    end_time: str,
    post_key: str,
    min_volunteers: int,
    max_volunteers: int,
    duration_hours: float = 4.0,
) -> Shift:
    return Shift(
        id=shift_id,
        day=day,
        start_time=start_time,
        end_time=end_time,
        duration_hours=duration_hours,
        post_key=post_key,
        post_name=POST_NAMES[post_key],
        min_volunteers=min_volunteers,
        max_volunteers=max_volunteers,
    )


def _email_from_name(full_name: str) -> str:
    ascii_name = (
        full_name.lower()
        .replace("â", "a")
        .replace("ă", "a")
        .replace("î", "i")
        .replace("ș", "s")
        .replace("ț", "t")
    )
    return f"{'.'.join(ascii_name.split())}@gmail.com"


def _volunteer(
    index: int,
    full_name: str,
    availability_raw: Optional[str],
    preferred_post: Optional[str],
    age: int = 24,
    email: Optional[str] = "__auto__",
    all_emails: Optional[tuple[str, ...]] = None,
    phone: Optional[str] = "__auto__",
    merged_count: int = 1,
    notes: Optional[list[str]] = None,
) -> Volunteer:
    status, slots = _FIXTURE_AVAILABILITY[availability_raw]
    resolved_email = _email_from_name(full_name) if email == "__auto__" else email
    resolved_all_emails = (
        all_emails
        if all_emails is not None
        else ((resolved_email,) if resolved_email else ())
    )
    resolved_phone = f"+373691000{index:02d}" if phone == "__auto__" else phone
    return Volunteer(
        id=f"v_{index:03d}",
        full_name=full_name,
        availability_raw=availability_raw,
        availability_status=status,
        availability_slots=list(slots),
        preferred_post=preferred_post,
        merged_count=merged_count,
        notes=list(notes) if notes else [],
        pii=VolunteerPII(
            email=resolved_email,
            all_emails=resolved_all_emails,
            phone=resolved_phone,
            age=age,
        ),
    )


def _assignment(
    shift: Shift,
    volunteer_id: str,
    checkin_status: CheckinStatus = CheckinStatus.PENDING,
    late_minutes: int = 0,
) -> Assignment:
    if checkin_status == CheckinStatus.PRESENT:
        worked = shift.duration_hours
        applied_late = 0
        checked_at: Optional[datetime] = FIXED_CHECKIN_AT
    elif checkin_status == CheckinStatus.LATE:
        applied_late = late_minutes
        worked = max(0.0, round(shift.duration_hours - applied_late / 60.0, 2))
        checked_at = FIXED_CHECKIN_AT
    elif checkin_status == CheckinStatus.ABSENT:
        applied_late = 0
        worked = 0.0
        checked_at = FIXED_CHECKIN_AT
    else:
        applied_late = 0
        worked = 0.0
        checked_at = None

    return Assignment(
        shift_id=shift.id,
        volunteer_id=volunteer_id,
        checkin_status=checkin_status,
        late_minutes=applied_late,
        worked_hours=worked,
        checked_in_at=checked_at,
    )


def build_fixtures() -> tuple[list[Shift], list[Volunteer], list[Assignment]]:
    shifts = [
        _shift("T01", DayCode.SAT, "09:00", "13:00", "inregistrare", 6, 10),
        _shift("T02", DayCode.SAT, "09:00", "13:00", "logistica", 4, 8),
        _shift("T03", DayCode.SAT, "13:00", "17:00", "inregistrare", 4, 8),
        _shift("T04", DayCode.SAT, "13:00", "17:00", "info_point", 4, 6),
        _shift("T05", DayCode.SAT, "17:00", "21:00", "logistica", 4, 6),
        _shift("T06", DayCode.SAT, "09:00", "13:00", "info_point", 4, 6),
        _shift("T07", DayCode.SAT, "17:00", "21:00", "inregistrare", 5, 8),
        _shift("T08", DayCode.SUN, "09:00", "13:00", "inregistrare", 6, 10),
        _shift("T09", DayCode.SUN, "09:00", "13:00", "logistica", 4, 8),
        _shift("T10", DayCode.SUN, "13:00", "17:00", "info_point", 4, 6),
        _shift("T11", DayCode.SUN, "13:00", "17:00", "inregistrare", 5, 8),
        _shift("T12", DayCode.SUN, "09:00", "13:00", "info_point", 4, 6),
        _shift("T13", DayCode.SUN, "13:00", "17:00", "logistica", 8, 12),
        _shift("T14", DayCode.SUN, "17:00", "20:00", "demontare", 8, 12, duration_hours=3.0),
    ]

    volunteers = [
        _volunteer(1, "Gheorghe Railean", "ambele zile", "Înregistrare", age=28),
        _volunteer(
            2,
            "Eugen Cucu",
            "Saturday afternoon",
            "Info-point",
            age=16,
            email="eugen.cucu@gmail.com",
            all_emails=("eugen.cucu@gmail.com", "eugen.cucu2008@mail.md"),
            merged_count=2,
            notes=["acord părinte atașat", "am schimbat disponibilitatea"],
        ),
        _volunteer(3, "Ana Popescu", "sâmbătă", "Logistică", age=22),
        _volunteer(4, "Maria Ciobanu", "sâmbătă", "Înregistrare", age=25),
        _volunteer(5, "Ion Rusu", "sâmbătă", "Logistică", age=31),
        _volunteer(6, "Elena Botnaru", "ambele zile", "Info-point", age=20),
        _volunteer(7, "Victor Lungu", "ambele zile", "Logistică", age=29),
        _volunteer(8, "Cristina Moraru", "sâmbătă", "Info-point", age=19),
        _volunteer(9, "Andrei Ceban", "duminică", "Logistică", age=27),
        _volunteer(10, "Natalia Turcan", "duminică", "Înregistrare", age=23),
        _volunteer(11, "Dumitru Sârbu", "duminică", "Demontare", age=35),
        _volunteer(12, "Irina Grosu", "ambele zile", "Demontare", age=26),
        _volunteer(13, "Sergiu Melnic", "depinde", "Logistică", age=33),
        _volunteer(14, "Olga Rotari", "vineri seara", "Info-point", age=21),
        _volunteer(15, "Pavel Cojocaru", None, None, age=40),
        _volunteer(
            16,
            "Daniela Munteanu",
            "ambele zile",
            "Înregistrare",
            age=24,
            email=None,
            all_emails=(),
        ),
        _volunteer(
            17,
            "Alexandru Bivol",
            "sâmbătă",
            "Logistică",
            age=30,
            phone=None,
        ),
        _volunteer(18, "Tatiana Railean", "duminică", None, age=28),
        _volunteer(19, "Mihai Ursu", "duminică dimineața", "Info-point", age=18),
        _volunteer(20, "Valentina Gutu", "ambele zile", "Logistică", age=32),
    ]

    shifts_by_id = {s.id: s for s in shifts}
    specs: list[tuple[str, str, CheckinStatus, int]] = [
        # T05: full (6/6) with all 4 checkin statuses
        ("T05", "v_001", CheckinStatus.PRESENT, 0),
        ("T05", "v_002", CheckinStatus.LATE, DEFAULT_LATE_MINUTES),
        ("T05", "v_003", CheckinStatus.PRESENT, 0),
        ("T05", "v_004", CheckinStatus.ABSENT, 0),
        ("T05", "v_005", CheckinStatus.PRESENT, 0),
        ("T05", "v_007", CheckinStatus.PENDING, 0),
        # T03: covered (5/4..8)
        ("T03", "v_006", CheckinStatus.PENDING, 0),
        ("T03", "v_008", CheckinStatus.PENDING, 0),
        ("T03", "v_017", CheckinStatus.PENDING, 0),
        ("T03", "v_020", CheckinStatus.PENDING, 0),
        ("T03", "v_012", CheckinStatus.PENDING, 0),
        # T01: uncovered (2/6..10)
        ("T01", "v_016", CheckinStatus.PENDING, 0),
        ("T01", "v_004", CheckinStatus.PENDING, 0),
        # T02: covered (4/4..8)
        ("T02", "v_005", CheckinStatus.PENDING, 0),
        ("T02", "v_007", CheckinStatus.PENDING, 0),
        ("T02", "v_017", CheckinStatus.PENDING, 0),
        ("T02", "v_020", CheckinStatus.PENDING, 0),
        # T08: uncovered (3/6..10)
        ("T08", "v_001", CheckinStatus.PENDING, 0),
        ("T08", "v_010", CheckinStatus.PENDING, 0),
        ("T08", "v_018", CheckinStatus.PENDING, 0),
        # T09: covered (4/4..8)
        ("T09", "v_009", CheckinStatus.PENDING, 0),
        ("T09", "v_006", CheckinStatus.PENDING, 0),
        ("T09", "v_012", CheckinStatus.PENDING, 0),
        ("T09", "v_020", CheckinStatus.PENDING, 0),
        # T14: uncovered (2/8..12)
        ("T14", "v_011", CheckinStatus.PENDING, 0),
        ("T14", "v_012", CheckinStatus.PENDING, 0),
    ]
    assignments = [
        _assignment(shifts_by_id[sid], vid, status, late)
        for sid, vid, status, late in specs
    ]

    return shifts, volunteers, assignments
