"""Comprehensive tests for BE-1 production CSV parser, deduplication, and import persistence."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import pytest
from fastapi.testclient import TestClient

from app.domain.errors import InvalidCsvError
from app.domain.models import (
    AvailabilitySlot,
    AvailabilityStatus,
    DayCode,
    Shift,
)
from app.main import app
from app.repositories.in_memory_repo import InMemoryRepository
from app.services.import_service import ImportService
from app.services.parser import CsvParser, merge_slots, parse_availability

REPO_ROOT = Path(__file__).resolve().parents[2]


def _find_csv(filename: str) -> Optional[Path]:
    for candidate in (REPO_ROOT / "data" / filename, REPO_ROOT.parent / filename):
        if candidate.is_file():
            return candidate
    return None


TURE_CSV = _find_csv("ture.csv")
VOLUNTARI_CSV = _find_csv("voluntari.csv")


def _login(client: TestClient, username: str, password: str) -> str:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return res.json()["token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
def reset_state() -> None:
    client = TestClient(app)
    res = client.post("/api/v1/dev/reset")
    assert res.status_code == 200


# --------------------------------------------------------------------------------------
# 1. Real ture.csv
# --------------------------------------------------------------------------------------


@pytest.mark.skipif(TURE_CSV is None, reason="ture.csv not found in data/ or parent directory")
def test_real_ture_csv_parsing() -> None:
    assert TURE_CSV is not None
    parser = CsvParser()
    result = parser.parse_shifts(TURE_CSV.read_bytes())

    assert len(result.shifts) == 14
    assert result.event_days == (DayCode.SAT, DayCode.SUN)
    assert result.warnings == []

    by_id = {s.id: s for s in result.shifts}
    t01 = by_id["T01"]
    assert t01.day == DayCode.SAT
    assert t01.start_time == "08:00"
    assert t01.end_time == "12:00"
    assert t01.duration_hours == 4.0
    assert t01.post_key == "inregistrare"
    assert t01.post_name == "Înregistrare"
    assert t01.min_volunteers == 6
    assert t01.max_volunteers == 10

    t14 = by_id["T14"]
    assert t14.day == DayCode.SUN
    assert t14.start_time == "20:00"
    assert t14.end_time == "23:00"
    assert t14.duration_hours == 3.0
    assert t14.post_key == "demontare"
    assert t14.post_name == "Demontare"
    assert t14.min_volunteers == 6
    assert t14.max_volunteers == 10


# --------------------------------------------------------------------------------------
# 2. Real voluntari.csv
# --------------------------------------------------------------------------------------


@pytest.mark.skipif(
    TURE_CSV is None or VOLUNTARI_CSV is None,
    reason="ture.csv / voluntari.csv not found in data/ or parent directory",
)
def test_real_voluntari_csv_invariants_and_merges() -> None:
    assert TURE_CSV is not None and VOLUNTARI_CSV is not None
    parser = CsvParser()
    shifts_result = parser.parse_shifts(TURE_CSV.read_bytes())
    vol_result = parser.parse_volunteers(VOLUNTARI_CSV.read_bytes(), shifts_result.event_days)

    assert vol_result.raw_rows == 150
    assert len(vol_result.volunteers) == 120
    assert vol_result.merged_duplicate_groups == 30
    assert vol_result.duplicate_rows_removed == 30

    # Deterministic IDs
    assert vol_result.volunteers[0].id == "v_001"
    assert vol_result.volunteers[-1].id == "v_120"

    # Namesakes kept strictly separate
    victorias = [v for v in vol_result.volunteers if v.full_name == "Victoria Cojocaru"]
    assert len(victorias) == 2
    assert sorted(v.pii.age for v in victorias if v.pii) == [28, 40]

    stefans = [v for v in vol_result.volunteers if v.full_name == "Ștefan Stratan"]
    assert len(stefans) == 2
    assert sorted(v.pii.age for v in stefans if v.pii) == [19, 31]

    by_name = {v.full_name: v for v in vol_result.volunteers if v.full_name not in ("Victoria Cojocaru", "Ștefan Stratan")}

    # Point merge: Eugen Cucu
    eugen = by_name["Eugen Cucu"]
    assert eugen.merged_count == 2
    assert eugen.availability_raw == "Saturday afternoon"
    assert eugen.availability_status == AvailabilityStatus.PARSED
    assert eugen.availability_slots == [
        AvailabilitySlot(day=DayCode.SAT, start_time="12:00", end_time="20:00")
    ]
    assert eugen.pii is not None
    assert eugen.pii.phone == "+37369930027"
    assert isinstance(eugen.pii.all_emails, tuple)
    assert eugen.pii.all_emails == ("e.cucu@gmail.com", "eugen.cucu.work@gmail.com")
    assert "acord părinte atașat" in eugen.notes
    assert "am schimbat disponibilitatea" in eugen.notes

    # Point merge: Florin Tofan
    tofan = by_name["Florin Tofan"]
    assert tofan.merged_count == 2
    assert tofan.full_name == "Florin Tofan"
    assert tofan.pii is not None
    assert tofan.pii.phone == "+37369302610"

    # Point merge: Florin Baciu
    baciu = by_name["Florin Baciu"]
    assert baciu.merged_count == 2

    # Point merge: Victoria Bivol
    bivol = by_name["Victoria Bivol"]
    assert bivol.merged_count == 2
    assert bivol.full_name == "Victoria Bivol"
    assert bivol.availability_raw == "doar sâmbătă"

    # Missing contacts after deduplication
    no_email = sum(1 for v in vol_result.volunteers if v.pii is None or v.pii.email is None)
    no_phone = sum(1 for v in vol_result.volunteers if v.pii is None or v.pii.phone is None)
    assert no_email == 4
    assert no_phone == 3

    # Availability breakdown (uses M0.2 enum keys)
    breakdown = vol_result.availability_breakdown
    assert breakdown[AvailabilityStatus.PARSED] == 111
    assert breakdown[AvailabilityStatus.UNKNOWN] == 4
    assert breakdown[AvailabilityStatus.OUT_OF_EVENT] == 3
    assert breakdown[AvailabilityStatus.EMPTY] == 2
    assert sum(breakdown.values()) == 120
    assert {k.value for k in breakdown} == {"valid", "unknown", "out_of_event", "empty"}

    # Shift coverage checks
    shifts_by_id = {s.id: s for s in shifts_result.shifts}
    t01 = shifts_by_id["T01"]  # SAT 08:00-12:00
    t03 = shifts_by_id["T03"]  # SAT 12:00-16:00

    assert not tofan.is_available_for(t01)  # Sambata de la 9 pana la 13
    assert not tofan.is_available_for(t03)

    silvia = by_name["Silvia Cojocaru"]  # sâmbătă 10-16
    assert not silvia.is_available_for(t01)
    assert silvia.is_available_for(t03)


# --------------------------------------------------------------------------------------
# 3. Synthetic generalization tests (arbitrary mentor CSVs)
# --------------------------------------------------------------------------------------


def test_transitive_three_way_merge_and_no_merge_on_empty_contacts() -> None:
    csv_bytes = (
        "Marca temporală,Nume complet,Email,Telefon,Vârsta,Disponibilitate,Post preferat,Observații\n"
        "2026-11-20 10:00,ion popescu,ion@example.com,069111222,25,sâmbătă dimineața,Info-point,first\n"
        "2026-11-21 10:00,ION POPESCU,ion@example.com,,25,sâmbătă 12-16,Info-point,second\n"
        "2026-11-22 10:00,Ion Popescu,ion.new@example.com,+373 69 111 222,26,ambele zile,Logistică,third\n"
        "2026-11-23 10:00,Anon One,,,22,sâmbătă,Info-point,\n"
        "2026-11-24 10:00,Anon Two,,,23,duminică,Info-point,\n"
    ).encode("utf-8")

    parser = CsvParser()
    res = parser.parse_volunteers(csv_bytes, (DayCode.SAT, DayCode.SUN))

    assert res.raw_rows == 5
    assert len(res.volunteers) == 3
    assert res.merged_duplicate_groups == 1
    assert res.duplicate_rows_removed == 2

    ion = res.volunteers[0]
    assert ion.id == "v_001"
    assert ion.full_name == "Ion Popescu"
    assert ion.merged_count == 3
    assert ion.availability_raw == "ambele zile"
    assert ion.preferred_post == "Logistică"
    assert ion.notes == ["first", "second", "third"]
    assert ion.pii is not None
    assert ion.pii.email == "ion.new@example.com"
    assert ion.pii.all_emails == ("ion@example.com", "ion.new@example.com")
    assert ion.pii.phone == "+37369111222"
    assert ion.pii.age == 26

    # Both no-contact rows stay separate
    anon_names = [v.full_name for v in res.volunteers[1:]]
    assert anon_names == ["Anon One", "Anon Two"]
    missing_contact_warnings = [w for w in res.warnings if w.code == "MISSING_CONTACT"]
    assert len(missing_contact_warnings) == 2


def test_weekdays_english_headers_and_negation() -> None:
    shifts_csv = (
        "ID,Day,Start,End,Role,Min,Max\n"
        "S1,Monday,09:30,13:30,Registration,2,5\n"
        "S2,Понедельник,14:00,18:00,Logistics,2,4\n"
        "S3,Tuesday,10:00,14:00,Info,1,3\n"
    ).encode("utf-8")
    parser = CsvParser()
    shifts_res = parser.parse_shifts(shifts_csv)
    assert shifts_res.event_days == (DayCode.MON, DayCode.TUE)
    assert len(shifts_res.shifts) == 3

    status_mon, slots_mon = parse_availability("Monday 09:30-13:30", (DayCode.MON, DayCode.TUE))
    assert status_mon == AvailabilityStatus.PARSED
    assert slots_mon == [AvailabilitySlot(DayCode.MON, "09:30", "13:30")]

    status_fri, slots_fri = parse_availability("vineri 18-22", (DayCode.FRI, DayCode.SAT))
    assert status_fri == AvailabilityStatus.PARSED
    assert slots_fri == [AvailabilitySlot(DayCode.FRI, "18:00", "22:00")]

    status_neg, slots_neg = parse_availability("nu pot luni", (DayCode.MON, DayCode.TUE))
    assert status_neg == AvailabilityStatus.PARSED
    assert slots_neg == [AvailabilitySlot(DayCode.TUE, "08:00", "23:00")]

    # Slot merging (overlapping + touching)
    merged = merge_slots(
        [
            AvailabilitySlot(DayCode.SAT, "12:00", "16:00"),
            AvailabilitySlot(DayCode.SAT, "08:00", "12:00"),
            AvailabilitySlot(DayCode.SAT, "14:00", "18:00"),
            AvailabilitySlot(DayCode.SUN, "10:00", "12:00"),
        ]
    )
    assert merged == [
        AvailabilitySlot(DayCode.SAT, "08:00", "18:00"),
        AvailabilitySlot(DayCode.SUN, "10:00", "12:00"),
    ]


def test_dirty_data_resilience_and_warnings() -> None:
    shifts_csv = (
        "ID,Zi,Început,Sfârșit,Post,Minim,Maxim\n"
        ",,,,,, \n"
        "A1,Sâmbătă,08:00,12:00,Info,2,4\n"
        "A1,Sâmbătă,12:00,16:00,Info,2,4\n"  # duplicate ID
        "A2,InvalidDay,08:00,12:00,Info,2,4\n"  # invalid day
        "A3,Duminică,16:00,12:00,Info,2,4\n"  # start >= end
        "A4,Duminică,08:00,12:00,Info,5,2\n"  # min > max
    ).encode("utf-8")
    parser = CsvParser()
    s_res = parser.parse_shifts(shifts_csv)
    assert [s.id for s in s_res.shifts] == ["A1"]
    assert sum(1 for w in s_res.warnings if w.code == "INVALID_ROW") == 4

    vols_csv = (
        "Timestamp,Full name,Email,Phone,Age,Availability\n"
        "2026-11-20 10:00,Alice,a@example.com,(+373) 69-123-456,abc,sâmbătă 20:00-12:00\n"
        "not-a-date,Bob,b@example.com,+40 721 123 456,-5,poate după 10?\n"
        "22.11.2026 09:30,Carol,c@example.com,079123456,150,25:00\n"
        "2026-11-23 11:00,Dan,d@example.com,69000111,22,sâmbătă 08:00-12:00\n"
        ",,,,,\n"
    ).encode("utf-8")
    v_res = parser.parse_volunteers(vols_csv, (DayCode.SAT, DayCode.SUN))
    assert v_res.raw_rows == 4
    assert len(v_res.volunteers) == 4

    by_name = {v.full_name: v for v in v_res.volunteers}
    assert by_name["Alice"].pii is not None
    assert by_name["Alice"].pii.phone == "+37369123456"
    assert by_name["Alice"].pii.age is None
    assert by_name["Alice"].availability_status == AvailabilityStatus.UNKNOWN

    assert by_name["Bob"].pii is not None
    assert by_name["Bob"].pii.phone == "+40721123456"
    assert by_name["Bob"].pii.age is None
    assert by_name["Bob"].availability_status == AvailabilityStatus.UNKNOWN

    assert by_name["Carol"].pii is not None
    assert by_name["Carol"].pii.phone == "+37379123456"
    assert by_name["Carol"].pii.age is None
    assert by_name["Carol"].availability_status == AvailabilityStatus.UNKNOWN

    assert by_name["Dan"].pii is not None
    assert by_name["Dan"].pii.phone == "+37369000111"
    assert by_name["Dan"].pii.age == 22
    assert by_name["Dan"].availability_status == AvailabilityStatus.PARSED

    warning_codes = {w.code for w in v_res.warnings}
    assert "INVALID_AGE" in warning_codes
    assert "INVALID_TIMESTAMP" in warning_codes
    assert "UNKNOWN_AVAILABILITY" in warning_codes
    assert "EMPTY_ROW" in warning_codes


def test_invalid_files_raise_invalid_csv_error() -> None:
    parser = CsvParser()
    bad_payloads = [
        b"",
        b"   \r\n\t ",
        b"\x00\xff",
        b"\xff\xfe\xfd",
        b"OnlyOneColumn\nValue\n",
        b"ColA,ColB\n1,2\n",
    ]
    for payload in bad_payloads:
        with pytest.raises(InvalidCsvError):
            parser.parse_shifts(payload)
        with pytest.raises(InvalidCsvError):
            parser.parse_volunteers(payload, (DayCode.SAT, DayCode.SUN))

    # Header ok, 0 valid shifts
    zero_valid_shifts = (
        "ID,Zi,Început,Sfârșit,Post,Minim,Maxim\n"
        "S1,NotADay,08:00,12:00,Info,1,2\n"
    ).encode("utf-8")
    with pytest.raises(InvalidCsvError):
        parser.parse_shifts(zero_valid_shifts)


def test_import_service_defaults_event_days_when_no_shifts_loaded() -> None:
    repo = InMemoryRepository()
    repo.replace_shifts([])
    repo.replace_assignments([])
    svc = ImportService(repo, CsvParser())

    vols_csv = (
        "Nume complet,Email,Telefon,Disponibilitate\n"
        "Ana Test,ana@example.com,069123456,sâmbătă 08:00-12:00\n"
    ).encode("utf-8")
    report = svc.import_volunteers(vols_csv)
    assert report.shifts_count == 0
    assert report.unique_volunteers == 1
    assert report.availability_breakdown[AvailabilityStatus.PARSED] == 1
    assert any(w.code == "DEFAULT_EVENT_DAYS" for w in report.warnings)


def test_shifts_interval_format_compatibility_emits_warnings() -> None:
    csv_bytes = (
        "ID,Zi,Interval,Post\n"
        "M1,Sâmbătă,09:00-13:00,Info\n"
    ).encode("utf-8")
    res = CsvParser().parse_shifts(csv_bytes)
    assert len(res.shifts) == 1
    assert res.shifts[0].min_volunteers == 0
    assert res.shifts[0].max_volunteers == 0
    codes = {w.code for w in res.warnings}
    assert "MISSING_MIN_COLUMN" in codes
    assert "MISSING_MAX_COLUMN" in codes


# --------------------------------------------------------------------------------------
# 4. HTTP API integration (TestClient)
# --------------------------------------------------------------------------------------


@pytest.mark.skipif(
    TURE_CSV is None or VOLUNTARI_CSV is None,
    reason="ture.csv / voluntari.csv not found in data/ or parent directory",
)
def test_http_import_persistence_pii_stripping_and_reset() -> None:
    assert TURE_CSV is not None and VOLUNTARI_CSV is not None
    client = TestClient(app)
    org_token = _login(client, "organizer", "organizer123")
    coord_token = _login(client, "coordinator", "coordinator123")

    # Import shifts
    s_import = client.post(
        "/api/v1/import/shifts",
        headers=_auth(org_token),
        files={"file": ("ture.csv", TURE_CSV.read_bytes(), "text/csv")},
    )
    assert s_import.status_code == 200, s_import.text
    assert s_import.json()["shifts_count"] == 14

    shifts_res = client.get("/api/v1/shifts", headers=_auth(org_token))
    assert shifts_res.status_code == 200
    assert shifts_res.json()["summary"]["total_shifts"] == 14
    shift_ids = [item["id"] for item in shifts_res.json()["items"]]
    assert "T01" in shift_ids and "T14" in shift_ids

    # Import volunteers
    v_import = client.post(
        "/api/v1/import/volunteers",
        headers=_auth(org_token),
        files={"file": ("voluntari.csv", VOLUNTARI_CSV.read_bytes(), "text/csv")},
    )
    assert v_import.status_code == 200, v_import.text
    v_body = v_import.json()
    assert v_body["raw_volunteer_rows"] == 150
    assert v_body["unique_volunteers"] == 120
    assert v_body["merged_duplicate_groups"] == 30
    assert v_body["duplicate_rows_removed"] == 30
    assert v_body["availability_breakdown"] == {
        "valid": 111,
        "unknown": 4,
        "out_of_event": 3,
        "empty": 2,
    }

    # Organizer sees 120 with PII
    org_vols = client.get("/api/v1/volunteers", headers=_auth(org_token))
    assert org_vols.status_code == 200
    assert org_vols.json()["total"] == 120
    assert all("pii" in item for item in org_vols.json()["items"])

    # Coordinator sees 120 strictly without "pii" and cannot search by phone
    coord_vols = client.get("/api/v1/volunteers", headers=_auth(coord_token))
    assert coord_vols.status_code == 200
    assert coord_vols.json()["total"] == 120
    assert all("pii" not in item for item in coord_vols.json()["items"])
    assert '"pii"' not in coord_vols.text
    assert "+373" not in coord_vols.text

    coord_search = client.get(
        "/api/v1/volunteers",
        params={"search": "+373"},
        headers=_auth(coord_token),
    )
    assert coord_search.status_code == 200
    assert coord_search.json()["total"] == 0

    # Public schedule remains healthy (stale assignments cleared)
    pub_res = client.get("/api/v1/public/schedule")
    assert pub_res.status_code == 200
    assert pub_res.json()["summary"]["total_shifts"] == 14
    assert pub_res.json()["summary"]["total_planned_hours"] == 0.0

    # Dev reset restores original mock fixtures
    reset_res = client.post("/api/v1/dev/reset")
    assert reset_res.status_code == 200
    assert reset_res.json() == {"reset": True}

    after_reset = client.get("/api/v1/volunteers", headers=_auth(org_token))
    assert after_reset.status_code == 200
    assert after_reset.json()["total"] == 20
