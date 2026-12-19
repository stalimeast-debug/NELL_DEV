import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Clock,
  Download,
  Printer,
  RefreshCw,
  Search,
  Users,
} from "lucide-react";
import { getPublicSchedule } from "../../shared/api/endpoints";
import type {
  CheckinStatus,
  CoverageStatus,
  DayCode,
  PublicScheduleResponse,
  ShiftWithAssignments,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card, type CardAccent } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { Input, Select } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Mascot } from "../../shared/ui/Mascot";
import { MetricCard } from "../../shared/ui/MetricCard";
import { StatusBadge } from "../../shared/ui/StatusBadge";
import { useToast } from "../../shared/ui/ToastProvider";
import { downloadCsv } from "../../shared/utils/exportCsv";
import { formatHours, formatRelativeTime } from "../../shared/utils/format";

function checkinDotTone(status: CheckinStatus): string {
  switch (status) {
    case "present":
      return "bg-[var(--success)]";
    case "late":
      return "bg-[var(--warning)]";
    case "absent":
      return "bg-[var(--danger)]";
    case "pending":
      return "bg-[var(--border-strong)]";
  }
}

function coverageBarTone(status: CoverageStatus): string {
  switch (status) {
    case "full":
      return "bg-[var(--info)]";
    case "covered":
      return "bg-[var(--success)]";
    case "uncovered":
      return "bg-[var(--danger)]";
  }
}

function coverageAccent(status: CoverageStatus): CardAccent {
  switch (status) {
    case "full":
      return "info";
    case "covered":
      return "success";
    case "uncovered":
      return "danger";
  }
}

const POLL_INTERVAL_MS = 20_000;

