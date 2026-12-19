import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckSquare, ChevronRight, RefreshCw } from "lucide-react";
import { listShifts } from "../../shared/api/endpoints";
import type {
  CoverageStatus,
  DayCode,
  ShiftsResponse,
  ShiftWithAssignments,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { MetricCard } from "../../shared/ui/MetricCard";
import { PageHeader } from "../../shared/ui/PageHeader";
import { StatusBadge } from "../../shared/ui/StatusBadge";
import { formatHours } from "../../shared/utils/format";
import { NotificationsDrawerButton } from "../schedule/NotificationsDrawer";

function countAttendance(shift: ShiftWithAssignments) {
  let present = 0;
  let late = 0;
  let absent = 0;
  let pending = 0;
  for (const a of shift.assignments) {
    if (a.checkin_status === "present") present += 1;
    else if (a.checkin_status === "late") late += 1;
    else if (a.checkin_status === "absent") absent += 1;
    else pending += 1;
  }
  const total = shift.assignments.length;
  const checked = present + late + absent;
  return { present, late, absent, pending, total, checked };
}

function stripeClass(status: CoverageStatus): string {
  switch (status) {
    case "full":
      return "border-l-[3px] border-l-[var(--info)]";
    case "covered":
      return "border-l-[3px] border-l-[var(--success)]";
    case "uncovered":
      return "border-l-[3px] border-l-[var(--danger)]";
  }
}

const POLL_INTERVAL_MS = 20_000;

export function CheckinShiftsPage() {
  const [data, setData] = useState<ShiftsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const [selectedDay, setSelectedDay] = useState<DayCode | "">("");
  const [onlyPending, setOnlyPending] = useState(false);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    else setRefreshing(true);
    try {
      const res = await listShifts();
      setData(res);
      if (!silent) setError(null);
    } catch (err) {
      if (!silent) setError(err);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void load(false);
  }, [load]);

  // 20-second visibility-aware polling
  useEffect(() => {
    const intervalId = window.setInterval(() => {
      if (!document.hidden) {
        void load(true);
      }
    }, POLL_INTERVAL_MS);

    const handleVisibility = () => {
      if (!document.hidden) {
        void load(true);
      }
    };
    document.addEventListener("visibilitychange", handleVisibility);

    return () => {
      window.clearInterval(intervalId);
      document.removeEventListener("visibilitychange", handleVisibility);
    };
  }, [load]);

  const { days, summary } = useMemo(() => {
    const items = data?.items ?? [];
    const dayMap = new Map<DayCode, string>();
    let totalSlots = 0;
    let checkedSlots = 0;
    let pendingSlots = 0;

    for (const s of items) {
      if (!dayMap.has(s.day)) dayMap.set(s.day, s.day_label);
      const counts = countAttendance(s);
      totalSlots += counts.total;
      checkedSlots += counts.checked;
      pendingSlots += counts.pending;
    }

    return {
      days: Array.from(dayMap.entries()).map(([code, label]) => ({
        code,
        label,
      })),
      summary: { totalSlots, checkedSlots, pendingSlots },
    };
  }, [data]);

  const groupedShifts = useMemo(() => {
    const items = (data?.items ?? []).filter((shift) => {
      if (selectedDay && shift.day !== selectedDay) return false;
      if (onlyPending && countAttendance(shift).pending === 0) return false;
      return true;
    });

    const groups: Array<{
      day: DayCode;
      dayLabel: string;
      shifts: ShiftWithAssignments[];
    }> = [];
    const map = new Map<DayCode, number>();

    for (const shift of items) {
      const idx = map.get(shift.day);
      if (idx !== undefined) {
        groups[idx].shifts.push(shift);
      } else {
        map.set(shift.day, groups.length);
        groups.push({
          day: shift.day,
          dayLabel: shift.day_label,
          shifts: [shift],
        });
      }
    }
    return groups;
  }, [data, selectedDay, onlyPending]);

  const liveUnderstaffedShifts = useMemo(
    () =>
      (data?.items ?? []).filter(
        (s) => Boolean(s.is_understaffed_live) && (s.absent_count ?? 0) > 0
      ),
    [data]
  );

  if (loading) return <LoadingState label="Loading shifts for check-in..." />;

  const overallPercent =
    summary.totalSlots > 0
      ? Math.round((summary.checkedSlots / summary.totalSlots) * 100)
      : 0;

  return (
    <div className="animate-ui-in space-y-5">
      <PageHeader
        title="Mobile Check-in"
        subtitle="Select a shift to mark volunteer attendance or scan QR passes."
        actions={
          <>
            <NotificationsDrawerButton />
            <Button
              variant="secondary"
              loading={refreshing}
              leftIcon={<RefreshCw className="h-4 w-4" aria-hidden="true" />}
              onClick={() => void load(true)}
            >
              Refresh
            </Button>
          </>
        }
      />

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load()}
      />

      {liveUnderstaffedShifts.length > 0 && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-[var(--radius-lg)] border border-[var(--danger-border)] bg-[var(--danger-bg)] p-3.5 text-sm text-[var(--text)]"
        >
          <AlertTriangle
            className="mt-0.5 h-5 w-5 shrink-0 text-[var(--danger)]"
            aria-hidden="true"
          />
          <div>
            <p className="font-semibold">
              {liveUnderstaffedShifts.length} shift
              {liveUnderstaffedShifts.length === 1 ? "" : "s"} understaffed live
            </p>
            <p className="mt-0.5 text-xs text-[var(--text-muted)]">
              Open a flagged shift to swap in an available replacement:{" "}
              {liveUnderstaffedShifts
                .map(
                  (s) =>
                    `${s.id} (${s.active_count ?? s.assigned_count}/${s.min_volunteers} active)`
                )
                .join(", ")}
              .
            </p>
          </div>
        </div>
      )}

      <section
        aria-label="Check-in summary metrics"
        className="grid grid-cols-3 gap-2.5 sm:gap-3"
      >
        <MetricCard
          label="Checked"
          value={`${summary.checkedSlots}/${summary.totalSlots}`}
          tone="success"
        />
        <MetricCard
          label="Pending"
          value={summary.pendingSlots}
          tone={summary.pendingSlots > 0 ? "warning" : "neutral"}
        />
        <MetricCard label="Progress" value={`${overallPercent}%`} />
      </section>

      <Card padding="sm" className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setSelectedDay("")}
            className={`min-h-[44px] rounded-[var(--radius-md)] border px-3.5 text-sm font-semibold transition-colors ${
              selectedDay === ""
                ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]"
            }`}
          >
            All days
          </button>
          {days.map((d) => (
            <button
              key={d.code}
              type="button"
              onClick={() => setSelectedDay(d.code)}
              className={`min-h-[44px] rounded-[var(--radius-md)] border px-3.5 text-sm font-semibold transition-colors ${
                selectedDay === d.code
                  ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                  : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]"
              }`}
            >
              {d.label}
            </button>
          ))}
        </div>

        <button
          type="button"
          aria-pressed={onlyPending}
          onClick={() => setOnlyPending((prev) => !prev)}
          className={`inline-flex min-h-[44px] items-center gap-2 rounded-[var(--radius-md)] border px-3.5 text-sm font-semibold transition-colors ${
            onlyPending
              ? "border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning)]"
              : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-subtle)]"
          }`}
        >
          <span
            className={`h-2 w-2 rounded-full ${
              onlyPending ? "bg-[var(--warning)]" : "bg-[var(--border-strong)]"
            }`}
            aria-hidden="true"
          />
          <span>Pending only</span>
        </button>
      </Card>

      {groupedShifts.length === 0 ? (
        <EmptyState
          icon={<CheckSquare className="h-5 w-5" />}
          title="No shifts to display"
          description="Try selecting all days or disabling the pending-only filter."
          action={
            <Button
              variant="secondary"
              onClick={() => {
                setSelectedDay("");
                setOnlyPending(false);
              }}
            >
              Show all shifts
            </Button>
          }
        />
      ) : (
        <div className="space-y-6">
          {groupedShifts.map((group) => (
            <section key={group.day} className="space-y-2.5">
              <div className="flex items-center gap-3">
                <h2 className="shrink-0 text-xs font-bold uppercase tracking-wider text-[var(--text-subtle)]">
                  {group.dayLabel} · {group.shifts.length} shift
                  {group.shifts.length === 1 ? "" : "s"}
                </h2>
                <div
                  className="h-px flex-1 bg-[var(--border)]"
                  aria-hidden="true"
                />
              </div>

              <div className="space-y-2.5">
                {group.shifts.map((shift) => {
                  const counts = countAttendance(shift);
                  const pct =
                    counts.total > 0
                      ? Math.round((counts.checked / counts.total) * 100)
                      : 0;

                  return (
                    <Link
                      key={shift.id}
                      to={`/checkin/${shift.id}`}
                      style={{ boxShadow: "var(--shadow-card)" }}
                      className={`block rounded-[var(--radius-lg)] border border-[var(--border)] bg-[var(--surface)] p-4 transition-all hover:border-[var(--border-strong)] hover:bg-[var(--surface-elevated)] active:scale-[0.995] ${stripeClass(
                        shift.coverage_status
                      )}`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] px-2 py-0.5 font-mono text-xs font-semibold text-[var(--text)]">
                              {shift.id}
                            </span>
                            <span className="font-mono text-xs font-semibold tabular-nums text-[var(--text-muted)]">
                              {shift.start_time}–{shift.end_time}
                            </span>
                          </div>
                          <p className="mt-1.5 text-base font-bold text-[var(--text)]">
                            {shift.post_name}
                          </p>
                          <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                            {formatHours(shift.duration_hours)} · {counts.total}{" "}
                            assigned
                          </p>
                        </div>

                        <div className="flex shrink-0 items-center gap-1.5">
                          {Boolean(shift.is_understaffed_live) &&
                            (shift.absent_count ?? 0) > 0 && (
                              <span className="inline-flex items-center gap-1 rounded-full border border-[var(--danger-border)] bg-[var(--danger-bg)] px-2 py-0.5 text-xs font-semibold text-[var(--danger)]">
                                <AlertTriangle
                                  className="h-3 w-3"
                                  aria-hidden="true"
                                />
                                <span>
                                  {shift.active_count ?? counts.total - counts.absent}/
                                  {shift.min_volunteers}
                                </span>
                              </span>
                            )}
                          <StatusBadge status={shift.coverage_status} />
                          <ChevronRight
                            className="h-5 w-5 text-[var(--text-subtle)]"
                            aria-hidden="true"
                          />
                        </div>
                      </div>

                      {counts.total > 0 && (
                        <div className="mt-3 space-y-2">
                          <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]">
                            <div
                              className="h-full rounded-full bg-[var(--success)] transition-all"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                          <div className="flex flex-wrap items-center gap-2 text-xs tabular-nums text-[var(--text-muted)]">
                            <span className="font-semibold text-[var(--text)]">
                              {counts.checked}/{counts.total} checked
                            </span>
                            {counts.present > 0 && (
                              <span>{counts.present} present</span>
                            )}
                            {counts.late > 0 && <span>{counts.late} late</span>}
                            {counts.absent > 0 && (
                              <span>{counts.absent} absent</span>
                            )}
                            {counts.pending > 0 && (
                              <span>{counts.pending} pending</span>
                            )}
                          </div>
                        </div>
                      )}
                    </Link>
                  );
                })}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
