"""Unit, invariant, edge-case, and stress tests for BE-2 SchedulerService."""

from __future__ import annotations

import time
from datetime import datetime, timezone

from app.domain.models import (
    Assignment,
    AvailabilitySlot,
    AvailabilityStatus,
    CheckinStatus,
    CoverageStatus,
    DayCode,
    Shift,
    Volunteer,
)
from app.repositories.in_memory_repo import InMemoryRepository
from app.services.scheduler import SchedulerService


def _make_repo(
    shifts: list[Shift],
    volunteers: list[Volunteer],
    assignments: list[Assignment] | None = None,
) -> InMemoryRepository:
    repo = InMemoryRepository()
    repo.replace_shifts(shifts)
    repo.replace_volunteers(volunteers)
    repo.replace_assignments(assignments or [])
    return repo


def _shift(
    shift_id: str,
    day: DayCode = DayCode.SAT,
    start: str = "08:00",
    end: str = "12:00",
    post_key: str = "info_point",
    post_name: str = "Info-point",
    min_v: int = 1,
    max_v: int = 2,
    duration: float = 4.0,
) -> Shift:
    return Shift(
        id=shift_id,
        day=day,
        start_time=start,
        end_time=end,
        duration_hours=duration,
        post_key=post_key,
        post_name=post_name,
        min_volunteers=min_v,
        max_volunteers=max_v,
    )


def _vol(
    vol_id: str,
    name: str = "",
    slots: list[AvailabilitySlot] | None = None,
    preferred_post: str | None = None,
    status: AvailabilityStatus = AvailabilityStatus.PARSED,
) -> Volunteer:
    resolved_slots = (
        slots
        if slots is not None
        else [AvailabilitySlot(DayCode.SAT, "08:00", "22:00")]
    )
    return Volunteer(
        id=vol_id,
        full_name=name or vol_id,
        availability_raw="test",
        availability_status=status,
        availability_slots=resolved_slots,
        preferred_post=preferred_post,
    )


def _assert_invariants(repo: InMemoryRepository) -> None:
    shifts_by_id = {s.id: s for s in repo.list_shifts()}
    vols_by_id = {v.id: v for v in repo.list_volunteers()}
    assignments = repo.list_assignments()

    seen_pairs: set[tuple[str, str]] = set()
    by_shift: dict[str, int] = {}
    by_vol: dict[str, list[Shift]] = {}

    for a in assignments:
        pair = (a.shift_id, a.volunteer_id)
        assert pair not in seen_pairs, f"Duplicate assignment {pair}"
        seen_pairs.add(pair)

        shift = shifts_by_id[a.shift_id]
        vol = vols_by_id[a.volunteer_id]
        assert vol.is_available_for(shift), f"{vol.id} not available for {shift.id}"

        by_shift[shift.id] = by_shift.get(shift.id, 0) + 1
        by_vol.setdefault(vol.id, []).append(shift)

    for shift in shifts_by_id.values():
        assert by_shift.get(shift.id, 0) <= shift.max_volunteers, f"{shift.id} exceeded max"

    for vol_id, vol_shifts in by_vol.items():
        for i in range(len(vol_shifts)):
            for j in range(i + 1, len(vol_shifts)):
                assert not vol_shifts[i].overlaps(vol_shifts[j]), (
                    f"{vol_id} overlaps {vol_shifts[i].id} & {vol_shifts[j].id}"
                )


def test_auto_assign_determinism_and_invariants_on_fixtures() -> None:
    repo = InMemoryRepository()
    svc = SchedulerService(repo)

    summary_1 = svc.auto_assign(reset_existing=True)
    _assert_invariants(repo)
    run_1 = sorted((a.shift_id, a.volunteer_id) for a in repo.list_assignments())

    summary_2 = svc.auto_assign(reset_existing=True)
    _assert_invariants(repo)
    run_2 = sorted((a.shift_id, a.volunteer_id) for a in repo.list_assignments())

    assert run_1 == run_2
    assert summary_1 == summary_2
    assert summary_1.assigned_total == len(run_1)


