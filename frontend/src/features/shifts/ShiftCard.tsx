import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowLeftRight,
  BellRing,
  CheckSquare,
  Trash2,
  UserPlus,
} from "lucide-react";
import type {
  Assignment,
  ConfirmationStatus,
  CoverageStatus,
  ShiftWithAssignments,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card, type CardAccent } from "../../shared/ui/Card";
import { StatusBadge } from "../../shared/ui/StatusBadge";
import { formatHours } from "../../shared/utils/format";

export interface ShiftCardProps {
  shift: ShiftWithAssignments;
  removingKey: string | null;
  onAddVolunteer: (shift: ShiftWithAssignments) => void;
  onRemoveVolunteer: (shift: ShiftWithAssignments, assignment: Assignment) => void;
  onSwapVolunteer: (shift: ShiftWithAssignments, assignment: Assignment) => void;
  onSendReminder?: (shift: ShiftWithAssignments) => void;
}

const CONFIRMATION_LABELS: Record<ConfirmationStatus, string> = {
  unconfirmed: "Unconfirmed",
  confirmed: "Confirmed",
  declined: "Declined",
};

const CONFIRMATION_STYLES: Record<ConfirmationStatus, string> = {
  unconfirmed:
    "border-[var(--neutral-border)] bg-[var(--neutral-bg)] text-[var(--neutral)]",
  confirmed:
    "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success)]",
  declined:
    "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger)]",
};

function progressTone(status: CoverageStatus): string {
  switch (status) {
    case "full":
      return "bg-[var(--info)]";
    case "covered":
      return "bg-[var(--success)]";
    case "uncovered":
      return "bg-[var(--danger)]";
  }
}

function cardAccent(status: CoverageStatus): CardAccent {
  switch (status) {
    case "full":
      return "info";
    case "covered":
      return "success";
    case "uncovered":
      return "danger";
  }
}

