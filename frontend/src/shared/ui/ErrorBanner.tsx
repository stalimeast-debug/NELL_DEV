import { AlertCircle, RefreshCw, X } from "lucide-react";
import { ApiError } from "../api/client";

export interface ErrorBannerProps {
  error: unknown;
  onDismiss?: () => void;
  onRetry?: () => void;
}

export function extractErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message || "Request failed. Please try again.";
  }
  if (error instanceof Error) {
    return error.message || "Something went wrong. Please try again.";
  }
  if (typeof error === "string" && error.trim()) {
    return error;
  }
  return "Something went wrong. Please try again.";
}

export function ErrorBanner({ error, onDismiss, onRetry }: ErrorBannerProps) {
  if (!error) return null;

  const message = extractErrorMessage(error);

  return (
    <div
      role="alert"
      className="flex flex-col gap-3 rounded-[var(--radius-sm)] border border-[var(--danger-border)] bg-[var(--danger-bg)] p-3.5 text-[var(--danger-fg)] sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex min-w-0 items-start gap-2.5 text-sm">
        <AlertCircle
          className="mt-0.5 h-[18px] w-[18px] shrink-0"
          strokeWidth={1.75}
          aria-hidden="true"
        />
        <p className="min-w-0 break-words font-medium leading-snug">
          {message}
        </p>
      </div>
      {(onRetry || onDismiss) && (
        <div className="flex shrink-0 items-center gap-2">
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--danger-border)] bg-[var(--surface)] px-3 text-sm font-semibold text-[var(--danger-fg)] transition-colors hover:bg-[var(--surface-hover)] sm:min-h-[36px]"
            >
              <RefreshCw className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
              <span>Retry</span>
            </button>
          )}
          {onDismiss && (
            <button
              type="button"
              onClick={onDismiss}
              aria-label="Dismiss error"
              className="inline-flex h-11 w-11 items-center justify-center rounded-[var(--radius-sm)] text-[var(--danger-fg)] transition-colors hover:bg-[var(--surface-hover)]"
            >
              <X className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
            </button>
          )}
        </div>
      )}
    </div>
  );
}
