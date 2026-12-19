"""Domain enums, entities, and inter-module DTOs.

Strictly standard library only — zero imports from FastAPI, Pydantic, or SQLite.
Frozen after M0.2.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class DayCode(str, Enum):
    MON = "mon"
    TUE = "tue"
    WED = "wed"
    THU = "thu"
    FRI = "fri"
    SAT = "sat"
    SUN = "sun"


_DAY_ORDER: dict[DayCode, int] = {day: idx for idx, day in enumerate(DayCode)}

DAY_LABELS: dict[DayCode, str] = {
    DayCode.MON: "Luni",
    DayCode.TUE: "Marți",
    DayCode.WED: "Miercuri",
    DayCode.THU: "Joi",
    DayCode.FRI: "Vineri",
    DayCode.SAT: "Sâmbătă",
    DayCode.SUN: "Duminică",
}


def day_order(day: DayCode) -> int:
    """Return weekday ordering index (mon=0 .. sun=6)."""
    return _DAY_ORDER[day]


class AvailabilityStatus(str, Enum):
    PARSED = "valid"
    UNKNOWN = "unknown"
    OUT_OF_EVENT = "out_of_event"
    EMPTY = "empty"


class CheckinStatus(str, Enum):
    PENDING = "pending"
    PRESENT = "present"
    LATE = "late"
    ABSENT = "absent"


class CoverageStatus(str, Enum):
    UNCOVERED = "uncovered"
    COVERED = "covered"
    FULL = "full"


class Role(str, Enum):
    ADMIN = "admin"
    ORGANIZER = "organizer"
    COORDINATOR = "coordinator"
    VOLUNTEER = "volunteer"


@dataclass(frozen=True, slots=True)
class Shift:
    id: str
    day: DayCode
    start_time: str
    end_time: str
    duration_hours: float
    post_key: str
    post_name: str
    min_volunteers: int
    max_volunteers: int

    def overlaps(self, other: Shift) -> bool:
        """Return True if two shifts overlap in time (touching endpoints do not overlap)."""
        return (
            self.day == other.day
            and self.start_time < other.end_time
            and other.start_time < self.end_time
        )


@dataclass(frozen=True, slots=True)
class AvailabilitySlot:
    day: DayCode
    start_time: str
    end_time: str

    def covers(self, shift: Shift) -> bool:
        """Return True if this slot completely contains the shift window."""
        return (
            self.day == shift.day
            and self.start_time <= shift.start_time
            and self.end_time >= shift.end_time
        )


@dataclass(frozen=True, slots=True)
class VolunteerPII:
    email: Optional[str] = None
    all_emails: tuple[str, ...] = ()
    phone: Optional[str] = None
    age: Optional[int] = None


@dataclass(slots=True)
class Volunteer:
    id: str
    full_name: str
    availability_raw: Optional[str]
    availability_status: AvailabilityStatus
    availability_slots: list[AvailabilitySlot] = field(default_factory=list)
    preferred_post: Optional[str] = None
    merged_count: int = 1
    notes: list[str] = field(default_factory=list)
    pii: Optional[VolunteerPII] = None

    def is_available_for(self, shift: Shift) -> bool:
        """Return True if at least one availability slot covers the given shift."""
        return any(slot.covers(shift) for slot in self.availability_slots)


@dataclass(slots=True)
class Assignment:
    shift_id: str
    volunteer_id: str
    checkin_status: CheckinStatus = CheckinStatus.PENDING
    late_minutes: int = 0
    worked_hours: float = 0.0
    checked_in_at: Optional[datetime] = None


@dataclass(frozen=True, slots=True)
class ImportWarning:
    source: str
    row_number: Optional[int]
    code: str
    message: str


@dataclass(slots=True)
class ImportReport:
    shifts_count: int
    raw_volunteer_rows: int
    unique_volunteers: int
    merged_duplicate_groups: int
    duplicate_rows_removed: int
    availability_breakdown: dict[AvailabilityStatus, int]
    warnings: list[ImportWarning] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class CoverageInfo:
    assigned_count: int
    coverage_status: CoverageStatus
    is_uncovered: bool
    coverage_percent: int


@dataclass(frozen=True, slots=True)
class UserContext:
    id: str
    display_name: str
    role: Role
    volunteer_id: Optional[str] = None
    account_id: Optional[str] = None


# Inter-module DTOs


@dataclass(frozen=True, slots=True)
class ShiftsParseResult:
    shifts: list[Shift]
    event_days: tuple[DayCode, ...]
    warnings: list[ImportWarning]


@dataclass(frozen=True, slots=True)
class VolunteersParseResult:
    volunteers: list[Volunteer]
    raw_rows: int
    merged_duplicate_groups: int
    duplicate_rows_removed: int
    availability_breakdown: dict[AvailabilityStatus, int]
    warnings: list[ImportWarning]


@dataclass(frozen=True, slots=True)
class ShiftsImportResult:
    shifts_count: int
    event_days: tuple[DayCode, ...]
    warnings: list[ImportWarning]


@dataclass(frozen=True, slots=True)
class CandidateInfo:
    id: str
    full_name: str
    preferred_post: Optional[str]
    matches_preferred_post: bool
    current_shifts_count: int


@dataclass(frozen=True, slots=True)
class AssignmentMutationResult:
    assignment: Assignment
    volunteer_full_name: str
    shift_coverage: CoverageInfo


@dataclass(frozen=True, slots=True)
class AutoAssignSummary:
    assigned_total: int
    uncovered_shifts_count: int
    uncovered_shift_ids: list[str]
    unassigned_volunteers_count: int


@dataclass(frozen=True, slots=True)
class CheckinResult:
    assignment: Assignment
    volunteer_full_name: str
    volunteer_total_worked_hours: float
    event_total_worked_hours: float
