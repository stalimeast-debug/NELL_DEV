import type {
  AvailabilityStatus,
  CheckinStatus,
  CoverageStatus,
} from "../types/api";

export type BadgeStatus = CoverageStatus | CheckinStatus | AvailabilityStatus;

const STATUS_STYLES: Record<BadgeStatus, string> = {
  uncovered: "bg-rose-100 text-rose-800 border-rose-200",
  covered: "bg-emerald-100 text-emerald-800 border-emerald-200",
  full: "bg-blue-100 text-blue-800 border-blue-200",
  pending: "bg-slate-100 text-slate-700 border-slate-200",
  present: "bg-emerald-100 text-emerald-800 border-emerald-200",
  late: "bg-amber-100 text-amber-800 border-amber-200",
  absent: "bg-rose-100 text-rose-800 border-rose-200",
  valid: "bg-emerald-100 text-emerald-800 border-emerald-200",
  unknown: "bg-amber-100 text-amber-800 border-amber-200",
  out_of_event: "bg-rose-100 text-rose-800 border-rose-200",
  empty: "bg-slate-100 text-slate-600 border-slate-200",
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
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${STATUS_STYLES[status]}`}
    >
      {label ?? STATUS_LABELS[status]}
    </span>
  );
}