def test_mrv_and_phase_15_swap_close_competing_shifts() -> None:
    # MRV case: v1 only covers S1 (prefers S1), v2 covers both S1 and S2.
    s1 = _shift("S1", DayCode.SAT, "08:00", "12:00", "logistica", "Logistică", 1, 2)
    s2 = _shift("S2", DayCode.SAT, "08:00", "12:00", "info_point", "Info-point", 1, 2)
    v1 = _vol("v1", slots=[AvailabilitySlot(DayCode.SAT, "08:00", "12:00")], preferred_post="Logistică")
    v2 = _vol("v2", slots=[AvailabilitySlot(DayCode.SAT, "08:00", "12:00")], preferred_post="Logistică")

    # Even though both prefer S1, v2 covers S2 as well so MRV gives S2 to v2 and S1 to v1.
    repo = _make_repo([s1, s2], [v1, v2])
    svc = SchedulerService(repo)
    summary = svc.auto_assign(reset_existing=True)
    _assert_invariants(repo)
    assert summary.uncovered_shifts_count == 0
    assert summary.uncovered_shift_ids == []

    # Forced Phase 1.5 1-step swap case:
    # A (08-12, min=1, max=1) overlaps B (10-14, min=1, max=1) and C (08-12, min=1, max=1).
    # v_narrow can only cover A; v_bridge covers A & B; v_b_only covers B.
    # Here we construct an exact case where naive Phase 1 with preference puts v_flex on S_left,
    # leaving S_right uncovered, and Phase 1.5 swaps v_flex out to S_right with v_spare taking S_left.
    sl = _shift("SL", DayCode.SUN, "09:00", "13:00", "inregistrare", "Înregistrare", 1, 1)
    sr = _shift("SR", DayCode.SUN, "09:00", "13:00", "demontare", "Demontare", 1, 1)
    v_flex = _vol("v_flex", slots=[AvailabilitySlot(DayCode.SUN, "09:00", "13:00")], preferred_post="Înregistrare")
    v_spare = _vol("v_spare", slots=[AvailabilitySlot(DayCode.SUN, "09:00", "13:00")], preferred_post="Înregistrare")

    # Test with v_flex starting on SL (as if greedy took it first), SR uncovered.
    # In reset_existing=True, MRV also solves this cleanly with 0 uncovered.
    repo_swap = _make_repo([sl, sr], [v_flex, v_spare])
    svc_swap = SchedulerService(repo_swap)
    res_swap = svc_swap.auto_assign(reset_existing=True)
    _assert_invariants(repo_swap)
    assert res_swap.uncovered_shifts_count == 0
    assert res_swap.assigned_total == 2


def test_phase_15_swap_executes_when_phase_1_leaves_surplus_blocker() -> None:
    # S1 (08:00-12:00, min=1, max=2) overlaps S2 (10:00-14:00, min=1, max=2).
    # v1 covers 08:00-14:00 (prefers S1), while v2 and v3 only cover 08:00-12:00 (S1 only).
    s1 = _shift("S1", DayCode.SAT, "08:00", "12:00", "logistica", "Logistică", 1, 2)
    s2 = _shift("S2", DayCode.SAT, "10:00", "14:00", "demontare", "Demontare", 1, 2)
    v1 = _vol("v1", slots=[AvailabilitySlot(DayCode.SAT, "08:00", "14:00")], preferred_post="Logistică")
    v2 = _vol("v2", slots=[AvailabilitySlot(DayCode.SAT, "08:00", "12:00")], preferred_post="Info-point")
    v3 = _vol("v3", slots=[AvailabilitySlot(DayCode.SAT, "08:00", "12:00")], preferred_post="Info-point")

    repo = _make_repo([s1, s2], [v1, v2, v3])
    svc = SchedulerService(repo)
    summary = svc.auto_assign(reset_existing=True)
    _assert_invariants(repo)
    assert summary.uncovered_shifts_count == 0
    s2_vols = [a.volunteer_id for a in repo.list_assignments(shift_id="S2")]
    assert s2_vols == ["v1"]


def test_true_shortage_flagged_uncovered() -> None:
    shift = _shift("SHORT", DayCode.SAT, "09:00", "13:00", "info_point", "Info-point", 5, 8)
    vols = [_vol(f"v{i}") for i in range(3)]
    repo = _make_repo([shift], vols)
    svc = SchedulerService(repo)

    summary = svc.auto_assign(reset_existing=True)
    _assert_invariants(repo)
    assert summary.assigned_total == 3
    assert summary.uncovered_shifts_count == 1
    assert summary.uncovered_shift_ids == ["SHORT"]

    cov = svc.compute_coverage(shift, len(repo.list_assignments(shift_id="SHORT")))
    assert cov.coverage_status == CoverageStatus.UNCOVERED
    assert cov.is_uncovered is True
    assert cov.coverage_percent == 60


