import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  Calendar,
  Download,
  Printer,
  RefreshCw,
  Search,
  ShieldCheck,
} from "lucide-react";
import { getPublicSchedule, listEvents } from "../../shared/api/endpoints";
import { useActiveEvent } from "../../shared/auth/EventContext";
import type {
  CheckinStatus,
  CoverageStatus,
  DayCode,
  EventSummary,
  PublicScheduleResponse,
  ShiftWithAssignments,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { InlineAlert } from "../../shared/ui/InlineAlert";
import { Input, SelectField } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { PageContainer } from "../../shared/ui/PageContainer";
import { StatusBadge } from "../../shared/ui/StatusBadge";
import { useToast } from "../../shared/ui/ToastProvider";
import { WinterGarlandHero } from "../../shared/ui/WinterGarlandHero";
import { downloadCsv } from "../../shared/utils/exportCsv";
import { formatHours, formatRelativeTime } from "../../shared/utils/format";

function checkinDotTone(status: CheckinStatus): string {
  switch (status) {
    case "present":
      return "bg-[var(--success-solid)]";
    case "late":
      return "bg-[var(--warning-solid)]";
    case "absent":
      return "bg-[var(--danger-solid)]";
    case "pending":
      return "bg-[var(--border-strong)]";
  }
}

function coverageBarTone(status: CoverageStatus): string {
  switch (status) {
    case "full":
      return "bg-[var(--info-solid)]";
    case "covered":
      return "bg-[var(--accent)]";
    case "uncovered":
      return "bg-[var(--danger-solid)]";
  }
}

const POLL_INTERVAL_MS = 20_000;
const ALL_EVENTS_VALUE = "__all__";

export function PublicSchedulePage() {
  const toast = useToast();
  const { activeEventId } = useActiveEvent();

  const [data, setData] = useState<PublicScheduleResponse | null>(null);
  const [events, setEvents] = useState<EventSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const [selectedEventId, setSelectedEventId] = useState<string>(activeEventId || "");
  const [groupBy, setGroupBy] = useState<"day" | "event">("day");
  const [selectedDay, setSelectedDay] = useState<DayCode | "">("");
  const [selectedPost, setSelectedPost] = useState("");
  const [selectedCoverage, setSelectedCoverage] = useState<CoverageStatus | "">(
    ""
  );
  const [search, setSearch] = useState("");

  const rosterRedacted = data?.roster_redacted === true;

  useEffect(() => {
    let active = true;
    void listEvents()
      .then((res) => {
        if (active) {
          setEvents(res.items.filter((e) => e.status === "published"));
        }
      })
      .catch(() => {
        if (active) setEvents([]);
      });
    return () => {
      active = false;
    };
  }, []);

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      else setRefreshing(true);
      try {
        const params =
          selectedEventId === ALL_EVENTS_VALUE
            ? { all_events: true }
            : selectedEventId
            ? { event_id: selectedEventId }
            : undefined;
        const res = await getPublicSchedule(params);
        setData(res);
        if (!silent) setError(null);
      } catch (err) {
        if (!silent) setError(err);
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [selectedEventId]
  );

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
          shift.post_name.toLowerCase().includes(q) ||
          (shift.event_title?.toLowerCase().includes(q) ?? false);
        const matchesVolunteer =
          !rosterRedacted &&
          shift.assignments.some((a) =>
            a.volunteer_name.toLowerCase().includes(q)
          );
        if (!matchesShift && !matchesVolunteer) return false;
      }
      return true;
    });
  }, [data, selectedDay, selectedPost, selectedCoverage, search, rosterRedacted]);

  const groupedByDay = useMemo(() => {
    const groups: Array<{
      key: string;
      label: string;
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
          key: shift.day,
          label: shift.day_label,
          shifts: [shift],
        });
      }
    }
    return groups;
  }, [filteredShifts]);

  const groupedByEvent = useMemo(() => {
    const groups: Array<{
      key: string;
      label: string;
      shifts: ShiftWithAssignments[];
    }> = [];
    const map = new Map<string, number>();

    for (const shift of filteredShifts) {
      const eventKey = shift.event_id ?? "default";
      const eventLabel = shift.event_title || shift.event_id || "Event Schedule";
      const idx = map.get(eventKey);
      if (idx !== undefined) {
        groups[idx].shifts.push(shift);
      } else {
        map.set(eventKey, groups.length);
        groups.push({
          key: eventKey,
          label: eventLabel,
          shifts: [shift],
        });
      }
    }
    return groups;
  }, [filteredShifts]);

  const groupedShifts = groupBy === "event" ? groupedByEvent : groupedByDay;

  const handleEventChange = (nextEventId: string) => {
    setSelectedEventId(nextEventId);
    setSelectedDay("");
    setSelectedPost("");
    setGroupBy(nextEventId === ALL_EVENTS_VALUE ? "event" : "day");
  };

  const handleExportCsv = () => {
    const headers = [
      ...(selectedEventId === ALL_EVENTS_VALUE ? ["Event"] : []),
      "Shift ID",
      "Day",
      "Start",
      "End",
      "Post",
      "Assigned",
      "Min",
      "Max",
      "Coverage Status",
      ...(rosterRedacted ? [] : ["Volunteers"]),
      "Worked Hours",
    ];
    const rows = filteredShifts.map((shift) => {
      const workedSum =
        Math.round(
          shift.assignments.reduce((sum, a) => sum + a.worked_hours, 0) * 100
        ) / 100;
      return [
        ...(selectedEventId === ALL_EVENTS_VALUE
          ? [shift.event_title || shift.event_id || ""]
          : []),
        shift.id,
        shift.day_label,
        shift.start_time,
        shift.end_time,
        shift.post_name,
        shift.assigned_count,
        shift.min_volunteers,
        shift.max_volunteers,
        shift.coverage_status,
        ...(rosterRedacted
          ? []
          : [shift.assignments.map((a) => a.volunteer_name).join("; ")]),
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
    <div className="animate-ui-in pb-12">
      <WinterGarlandHero compact fullBleed>
        <div className="flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
          <div className="max-w-2xl space-y-2">
            <h1 className="font-display text-[length:var(--text-h1)] font-semibold leading-[var(--leading-heading)] tracking-[var(--tracking-heading)] text-[var(--hero-fg)]">
              Public Schedule
            </h1>
            <p className="text-sm leading-relaxed text-[var(--hero-muted)] sm:text-base">
              Real-time shift coverage, assigned volunteer roster, and logged event hours across all posts.
              {data?.generated_at ? ` Updated ${formatRelativeTime(data.generated_at)}.` : ""}
            </p>
          </div>

          <div className="no-print flex flex-wrap items-center gap-2">
            <Button
              variant="hero-outline"
              size="md"
              leftIcon={<Download className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
              disabled={filteredShifts.length === 0}
              onClick={handleExportCsv}
            >
              Export CSV
            </Button>
            <Button
              variant="lantern"
              size="md"
              leftIcon={<Printer className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
              onClick={() => window.print()}
            >
              Print
            </Button>
            <Button
              variant="hero-outline"
              size="md"
              loading={refreshing}
              leftIcon={<RefreshCw className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
              onClick={() => void load(true)}
            >
              Refresh
            </Button>
          </div>
        </div>
      </WinterGarlandHero>

      <PageContainer className="mt-6 space-y-6">
        {summary && (
          <dl className="almanac-ledger" aria-label="Event schedule summary">
            <div className="px-4 py-3.5">
              <dt className="text-xs font-medium text-[var(--text-muted)]">Shifts covered</dt>
              <dd className="mt-1 font-display text-2xl font-semibold tabular-nums text-[var(--text)]">
                {summary.covered_shifts} / {summary.total_shifts}
              </dd>
              {summary.uncovered_shifts > 0 && (
                <p className="mt-0.5 text-xs font-medium text-[var(--warning-fg)]">
                  {summary.uncovered_shifts} uncovered
                </p>
              )}
            </div>
            <div className="px-4 py-3.5">
              <dt className="text-xs font-medium text-[var(--text-muted)]">Assigned volunteers</dt>
              <dd className="mt-1 font-display text-2xl font-semibold tabular-nums text-[var(--text)]">
                {summary.unique_assigned_volunteers}
              </dd>
            </div>
            <div className="px-4 py-3.5">
              <dt className="text-xs font-medium text-[var(--text-muted)]">Event Worked Hours</dt>
              <dd className="mt-1 font-display text-2xl font-semibold tabular-nums text-[var(--accent)]">
                {formatHours(summary.total_worked_hours)}
              </dd>
              <p className="mt-0.5 text-xs tabular-nums text-[var(--text-muted)]">
                {hoursPct}% of planned
              </p>
            </div>
            <div className="px-4 py-3.5">
              <dt className="text-xs font-medium text-[var(--text-muted)]">Event Planned Hours</dt>
              <dd className="mt-1 font-display text-2xl font-semibold tabular-nums text-[var(--text)]">
                {formatHours(summary.total_planned_hours)}
              </dd>
            </div>
          </dl>
        )}

        <ErrorBanner
          error={error}
          onDismiss={() => setError(null)}
          onRetry={() => void load()}
        />

        {rosterRedacted && (
          <InlineAlert tone="info" title="Public privacy mode">
            Individual names and check-in statuses are hidden for public visitors. Sign in to view your team roster.
          </InlineAlert>
        )}

        {liveUnderstaffedCount > 0 && (
          <InlineAlert
            tone="danger"
            title={`${liveUnderstaffedCount} shift${liveUnderstaffedCount === 1 ? "" : "s"} currently understaffed live`}
          >
            Reported absences dropped active coverage below minimum. Live counts are shown on each shift card below.
          </InlineAlert>
        )}

        {/* Filter Bar (hidden in print) */}
        <div className="no-print space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by day">
              <button
                type="button"
                aria-pressed={selectedDay === ""}
                onClick={() => setSelectedDay("")}
                className={`min-h-[44px] rounded-full border px-4 text-sm font-semibold transition-colors ${
                  selectedDay === ""
                    ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                    : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-hover)]"
                }`}
              >
                All days
              </button>
              {days.map((d) => (
                <button
                  key={d.code}
                  type="button"
                  aria-pressed={selectedDay === d.code}
                  onClick={() => setSelectedDay(d.code)}
                  className={`min-h-[44px] rounded-full border px-4 text-sm font-semibold transition-colors ${
                    selectedDay === d.code
                      ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                      : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-hover)]"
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

          <Card padding="sm" variant="operate" className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-12 sm:items-end">
              <div className="sm:col-span-5">
                <SelectField
                  id="public-schedule-event"
                  label="Event"
                  value={selectedEventId}
                  onChange={(e) => handleEventChange(e.target.value)}
                >
                  <option value={ALL_EVENTS_VALUE}>All events</option>
                  {events.map((ev) => (
                    <option key={ev.id} value={ev.id}>
                      {ev.title}
                    </option>
                  ))}
                  {selectedEventId &&
                    selectedEventId !== ALL_EVENTS_VALUE &&
                    !events.some((ev) => ev.id === selectedEventId) && (
                      <option value={selectedEventId}>{selectedEventId}</option>
                    )}
                </SelectField>
              </div>
              <div className="sm:col-span-7">
                <div className="space-y-1.5">
                  <span className="block text-sm font-medium text-[var(--text)]">
                    Group by
                  </span>
                  <div
                    role="group"
                    aria-label="Group schedule by"
                    className="inline-flex w-full rounded-[var(--radius-sm)] border border-[var(--border-strong)] bg-[var(--surface-subtle)] p-0.5 sm:w-auto"
                  >
                    <button
                      type="button"
                      aria-pressed={groupBy === "day"}
                      onClick={() => setGroupBy("day")}
                      className={`min-h-[44px] flex-1 rounded-[var(--radius-xs)] px-4 text-sm font-semibold transition-colors sm:flex-none ${
                        groupBy === "day"
                          ? "bg-[var(--accent)] text-[var(--accent-fg)]"
                          : "text-[var(--text-secondary)] hover:text-[var(--text)]"
                      }`}
                    >
                      By Day
                    </button>
                    <button
                      type="button"
                      aria-pressed={groupBy === "event"}
                      onClick={() => setGroupBy("event")}
                      className={`min-h-[44px] flex-1 rounded-[var(--radius-xs)] px-4 text-sm font-semibold transition-colors sm:flex-none ${
                        groupBy === "event"
                          ? "bg-[var(--accent)] text-[var(--accent-fg)]"
                          : "text-[var(--text-secondary)] hover:text-[var(--text)]"
                      }`}
                    >
                      By Event
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <div className="grid gap-3 border-t border-[var(--border)] pt-3 sm:grid-cols-12 sm:items-end">
              <div className="sm:col-span-6">
                <Input
                  id="public-schedule-search"
                  type="search"
                  label="Search"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder={
                    rosterRedacted
                      ? "Post or shift ID..."
                      : "Post, shift ID, or volunteer name..."
                  }
                  aria-label="Search public schedule"
                  leftIcon={<Search className="h-4 w-4" strokeWidth={1.75} />}
                />
              </div>
              <div className="sm:col-span-3">
                <SelectField
                  id="public-schedule-post"
                  label="Post"
                  value={selectedPost}
                  onChange={(e) => setSelectedPost(e.target.value)}
                >
                  <option value="">All posts</option>
                  {posts.map((p) => (
                    <option key={p.key} value={p.key}>
                      {p.name}
                    </option>
                  ))}
                </SelectField>
              </div>
              <div className="sm:col-span-3">
                <SelectField
                  id="public-schedule-status"
                  label="Coverage"
                  value={selectedCoverage}
                  onChange={(e) =>
                    setSelectedCoverage(e.target.value as CoverageStatus | "")
                  }
                >
                  <option value="">All statuses</option>
                  <option value="uncovered">Uncovered</option>
                  <option value="covered">Covered</option>
                  <option value="full">Full</option>
                </SelectField>
              </div>
            </div>
          </Card>
        </div>

        {/* Attendance Legend */}
        <div className="flex flex-wrap items-center justify-between gap-2 px-1 text-xs text-[var(--text-muted)]">
          <span className="font-semibold tabular-nums text-[var(--text-secondary)]">
            Showing {filteredShifts.length} shift{filteredShifts.length === 1 ? "" : "s"}
          </span>
          {!rosterRedacted && (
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
          )}
        </div>

        {/* Shifts Timeline Grouped by Day */}
        {groupedShifts.length === 0 ? (
          <EmptyState
            icon={<Calendar className="h-5 w-5" strokeWidth={1.75} />}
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
              <section key={group.key} className="space-y-3">
                <div className="flex items-center gap-3">
                  <h2 className="shrink-0 font-display text-lg font-semibold text-[var(--text)]">
                    {group.label}
                  </h2>
                  <span className="shrink-0 rounded-full bg-[var(--surface-subtle)] px-2 py-0.5 font-mono text-xs tabular-nums text-[var(--text-muted)]">
                    {group.shifts.length}
                  </span>
                  <div className="h-px flex-1 bg-[var(--border)]" aria-hidden="true" />
                </div>

                <div className="space-y-3">
                  {group.shifts.map((shift) => {
                    const liveUnderstaffed =
                      Boolean(shift.is_understaffed_live) &&
                      (shift.absent_count ?? 0) > 0;
                    return (
                      <Card
                        key={`${shift.event_id ?? "default"}:${shift.id}`}
                        padding="md"
                        variant="operate"
                        className="print-break-avoid"
                      >
                        <div className="flex flex-col gap-4 sm:flex-row">
                          {/* Time Dispatch Column */}
                          <div className="flex shrink-0 items-center justify-between gap-2 sm:w-36 sm:flex-col sm:items-start sm:justify-start sm:border-r sm:border-[var(--border)] sm:pr-4">
                            <div className="flex items-center gap-2 sm:flex-col sm:items-start sm:gap-1">
                              <span className="font-mono text-sm font-semibold tabular-nums text-[var(--text)]">
                                {shift.start_time}–{shift.end_time}
                              </span>
                              <span className="rounded bg-[var(--surface-subtle)] px-2 py-0.5 font-mono text-xs font-medium text-[var(--text-secondary)]">
                                {shift.id} · {formatHours(shift.duration_hours)}
                              </span>
                              {groupBy === "event" && (
                                <span className="text-xs font-medium text-[var(--text-muted)]">
                                  {shift.day_label}
                                </span>
                              )}
                            </div>
                            <div className="sm:hidden">
                              <StatusBadge status={shift.coverage_status} />
                            </div>
                          </div>

                          {/* Shift Content Column */}
                          <div className="min-w-0 flex-1 space-y-3">
                            <div className="flex flex-wrap items-start justify-between gap-2">
                              <div className="min-w-0">
                                <div className="flex flex-wrap items-center gap-2">
                                  <h3 className="text-base font-bold text-[var(--text)]">
                                    {shift.post_name}
                                  </h3>
                                  {selectedEventId === ALL_EVENTS_VALUE &&
                                    groupBy === "day" &&
                                    (shift.event_title || shift.event_id) && (
                                      <StatusBadge tone="neutral">
                                        {shift.event_title || shift.event_id}
                                      </StatusBadge>
                                    )}
                                </div>
                                <p className="mt-0.5 text-xs font-medium tabular-nums text-[var(--text-muted)]">
                                  Coverage: {shift.assigned_count} / {shift.min_volunteers}–{shift.max_volunteers} volunteers ({shift.coverage_percent}%)
                                  {(shift.absent_count ?? 0) > 0 && (
                                    <>
                                      {" "}· Active:{" "}
                                      <strong
                                        className={
                                          shift.is_understaffed_live
                                            ? "text-[var(--danger-fg)]"
                                            : "text-[var(--text)]"
                                        }
                                      >
                                        {shift.active_count ??
                                          Math.max(
                                            0,
                                            shift.assigned_count - (shift.absent_count ?? 0)
                                          )}
                                      </strong>{" "}
                                      ({shift.absent_count} absent)
                                    </>
                                  )}
                                </p>
                              </div>
                              <div className="hidden items-center gap-1.5 sm:flex">
                                {liveUnderstaffed && (
                                  <StatusBadge
                                    tone="danger"
                                    icon={<AlertTriangle className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />}
                                  >
                                    Understaffed live
                                  </StatusBadge>
                                )}
                                <StatusBadge status={shift.coverage_status} />
                              </div>
                            </div>

                            <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]">
                              <div
                                className={`h-full rounded-full transition-all ${
                                  liveUnderstaffed
                                    ? "bg-[var(--danger-solid)]"
                                    : coverageBarTone(shift.coverage_status)
                                }`}
                                style={{
                                  width: `${Math.min(100, shift.coverage_percent)}%`,
                                }}
                              />
                            </div>

                            {rosterRedacted ? (
                              <p className="text-xs font-medium text-[var(--text-muted)]">
                                {shift.assigned_count === 0
                                  ? "No volunteers assigned yet."
                                  : `${shift.assigned_count} volunteer${
                                      shift.assigned_count === 1 ? "" : "s"
                                    } assigned — roster hidden for public visitors.`}
                              </p>
                            ) : shift.assignments.length === 0 ? (
                              <p className="text-xs text-[var(--text-muted)]">
                                No volunteers assigned yet.
                              </p>
                            ) : (
                              <div className="flex flex-wrap gap-1.5">
                                {shift.assignments.map((a) => (
                                  <span
                                    key={a.volunteer_id}
                                    className="inline-flex items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-1 text-xs font-medium text-[var(--text)]"
                                    title={`Check-in status: ${a.checkin_status}`}
                                  >
                                    <span
                                      className={`h-2 w-2 rounded-full ${checkinDotTone(a.checkin_status)}`}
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
                    );
                  })}
                </div>
              </section>
            ))}
          </div>
        )}

        <p className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
          <ShieldCheck
            className="h-4 w-4 shrink-0 text-[var(--accent)]"
            strokeWidth={1.75}
            aria-hidden="true"
          />
          <span>
            Privacy guarantee: email, phone, and age fields are physically omitted from public schedule responses.
          </span>
        </p>
      </PageContainer>
    </div>
  );
}
