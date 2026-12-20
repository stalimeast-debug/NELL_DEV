import type { ReactNode } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  HelpCircle,
  MinusCircle,
  XCircle,
} from "lucide-react";
import type {
  AvailabilityStatus,
  CheckinStatus,
  CoverageStatus,
} from "../types/api";

export type BadgeTone =
  | "ok"
  | "warn"
  | "danger"
  | "info"
  | "neutral"
  | "lantern";

export type BadgeStatus = CoverageStatus | CheckinStatus | AvailabilityStatus;

const TONE_CLASSES: Record<BadgeTone, string> = {
  ok: "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success-fg)]",
  warn: "border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning-fg)]",
  danger:
    "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-fg)]",
  info: "border-[var(--info-border)] bg-[var(--info-bg)] text-[var(--info-fg)]",
  neutral:
    "border-[var(--neutral-border)] bg-[var(--neutral-bg)] text-[var(--neutral-fg)]",
  lantern:
    "border-[var(--lantern-border)] bg-[var(--lantern-soft)] text-[var(--lantern-soft-fg)]",
};

const STATUS_TONE: Record<BadgeStatus, BadgeTone> = {
  uncovered: "danger",
  covered: "ok",
  full: "info",
  pending: "neutral",
  present: "ok",
  late: "warn",
  absent: "danger",
  valid: "ok",
  unknown: "warn",
  out_of_event: "danger",
  empty: "neutral",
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

function statusIcon(status: BadgeStatus): ReactNode {
  switch (status) {
    case "covered":
    case "full":
    case "present":
    case "valid":
      return <CheckCircle2 className="h-3 w-3" strokeWidth={1.75} />;
    case "late":
      return <Clock className="h-3 w-3" strokeWidth={1.75} />;
    case "unknown":
      return <HelpCircle className="h-3 w-3" strokeWidth={1.75} />;
    case "uncovered":
    case "out_of_event":
      return <AlertTriangle className="h-3 w-3" strokeWidth={1.75} />;
    case "absent":
      return <XCircle className="h-3 w-3" strokeWidth={1.75} />;
    case "pending":
    case "empty":
      return <MinusCircle className="h-3 w-3" strokeWidth={1.75} />;
  }
}

export type StatusBadgeProps =
  | {
      tone: BadgeTone;
      icon?: ReactNode;
      children: ReactNode;
      className?: string;
      status?: never;
      label?: never;
    }
  | {
      status: BadgeStatus;
      label?: string;
      className?: string;
      tone?: never;
      icon?: never;
      children?: never;
    };

export function StatusBadge(props: StatusBadgeProps) {
  const tone: BadgeTone = props.tone ?? STATUS_TONE[props.status];
  const icon: ReactNode =
    props.tone !== undefined ? props.icon : statusIcon(props.status);
  const content: ReactNode =
    props.tone !== undefined
      ? props.children
      : props.label ?? STATUS_LABELS[props.status];
  const className = props.className ?? "";

  return (
    <span
      className={`inline-flex min-h-[24px] items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-semibold tabular-nums ${TONE_CLASSES[tone]} ${className}`}
    >
      {icon && (
        <span className="shrink-0" aria-hidden="true">
          {icon}
        </span>
      )}
      <span>{content}</span>
    </span>
  );
}