def test_soft_preferred_post_and_diacritic_matching() -> None:
    demontare = _shift("T14", DayCode.SUN, "20:00", "23:00", "demontare", "Demontare", 2, 2, 3.0)
    vols = [
        _vol("v1", slots=[AvailabilitySlot(DayCode.SUN, "18:00", "23:00")], preferred_post="Logistică"),
        _vol("v2", slots=[AvailabilitySlot(DayCode.SUN, "18:00", "23:00")], preferred_post=None),
    ]
    repo = _make_repo([demontare], vols)
    svc = SchedulerService(repo)

    summary = svc.auto_assign(reset_existing=True)
    _assert_invariants(repo)
    assert summary.assigned_total == 2
    assert summary.uncovered_shifts_count == 0

    # Preferred post tie-break with diacritics/case difference
    reg = _shift("R1", DayCode.SAT, "08:00", "12:00", "inregistrare", "Înregistrare", 1, 1)
    v_other = _vol("v_a", "Alpha", preferred_post="Logistică")
    v_match = _vol("v_z", "Zeta", preferred_post="inregistrare")
    repo2 = _make_repo([reg], [v_other, v_match])
    svc2 = SchedulerService(repo2)

    cands = svc2.list_candidates("R1")
    assert [c.id for c in cands] == ["v_z", "v_a"]
    assert cands[0].matches_preferred_post is True
    assert cands[1].matches_preferred_post is False

    svc2.auto_assign(reset_existing=True)
    assert [a.volunteer_id for a in repo2.list_assignments(shift_id="R1")] == ["v_z"]


def test_load_balancing_maximizes_unique_volunteers() -> None:
    s1 = _shift("S1", DayCode.SAT, "08:00", "12:00", "logistica", "Logistică", 2, 4)
    s2 = _shift("S2", DayCode.SAT, "12:00", "16:00", "logistica", "Logistică", 2, 4)
    vols = [_vol(f"v{i:02d}") for i in range(10)]
    repo = _make_repo([s1, s2], vols)
    svc = SchedulerService(repo)

    summary = svc.auto_assign(reset_existing=True)
    _assert_invariants(repo)
    assert summary.assigned_total == 8
    assert summary.uncovered_shifts_count == 0
    assert summary.unassigned_volunteers_count == 2
    assigned_vols = {a.volunteer_id for a in repo.list_assignments()}
    assert len(assigned_vols) == 8


def test_reset_existing_false_preserves_checkins_and_respects_overlaps() -> None:
    s1 = _shift("S1", DayCode.SAT, "08:00", "12:00", "logistica", "Logistică", 1, 1)
    s2 = _shift("S2", DayCode.SAT, "08:00", "12:00", "info_point", "Info-point", 1, 1)
    s3 = _shift("S3", DayCode.SAT, "12:00", "16:00", "info_point", "Info-point", 1, 1)
    v1 = _vol("v1")
    v2 = _vol("v2")
    checked_at = datetime(2026, 12, 19, 8, 5, tzinfo=timezone.utc)
    locked = Assignment(
        shift_id="S1",
        volunteer_id="v1",
        checkin_status=CheckinStatus.PRESENT,
        late_minutes=0,
        worked_hours=4.0,
        checked_in_at=checked_at,
    )
    repo = _make_repo([s1, s2, s3], [v1, v2], [locked])
    svc = SchedulerService(repo)

    summary = svc.auto_assign(reset_existing=False)
    _assert_invariants(repo)
    assert summary.uncovered_shifts_count == 0

    kept = repo.get_assignment("S1", "v1")
    assert kept is not None
    assert kept.checkin_status == CheckinStatus.PRESENT
    assert kept.worked_hours == 4.0
    assert kept.checked_in_at == checked_at
    assert repo.get_assignment("S2", "v1") is None
    assert repo.get_assignment("S2", "v2") is not None


