"""Comprehensive BE-3 tests for SQLiteRepository (StoragePort parity, persistence,
PII search isolation, transaction rollback, concurrency, and full-service E2E).
"""

from __future__ import annotations

import ast
import concurrent.futures
import inspect
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, get_type_hints

import pytest

from app.domain.models import (
    Assignment,
    AvailabilitySlot,
    AvailabilityStatus,
    CheckinStatus,
    DayCode,
    Role,
    Shift,
    UserContext,
    Volunteer,
    VolunteerPII,
)
from app.repositories.in_memory_repo import InMemoryRepository
from app.repositories.port import StoragePort
from app.repositories.sqlite_repo import SQLiteRepository
from app.services.checkin import CheckinService
from app.services.import_service import ImportService
from app.services.parser.csv_parser import CsvParser
from app.services.schedule_view import ScheduleViewService
from app.services.scheduler import SchedulerService
from app.services.security import SecurityService

EXPECTED_STORAGE_PORT_METHODS = (
    "replace_shifts",
    "list_shifts",
    "get_shift",
    "get_event_days",
    "replace_volunteers",
    "list_volunteers",
    "get_volunteer",
    "list_assignments",
    "get_assignment",
    "upsert_assignment",
    "replace_assignments",
    "delete_assignment",
    "save_session",
    "get_session",
    "delete_session",
)


# ---------------------------------------------------------------------------
# 1. StoragePort signature contract & schema / PRAGMA / dependency checks
# ---------------------------------------------------------------------------


def test_sqlite_repository_matches_storage_port_signatures_exactly() -> None:
    protocol_methods = [
        name
        for name, value in StoragePort.__dict__.items()
        if not name.startswith("_") and callable(value)
    ]
    assert len(protocol_methods) == 15
    assert set(protocol_methods) == set(EXPECTED_STORAGE_PORT_METHODS)

    for method_name in protocol_methods:
        assert hasattr(SQLiteRepository, method_name), f"Missing method: {method_name}"
        proto_fn = getattr(StoragePort, method_name)
        impl_fn = getattr(SQLiteRepository, method_name)

        proto_sig = inspect.signature(proto_fn)
        impl_sig = inspect.signature(impl_fn)
        assert impl_sig == proto_sig, (
            f"Signature mismatch for {method_name}: expected {proto_sig}, got {impl_sig}"
        )

        # Also compare resolved runtime type hints across both modules.
        assert get_type_hints(impl_fn) == get_type_hints(proto_fn), (
            f"Type hints mismatch for {method_name}"
        )

    init_sig = inspect.signature(SQLiteRepository.__init__)
    assert "db_path" in init_sig.parameters
    assert init_sig.parameters["db_path"].default == ":memory:"
    assert "seed_fixtures_if_empty" in init_sig.parameters
    assert (
        init_sig.parameters["seed_fixtures_if_empty"].kind
        == inspect.Parameter.KEYWORD_ONLY
    )
    assert init_sig.parameters["seed_fixtures_if_empty"].default is False


def test_schema_tables_indexes_pragmas_and_stdlib_purity(tmp_path: Path) -> None:
    db_file = tmp_path / "subdir" / "schema_check.db"
    with SQLiteRepository(db_file) as repo:
        assert db_file.exists()

        tables = {
            row[0]
            for row in repo._conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        assert {
            "shifts",
            "volunteers",
            "availability_slots",
            "assignments",
            "sessions",
        }.issubset(tables)

        indexes = {
            row[0]
            for row in repo._conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index'"
            ).fetchall()
        }
        assert {
            "idx_shifts_day_post",
            "idx_volunteers_status",
            "idx_volunteers_name_norm",
            "idx_slots_volunteer",
            "idx_slots_day",
            "idx_assignments_volunteer",
        }.issubset(indexes)

        assert repo._conn.execute("PRAGMA foreign_keys;").fetchone()[0] == 1
        assert repo._conn.execute("PRAGMA busy_timeout;").fetchone()[0] == 5000
        assert (
            str(repo._conn.execute("PRAGMA journal_mode;").fetchone()[0]).lower()
            == "wal"
        )

    # Double close must be safely idempotent.
    repo.close()

    # AST dependency purity check for sqlite_repo.py
    repo_path = (
        Path(__file__).resolve().parent.parent / "app" / "repositories" / "sqlite_repo.py"
    )
    tree = ast.parse(repo_path.read_text(encoding="utf-8"), filename=str(repo_path))
    forbidden_roots = {
        "sqlalchemy",
        "alembic",
        "aiosqlite",
        "fastapi",
        "starlette",
        "pydantic",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".", 1)[0] not in forbidden_roots
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".", 1)[0] not in forbidden_roots


