import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  ArrowLeftRight,
  Check,
  Clock,
  QrCode,
  RefreshCw,
  RotateCcw,
  Search,
  Users,
  X,
} from "lucide-react";
import { ApiError } from "../../shared/api/client";
import { checkin, listShifts } from "../../shared/api/endpoints";
import type {
  Assignment,
  CheckinStatus,
  ShiftWithAssignments,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { InlineAlert } from "../../shared/ui/InlineAlert";
import { Input } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { PageContainer } from "../../shared/ui/PageContainer";
import { PageHeader } from "../../shared/ui/PageHeader";
import { StatusBadge } from "../../shared/ui/StatusBadge";
import { useToast } from "../../shared/ui/ToastProvider";
import { formatHours, formatTime } from "../../shared/utils/format";
import {
  QuickSwapModal,
  type QuickSwapTarget,
} from "../shifts/QuickSwapModal";
import { QrCheckinModal } from "./QrCheckinModal";

const POLL_INTERVAL_MS = 20_000;

const LATE_MINUTE_CHIPS = [5, 10, 15, 30, 45, 60] as const;

const STATUS_FILTER_OPTIONS: Array<{
  value: CheckinStatus | "all";
  label: string;
}> = [
  { value: "all", label: "All" },
  { value: "pending", label: "Pending" },
  { value: "present", label: "Present" },
  { value: "late", label: "Late" },
  { value: "absent", label: "Absent" },
];

export function CheckinDetailPage() {
  const { shiftId = "" } = useParams();
  const toast = useToast();

  const [allShifts, setAllShifts] = useState<ShiftWithAssignments[]>([]);
  const [shift, setShift] = useState<ShiftWithAssignments | null>(null);
  const [eventHours, setEventHours] = useState<number | null>(null);
  const [volunteerTotals, setVolunteerTotals] = useState<Record<string, number>>(
    {}
  );
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);

  // Filters
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<CheckinStatus | "all">("all");

  // Inline late-minute adjustment controls
  const [openLateId, setOpenLateId] = useState<string | null>(null);
  const [customLateByVol, setCustomLateByVol] = useState<Record<string, string>>(
    {}
  );

  // QR modal & Quick Swap modal
  const [qrOpen, setQrOpen] = useState(false);
  const [swapTarget, setSwapTarget] = useState<QuickSwapTarget | null>(null);

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      else setRefreshing(true);
      try {
        const res = await listShifts();
        setAllShifts(res.items);
        setShift(res.items.find((s) => s.id === shiftId) ?? null);
        if (!silent) setError(null);
      } catch (err) {
        if (!silent) setError(err);
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [shiftId]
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

  const submitCheckin = useCallback(
    async (
      assignment: Assignment,
      status: CheckinStatus,
      lateMinutes?: number,
      options?: { fromQr?: boolean }
    ) => {
      setError(null);
      setBusyId(assignment.volunteer_id);
      try {
        const payload =
          status === "late"
            ? { checkin_status: status, late_minutes: lateMinutes ?? 15 }
            : { checkin_status: status };
        const res = await checkin(shiftId, assignment.volunteer_id, payload);

        setEventHours(res.event_total_worked_hours);
        setVolunteerTotals((prev) => ({
          ...prev,
          [assignment.volunteer_id]: res.volunteer_total_worked_hours,
        }));
        setShift((prev) => {
          if (!prev) return prev;
          const nextAssignments = prev.assignments.map((a) =>
            a.volunteer_id === assignment.volunteer_id ? res.assignment : a
          );
          const nextAbsent = nextAssignments.filter(
            (a) => a.checkin_status === "absent"
          ).length;
          const nextActive = Math.max(0, nextAssignments.length - nextAbsent);
          return {
            ...prev,
            assignments: nextAssignments,
            absent_count: nextAbsent,
            active_count: nextActive,
            is_understaffed_live: nextActive < prev.min_volunteers,
          };
        });

        if (status === "late") {
          setOpenLateId(assignment.volunteer_id);
          setCustomLateByVol((prev) => ({
            ...prev,
            [assignment.volunteer_id]: String(res.assignment.late_minutes),
          }));
        } else if (openLateId === assignment.volunteer_id) {
          setOpenLateId(null);
        }

        if (options?.fromQr && status === "present") {
          toast.success(`${assignment.volunteer_name} checked in as Present`, {
            label: "Mark Late",
            onClick: () => {
              void submitCheckin(res.assignment, "late", 15);
            },
          });
        } else {
          const statusText =
            status === "late"
              ? `Late (${res.assignment.late_minutes} min)`
              : status.charAt(0).toUpperCase() + status.slice(1);
          toast.success(
            `${assignment.volunteer_name}: ${statusText} (${formatHours(
              res.assignment.worked_hours
            )})`
          );
        }
      } catch (err) {
        if (
          err instanceof ApiError &&
          (err.status === 404 || err.status === 409)
        ) {
          const msg = `${extractErrorMessage(err)} Shift roster was reloaded.`;
          setError(msg);
          toast.error(msg);
          await load(true);
        } else {
          setError(err);
          toast.error(extractErrorMessage(err));
        }
      } finally {
        setBusyId(null);
      }
    },
    [shiftId, openLateId, toast, load]
  );

  const stats = useMemo(() => {
    const list = shift?.assignments ?? [];
    let present = 0;
    let late = 0;
    let absent = 0;
    let pending = 0;
    let shiftWorkedHours = 0;

    for (const a of list) {
      shiftWorkedHours += a.worked_hours;
      if (a.checkin_status === "present") present += 1;
      else if (a.checkin_status === "late") late += 1;
      else if (a.checkin_status === "absent") absent += 1;
      else pending += 1;
    }

    const total = list.length;
    const marked = present + late + absent;
    const pct = total > 0 ? Math.round((marked / total) * 100) : 0;

    return {
      present,
      late,
      absent,
      pending,
      total,
      marked,
      pct,
      shiftWorkedHours: Math.round(shiftWorkedHours * 100) / 100,
    };
  }, [shift]);

  const filteredAssignments = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (shift?.assignments ?? []).filter((a) => {
      if (statusFilter !== "all" && a.checkin_status !== statusFilter) {
        return false;
      }
      if (q && !a.volunteer_name.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
  }, [shift, search, statusFilter]);

  const absentCount = shift?.absent_count ?? stats.absent;
  const activeCount =
    shift?.active_count ?? Math.max(0, stats.total - absentCount);
  const isUnderstaffedLive = Boolean(
    shift && (shift.is_understaffed_live ?? activeCount < shift.min_volunteers)
  );

  if (loading) return <LoadingState label="Loading shift roster..." />;

  return (
    <PageContainer className="animate-ui-in space-y-4 py-5 md:py-7 md:pb-12">
      {/* Horizontal 1-tap shift switcher */}
      {allShifts.length > 1 && (
        <nav
          className="flex min-w-0 items-center gap-2 overflow-x-auto pb-1"
          aria-label="Quick switch shift"
        >
          {allShifts.slice(0, 8).map((s) => {
            const active = s.id === shift?.id;
            return (
              <Link
                key={s.id}
                to={`/checkin/${s.id}`}
                aria-current={active ? "page" : undefined}
                className={`inline-flex min-h-[44px] shrink-0 items-center gap-1.5 rounded-[var(--radius-sm)] border px-3 text-sm font-semibold transition-colors ${
                  active
                    ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                    : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--text)]"
                }`}
              >
                <span className="font-mono text-xs">{s.id}</span>
                <span className="whitespace-nowrap">{s.post_name}</span>
              </Link>
            );
          })}
        </nav>
      )}

      <PageHeader
        operateHeading
        title={shift ? `${shift.id} · ${shift.post_name}` : `Shift ${shiftId}`}
        subtitle={
          shift
            ? `${shift.day_label} · ${shift.start_time}–${shift.end_time} (${formatHours(
                shift.duration_hours
              )})`
            : "Shift not found."
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              loading={refreshing}
              leftIcon={<RefreshCw className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
              onClick={() => void load(true)}
            >
              Refresh
            </Button>
            {shift && (
              <Button
                variant="primary"
                size="sm"
                leftIcon={<QrCode className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
                onClick={() => setQrOpen(true)}
              >
                Scan QR
              </Button>
            )}
            <Link
              to="/checkin"
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-hover)]"
            >
              <ArrowLeft className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
              <span>All shifts</span>
            </Link>
          </div>
        }
      />

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load(false)}
      />

      {shift && isUnderstaffedLive && (
        <InlineAlert
          tone="danger"
          title={`Understaffed live: ${activeCount} active of ${shift.min_volunteers} required`}
        >
          {absentCount > 0
            ? `${absentCount} volunteer(s) marked absent. Tap Swap on a row below to bring in a replacement.`
            : "Assigned count is below minimum. Tap Swap if a replacement is needed."}
        </InlineAlert>
      )}

      {!shift ? (
        <EmptyState
          mascot={false}
          icon={<Users className="h-5 w-5" strokeWidth={1.75} />}
          title={`Shift ${shiftId} was not found`}
          description="Return to the check-in list to pick an active shift."
          action={
            <Link
              to="/checkin"
              className="inline-flex min-h-[44px] items-center rounded-[var(--radius-md)] bg-[var(--accent)] px-4 text-sm font-semibold text-[var(--accent-fg)]"
            >
              Back to shifts
            </Link>
          }
        />
      ) : (
        <>
          {/* Compact Field Dispatch Progress Console */}
          <Card padding="md" variant="operate" className="space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <div className="flex items-baseline gap-2">
                <span className="text-xl font-bold tabular-nums text-[var(--text)]">
                  {stats.marked}/{stats.total}
                </span>
                <span className="text-sm font-medium text-[var(--text-muted)]">
                  checked in ({stats.pct}%)
                </span>
              </div>
              <div className="text-right text-sm tabular-nums">
                <span className="font-bold text-[var(--text)]">
                  {formatHours(stats.shiftWorkedHours)}
                </span>{" "}
                <span className="text-[var(--text-muted)]">shift</span>
                {eventHours !== null && (
                  <span className="ml-2 rounded-full border border-[var(--success-border)] bg-[var(--success-bg)] px-2 py-0.5 text-xs font-semibold text-[var(--success-fg)]">
                    Event: {formatHours(eventHours)}
                  </span>
                )}
              </div>
            </div>

            <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]">
              <div
                className="h-full rounded-full bg-[var(--success-solid)] transition-all duration-300"
                style={{ width: `${stats.pct}%` }}
              />
            </div>

            <div className="grid grid-cols-4 gap-2 pt-0.5 text-center">
              <div className="rounded-[var(--radius-sm)] border border-[var(--success-border)] bg-[var(--success-bg)] px-2 py-1.5">
                <p className="text-base font-bold tabular-nums text-[var(--success-fg)]">
                  {stats.present}
                </p>
                <p className="text-[11px] font-medium text-[var(--text-muted)]">
                  Present
                </p>
              </div>
              <div className="rounded-[var(--radius-sm)] border border-[var(--warning-border)] bg-[var(--warning-bg)] px-2 py-1.5">
                <p className="text-base font-bold tabular-nums text-[var(--warning-fg)]">
                  {stats.late}
                </p>
                <p className="text-[11px] font-medium text-[var(--text-muted)]">
                  Late
                </p>
              </div>
              <div className="rounded-[var(--radius-sm)] border border-[var(--danger-border)] bg-[var(--danger-bg)] px-2 py-1.5">
                <p className="text-base font-bold tabular-nums text-[var(--danger-fg)]">
                  {stats.absent}
                </p>
                <p className="text-[11px] font-medium text-[var(--text-muted)]">
                  Absent
                </p>
              </div>
              <div className="rounded-[var(--radius-sm)] border border-[var(--neutral-border)] bg-[var(--neutral-bg)] px-2 py-1.5">
                <p className="text-base font-bold tabular-nums text-[var(--text)]">
                  {stats.pending}
                </p>
                <p className="text-[11px] font-medium text-[var(--text-muted)]">
                  Pending
                </p>
              </div>
            </div>
          </Card>

          {/* Search & Status Filters */}
          {shift.assignments.length > 0 && (
            <Card padding="sm" variant="operate" className="space-y-3">
              <Input
                id="checkin-roster-search"
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search volunteer by name..."
                aria-label="Search volunteer by name"
                leftIcon={<Search className="h-4 w-4" strokeWidth={1.75} />}
              />

              <div className="flex flex-wrap gap-2">
                {STATUS_FILTER_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    aria-pressed={statusFilter === opt.value}
                    onClick={() => setStatusFilter(opt.value)}
                    className={`min-h-[44px] rounded-[var(--radius-md)] border px-3 text-sm font-semibold transition-colors ${
                      statusFilter === opt.value
                        ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                        : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-hover)]"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            </Card>
          )}

          {/* Roster Cards */}
          {shift.assignments.length === 0 ? (
            <EmptyState
              mascot={false}
              icon={<Users className="h-5 w-5" strokeWidth={1.75} />}
              title="No volunteers assigned to this shift"
              description="Once an organizer assigns volunteers to this shift, they will appear here for check-in."
            />
          ) : filteredAssignments.length === 0 ? (
            <EmptyState
              mascot={false}
              icon={<Users className="h-5 w-5" strokeWidth={1.75} />}
              title="No matching volunteers"
              description="Clear the search text or choose All to view the full roster."
              action={
                <Button
                  variant="secondary"
                  onClick={() => {
                    setSearch("");
                    setStatusFilter("all");
                  }}
                >
                  Clear filters
                </Button>
              }
            />
          ) : (
            <div className="space-y-3">
              {filteredAssignments.map((a) => {
                const isBusy = busyId === a.volunteer_id;
                const checkedAt = formatTime(a.checked_in_at);
                const volunteerTotal = volunteerTotals[a.volunteer_id];
                const showLateChips =
                  a.checkin_status === "late" || openLateId === a.volunteer_id;
                const customInputValue =
                  customLateByVol[a.volunteer_id] ??
                  String(a.late_minutes > 0 ? a.late_minutes : 15);

                return (
                  <Card
                    key={a.volunteer_id}
                    padding="md"
                    variant="operate"
                    className="space-y-3"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="text-base font-bold text-[var(--text)]">
                          {a.volunteer_name}
                        </p>
                        <p className="mt-0.5 text-sm tabular-nums text-[var(--text-muted)]">
                          Worked:{" "}
                          <strong className="text-[var(--text)]">
                            {formatHours(a.worked_hours)}
                          </strong>
                          {a.late_minutes > 0
                            ? ` · Late ${a.late_minutes} min`
                            : ""}
                          {checkedAt ? ` · ${checkedAt}` : ""}
                        </p>
                        {volunteerTotal !== undefined && (
                          <p className="mt-0.5 text-xs font-semibold tabular-nums text-[var(--success-fg)]">
                            Volunteer total worked:{" "}
                            {formatHours(volunteerTotal)}
                          </p>
                        )}
                      </div>

                      <div className="flex shrink-0 flex-col items-end gap-1">
                        <StatusBadge status={a.checkin_status} />
                        <div className="flex items-center gap-2">
                          <Button
                            variant={
                              a.checkin_status === "absent" ||
                              isUnderstaffedLive
                                ? "danger"
                                : "secondary"
                            }
                            size="sm"
                            disabled={isBusy}
                            leftIcon={
                              <ArrowLeftRight
                                className="h-3.5 w-3.5"
                                strokeWidth={1.75}
                                aria-hidden="true"
                              />
                            }
                            onClick={() =>
                              setSwapTarget({ shift, assignment: a })
                            }
                          >
                            Swap
                          </Button>
                          {a.checkin_status !== "pending" && (
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => void submitCheckin(a, "pending")}
                              className="inline-flex min-h-[44px] items-center gap-1 px-1 text-xs font-semibold text-[var(--text-muted)] hover:text-[var(--text)] disabled:opacity-50"
                            >
                              <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
                              <span>Reset</span>
                            </button>
                          )}
                        </div>
                      </div>
                    </div>

                    {/* 3 equal 1-tap tactile buttons (>= 52px height) */}
                    <div className="grid grid-cols-3 gap-2">
                      <button
                        type="button"
                        disabled={isBusy}
                        aria-pressed={a.checkin_status === "present"}
                        onClick={() => void submitCheckin(a, "present")}
                        className={`inline-flex min-h-[54px] flex-col items-center justify-center gap-1 rounded-[var(--radius-sm)] border px-1.5 py-1.5 text-[13px] font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] active:scale-[0.98] disabled:opacity-55 sm:min-h-[52px] sm:flex-row sm:gap-1.5 sm:px-2 sm:text-sm ${
                          a.checkin_status === "present"
                            ? "border-[var(--success-fg)] bg-[var(--success-bg)] text-[var(--success-fg)]"
                            : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-hover)]"
                        }`}
                      >
                        <Check className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                        <span>Present</span>
                      </button>

                      <button
                        type="button"
                        disabled={isBusy}
                        aria-pressed={a.checkin_status === "late"}
                        onClick={() =>
                          void submitCheckin(
                            a,
                            "late",
                            a.late_minutes > 0 ? a.late_minutes : 15
                          )
                        }
                        className={`inline-flex min-h-[54px] flex-col items-center justify-center gap-1 rounded-[var(--radius-sm)] border px-1.5 py-1.5 text-[13px] font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] active:scale-[0.98] disabled:opacity-55 sm:min-h-[52px] sm:flex-row sm:gap-1.5 sm:px-2 sm:text-sm ${
                          a.checkin_status === "late"
                            ? "border-[var(--warning-fg)] bg-[var(--warning-bg)] text-[var(--warning-fg)]"
                            : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-hover)]"
                        }`}
                      >
                        <Clock className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                        <span>Late</span>
                      </button>

                      <button
                        type="button"
                        disabled={isBusy}
                        aria-pressed={a.checkin_status === "absent"}
                        onClick={() => void submitCheckin(a, "absent")}
                        className={`inline-flex min-h-[54px] flex-col items-center justify-center gap-1 rounded-[var(--radius-sm)] border px-1.5 py-1.5 text-[13px] font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] active:scale-[0.98] disabled:opacity-55 sm:min-h-[52px] sm:flex-row sm:gap-1.5 sm:px-2 sm:text-sm ${
                          a.checkin_status === "absent"
                            ? "border-[var(--danger-fg)] bg-[var(--danger-bg)] text-[var(--danger-fg)]"
                            : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-hover)]"
                        }`}
                      >
                        <X className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                        <span>Absent</span>
                      </button>
                    </div>

                    {/* Inline late-minute quick adjustment chips (>= 44px on mobile & desktop) */}
                    {showLateChips && (
                      <div className="animate-ui-in space-y-2.5 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] p-3">
                        <p className="text-xs font-semibold text-[var(--text-secondary)]">
                          Adjust late minutes
                        </p>
                        <div className="grid grid-cols-3 gap-1.5 sm:grid-cols-6">
                          {LATE_MINUTE_CHIPS.map((mins) => {
                            const selected =
                              a.checkin_status === "late" &&
                              a.late_minutes === mins;
                            return (
                              <button
                                key={mins}
                                type="button"
                                disabled={isBusy}
                                aria-pressed={selected}
                                onClick={() =>
                                  void submitCheckin(a, "late", mins)
                                }
                                className={`min-h-[44px] rounded-full border font-mono text-sm font-semibold tabular-nums transition-colors disabled:opacity-55 ${
                                  selected
                                    ? "border-[var(--warning-fg)] bg-[var(--warning-bg)] text-[var(--warning-fg)]"
                                    : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-hover)]"
                                }`}
                              >
                                {mins}m
                              </button>
                            );
                          })}
                        </div>

                        <form
                          onSubmit={(e) => {
                            e.preventDefault();
                            const parsed = Math.max(
                              0,
                              Math.round(Number(customInputValue) || 0)
                            );
                            void submitCheckin(a, "late", parsed);
                          }}
                          className="flex flex-wrap items-center gap-2"
                        >
                          <input
                            type="number"
                            min={0}
                            max={480}
                            step={1}
                            value={customInputValue}
                            onChange={(e) =>
                              setCustomLateByVol((prev) => ({
                                ...prev,
                                [a.volunteer_id]: e.target.value,
                              }))
                            }
                            aria-label={`Custom late minutes for ${a.volunteer_name}`}
                            className="min-h-[44px] w-24 rounded-[var(--radius-sm)] border border-[var(--border-strong)] bg-[var(--surface)] px-3 font-mono text-base tabular-nums text-[var(--text)] focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
                          />
                          <span className="text-sm text-[var(--text-muted)]">
                            min
                          </span>
                          <Button
                            type="submit"
                            variant="secondary"
                            size="sm"
                            loading={isBusy}
                            className="ml-auto"
                          >
                            Apply
                          </Button>
                        </form>
                      </div>
                    )}
                  </Card>
                );
              })}
            </div>
          )}

          <QrCheckinModal
            open={qrOpen}
            shift={shift}
            onClose={() => setQrOpen(false)}
            onMatchVolunteer={(assignment) =>
              submitCheckin(assignment, "present", undefined, { fromQr: true })
            }
          />

          <QuickSwapModal
            target={swapTarget}
            onClose={() => setSwapTarget(null)}
            onSwapped={() => load(true)}
          />
        </>
      )}
    </PageContainer>
  );
}
