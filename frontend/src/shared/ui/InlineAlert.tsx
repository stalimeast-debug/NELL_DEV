import type { ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Info } from "lucide-react";

export type AlertTone = "info" | "warn" | "danger" | "ok";

export interface InlineAlertProps {
  tone: AlertTone;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
  className?: string;
}

const STYLES: Record<AlertTone, string> = {
  info: "border-[var(--info-border)] bg-[var(--info-bg)] text-[var(--info-fg)]",
  warn: "border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning-fg)]",
  danger: "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-fg)]",
  ok: "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success-fg)]",
};

/** Full 1px bordered alert — never uses one-sided left border stripes (DESIGN.md). */
export function InlineAlert({
  tone,
  title,
  children,
  action,
  className = "",
}: InlineAlertProps) {
  const Icon =
    tone === "ok"
      ? CheckCircle2
      : tone === "info"
      ? Info
      : AlertTriangle;

  return (
    <div
      role={tone === "danger" ? "alert" : "status"}
      className={`flex flex-col gap-3 rounded-[var(--radius-sm)] border p-3.5 sm:flex-row sm:items-center sm:justify-between ${STYLES[tone]} ${className}`}
    >
      <div className="flex items-start gap-2.5">
        <Icon className="mt-0.5 h-[18px] w-[18px] shrink-0" strokeWidth={1.75} aria-hidden="true" />
        <div className="min-w-0 text-sm">
          <p className="font-semibold leading-snug">{title}</p>
          {children && (
            <p className="mt-0.5 leading-relaxed opacity-95">{children}</p>
          )}
        </div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}
