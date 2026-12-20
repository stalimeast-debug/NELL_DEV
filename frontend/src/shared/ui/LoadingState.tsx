import { Loader2 } from "lucide-react";

export interface LoadingStateProps {
  label?: string;
  variant?: "cards" | "inline";
}

export function LoadingState({
  label = "Loading...",
  variant = "cards",
}: LoadingStateProps) {
  if (variant === "inline") {
    return (
      <div
        role="status"
        aria-live="polite"
        className="flex min-h-[100px] items-center justify-center gap-2.5 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)] px-4 py-6 text-sm font-medium text-[var(--text-muted)]"
      >
        <Loader2
          className="h-5 w-5 animate-spin text-[var(--accent)]"
          strokeWidth={1.75}
          aria-hidden="true"
        />
        <span>{label}</span>
      </div>
    );
  }

  return (
    <div role="status" aria-live="polite" className="space-y-4">
      <div className="flex items-center gap-2 text-sm font-medium text-[var(--text-muted)]">
        <Loader2
          className="h-4 w-4 animate-spin text-[var(--accent)]"
          strokeWidth={1.75}
          aria-hidden="true"
        />
        <span>{label}</span>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3" aria-hidden="true">
        {[0, 1, 2].map((idx) => (
          <div
            key={idx}
            className="space-y-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)] p-4"
          >
            <div className="skeleton-line h-3 w-20 rounded" />
            <div className="skeleton-line h-7 w-16 rounded" />
          </div>
        ))}
      </div>

      <div className="space-y-3" aria-hidden="true">
        {[0, 1, 2].map((idx) => (
          <div
            key={idx}
            className="space-y-3 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)] p-4"
          >
            <div className="flex items-center justify-between gap-3">
              <div className="skeleton-line h-4 w-44 rounded" />
              <div className="skeleton-line h-5 w-20 rounded-full" />
            </div>
            <div className="skeleton-line h-3 w-32 rounded" />
            <div className="skeleton-line h-1.5 w-full rounded-full" />
          </div>
        ))}
      </div>
    </div>
  );
}
