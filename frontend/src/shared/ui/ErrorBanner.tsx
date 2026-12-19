import { ApiError } from "../api/client";

export interface ErrorBannerProps {
  error: unknown;
  onDismiss?: () => void;
}

export function ErrorBanner({ error, onDismiss }: ErrorBannerProps) {
  if (!error) return null;

  let code: string | null = null;
  let message = "Something went wrong. Please try again.";

  if (error instanceof ApiError) {
    code = error.code;
    message = error.message;
  } else if (error instanceof Error) {
    message = error.message;
  } else if (typeof error === "string") {
    message = error;
  }

  return (
    <div
      role="alert"
      className="flex items-start justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-rose-900"
    >
      <div className="min-w-0 text-base">
        {code && (
          <span className="mr-2 inline-block rounded bg-rose-200/70 px-1.5 py-0.5 text-xs font-semibold text-rose-900">
            {code}
          </span>
        )}
        <span>{message}</span>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          className="inline-flex min-h-[44px] shrink-0 items-center rounded-lg px-2 text-sm font-medium text-rose-800 hover:bg-rose-100"
        >
          Dismiss
        </button>
      )}
    </div>
  );
}