# ---------------------------------------------------------------------------
# 2. Parameterized behavioral parity: InMemoryRepository vs SQLiteRepository
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("sqlite_mode", ["memory", "file"])
def test_parity_with_in_memory_repository(tmp_path: Path, sqlite_mode: str) -> None:
    mem = InMemoryRepository()
    db_path: str | Path = ":memory:" if sqlite_mode == "memory" else tmp_path / "parity.db"

    with SQLiteRepository(db_path, seed_fixtures_if_empty=True) as sql:
        # Initial fixture state must match bit-for-bit.
        assert sql.list_shifts() == mem.list_shifts()
        assert sql.get_event_days() == mem.get_event_days()
        assert sql.list_volunteers() == mem.list_volunteers()
        assert sql.list_assignments() == mem.list_assignments()

        # Shift filtering and lookups.
        for day in (None, DayCode.MON, DayCode.SAT, DayCode.SUN):
            for post_key in (None, "inregistrare", "logistica", "nonexistent"):
                assert sql.list_shifts(day=day, post_key=post_key) == mem.list_shifts(
                    day=day, post_key=post_key
                )
        for sid in ("T01", "T05", "T14", "T99"):
            assert sql.get_shift(sid) == mem.get_shift(sid)

        # Volunteer filtering, search, diacritics, and lookups.
        for search in (None, "", "   ", "sarbu", "Sârbu", "+373", "eugen.cucu2008", "railean"):
            for inc_pii in (False, True):
                for status in (
                    None,
                    AvailabilityStatus.PARSED,
                    AvailabilityStatus.UNKNOWN,
                    AvailabilityStatus.OUT_OF_EVENT,
                    AvailabilityStatus.EMPTY,
                ):
                    for day in (None, DayCode.SAT, DayCode.SUN, DayCode.FRI):
                        assert sql.list_volunteers(
                            search=search,
                            include_pii_in_search=inc_pii,
                            availability_status=status,
                            day=day,
                        ) == mem.list_volunteers(
                            search=search,
                            include_pii_in_search=inc_pii,
                            availability_status=status,
                            day=day,
                        )
        for vid in ("v_001", "v_002", "v_016", "v_999"):
            assert sql.get_volunteer(vid) == mem.get_volunteer(vid)

        # Assignment lookups, upsert (insert + update preserving order), delete, replace.
        for sid in (None, "T05", "T03", "T99"):
            for vid in (None, "v_001", "v_012", "v_999"):
                assert sql.list_assignments(
                    shift_id=sid, volunteer_id=vid
                ) == mem.list_assignments(shift_id=sid, volunteer_id=vid)

        assert sql.get_assignment("T05", "v_002") == mem.get_assignment("T05", "v_002")
        assert sql.get_assignment("T05", "v_999") == mem.get_assignment("T05", "v_999")

        updated = Assignment(
            shift_id="T05",
            volunteer_id="v_002",
            checkin_status=CheckinStatus.PRESENT,
            late_minutes=0,
            worked_hours=4.0,
            checked_in_at=datetime(2026, 12, 19, 18, 0, tzinfo=timezone.utc),
        )
        added = Assignment(
            shift_id="T01",
            volunteer_id="v_008",
            checkin_status=CheckinStatus.PENDING,
            late_minutes=0,
            worked_hours=0.0,
            checked_in_at=None,
        )
        for repo in (mem, sql):
            repo.upsert_assignment(updated)
            repo.upsert_assignment(added)
        assert sql.list_assignments() == mem.list_assignments()
        assert sql.list_assignments(shift_id="T05") == mem.list_assignments(shift_id="T05")

        assert sql.delete_assignment("T01", "v_008") == mem.delete_assignment("T01", "v_008")
        assert sql.delete_assignment("T01", "v_008") == mem.delete_assignment("T01", "v_008")
        assert sql.list_assignments() == mem.list_assignments()

        # replace_shifts updating existing shifts + adding a weekday shift MUST preserve
        # valid existing assignments (must NOT wipe them via ON DELETE CASCADE).
        updated_shifts = mem.list_shifts()
        updated_shifts[0] = Shift(
            id=updated_shifts[0].id,
            day=updated_shifts[0].day,
            start_time=updated_shifts[0].start_time,
            end_time=updated_shifts[0].end_time,
            duration_hours=updated_shifts[0].duration_hours,
            post_key=updated_shifts[0].post_key,
            post_name="Înregistrare Actualizat",
            min_volunteers=5,
            max_volunteers=10,
        )
        mon_shift = Shift(
            id="T00",
            day=DayCode.MON,
            start_time="08:00",
            end_time="12:00",
            duration_hours=4.0,
            post_key="info_point",
            post_name="Info-point",
            min_volunteers=2,
            max_volunteers=4,
        )
        wed_shift = Shift(
            id="T99W",
            day=DayCode.WED,
            start_time="10:00",
            end_time="14:00",
            duration_hours=4.0,
            post_key="logistica",
            post_name="Logistică",
            min_volunteers=2,
            max_volunteers=4,
        )
        new_shifts = [wed_shift, *updated_shifts, mon_shift]
        for repo in (mem, sql):
            repo.replace_shifts(new_shifts)
        assert sql.list_shifts() == mem.list_shifts()
        assert sql.get_event_days() == mem.get_event_days()
        assert sql.get_event_days() == (DayCode.MON, DayCode.WED, DayCode.SAT, DayCode.SUN)
        assert sql.list_assignments() == mem.list_assignments()

        # replace_volunteers updating existing volunteers + adding multi-slot & pii=None
        # volunteer MUST preserve valid existing assignments.
        updated_vols = mem.list_volunteers()
        updated_vols[0].notes.append("notă nouă")
        multi_slot_vol = Volunteer(
            id="v_021",
            full_name="Ioana Călin",
            availability_raw="sâmbătă dimineață și seară",
            availability_status=AvailabilityStatus.PARSED,
            availability_slots=[
                AvailabilitySlot(DayCode.SAT, "08:00", "12:00"),
                AvailabilitySlot(DayCode.SAT, "16:00", "20:00"),
            ],
            preferred_post="Info-point",
            merged_count=1,
            notes=[],
            pii=None,
        )
        empty_pii_vol = Volunteer(
            id="v_022",
            full_name="Radu Mărginean",
            availability_raw=None,
            availability_status=AvailabilityStatus.EMPTY,
            availability_slots=[],
            preferred_post=None,
            merged_count=1,
            notes=[],
            pii=VolunteerPII(),
        )
        for repo in (mem, sql):
            repo.replace_volunteers([*updated_vols, multi_slot_vol, empty_pii_vol])
        assert sql.list_volunteers() == mem.list_volunteers()
        assert sql.list_volunteers(day=DayCode.SAT) == mem.list_volunteers(day=DayCode.SAT)
        assert sql.get_volunteer("v_021") == mem.get_volunteer("v_021")
        assert sql.get_volunteer("v_021").pii is None  # type: ignore[union-attr]
        assert sql.get_volunteer("v_022") == mem.get_volunteer("v_022")
        assert sql.get_volunteer("v_022").pii == VolunteerPII()  # type: ignore[union-attr]
        assert sql.list_assignments() == mem.list_assignments()

        # replace_assignments parity.
        subset = mem.list_assignments()[:3]
        for repo in (mem, sql):
            repo.replace_assignments(subset)
        assert sql.list_assignments() == mem.list_assignments()

        # Sessions parity + survival across reset_to_fixtures().
        org_ctx = UserContext("organizer", "Event Organizer", Role.ORGANIZER, None)
        vol_ctx = UserContext("volunteer", "Gheorghe Railean", Role.VOLUNTEER, "v_001")
        for repo in (mem, sql):
            repo.save_session("tok-1", org_ctx)
            repo.save_session("tok-2", vol_ctx)
        assert sql.get_session("tok-1") == mem.get_session("tok-1")
        assert sql.get_session("tok-2") == mem.get_session("tok-2")
        assert sql.get_session("missing") == mem.get_session("missing")

        # Overwrite existing session token.
        updated_ctx = UserContext("coordinator", "Shift Coordinator", Role.COORDINATOR, None)
        for repo in (mem, sql):
            repo.save_session("tok-1", updated_ctx)
        assert sql.get_session("tok-1") == mem.get_session("tok-1")

        # Delete existing and missing session tokens (idempotent).
        for repo in (mem, sql):
            repo.delete_session("tok-2")
            repo.delete_session("never-existed")
        assert sql.get_session("tok-2") == mem.get_session("tok-2")

        # reset_to_fixtures restores fixtures and preserves active sessions!
        for repo in (mem, sql):
            repo.reset_to_fixtures()
        assert sql.list_shifts() == mem.list_shifts()
        assert sql.list_volunteers() == mem.list_volunteers()
        assert sql.list_assignments() == mem.list_assignments()
        assert sql.get_session("tok-1") == mem.get_session("tok-1") == updated_ctx


