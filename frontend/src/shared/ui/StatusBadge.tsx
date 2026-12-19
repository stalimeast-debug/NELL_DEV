import type {
  AvailabilityStatus,
  CheckinStatus,
  CoverageStatus,
} from "../types/api";

export type BadgeStatus = CoverageStatus | CheckinStatus | AvailabilityStatus;

const STATUS_STYLES: Record<BadgeStatus, string> = {
  uncovered:
    "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger)]",
  covered:
    "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success)]",
  full: "border-[var(--info-border)] bg-[var(--info-bg)] text-[var(--info)]",
  pending:
    "border-[var(--neutral-border)] bg-[var(--neutral-bg)] text-[var(--neutral)]",
  present:
    "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success)]",
  late: "border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning)]",
  absent:
    "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger)]",
  valid:
    "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success)]",
  unknown:
    "border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning)]",
  out_of_event:
    "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger)]",
  empty:
    "border-[var(--neutral-border)] bg-[var(--neutral-bg)] text-[var(--neutral)]",
};

const DOT_STYLES: Record<BadgeStatus, string> = {
  uncovered: "bg-[var(--danger)]",
  covered: "bg-[var(--success)]",
  full: "bg-[var(--info)]",
  pending: "bg-[var(--text-subtle)]",
  present: "bg-[var(--success)]",
  late: "bg-[var(--warning)]",
  absent: "bg-[var(--danger)]",
  valid: "bg-[var(--success)]",
  unknown: "bg-[var(--warning)]",
  out_of_event: "bg-[var(--danger)]",
  empty: "bg-[var(--text-subtle)]",
};

const STATUS_LABELS: Record<BadgeStatus, string> = {
  uncovered: "Uncovered",
  covered: "Covered",
  full: "Full",
  pending: "Pending",
  present: "Present",
  late: "Late",
  absent: "Absent",
  valid: "Valid",
  unknown: "Unknown",
  out_of_event: "Out of event",
  empty: "Empty",
};

export interface StatusBadgeProps {
  status: BadgeStatus;
  label?: string;
}

export function StatusBadge({ status, label }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-medium ${STATUS_STYLES[status]}`}
    >
      <span
        className={`h-1.5 w-1.5 shrink-0 rounded-full ${DOT_STYLES[status]}`}
        aria-hidden="true"
      />
      <span>{label ?? STATUS_LABELS[status]}</span>
    </span>
  );
}