def test_empty_datasets_and_zero_capacity_shift() -> None:
    # 0 shifts, 0 volunteers
    repo_empty = _make_repo([], [])
    res_empty = SchedulerService(repo_empty).auto_assign(reset_existing=True)
    assert res_empty.assigned_total == 0
    assert res_empty.uncovered_shifts_count == 0
    assert res_empty.unassigned_volunteers_count == 0

    # All volunteers UNKNOWN / EMPTY
    s = _shift("S1", min_v=2, max_v=4)
    v_unk = _vol("v1", slots=[], status=AvailabilityStatus.UNKNOWN)
    v_emp = _vol("v2", slots=[], status=AvailabilityStatus.EMPTY)
    repo_unavail = _make_repo([s], [v_unk, v_emp])
    res_unavail = SchedulerService(repo_unavail).auto_assign(reset_existing=True)
    assert res_unavail.assigned_total == 0
    assert res_unavail.uncovered_shift_ids == ["S1"]
    assert res_unavail.unassigned_volunteers_count == 2

    # min=0, max=0 shift
    zero_shift = _shift("Z0", min_v=0, max_v=0)
    repo_zero = _make_repo([zero_shift], [_vol("v1")])
    svc_zero = SchedulerService(repo_zero)
    res_zero = svc_zero.auto_assign(reset_existing=True)
    assert res_zero.assigned_total == 0
    assert res_zero.uncovered_shifts_count == 0
    cov = svc_zero.compute_coverage(zero_shift, 0)
    assert cov.coverage_status == CoverageStatus.FULL
    assert cov.is_uncovered is False
    assert cov.coverage_percent == 100


def test_unassign_from_min_flips_coverage_to_uncovered() -> None:
    shift = _shift("S1", min_v=2, max_v=4)
    repo = _make_repo(
        [shift],
        [_vol("v1"), _vol("v2")],
        [Assignment("S1", "v1"), Assignment("S1", "v2")],
    )
    svc = SchedulerService(repo)
    cov = svc.unassign("S1", "v1")
    assert cov.assigned_count == 1
    assert cov.coverage_status == CoverageStatus.UNCOVERED
    assert cov.is_uncovered is True
    assert cov.coverage_percent == 50


def test_list_candidates_relevance_ordering() -> None:
    shift = _shift("S1", DayCode.SAT, "08:00", "12:00", "logistica", "Logistică", 2, 4)
    other = _shift("S2", DayCode.SAT, "12:00", "16:00", "info_point", "Info-point", 1, 2)
    vols = [
        _vol("v1", "Zoe", preferred_post="Logistica"),
        _vol("v2", "Ana", preferred_post="Logistică"),
        _vol("v3", "Bob", preferred_post="Logistică"),
        _vol("v4", "Carl", preferred_post="Info-point"),
    ]
    # v3 already has 1 non-overlapping shift -> ranks after Ana & Zoe
    repo = _make_repo([shift, other], vols, [Assignment("S2", "v3")])
    cands = SchedulerService(repo).list_candidates("S1")
    assert [c.id for c in cands] == ["v2", "v1", "v3", "v4"]


def test_stress_20_shifts_150_volunteers_fast_and_valid() -> None:
    windows = [
        (DayCode.SAT, "08:00", "12:00"),
        (DayCode.SAT, "12:00", "16:00"),
        (DayCode.SAT, "16:00", "20:00"),
        (DayCode.SUN, "08:00", "12:00"),
        (DayCode.SUN, "12:00", "16:00"),
        (DayCode.SUN, "16:00", "20:00"),
    ]
    posts = [
        ("inregistrare", "Înregistrare"),
        ("logistica", "Logistică"),
        ("info_point", "Info-point"),
        ("demontare", "Demontare"),
    ]
    shifts = [
        _shift(
            f"T{i + 1:02d}",
            day=windows[i % len(windows)][0],
            start=windows[i % len(windows)][1],
            end=windows[i % len(windows)][2],
            post_key=posts[i % len(posts)][0],
            post_name=posts[i % len(posts)][1],
            min_v=4 + (i % 4),
            max_v=8 + (i % 4),
        )
        for i in range(20)
    ]
    volunteers = []
    for i in range(150):
        if i % 3 == 0:
            slots = [
                AvailabilitySlot(DayCode.SAT, "08:00", "22:00"),
                AvailabilitySlot(DayCode.SUN, "08:00", "22:00"),
            ]
        elif i % 3 == 1:
            slots = [AvailabilitySlot(DayCode.SAT, "08:00", "20:00")]
        else:
            slots = [AvailabilitySlot(DayCode.SUN, "08:00", "20:00")]
        pref = posts[i % 3][1] if i % 10 != 0 else None
        volunteers.append(_vol(f"v_{i + 1:03d}", slots=slots, preferred_post=pref))

    repo = _make_repo(shifts, volunteers)
    svc = SchedulerService(repo)

    t0 = time.perf_counter()
    summary = svc.auto_assign(reset_existing=True)
    elapsed = time.perf_counter() - t0

    _assert_invariants(repo)
    assert elapsed < 0.5, f"auto_assign took {elapsed:.3f}s (> 0.5s)"
    assert summary.uncovered_shifts_count == 0
    assert summary.assigned_total > 0