def test_sqlite_repository_returns_defensive_copies() -> None:
    with SQLiteRepository(":memory:", seed_fixtures_if_empty=True) as repo:
        vol = repo.get_volunteer("v_002")
        assert vol is not None
        orig_name = vol.full_name
        orig_notes = list(vol.notes)
        orig_slots = list(vol.availability_slots)

        vol.full_name = "MUTATED"
        vol.notes.append("TAMPERED")
        vol.availability_slots.clear()

        reloaded = repo.get_volunteer("v_002")
        assert reloaded is not None
        assert reloaded.full_name == orig_name
        assert reloaded.notes == orig_notes
        assert reloaded.availability_slots == orig_slots

        assignments = repo.list_assignments(shift_id="T05")
        orig_hours = assignments[0].worked_hours
        assignments[0].worked_hours = 999.0
        assert repo.list_assignments(shift_id="T05")[0].worked_hours == orig_hours


# ---------------------------------------------------------------------------
# 3. Disk persistence across restart
# ---------------------------------------------------------------------------


def test_disk_persistence_across_restart_and_no_reseed_overwrite(tmp_path: Path) -> None:
    db_file = tmp_path / "persisted" / "event.db"
    utc_ts = datetime(2026, 12, 19, 17, 15, 30, 123456, tzinfo=timezone.utc)
    offset_ts = datetime(2026, 12, 20, 10, 5, 0, tzinfo=timezone(timedelta(hours=2)))

    shifts = [
        Shift("S_FRI", DayCode.FRI, "18:00", "22:00", 4.0, "setup", "Setup", 2, 4),
        Shift("S_SAT", DayCode.SAT, "09:00", "13:00", 4.0, "info_point", "Info-point", 3, 6),
    ]
    volunteers = [
        Volunteer(
            id="v_100",
            full_name="Ana Țîbuleac",
            availability_raw="vineri și sâmbătă",
            availability_status=AvailabilityStatus.PARSED,
            availability_slots=[
                AvailabilitySlot(DayCode.FRI, "17:00", "23:00"),
                AvailabilitySlot(DayCode.SAT, "08:00", "14:00"),
            ],
            preferred_post="Info-point",
            merged_count=3,
            notes=["prima notă", "a doua notă cu diacritice: șțâăî"],
            pii=VolunteerPII(
                email="ana.tibuleac@gmail.com",
                all_emails=("ana.tibuleac@gmail.com", "ana.backup@mail.md", "ana@ngo.org"),
                phone="+37369123456",
                age=24,
            ),
        ),
        Volunteer(
            id="v_101",
            full_name="Ștefan Stratan",
            availability_raw="sâmbătă",
            availability_status=AvailabilityStatus.PARSED,
            availability_slots=[AvailabilitySlot(DayCode.SAT, "08:00", "20:00")],
            preferred_post=None,
            merged_count=1,
            notes=[],
            pii=None,
        ),
    ]
    assignments = [
        Assignment(
            shift_id="S_FRI",
            volunteer_id="v_100",
            checkin_status=CheckinStatus.PRESENT,
            late_minutes=0,
            worked_hours=4.0,
            checked_in_at=utc_ts,
        ),
        Assignment(
            shift_id="S_SAT",
            volunteer_id="v_100",
            checkin_status=CheckinStatus.LATE,
            late_minutes=15,
            worked_hours=3.75,
            checked_in_at=offset_ts,
        ),
        Assignment(
            shift_id="S_SAT",
            volunteer_id="v_101",
            checkin_status=CheckinStatus.PENDING,
            late_minutes=0,
            worked_hours=0.0,
            checked_in_at=None,
        ),
    ]
    session_user = UserContext(
        id="organizer",
        display_name="Event Organizer",
        role=Role.ORGANIZER,
        volunteer_id=None,
    )

    repo1 = SQLiteRepository(db_file)
    repo1.replace_shifts(shifts)
    repo1.replace_volunteers(volunteers)
    repo1.replace_assignments(assignments)
    repo1.save_session("persisted-token-xyz", session_user)
    repo1.close()

    # Reopen with seed_fixtures_if_empty=True: existing data MUST NOT be overwritten.
    with SQLiteRepository(db_file, seed_fixtures_if_empty=True) as repo2:
        assert repo2.list_shifts() == shifts
        assert repo2.get_event_days() == (DayCode.FRI, DayCode.SAT)
        assert repo2.list_volunteers() == volunteers

        v100 = repo2.get_volunteer("v_100")
        assert v100 == volunteers[0]
        assert v100 is not None and v100.pii is not None
        assert isinstance(v100.pii.all_emails, tuple)
        assert v100.pii.all_emails == (
            "ana.tibuleac@gmail.com",
            "ana.backup@mail.md",
            "ana@ngo.org",
        )
        assert v100.notes == ["prima notă", "a doua notă cu diacritice: șțâăî"]

        v101 = repo2.get_volunteer("v_101")
        assert v101 == volunteers[1]
        assert v101 is not None and v101.pii is None

        loaded_assignments = repo2.list_assignments()
        assert loaded_assignments == assignments
        assert loaded_assignments[0].checked_in_at == utc_ts
        assert loaded_assignments[0].checked_in_at is not None
        assert loaded_assignments[0].checked_in_at.tzinfo == timezone.utc
        assert loaded_assignments[1].checked_in_at == offset_ts
        assert loaded_assignments[1].checked_in_at is not None
        assert loaded_assignments[1].checked_in_at.utcoffset() == timedelta(hours=2)
        assert loaded_assignments[2].checked_in_at is None

        assert repo2.get_session("persisted-token-xyz") == session_user


