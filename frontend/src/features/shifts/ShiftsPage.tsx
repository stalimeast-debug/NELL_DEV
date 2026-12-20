import { useCallback, useEffect, useMemo, useState } from "react";
import {
  BellRing,
  ClipboardList,
  Copy,
  Mail,
  Sparkles,
} from "lucide-react";
import {
  autoAssign,
  listShifts,
  sendShiftReminders,
  unassignVolunteer,
} from "../../shared/api/endpoints";
import type {
  Assignment,
  AutoAssignResult,
  DayCode,
  ReminderKind,
  ShiftReminderResponse,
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
import { PageContainer } from "../../shared/ui/PageContainer";
import { PageHeader } from "../../shared/ui/PageHeader";
import { InlineAlert } from "../../shared/ui/InlineAlert";
import { useToast } from "../../shared/ui/ToastProvider";
import { CandidatePickerModal } from "./CandidatePickerModal";
import { QuickSwapModal, type QuickSwapTarget } from "./QuickSwapModal";
import { ShiftCard } from "./ShiftCard";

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
  const [removeTarget, setRemoveTarget] = useState<{
    shift: ShiftWithAssignments;
    assignment: Assignment;
  } | null>(null);
  const [removeReason, setRemoveReason] = useState("");
  const [removeError, setRemoveError] = useState<unknown>(null);

  // Reminder modal
  const [reminderShift, setReminderShift] =
    useState<ShiftWithAssignments | null>(null);
  const [reminderKind, setReminderKind] =
    useState<ReminderKind>("confirmation_72h");
  const [sendingReminder, setSendingReminder] = useState(false);
  const [reminderError, setReminderError] = useState<unknown>(null);
  const [reminderResult, setReminderResult] =
    useState<ShiftReminderResponse | null>(null);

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

  const openReminderModal = (shift: ShiftWithAssignments) => {
    setReminderShift(shift);
    setReminderKind("confirmation_72h");
    setReminderError(null);
    setReminderResult(null);
  };

  const handleSendReminder = async () => {
    if (!reminderShift) return;
    setReminderError(null);
    setSendingReminder(true);
    try {
      const res = await sendShiftReminders(reminderShift.id, {
        kind: reminderKind,
      });
      setReminderResult(res);
      toast.success(
        `Sent ${res.sent_count} in-app reminder${res.sent_count === 1 ? "" : "s"} for ${res.shift_id}.`
      );
    } catch (err) {
      setReminderError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setSendingReminder(false);
    }
  };

  const handleCopyDigest = async () => {
    if (!reminderResult) return;
    const { subject, body } = reminderResult.mailto_digest;
    const text = `Subject: ${subject}\n\n${body}`;
    try {
      await navigator.clipboard.writeText(text);
      toast.success("Reminder digest copied to clipboard.");
    } catch {
      const textarea = document.createElement("textarea");
      textarea.value = text;
      textarea.style.position = "fixed";
      textarea.style.opacity = "0";
      document.body.appendChild(textarea);
      textarea.select();
      try {
        document.execCommand("copy");
        toast.success("Reminder digest copied to clipboard.");
      } catch {
        toast.error("Could not copy automatically. Select and copy the text.");
      } finally {
        document.body.removeChild(textarea);
      }
    }
  };

  const openRemoveModal = (
    shift: ShiftWithAssignments,
    assignment: Assignment
  ) => {
    setRemoveTarget({ shift, assignment });
    setRemoveReason("");
    setRemoveError(null);
  };

  const handleConfirmRemoveVolunteer = async () => {
    if (!removeTarget) return;
    const trimmedReason = removeReason.trim();
    if (trimmedReason.length < 5) {
      setRemoveError("Please provide a reason of at least 5 characters.");
      return;
    }
    const { shift, assignment } = removeTarget;
    const key = `${shift.id}:${assignment.volunteer_id}`;
    setRemoveError(null);
    setRemovingKey(key);
    try {
      await unassignVolunteer(shift.id, assignment.volunteer_id, trimmedReason);
      setRemoveTarget(null);
      setRemoveReason("");
      await loadShifts(true);
      toast.info(`Removed ${assignment.volunteer_name} from ${shift.id}.`);
    } catch (err) {
      setRemoveError(err);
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
    <PageContainer className="animate-ui-in space-y-5 py-6 sm:py-8">
      <PageHeader
        title="Shifts & Assignments"
        subtitle="Review shift coverage, run auto-assignment, or manually add and swap volunteers."
        actions={
          <Button
            variant="primary"
            leftIcon={<Sparkles className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
            onClick={() => setAutoModalOpen(true)}
          >
            Auto-Assign
          </Button>
        }
      />

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void loadShifts()}
      />

      {/* Live understaffed banner triggered by absences */}
      {liveUnderstaffedShifts.length > 0 && (
        <InlineAlert
          tone="danger"
          title={`${liveUnderstaffedShifts.length} shift${liveUnderstaffedShifts.length === 1 ? "" : "s"} understaffed live due to absences`}
        >
          Active staffing dropped below minimum on:{" "}
          {liveUnderstaffedShifts
            .map(
              (s) =>
                `${s.id} (${s.active_count ?? s.assigned_count}/${s.min_volunteers} active)`
            )
            .join(", ")}
          .
        </InlineAlert>
      )}

      {/* Uncovered shifts alert banner OR All-covered celebration */}
      {summary && uncoveredCount > 0 ? (
        <InlineAlert
          tone="warn"
          title={`${uncoveredCount} shift${uncoveredCount === 1 ? "" : "s"} below minimum volunteer coverage`}
          action={
            <Button
              variant={onlyUncovered ? "primary" : "secondary"}
              size="sm"
              onClick={() => setOnlyUncovered((prev) => !prev)}
            >
              {onlyUncovered ? "Showing uncovered" : "Uncovered only"}
            </Button>
          }
        >
          Assign eligible volunteers or run Auto-Assign to fill remaining gaps.
        </InlineAlert>
      ) : (
        summary &&
        summary.total_shifts > 0 && (
          <Card
            padding="sm"
            variant="operate"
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
                ? "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-fg)]"
                : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-hover)]"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                onlyUncovered ? "bg-[var(--danger-solid)]" : "bg-[var(--border-strong)]"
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
              <div className="flex items-center gap-3">
                <h2 className="shrink-0 font-display text-lg font-semibold text-[var(--text)]">
                  {group.dayLabel}
                </h2>
                <span className="shrink-0 rounded-full bg-[var(--surface-subtle)] px-2 py-0.5 font-mono text-xs tabular-nums text-[var(--text-muted)]">
                  {group.shifts.length}
                </span>
                <div className="h-px flex-1 bg-[var(--border)]" aria-hidden="true" />
              </div>

              <div className="space-y-3">
                {group.shifts.map((shift) => (
                  <ShiftCard
                    key={shift.id}
                    shift={shift}
                    removingKey={removingKey}
                    onAddVolunteer={(s) => setPickerShiftId(s.id)}
                    onRemoveVolunteer={(s, a) => openRemoveModal(s, a)}
                    onSwapVolunteer={(s, a) =>
                      setSwapTarget({ shift: s, assignment: a })
                    }
                    onSendReminder={openReminderModal}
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

      {/* Remove Volunteer (Mandatory Reason) Modal */}
      <Modal
        open={removeTarget !== null}
        onClose={() => {
          if (!removingKey) setRemoveTarget(null);
        }}
        title={
          removeTarget
            ? `Remove ${removeTarget.assignment.volunteer_name}?`
            : "Remove volunteer"
        }
        subtitle={
          removeTarget
            ? `Shift ${removeTarget.shift.id} · ${removeTarget.shift.post_name} (${removeTarget.shift.day_label} ${removeTarget.shift.start_time}–${removeTarget.shift.end_time})`
            : undefined
        }
        maxWidthClass="md:max-w-md"
        footer={
          <>
            <Button
              variant="ghost"
              disabled={removingKey !== null}
              onClick={() => setRemoveTarget(null)}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              loading={removingKey !== null}
              disabled={removeReason.trim().length < 5}
              onClick={() => void handleConfirmRemoveVolunteer()}
            >
              Confirm Removal
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <ErrorBanner
            error={removeError}
            onDismiss={() => setRemoveError(null)}
          />
          <p className="text-sm text-[var(--text-muted)]">
            A reason is required and will be recorded in the event log and sent to the volunteer.
          </p>
          <div className="w-full">
            <label
              htmlFor="remove-volunteer-reason"
              className="mb-1.5 block text-sm font-medium text-[var(--text)]"
            >
              Reason for removal * (min 5 characters)
            </label>
            <textarea
              id="remove-volunteer-reason"
              rows={3}
              required
              minLength={5}
              maxLength={300}
              disabled={removingKey !== null}
              value={removeReason}
              onChange={(e) => setRemoveReason(e.target.value)}
              placeholder="e.g. Shift rescheduled or rebalanced across posts"
              className="w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-2.5 text-base text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            />
            <p className="mt-1 text-xs tabular-nums text-[var(--text-muted)]">
              {removeReason.trim().length} / 300 characters (min 5)
            </p>
          </div>
        </div>
      </Modal>

      {/* 72h Confirmation / 24h Reminder Modal */}
      <Modal
        open={reminderShift !== null}
        onClose={() => {
          if (!sendingReminder) setReminderShift(null);
        }}
        title={
          reminderShift
            ? `Send Reminder · ${reminderShift.id}`
            : "Send Reminder"
        }
        subtitle={
          reminderShift
            ? `${reminderShift.post_name} (${reminderShift.day_label} ${reminderShift.start_time}–${reminderShift.end_time})`
            : undefined
        }
        maxWidthClass="md:max-w-lg"
        footer={
          <>
            <Button
              variant="ghost"
              disabled={sendingReminder}
              onClick={() => setReminderShift(null)}
            >
              Close
            </Button>
            {!reminderResult && (
              <Button
                variant="primary"
                loading={sendingReminder}
                leftIcon={<BellRing className="h-4 w-4" aria-hidden="true" />}
                onClick={() => void handleSendReminder()}
              >
                Send Reminders
              </Button>
            )}
          </>
        }
      >
        <div className="space-y-4">
          <ErrorBanner
            error={reminderError}
            onDismiss={() => setReminderError(null)}
          />

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            <button
              type="button"
              disabled={sendingReminder}
              aria-pressed={reminderKind === "confirmation_72h"}
              onClick={() => {
                setReminderKind("confirmation_72h");
                setReminderResult(null);
              }}
              className={`min-h-[44px] rounded-[var(--radius-md)] border px-3 py-2 text-left text-sm transition-colors ${
                reminderKind === "confirmation_72h"
                  ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                  : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-subtle)]"
              }`}
            >
              <p className="font-semibold">72h Confirmation</p>
              <p className="text-xs text-[var(--text-muted)]">
                Ask volunteers to confirm attendance
              </p>
            </button>
            <button
              type="button"
              disabled={sendingReminder}
              aria-pressed={reminderKind === "reminder_24h"}
              onClick={() => {
                setReminderKind("reminder_24h");
                setReminderResult(null);
              }}
              className={`min-h-[44px] rounded-[var(--radius-md)] border px-3 py-2 text-left text-sm transition-colors ${
                reminderKind === "reminder_24h"
                  ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                  : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-subtle)]"
              }`}
            >
              <p className="font-semibold">24h Reminder</p>
              <p className="text-xs text-[var(--text-muted)]">
                Send final day-before shift reminder
              </p>
            </button>
          </div>

          {reminderResult && (
            <div className="space-y-3 rounded-[var(--radius-md)] border border-[var(--success-border)] bg-[var(--success-bg)] p-3.5 text-sm">
              <p className="font-semibold text-[var(--success-fg)]">
                Sent {reminderResult.sent_count} in-app reminder
                {reminderResult.sent_count === 1 ? "" : "s"} (
                {reminderResult.mailto_digest.recipients_count} recipient
                {reminderResult.mailto_digest.recipients_count === 1 ? "" : "s"}
                ).
              </p>
              <p className="text-xs text-[var(--text-muted)]">
                This mail digest contains zero volunteer email addresses or
                personal contact details. Paste it into your mail client and add
                recipients using BCC if needed.
              </p>

              <div className="space-y-2 rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface)] p-3 text-xs">
                <p className="font-semibold text-[var(--text)]">
                  Subject: {reminderResult.mailto_digest.subject}
                </p>
                <pre className="whitespace-pre-wrap break-words font-sans text-[var(--text-muted)]">
                  {reminderResult.mailto_digest.body}
                </pre>
              </div>

              <div className="flex flex-wrap gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={<Copy className="h-4 w-4" aria-hidden="true" />}
                  onClick={() => void handleCopyDigest()}
                >
                  Copy Text
                </Button>
                <a
                  href={`mailto:?subject=${encodeURIComponent(
                    reminderResult.mailto_digest.subject
                  )}&body=${encodeURIComponent(
                    reminderResult.mailto_digest.body
                  )}`}
                  className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--accent)] bg-[var(--accent)] px-3.5 text-sm font-semibold text-[var(--accent-fg)] transition-colors hover:bg-[var(--accent-hover)]"
                >
                  <Mail className="h-4 w-4" aria-hidden="true" />
                  <span>Open Mail Client</span>
                </a>
              </div>
            </div>
          )}
        </div>
      </Modal>
    </PageContainer>
  );
}