export function PublicSchedulePage() {
  const toast = useToast();

  const [data, setData] = useState<PublicScheduleResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const [selectedDay, setSelectedDay] = useState<DayCode | "">("");
  const [selectedPost, setSelectedPost] = useState("");
  const [selectedCoverage, setSelectedCoverage] = useState<CoverageStatus | "">(
    ""
  );
  const [search, setSearch] = useState("");

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    else setRefreshing(true);
    try {
      const res = await getPublicSchedule();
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

  const { days, posts } = useMemo(() => {
    const dayMap = new Map<DayCode, string>();
    const postMap = new Map<string, string>();
    for (const s of data?.shifts ?? []) {
      if (!dayMap.has(s.day)) dayMap.set(s.day, s.day_label);
      if (!postMap.has(s.post_key)) postMap.set(s.post_key, s.post_name);
    }
    return {
      days: Array.from(dayMap.entries()).map(([code, label]) => ({
        code,
        label,
      })),
      posts: Array.from(postMap.entries()).map(([key, name]) => ({
        key,
        name,
      })),
    };
  }, [data]);

  const filteredShifts = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (data?.shifts ?? []).filter((shift) => {
      if (selectedDay && shift.day !== selectedDay) return false;
      if (selectedPost && shift.post_key !== selectedPost) return false;
      if (selectedCoverage && shift.coverage_status !== selectedCoverage) {
        return false;
      }
      if (q) {
        const matchesShift =
          shift.id.toLowerCase().includes(q) ||
          shift.post_name.toLowerCase().includes(q);
        const matchesVolunteer = shift.assignments.some((a) =>
          a.volunteer_name.toLowerCase().includes(q)
        );
        if (!matchesShift && !matchesVolunteer) return false;
      }
      return true;
    });
  }, [data, selectedDay, selectedPost, selectedCoverage, search]);

  const groupedShifts = useMemo(() => {
    const groups: Array<{
      day: DayCode;
      dayLabel: string;
      shifts: ShiftWithAssignments[];
    }> = [];
    const map = new Map<DayCode, number>();

    for (const shift of filteredShifts) {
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
  }, [filteredShifts]);

  const handleExportCsv = () => {
    const headers = [
      "Shift ID",
      "Day",
      "Start",
      "End",
      "Post",
      "Assigned",
      "Min",
      "Max",
      "Coverage Status",
      "Volunteers",
      "Worked Hours",
    ];
    const rows = filteredShifts.map((shift) => {
      const workedSum =
        Math.round(
          shift.assignments.reduce((sum, a) => sum + a.worked_hours, 0) * 100
        ) / 100;
      return [
        shift.id,
        shift.day_label,
        shift.start_time,
        shift.end_time,
        shift.post_name,
        shift.assigned_count,
        shift.min_volunteers,
        shift.max_volunteers,
        shift.coverage_status,
        shift.assignments.map((a) => a.volunteer_name).join("; "),
        workedSum,
      ];
    });
    downloadCsv("volunteer-schedule.csv", headers, rows);
    toast.success("Exported volunteer-schedule.csv.");
  };

  const liveUnderstaffedCount = useMemo(
    () =>
      (data?.shifts ?? []).filter(
        (s) => Boolean(s.is_understaffed_live) && (s.absent_count ?? 0) > 0
      ).length,
    [data]
  );

  if (loading) return <LoadingState label="Loading public schedule..." />;

  const summary = data?.summary;
  const hoursPct =
    summary && summary.total_planned_hours > 0
      ? Math.min(
          100,
          Math.round(
            (summary.total_worked_hours / summary.total_planned_hours) * 100
          )
        )
      : 0;
  const hasFilters = Boolean(
    selectedDay || selectedPost || selectedCoverage || search.trim()
  );

  return (
    <div className="animate-ui-in space-y-6">
      {/* Showcase Header Band */}
      <Card padding="lg" className="space-y-5">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center">
            <Mascot
              pose={
                summary &&
                summary.total_shifts > 0 &&
                summary.uncovered_shifts === 0
                  ? "success"
                  : "welcome"
              }
              size="md"
              interactive
              tipAlign="left"
              tips={[
                summary
                  ? `${summary.covered_shifts} of ${summary.total_shifts} shifts covered right now!`
                  : "Live volunteer schedule is active!",
                summary
                  ? `${formatHours(summary.total_worked_hours)} logged across ${summary.unique_assigned_volunteers} volunteers.`
                  : "Every volunteer shift counts!",
                "Use Export CSV or Print to share the schedule (zero PII).",
                "Sign in as Volunteer to get your personal QR Pass.",
              ]}
            />
            <div className="min-w-0 space-y-2">
              <div className="inline-flex items-center gap-2 rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] px-3 py-1 text-xs font-semibold text-[var(--accent)]">
                <span
                  className="h-2 w-2 rounded-full bg-[var(--success)]"
                  aria-hidden="true"
                />
                <span>
                  Live Operations Board
                  {data?.generated_at
                    ? ` · Updated ${formatRelativeTime(data.generated_at)}`
                    : ""}
                </span>
              </div>
              <h1 className="text-2xl font-bold tracking-tight text-[var(--text)] sm:text-3xl">
                Public Schedule
              </h1>
              <p className="max-w-2xl text-sm text-[var(--text-muted)] sm:text-base">
                Real-time shift coverage, assigned volunteer roster, and logged
                event hours across all posts.
              </p>
            </div>
          </div>

          <div className="no-print flex flex-wrap items-center gap-2">
            <Button
              variant="primary"
              size="sm"
              leftIcon={<Download className="h-4 w-4" aria-hidden="true" />}
              disabled={filteredShifts.length === 0}
              onClick={handleExportCsv}
            >
              Export CSV
            </Button>
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<Printer className="h-4 w-4" aria-hidden="true" />}
              onClick={() => window.print()}
            >
              Print
            </Button>
            <Button
              variant="secondary"
              size="sm"
              loading={refreshing}
              leftIcon={<RefreshCw className="h-4 w-4" aria-hidden="true" />}
              onClick={() => void load(true)}
            >
              Refresh
            </Button>
          </div>
        </div>

        {/* Summary KPI Strip */}
        {summary && (
          <section
            aria-label="Event schedule summary"
            className="grid grid-cols-2 gap-3 border-t border-[var(--border)] pt-5 lg:grid-cols-4"
          >
            <MetricCard
              label="Total worked hours"
              value={formatHours(summary.total_worked_hours)}
              tone="success"
              icon={<Clock className="h-4 w-4" />}
              footer={
                <div className="space-y-1">
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]">
                    <div
                      className="h-full rounded-full bg-[var(--success)] transition-all"
                      style={{ width: `${hoursPct}%` }}
                    />
                  </div>
                  <p className="text-[11px] font-medium tabular-nums text-[var(--text-subtle)]">
                    {hoursPct}% of planned hours
                  </p>
                </div>
              }
            />
            <MetricCard
              label="Total planned hours"
              value={formatHours(summary.total_planned_hours)}
              hint="Across scheduled shifts"
              icon={<Calendar className="h-4 w-4" />}
            />
            <MetricCard
              label="Covered / Total shifts"
              value={`${summary.covered_shifts}/${summary.total_shifts}`}
              hint={
                summary.uncovered_shifts > 0
                  ? `${summary.uncovered_shifts} still uncovered`
                  : "All shifts covered"
              }
              tone={summary.uncovered_shifts > 0 ? "warning" : "success"}
              icon={<CheckCircle2 className="h-4 w-4" />}
            />
            <MetricCard
              label="Assigned volunteers"
              value={summary.unique_assigned_volunteers}
              hint="Unique people scheduled"
              tone="info"
              icon={<Users className="h-4 w-4" />}
            />
          </section>
        )}
      </Card>

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load()}
      />

      {liveUnderstaffedCount > 0 && (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-[var(--radius-lg)] border border-[var(--danger-border)] bg-[var(--danger-bg)] p-3.5 text-sm text-[var(--text)]"
        >
          <AlertTriangle
            className="mt-0.5 h-5 w-5 shrink-0 text-[var(--danger)]"
            aria-hidden="true"
          />
          <p>
            <strong>
              {liveUnderstaffedCount} shift
              {liveUnderstaffedCount === 1 ? "" : "s"} currently understaffed live
            </strong>{" "}
            due to reported absences. Active counts are shown on each shift card below.
          </p>
        </div>
      )}

      {/* Filter Bar (hidden in print) */}
      <Card padding="sm" className="no-print space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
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

          {hasFilters && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setSelectedDay("");
                setSelectedPost("");
                setSelectedCoverage("");
                setSearch("");
              }}
            >
              Clear filters
            </Button>
          )}
        </div>

        <div className="grid gap-2.5 sm:grid-cols-12">
          <div className="sm:col-span-6">
            <Input
              id="public-schedule-search"
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search post, shift ID, or volunteer name..."
              aria-label="Search public schedule"
              leftIcon={<Search className="h-4 w-4" />}
            />
          </div>
          <div className="sm:col-span-3">
            <Select
              id="public-schedule-post"
              aria-label="Filter by post"
              value={selectedPost}
              onChange={(e) => setSelectedPost(e.target.value)}
            >
              <option value="">All posts</option>
              {posts.map((p) => (
                <option key={p.key} value={p.key}>
                  {p.name}
                </option>
              ))}
            </Select>
          </div>
          <div className="sm:col-span-3">
            <Select
              id="public-schedule-status"
              aria-label="Filter by coverage status"
              value={selectedCoverage}
              onChange={(e) =>
                setSelectedCoverage(e.target.value as CoverageStatus | "")
              }
            >
              <option value="">All statuses</option>
              <option value="uncovered">Uncovered</option>
              <option value="covered">Covered</option>
              <option value="full">Full</option>
            </Select>
          </div>
        </div>
      </Card>

      {/* Subtle Attendance Legend */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-1 text-xs text-[var(--text-muted)]">
        <span className="font-semibold uppercase tracking-wide text-[var(--text-subtle)]">
          Showing {filteredShifts.length} shift
          {filteredShifts.length === 1 ? "" : "s"}
        </span>
        <div className="flex flex-wrap items-center gap-3">
          {(
            [
              ["present", "Present"],
              ["late", "Late"],
              ["absent", "Absent"],
              ["pending", "Pending"],
            ] as Array<[CheckinStatus, string]>
          ).map(([status, label]) => (
            <span key={status} className="inline-flex items-center gap-1.5">
              <span
                className={`h-2 w-2 rounded-full ${checkinDotTone(status)}`}
                aria-hidden="true"
              />
              <span>{label}</span>
            </span>
          ))}
        </div>
      </div>

      {/* Shifts Timeline Grouped by Day */}
      {groupedShifts.length === 0 ? (
        <EmptyState
          icon={<Calendar className="h-5 w-5" />}
          title="No shifts match your filters"
          description="Try resetting search or choosing all days and posts."
          action={
            hasFilters ? (
              <Button
                variant="secondary"
                onClick={() => {
                  setSelectedDay("");
                  setSelectedPost("");
                  setSelectedCoverage("");
                  setSearch("");
                }}
              >
                Reset filters
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="space-y-6">
          {groupedShifts.map((group) => (
            <section key={group.day} className="space-y-3">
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

              <div className="space-y-3">
                {group.shifts.map((shift) => (
                  <Card
                    key={shift.id}
                    padding="md"
                    accent={coverageAccent(shift.coverage_status)}
                    className="print-break-avoid"
                  >
                    <div className="flex flex-col gap-4 sm:flex-row">
                      {/* Time Dispatch Column */}
                      <div className="flex shrink-0 items-center justify-between gap-2 sm:w-36 sm:flex-col sm:items-start sm:justify-start sm:border-r sm:border-[var(--border)] sm:pr-4">
                        <div className="flex items-center gap-2 sm:flex-col sm:items-start sm:gap-1">
                          <span className="font-mono text-sm font-semibold tabular-nums text-[var(--text)]">
                            {shift.start_time}–{shift.end_time}
                          </span>
                          <span className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] px-2 py-0.5 font-mono text-xs font-semibold text-[var(--text-muted)]">
                            {shift.id} · {formatHours(shift.duration_hours)}
                          </span>
                        </div>
                        <div className="sm:hidden">
                          <StatusBadge status={shift.coverage_status} />
                        </div>
                      </div>

                      {/* Shift Content Column */}
                      <div className="min-w-0 flex-1 space-y-3">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="min-w-0">
                            <h3 className="text-base font-bold text-[var(--text)]">
                              {shift.post_name}
                            </h3>
                            <p className="mt-0.5 text-xs font-medium tabular-nums text-[var(--text-muted)]">
                              Coverage: {shift.assigned_count} /{" "}
                              {shift.min_volunteers}–{shift.max_volunteers}{" "}
                              volunteers ({shift.coverage_percent}%)
                              {(shift.absent_count ?? 0) > 0 && (
                                <>
                                  {" "}
                                  · Active:{" "}
                                  <strong
                                    className={
                                      shift.is_understaffed_live
                                        ? "text-[var(--danger)]"
                                        : "text-[var(--text)]"
                                    }
                                  >
                                    {shift.active_count ??
                                      Math.max(
                                        0,
                                        shift.assigned_count -
                                          (shift.absent_count ?? 0)
                                      )}
                                  </strong>
                                  {" "}({shift.absent_count} absent)
                                </>
                              )}
                            </p>
                          </div>
                          <div className="hidden items-center gap-1.5 sm:flex">
                            {Boolean(shift.is_understaffed_live) &&
                              (shift.absent_count ?? 0) > 0 && (
                                <span className="inline-flex items-center gap-1 rounded-full border border-[var(--danger-border)] bg-[var(--danger-bg)] px-2 py-0.5 text-xs font-semibold text-[var(--danger)]">
                                  <AlertTriangle
                                    className="h-3 w-3"
                                    aria-hidden="true"
                                  />
                                  <span>Understaffed live</span>
                                </span>
                              )}
                            <StatusBadge status={shift.coverage_status} />
                          </div>
                        </div>

                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]">
                          <div
                            className={`h-full rounded-full transition-all ${coverageBarTone(
                              shift.coverage_status
                            )}`}
                            style={{
                              width: `${Math.min(100, shift.coverage_percent)}%`,
                            }}
                          />
                        </div>

                        {shift.assignments.length === 0 ? (
                          <p className="text-xs text-[var(--text-subtle)]">
                            No volunteers assigned yet.
                          </p>
                        ) : (
                          <div className="flex flex-wrap gap-1.5">
                            {shift.assignments.map((a) => (
                              <span
                                key={a.volunteer_id}
                                className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface-elevated)] px-2.5 py-1 text-xs font-medium text-[var(--text)]"
                                title={`Check-in status: ${a.checkin_status}`}
                              >
                                <span
                                  className={`h-2 w-2 rounded-full ${checkinDotTone(
                                    a.checkin_status
                                  )}`}
                                  aria-hidden="true"
                                />
                                <span>{a.volunteer_name}</span>
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  </Card>
                ))}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