# ---------------------------------------------------------------------------
# 4. Server-side PII search protection, diacritics, and LIKE wildcard escaping
# ---------------------------------------------------------------------------


def test_pii_search_isolation_diacritics_and_like_escaping() -> None:
    volunteers = [
        Volunteer(
            id="v_001",
            full_name="Ana Țîbuleac",
            availability_raw="sâmbătă",
            availability_status=AvailabilityStatus.PARSED,
            availability_slots=[AvailabilitySlot(DayCode.SAT, "08:00", "20:00")],
            pii=VolunteerPII(
                email="ana.tibuleac@gmail.com",
                all_emails=("ana.tibuleac@gmail.com", "ana.alt@mail.md"),
                phone="+37369111222",
                age=23,
            ),
        ),
        Volunteer(
            id="v_002",
            full_name="Ștefan Stratan",
            availability_raw="duminică",
            availability_status=AvailabilityStatus.PARSED,
            availability_slots=[AvailabilitySlot(DayCode.SUN, "08:00", "20:00")],
            pii=VolunteerPII(
                email="stefan.stratan@gmail.com",
                all_emails=("stefan.stratan@gmail.com",),
                phone="+37369333444",
                age=27,
            ),
        ),
        Volunteer(
            id="v_003",
            full_name="Şerban Ţăranu",  # legacy cedilla diacritics (U+015E / U+0162)
            availability_raw="sâmbătă",
            availability_status=AvailabilityStatus.PARSED,
            availability_slots=[AvailabilitySlot(DayCode.SAT, "08:00", "20:00")],
            pii=VolunteerPII(
                email="serban.taranu@example.md",
                all_emails=("serban.taranu@example.md",),
                phone="+37369555666",
                age=30,
            ),
        ),
    ]

    with SQLiteRepository(":memory:") as repo:
        repo.replace_volunteers(volunteers)

        # Diacritic- and case-insensitive name matching with include_pii_in_search=False.
        assert [v.id for v in repo.list_volunteers(search="tibuleac", include_pii_in_search=False)] == [
            "v_001"
        ]
        assert [v.id for v in repo.list_volunteers(search="ȚÎBULEAC", include_pii_in_search=False)] == [
            "v_001"
        ]
        assert [v.id for v in repo.list_volunteers(search="STEFAN", include_pii_in_search=False)] == [
            "v_002"
        ]
        assert [v.id for v in repo.list_volunteers(search="serban taranu", include_pii_in_search=False)] == [
            "v_003"
        ]

        # Trace actual SQL to guarantee PII columns are absent from WHERE when False.
        traced_queries: list[str] = []
        repo._conn.set_trace_callback(traced_queries.append)
        try:
            for blocked_query in (
                "+373",
                "@gmail.com",
                "ana.alt@mail.md",
                "%",
                "_",
                "\\",
                "'; DROP TABLE volunteers; --",
            ):
                assert (
                    repo.list_volunteers(
                        search=blocked_query, include_pii_in_search=False
                    )
                    == []
                ), f"Query {blocked_query!r} should return [] when include_pii_in_search=False"
        finally:
            repo._conn.set_trace_callback(None)

        volunteer_selects = [q for q in traced_queries if "FROM volunteers" in q]
        assert volunteer_selects
        for sql_stmt in volunteer_selects:
            where_part = sql_stmt.split("WHERE", 1)[1] if "WHERE" in sql_stmt else ""
            for pii_col in ("pii_email", "pii_phone", "pii_all_emails", "pii_age"):
                assert pii_col not in where_part, (
                    f"PII column {pii_col} leaked into WHERE clause: {sql_stmt}"
                )

        # Table survived SQL-injection payload intact.
        assert len(repo.list_volunteers()) == 3

        # With include_pii_in_search=True, phone, primary email, and secondary all_emails match.
        assert [v.id for v in repo.list_volunteers(search="+373", include_pii_in_search=True)] == [
            "v_001",
            "v_002",
            "v_003",
        ]
        assert [
            v.id for v in repo.list_volunteers(search="@gmail.com", include_pii_in_search=True)
        ] == ["v_001", "v_002"]
        assert [
            v.id for v in repo.list_volunteers(search="ANA.ALT@MAIL.MD", include_pii_in_search=True)
        ] == ["v_001"]
        # LIKE wildcards remain escaped even when include_pii_in_search=True.
        assert repo.list_volunteers(search="%", include_pii_in_search=True) == []
        assert repo.list_volunteers(search="_", include_pii_in_search=True) == []


