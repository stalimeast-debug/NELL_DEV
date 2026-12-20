import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";

export type ToastTone = "success" | "ok" | "error" | "info";

export interface ToastAction {
  label: string;
  onClick: () => void;
}

export interface ToastOptions {
  message: string;
  tone?: ToastTone;
  action?: ToastAction;
  durationMs?: number;
}

interface ToastItem {
  id: number;
  message: string;
  tone: "ok" | "error" | "info";
  action?: ToastAction;
}

export interface ToastContextValue {
  notify: (options: ToastOptions) => void;
  success: (message: string, action?: ToastAction) => void;
  error: (message: string) => void;
  info: (message: string, action?: ToastAction) => void;
  showToast: (message: string, tone?: ToastTone) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

function normalizeTone(tone: ToastTone): "ok" | "error" | "info" {
  return tone === "success" ? "ok" : tone;
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const nextId = useRef(1);

  const dismiss = useCallback((id: number) => {
    setItems((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const notify = useCallback(
    ({ message, tone = "info", action, durationMs }: ToastOptions) => {
      const resolvedTone = normalizeTone(tone);
      const id = nextId.current++;
      setItems((prev) => [
        ...prev.slice(-2),
        { id, message, tone: resolvedTone, action },
      ]);
      // Errors do NOT auto-dismiss unless an explicit positive durationMs is supplied.
      const timeout =
        durationMs !== undefined
          ? durationMs
          : resolvedTone === "error"
          ? 0
          : 4200;
      if (timeout > 0) {
        window.setTimeout(() => dismiss(id), timeout);
      }
    },
    [dismiss]
  );

  const value = useMemo<ToastContextValue>(
    () => ({
      notify,
      success: (message, action) => notify({ message, tone: "ok", action }),
      error: (message) => notify({ message, tone: "error", durationMs: 0 }),
      info: (message, action) => notify({ message, tone: "info", action }),
      showToast: (message, tone = "ok") => notify({ message, tone }),
    }),
    [notify]
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        aria-live="polite"
        aria-atomic="true"
        className="no-print pointer-events-none fixed inset-x-3 bottom-20 z-[var(--z-toast)] flex flex-col items-center gap-2 md:inset-x-auto md:bottom-auto md:right-5 md:top-20 md:items-end"
      >
        {items.map((item) => (
          <div
            key={item.id}
            role={item.tone === "error" ? "alert" : "status"}
            style={{ boxShadow: "var(--shadow-float)" }}
            className={`animate-ui-in pointer-events-auto flex w-full max-w-sm items-start gap-2.5 rounded-[var(--radius-md)] px-4 py-3 text-sm font-medium ${
              item.tone === "error"
                ? "bg-[var(--danger-solid)] text-[var(--text-inverse)]"
                : item.tone === "info"
                ? "bg-[var(--popover-bg)] text-[var(--popover-fg)]"
                : "bg-[var(--accent)] text-[var(--accent-fg)]"
            }`}
          >
            <span className="mt-0.5 shrink-0" aria-hidden="true">
              {item.tone === "error" ? (
                <AlertTriangle className="h-4 w-4" strokeWidth={1.75} />
              ) : item.tone === "info" ? (
                <Info className="h-4 w-4" strokeWidth={1.75} />
              ) : (
                <CheckCircle2 className="h-4 w-4" strokeWidth={1.75} />
              )}
            </span>
            <p className="min-w-0 flex-1 leading-snug">{item.message}</p>
            {item.action && (
              <button
                type="button"
                onClick={() => {
                  item.action?.onClick();
                  dismiss(item.id);
                }}
                className="min-h-[36px] shrink-0 rounded-[var(--radius-xs)] border border-white/30 bg-white/15 px-2.5 text-xs font-semibold text-white transition-colors hover:bg-white/25"
              >
                {item.action.label}
              </button>
            )}
            <button
              type="button"
              onClick={() => dismiss(item.id)}
              aria-label="Dismiss notification"
              className="-my-1.5 -mr-2 inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-md opacity-85 hover:opacity-100"
            >
              <X className="h-4 w-4" strokeWidth={1.75} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast must be used inside ToastProvider");
  }
  return ctx;
}
