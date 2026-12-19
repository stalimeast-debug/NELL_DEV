import { useCallback, useEffect, useMemo, useState } from "react";
import { AlertTriangle, ClipboardList, Sparkles } from "lucide-react";
import {
  autoAssign,
  listShifts,
  unassignVolunteer,
} from "../../shared/api/endpoints";
import type {
  Assignment,
  AutoAssignResult,
  DayCode,
  ShiftsResponse,
  ShiftWithAssignments,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Select } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Mascot } from "../../shared/ui/Mascot";
import { MetricCard } from "../../shared/ui/MetricCard";
import { Modal } from "../../shared/ui/Modal";
import { PageHeader } from "../../shared/ui/PageHeader";
import { useToast } from "../../shared/ui/ToastProvider";
import { CandidatePickerModal } from "./CandidatePickerModal";
import { QuickSwapModal, type QuickSwapTarget } from "./QuickSwapModal";
import { ShiftCard } from "./ShiftCard";
import { NotificationsDrawerButton } from "../schedule/NotificationsDrawer";

export function ShiftsPage() {
  const toast = useToast();

  const [data, setData] = useState<ShiftsResponse | null>(null);
  const [allDays, setAllDays] = useState<Array<{ code: DayCode; label: string }>>(
    []
  );
  const [allPosts, setAllPosts] = useState<Array<{ key: string; name: string }>>(
    []
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  // Filters
  const [selectedDay, setSelectedDay] = useState<DayCode | "">("");
  const [selectedPost, setSelectedPost] = useState("");
  const [onlyUncovered, setOnlyUncovered] = useState(false);

  // Auto-assign modal & result
  const [autoModalOpen, setAutoModalOpen] = useState(false);
  const [runningAuto, setRunningAuto] = useState(false);
  const [lastRun, setLastRun] = useState<AutoAssignResult | null>(null);

  // Per-shift modals & actions
  const [pickerShiftId, setPickerShiftId] = useState<string | null>(null);
  const [swapTarget, setSwapTarget] = useState<QuickSwapTarget | null>(null);
  const [removingKey, setRemovingKey] = useState<string | null>(null);

  const loadFilterOptions = useCallback(async () => {
    try {
      const full = await listShifts();
      const dayMap = new Map<DayCode, string>();
      const postMap = new Map<string, string>();
      for (const s of full.items) {
        if (!dayMap.has(s.day)) dayMap.set(s.day, s.day_label);
        if (!postMap.has(s.post_key)) postMap.set(s.post_key, s.post_name);
      }
      setAllDays(
        Array.from(dayMap.entries()).map(([code, label]) => ({ code, label }))
      );
      setAllPosts(
        Array.from(postMap.entries()).map(([key, name]) => ({ key, name }))
      );
    } catch {
      // Main fetch handles visible error reporting.
    }
  }, []);

  const loadShifts = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      try {
        const res = await listShifts({
          day: selectedDay || undefined,
          post_key: selectedPost || undefined,
          only_uncovered: onlyUncovered || undefined,
        });
        setData(res);
      } catch (err) {
        setError(err);
      } finally {
        setLoading(false);
      }
    },
    [selectedDay, selectedPost, onlyUncovered]
  );

  useEffect(() => {
    void loadFilterOptions();
  }, [loadFilterOptions]);

  useEffect(() => {
    void loadShifts();
  }, [loadShifts]);

  const handleRunAutoAssign = async (resetExisting: boolean) => {
    setError(null);
    setRunningAuto(true);
    try {
      const result = await autoAssign({ reset_existing: resetExisting });
      setLastRun(result);
      setAutoModalOpen(false);
      await loadShifts(true);
      toast.success(
        `Auto-assign finished: ${result.assigned_total} assignment${
          result.assigned_total === 1 ? "" : "s"
        } created.`
      );
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setRunningAuto(false);
    }
  };

  const handleRemoveVolunteer = async (
    shift: ShiftWithAssignments,
    assignment: Assignment
  ) => {
    const key = `${shift.id}:${assignment.volunteer_id}`;
    setError(null);
    setRemovingKey(key);
    try {
      await unassignVolunteer(shift.id, assignment.volunteer_id);
      await loadShifts(true);
      toast.info(`Removed ${assignment.volunteer_name} from ${shift.id}.`);
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setRemovingKey(null);
    }
  };

  const groupedByDay = useMemo(() => {
    const groups: Array<{
      day: DayCode;
      dayLabel: string;
      shifts: ShiftWithAssignments[];
    }> = [];
    const map = new Map<DayCode, number>();
    for (const shift of data?.items ?? []) {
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
  }, [data]);

  const activePickerShift = useMemo(() => {
    if (!pickerShiftId || !data) return null;
    return data.items.find((s) => s.id === pickerShiftId) ?? null;
  }, [pickerShiftId, data]);

  const summary = data?.summary;
  const uncoveredCount = summary?.uncovered_shifts ?? 0;
  const liveUnderstaffedShifts = useMemo(
    () =>
      (data?.items ?? []).filter(
        (s) => Boolean(s.is_understaffed_live) && (s.absent_count ?? 0) > 0
      ),
    [data]
  );

  return (
    <div className="space-y-5">
      <PageHeader
        title="Shifts & Assignments"
        subtitle="Review shift coverage, run auto-assignment, or manually add and swap volunteers."
        actions={
          <>
            <NotificationsDrawerButton />
            <Button
              variant="primary"
              leftIcon={<Sparkles className="h-4 w-4" aria-hidden="true" />}
              onClick={() => setAutoModalOpen(true)}
            >
              Auto-Assign
            </Button>
          </>
        }
      />

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void loadShifts()}
      />

      {/* Live understaffed banner triggered by absences */}
      {liveUnderstaffedShifts.length > 0 && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-[var(--radius-lg)] border border-[var(--danger-border)] bg-[var(--danger-bg)] p-4 text-sm text-[var(--text)]"
        >
          <AlertTriangle
            className="mt-0.5 h-5 w-5 shrink-0 text-[var(--danger)]"
            aria-hidden="true"
          />
          <div>
            <p className="font-semibold">
              {liveUnderstaffedShifts.length} shift
              {liveUnderstaffedShifts.length === 1 ? "" : "s"} understaffed live due to absences
            </p>
            <p className="mt-0.5 text-xs text-[var(--text-muted)]">
              Active staffing dropped below minimum on:{" "}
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

      {/* Uncovered shifts alert banner OR All-covered celebration */}
      {summary && uncoveredCount > 0 ? (
        <div
          role="status"
          className="flex flex-col gap-3 rounded-[var(--radius-lg)] border border-[var(--warning-border)] bg-[var(--warning-bg)] p-4 sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="flex items-center gap-3">
            <Mascot pose="empty" size="sm" />
            <div className="min-w-0 text-sm">
              <p className="flex items-center gap-1.5 font-semibold text-[var(--text)]">
                <AlertTriangle
                  className="h-4 w-4 shrink-0 text-[var(--warning)]"
                  aria-hidden="true"
                />
                <span>
                  {uncoveredCount} shift{uncoveredCount === 1 ? "" : "s"} below
                  minimum volunteer coverage
                </span>
              </p>
              <p className="mt-0.5 text-[var(--text-muted)]">
                Assign eligible volunteers or run Auto-Assign to fill remaining
                gaps.
              </p>
            </div>
          </div>
          <Button
            variant={onlyUncovered ? "primary" : "secondary"}
            size="sm"
            onClick={() => setOnlyUncovered((prev) => !prev)}
            className="shrink-0"
          >
            {onlyUncovered ? "Showing uncovered" : "Uncovered only"}
          </Button>
        </div>
      ) : (
        summary &&
        summary.total_shifts > 0 && (
          <Card
            padding="sm"
            accent="success"
            className="flex items-center gap-3.5"
          >
            <Mascot pose="success" size="sm" />
            <div className="min-w-0 text-sm">
              <p className="font-bold text-[var(--text)]">
                All {summary.total_shifts} shifts meet minimum volunteer coverage
              </p>
              <p className="mt-0.5 text-[var(--text-muted)]">
                You can still fine-tune assignments, swap volunteers, or open
                live check-in.
              </p>
            </div>
          </Card>
        )
      )}

      {/* Last Auto-Assign Result Summary */}
      {lastRun && (
        <Card padding="sm" className="border-[var(--info-border)] bg-[var(--info-bg)]">
          <div className="flex flex-wrap items-start justify-between gap-2 text-sm">
            <div>
              <p className="font-semibold text-[var(--text)]">
                Auto-assign summary: {lastRun.assigned_total} assigned
              </p>
              <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                Remaining uncovered shifts: {lastRun.uncovered_shifts_count} ·
                Unassigned volunteers: {lastRun.unassigned_volunteers_count}
                {lastRun.uncovered_shift_ids.length > 0
                  ? ` · Needs attention: ${lastRun.uncovered_shift_ids.join(", ")}`
                  : ""}
              </p>
            </div>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setLastRun(null)}
            >
              Dismiss
            </Button>
          </div>
        </Card>
      )}

      {/* KPI Metrics */}
      {summary && (
        <section
          aria-label="Shift coverage metrics"
          className="grid grid-cols-3 gap-3"
        >
          <MetricCard label="Total shifts" value={summary.total_shifts} />
          <MetricCard
            label="Covered"
            value={summary.covered_shifts}
            tone="success"
          />
          <MetricCard
            label="Uncovered"
            value={summary.uncovered_shifts}
            tone={summary.uncovered_shifts > 0 ? "danger" : "neutral"}
          />
        </section>
      )}

      {/* Filters */}
      <Card padding="sm" className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setSelectedDay("")}
            className={`min-h-[44px] rounded-[var(--radius-md)] border px-3.5 text-sm font-medium transition-colors ${
              selectedDay === ""
                ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]"
            }`}
          >
            All days
          </button>
          {allDays.map((day) => (
            <button
              key={day.code}
              type="button"
              onClick={() => setSelectedDay(day.code)}
              className={`min-h-[44px] rounded-[var(--radius-md)] border px-3.5 text-sm font-medium transition-colors ${
                selectedDay === day.code
                  ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                  : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]"
              }`}
            >
              {day.label}
            </button>
          ))}
        </div>

        <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center">
          <div className="sm:w-64">
            <Select
              id="shifts-post-filter"
              aria-label="Filter shifts by post"
              value={selectedPost}
              onChange={(e) => setSelectedPost(e.target.value)}
            >
              <option value="">All posts</option>
              {allPosts.map((p) => (
                <option key={p.key} value={p.key}>
                  {p.name}
                </option>
              ))}
            </Select>
          </div>

          <button
            type="button"
            aria-pressed={onlyUncovered}
            onClick={() => setOnlyUncovered((prev) => !prev)}
            className={`inline-flex min-h-[44px] items-center justify-center gap-2 rounded-[var(--radius-md)] border px-4 text-sm font-medium transition-colors ${
              onlyUncovered
                ? "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger)]"
                : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-subtle)]"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                onlyUncovered ? "bg-[var(--danger)]" : "bg-[var(--border-strong)]"
              }`}
              aria-hidden="true"
            />
            <span>Uncovered only</span>
          </button>
        </div>
      </Card>

      {/* Shifts grouped by day */}
      {loading ? (
        <LoadingState label="Loading shifts..." />
      ) : groupedByDay.length === 0 ? (
        <EmptyState
          icon={<ClipboardList className="h-5 w-5" />}
          title="No shifts match these filters"
          description="Try clearing the day, post, or uncovered filter to see all event shifts."
          action={
            <Button
              variant="secondary"
              onClick={() => {
                setSelectedDay("");
                setSelectedPost("");
                setOnlyUncovered(false);
              }}
            >
              Reset filters
            </Button>
          }
        />
      ) : (
        <div className="space-y-6">
          {groupedByDay.map((group) => (
            <section key={group.day} className="space-y-3">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-[var(--text-subtle)]">
                {group.dayLabel} · {group.shifts.length} shift
                {group.shifts.length === 1 ? "" : "s"}
              </h2>

              <div className="space-y-3">
                {group.shifts.map((shift) => (
                  <ShiftCard
                    key={shift.id}
                    shift={shift}
                    removingKey={removingKey}
                    onAddVolunteer={(s) => setPickerShiftId(s.id)}
                    onRemoveVolunteer={(s, a) =>
                      void handleRemoveVolunteer(s, a)
                    }
                    onSwapVolunteer={(s, a) =>
                      setSwapTarget({ shift: s, assignment: a })
                    }
                  />
                ))}
              </div>
            </section>
          ))}
        </div>
      )}

      {/* Auto-Assign confirmation modal */}
      <Modal
        open={autoModalOpen}
        onClose={() => {
          if (!runningAuto) setAutoModalOpen(false);
        }}
        title="Run Auto-Assign"
        subtitle="Choose whether to fill only open slots or reset all current assignments first."
        maxWidthClass="md:max-w-md"
        footer={
          <Button
            variant="ghost"
            disabled={runningAuto}
            onClick={() => setAutoModalOpen(false)}
          >
            Cancel
          </Button>
        }
      >
        <div className="space-y-3">
          <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5 text-sm">
            <p className="font-semibold text-[var(--text)]">
              Keep existing assignments
            </p>
            <p className="mt-1 text-xs text-[var(--text-muted)]">
              Preserves current manual assignments and fills remaining open
              slots using volunteer availability and preferred posts.
            </p>
            <Button
              variant="primary"
              fullWidth
              loading={runningAuto}
              onClick={() => void handleRunAutoAssign(false)}
              className="mt-3"
            >
              Auto-Assign (Keep existing)
            </Button>
          </div>

          <div className="rounded-[var(--radius-md)] border border-[var(--warning-border)] bg-[var(--warning-bg)] p-3.5 text-sm">
            <p className="font-semibold text-[var(--text)]">
              Reset and reassign all pending shifts
            </p>
            <p className="mt-1 text-xs text-[var(--text-muted)]">
              Clears pending assignments and recomputes the schedule from scratch.
              Checked-in assignments (present, late, absent) stay frozen and count toward capacity and overlap checks.
            </p>
            <Button
              variant="danger"
              fullWidth
              loading={runningAuto}
              onClick={() => void handleRunAutoAssign(true)}
              className="mt-3"
            >
              Reset &amp; Reassign All
            </Button>
          </div>
        </div>
      </Modal>

      {/* Candidate Picker Modal */}
      <CandidatePickerModal
        shift={activePickerShift}
        onClose={() => setPickerShiftId(null)}
        onAssigned={() => loadShifts(true)}
      />

      {/* Quick Swap Modal */}
      <QuickSwapModal
        target={swapTarget}
        onClose={() => setSwapTarget(null)}
        onSwapped={() => loadShifts(true)}
      />
    </div>
  );
}