# ---------------------------------------------------------------------------
# 5. Atomic transaction rollback on mid-operation errors
# ---------------------------------------------------------------------------


def test_transaction_rollback_preserves_previous_state(tmp_path: Path) -> None:
    db_file = tmp_path / "rollback.db"
    with SQLiteRepository(db_file, seed_fixtures_if_empty=True) as repo:
        orig_shifts = repo.list_shifts()
        orig_vols = repo.list_volunteers()
        orig_assignments = repo.list_assignments()

        # 5a. replace_assignments fails on invalid FK after deleting old rows and inserting row 1.
        valid_assignment = Assignment("T01", "v_001", CheckinStatus.PRESENT, 0, 4.0)
        invalid_fk_assignment = Assignment("T_DOES_NOT_EXIST", "v_001", CheckinStatus.PENDING)
        with pytest.raises(sqlite3.IntegrityError):
            repo.replace_assignments([valid_assignment, invalid_fk_assignment])

        assert repo.list_assignments() == orig_assignments

        # 5b. replace_volunteers fails mid-batch on NULL id (NOT NULL constraint).
        valid_vol = Volunteer(
            id="v_001",
            full_name="Updated Name Should Roll Back",
            availability_raw="ambele zile",
            availability_status=AvailabilityStatus.PARSED,
            availability_slots=[AvailabilitySlot(DayCode.SAT, "08:00", "22:00")],
        )
        broken_vol = Volunteer(
            id=None,  # type: ignore[arg-type]
            full_name="Broken Volunteer",
            availability_raw=None,
            availability_status=AvailabilityStatus.EMPTY,
        )
        with pytest.raises(sqlite3.IntegrityError):
            repo.replace_volunteers([valid_vol, broken_vol])

        assert repo.list_volunteers() == orig_vols
        assert repo.list_assignments() == orig_assignments

        # 5b-2. replace_volunteers fails mid-batch during availability_slots insert
        # (tests cross-table rollback across volunteers + availability_slots).
        broken_slot_vol = Volunteer(
            id="v_002",
            full_name="Broken Slot Volunteer",
            availability_raw="sâmbătă",
            availability_status=AvailabilityStatus.PARSED,
            availability_slots=[
                AvailabilitySlot(DayCode.SAT, None, "12:00")  # type: ignore[arg-type]
            ],
        )
        with pytest.raises(sqlite3.IntegrityError):
            repo.replace_volunteers([valid_vol, broken_slot_vol])

        assert repo.list_volunteers() == orig_vols
        assert repo.list_assignments() == orig_assignments

        # 5c. replace_shifts fails mid-batch -> old shifts and assignments remain intact.
        valid_shift = Shift(
            "T01", DayCode.SAT, "09:00", "13:00", 4.0, "inregistrare", "Changed", 6, 10
        )
        broken_shift = Shift(
            "T02",
            DayCode.SAT,
            "09:00",
            "13:00",
            4.0,
            "logistica",
            None,  # type: ignore[arg-type]
            4,
            8,
        )
        with pytest.raises(sqlite3.IntegrityError):
            repo.replace_shifts([valid_shift, broken_shift])

        assert repo.list_shifts() == orig_shifts
        assert repo.list_assignments() == orig_assignments