export function ShiftCard({
  shift,
  removingKey,
  onAddVolunteer,
  onRemoveVolunteer,
  onSwapVolunteer,
  onSendReminder,
}: ShiftCardProps) {
  const isFull = shift.coverage_status === "full";
  const needed = Math.max(0, shift.min_volunteers - shift.assigned_count);
  const badgeLabel =
    shift.is_uncovered && needed > 0
      ? `Uncovered (need +${needed})`
      : undefined;
  const absentCount = shift.absent_count ?? 0;
  const activeCount = shift.active_count ?? Math.max(0, shift.assigned_count - absentCount);
  const isUnderstaffedLive = Boolean(shift.is_understaffed_live);
  const declinedCount = shift.assignments.filter(
    (a) => a.confirmation_status === "declined"
  ).length;

  const maxCap = Math.max(shift.max_volunteers, shift.min_volunteers, 1);
  const fillPct = Math.min(100, Math.round((shift.assigned_count / maxCap) * 100));
  const minMarkerPct = Math.min(
    100,
    Math.round((shift.min_volunteers / maxCap) * 100)
  );

  return (
    <Card
      padding="md"
      accent={cardAccent(shift.coverage_status)}
      className="space-y-4"
    >
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] px-2 py-0.5 font-mono text-xs font-semibold text-[var(--text)]">
              {shift.id}
            </span>
            <h3 className="text-base font-bold text-[var(--text)]">
              {shift.post_name}
            </h3>
            <StatusBadge status={shift.coverage_status} label={badgeLabel} />
          </div>
          <p className="mt-1 text-sm tabular-nums text-[var(--text-muted)]">
            {shift.day_label} ·{" "}
            <span className="font-mono font-medium text-[var(--text)]">
              {shift.start_time}–{shift.end_time}
            </span>{" "}
            ({formatHours(shift.duration_hours)})
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {onSendReminder && (
            <Button
              variant="secondary"
              size="sm"
              disabled={shift.assignments.length === 0}
              leftIcon={<BellRing className="h-4 w-4" aria-hidden="true" />}
              onClick={() => onSendReminder(shift)}
              title={
                shift.assignments.length === 0
                  ? "Assign volunteers before sending reminders"
                  : "Send 72h confirmation or 24h reminder"
              }
            >
              Send Reminder
            </Button>
          )}
          <Link
            to={`/checkin/${shift.id}`}
            className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]"
          >
            <CheckSquare className="h-4 w-4" aria-hidden="true" />
            <span>Check-in</span>
          </Link>
          <Button
            variant="primary"
            size="sm"
            disabled={isFull}
            leftIcon={<UserPlus className="h-4 w-4" aria-hidden="true" />}
            onClick={() => onAddVolunteer(shift)}
            title={
              isFull
                ? "Shift has reached maximum volunteer capacity"
                : "Add an eligible volunteer"
            }
          >
            {isFull ? "Full" : "Add"}
          </Button>
        </div>
      </div>

      {/* Live understaffed alert when absences drop active staffing below min */}
      {isUnderstaffedLive && absentCount > 0 && (
        <div
          role="status"
          className="flex items-start gap-2 rounded-[var(--radius-md)] border border-[var(--danger-border)] bg-[var(--danger-bg)] px-3 py-2 text-xs text-[var(--text)]"
        >
          <AlertTriangle
            className="mt-0.5 h-4 w-4 shrink-0 text-[var(--danger)]"
            aria-hidden="true"
          />
          <span>
            <strong>Understaffed live:</strong> {activeCount} active of{" "}
            {shift.min_volunteers} required ({absentCount} absent). Use Swap on an
            absent row to replace immediately.
          </span>
        </div>
      )}

      {/* Declined confirmation alert so organizer can swap immediately */}
      {declinedCount > 0 && (
        <div
          role="status"
          className="flex items-start gap-2 rounded-[var(--radius-md)] border border-[var(--warning-border)] bg-[var(--warning-bg)] px-3 py-2 text-xs text-[var(--text)]"
        >
          <AlertTriangle
            className="mt-0.5 h-4 w-4 shrink-0 text-[var(--warning)]"
            aria-hidden="true"
          />
          <span>
            <strong>
              {declinedCount} volunteer{declinedCount === 1 ? "" : "s"} declined
              confirmation.
            </strong>{" "}
            Use Swap on the highlighted row to assign a replacement.
          </span>
        </div>
      )}

      {/* Capacity scale with minimum threshold marker */}
      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs tabular-nums">
          <span className="text-[var(--text-muted)]">
            Assigned:{" "}
            <strong className="text-[var(--text)]">
              {shift.assigned_count}
            </strong>
            {absentCount > 0 && (
              <>
                {" "}
                · Active:{" "}
                <strong
                  className={
                    isUnderstaffedLive
                      ? "text-[var(--danger)]"
                      : "text-[var(--text)]"
                  }
                >
                  {activeCount}
                </strong>
                {" "}({absentCount} absent)
              </>
            )}{" "}
            · min {shift.min_volunteers} / max {shift.max_volunteers}
          </span>
          <span className="font-semibold text-[var(--text)]">
            {shift.coverage_percent}% of min
          </span>
        </div>
        <div className="relative h-2 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]">
          <div
            className={`h-full rounded-full transition-all duration-300 ${progressTone(
              shift.coverage_status
            )}`}
            style={{ width: `${fillPct}%` }}
          />
          {minMarkerPct > 0 && minMarkerPct < 100 && (
            <span
              title={`Minimum required: ${shift.min_volunteers}`}
              className="absolute inset-y-0 w-0.5 bg-[var(--text)]/40"
              style={{ left: `${minMarkerPct}%` }}
              aria-hidden="true"
            />
          )}
        </div>
      </div>

      {/* Assigned volunteers list */}
      <div className="space-y-2 border-t border-[var(--border)] pt-3">
        <p className="text-xs font-bold uppercase tracking-wide text-[var(--text-subtle)]">
          Assigned volunteers ({shift.assignments.length})
        </p>

        {shift.assignments.length === 0 ? (
          <p className="rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-subtle)]/60 px-3.5 py-3 text-sm text-[var(--text-muted)]">
            No volunteers assigned yet. Use Add or Auto-Assign to cover this shift.
          </p>
        ) : (
          <div className="divide-y divide-[var(--border)] overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)]">
            {shift.assignments.map((a) => {
              const isRemoving =
                removingKey === `${shift.id}:${a.volunteer_id}`;
              const confirmStatus: ConfirmationStatus =
                a.confirmation_status ?? "unconfirmed";
              const isDeclined = confirmStatus === "declined";
              return (
                <div
                  key={a.volunteer_id}
                  className={`flex flex-col gap-2 px-3.5 py-2.5 sm:flex-row sm:items-center sm:justify-between ${
                    isDeclined
                      ? "bg-[var(--danger-bg)]/60"
                      : "bg-[var(--surface)]"
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-[var(--text)]">
                        {a.volunteer_name}
                      </span>
                      <StatusBadge status={a.checkin_status} />
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${CONFIRMATION_STYLES[confirmStatus]}`}
                      >
                        {CONFIRMATION_LABELS[confirmStatus]}
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs tabular-nums text-[var(--text-muted)]">
                      Worked: {formatHours(a.worked_hours)}
                      {a.late_minutes > 0 ? ` · Late ${a.late_minutes} min` : ""}
                      {isDeclined ? " · Declined — swap recommended" : ""}
                    </p>
                  </div>

                  <div className="flex shrink-0 items-center gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={isRemoving}
                      leftIcon={
                        <ArrowLeftRight
                          className="h-3.5 w-3.5"
                          aria-hidden="true"
                        />
                      }
                      onClick={() => onSwapVolunteer(shift, a)}
                    >
                      Swap
                    </Button>
                    <Button
                      variant="danger"
                      size="sm"
                      loading={isRemoving}
                      leftIcon={
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      }
                      onClick={() => onRemoveVolunteer(shift, a)}
                    >
                      Remove
                    </Button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </Card>
  );
}
