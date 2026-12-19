import type { ReactNode } from "react";
import { Card } from "./Card";

export type MetricTone = "neutral" | "success" | "warning" | "danger" | "info";

export interface MetricCardProps {
  label: string;
  value: ReactNode;
  hint?: string;
  tone?: MetricTone;
  icon?: ReactNode;
  footer?: ReactNode;
  className?: string;
}

const VALUE_TONE: Record<MetricTone, string> = {
  neutral: "text-[var(--text)]",
  success: "text-[var(--success)]",
  warning: "text-[var(--warning)]",
  danger: "text-[var(--danger)]",
  info: "text-[var(--info)]",
};

export function MetricCard({
  label,
  value,
  hint,
  tone = "neutral",
  icon,
  footer,
  className = "",
}: MetricCardProps) {
  return (
    <Card padding="sm" className={`min-w-0 ${className}`}>
      <div className="flex items-center justify-between gap-1.5">
        <p className="truncate text-xs font-semibold uppercase tracking-wide text-[var(--text-subtle)]">
          {label}
        </p>
        {icon && (
          <span className="shrink-0 text-[var(--text-subtle)]" aria-hidden="true">
            {icon}
          </span>
        )}
      </div>
      <p
        className={`mt-1.5 text-2xl font-bold tracking-tight tabular-nums ${VALUE_TONE[tone]}`}
      >
        {value}
      </p>
      {hint && (
        <p className="mt-0.5 truncate text-xs text-[var(--text-muted)]">{hint}</p>
      )}
      {footer && <div className="mt-2.5">{footer}</div>}
    </Card>
  );
}