# ---------------------------------------------------------------------------
# 6. Multi-threaded concurrency stress test
# ---------------------------------------------------------------------------


def test_multithreaded_concurrent_checkins_and_reads(tmp_path: Path) -> None:
    db_file = tmp_path / "stress.db"
    with SQLiteRepository(db_file, seed_fixtures_if_empty=True) as repo:
        target_pairs = [
            ("T05", "v_001"),
            ("T05", "v_002"),
            ("T05", "v_003"),
            ("T05", "v_004"),
            ("T05", "v_005"),
            ("T05", "v_007"),
            ("T03", "v_006"),
            ("T03", "v_008"),
        ]

        def worker(op_idx: int) -> int:
            shift_id, vol_id = target_pairs[op_idx % len(target_pairs)]
            late_mins = (op_idx % 4) * 5
            worked = round(4.0 - late_mins / 60.0, 2)
            assignment = Assignment(
                shift_id=shift_id,
                volunteer_id=vol_id,
                checkin_status=CheckinStatus.LATE if late_mins else CheckinStatus.PRESENT,
                late_minutes=late_mins,
                worked_hours=worked,
                checked_in_at=datetime(2026, 12, 19, 17, op_idx % 60, tzinfo=timezone.utc),
            )
            repo.upsert_assignment(assignment)
            shift = repo.get_shift(shift_id)
            assert shift is not None and shift.id == shift_id
            items = repo.list_assignments(shift_id=shift_id)
            assert any(a.volunteer_id == vol_id for a in items)
            return len(items)

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(worker, i) for i in range(48)]
            results = [f.result() for f in futures]

        assert len(results) == 48
        assert all(count > 0 for count in results)
        # All 8 target assignments are checked in (non-pending).
        for shift_id, vol_id in target_pairs:
            loaded = repo.get_assignment(shift_id, vol_id)
            assert loaded is not None
            assert loaded.checkin_status in (CheckinStatus.PRESENT, CheckinStatus.LATE)
            assert loaded.checked_in_at is not None


# ---------------------------------------------------------------------------
# 7. End-to-end test of all real backend services over SQLiteRepository
# ---------------------------------------------------------------------------


def test_e2e_all_services_over_sqlite_repository(tmp_path: Path) -> None:
    db_file = tmp_path / "e2e.db"

    repo1 = SQLiteRepository(db_file, seed_fixtures_if_empty=True)
    security1 = SecurityService(repo1)
    import_svc1 = ImportService(repo1, CsvParser())
    scheduler1 = SchedulerService(repo1)
    checkin1 = CheckinService(repo1)
    view1 = ScheduleViewService(repo1, scheduler1, security1)

    # 1. Login organizer and coordinator (sessions persisted to SQLite).
    org_token, org_user = security1.login("organizer", "organizer123")
    coord_token, coord_user = security1.login("coordinator", "coordinator123")
    assert org_user.role == Role.ORGANIZER
    assert coord_user.role == Role.COORDINATOR

    # 2. Smoke-check ImportService persistence over SQLiteRepository.
    shifts_csv = (
        "id,day,start_time,end_time,post,min_volunteers,max_volunteers\n"
        "T01,sat,09:00,13:00,Înregistrare,1,4\n"
    ).encode("utf-8")
    volunteers_csv = (
        "nume,email,telefon,disponibilitate\n"
        "Ana Popescu,ana@example.com,+37369100001,sâmbătă\n"
    ).encode("utf-8")
    shifts_imp = import_svc1.import_shifts(shifts_csv)
    vols_imp = import_svc1.import_volunteers(volunteers_csv)
    assert shifts_imp.shifts_count == 1
    assert vols_imp.unique_volunteers == 1

    # 3. Auto-assign shifts and record a LATE (15 min) check-in.
    summary = scheduler1.auto_assign(reset_existing=True)
    assert summary.assigned_total > 0

    all_assignments = repo1.list_assignments()
    assert all_assignments
    chosen = all_assignments[0]
    chosen_shift = repo1.get_shift(chosen.shift_id)
    assert chosen_shift is not None

    checkin_res = checkin1.record_checkin(
        chosen.shift_id,
        chosen.volunteer_id,
        CheckinStatus.LATE,
        15,
    )
    expected_worked = max(0.0, round(chosen_shift.duration_hours - 15 / 60.0, 2))
    assert checkin_res.assignment.checkin_status == CheckinStatus.LATE
    assert checkin_res.assignment.late_minutes == 15
    assert checkin_res.assignment.worked_hours == expected_worked
    assert checkin_res.event_total_worked_hours == expected_worked

    # Ensure view1 works before restart.
    pub_before = view1.get_public_schedule()
    assert pub_before["summary"]["total_worked_hours"] == expected_worked

    # 4. Simulate server restart: close repo1, reopen fresh repo2 + services.
    repo1.close()

    with SQLiteRepository(db_file, seed_fixtures_if_empty=True) as repo2:
        security2 = SecurityService(repo2)
        scheduler2 = SchedulerService(repo2)
        view2 = ScheduleViewService(repo2, scheduler2, security2)

        # Persisted sessions survive restart.
        assert security2.resolve_user(org_token) == org_user
        assert security2.resolve_user(coord_token) == coord_user

        # Public schedule confirms persisted worked hours and zero PII leakage.
        pub_after = view2.get_public_schedule()
        assert pub_after["summary"]["total_worked_hours"] == expected_worked
        assert pub_after["summary"]["total_shifts"] == 1
        raw_pub_json = json.dumps(pub_after)
        for forbidden in ('"pii"', "ana@example.com", "@gmail.com", "+373"):
            assert forbidden not in raw_pub_json

        # Volunteer schedule confirms persisted hours for the checked-in volunteer.
        vol_sched = view2.get_volunteer_schedule(chosen.volunteer_id)
        assert vol_sched["total_worked_hours"] == expected_worked
        assert '"pii"' not in json.dumps(vol_sched)

        # Coordinator PII search protection holds end-to-end after restart.
        assert view2.list_volunteers(coord_user, search="+373")["total"] == 0
        org_search = view2.list_volunteers(org_user, search="+373")
        assert org_search["total"] > 0
        assert all("pii" in item for item in org_search["items"])
