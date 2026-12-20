import { useState } from "react";
import { AlertTriangle, RotateCcw } from "lucide-react";
import { resetEvent } from "../../shared/api/endpoints";
import { Button } from "../../shared/ui/Button";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Modal } from "../../shared/ui/Modal";
import { useToast } from "../../shared/ui/ToastProvider";

export interface EventResetModalProps {
  open: boolean;
  onClose: () => void;
  onResetComplete: () => Promise<void>;
}

export function EventResetModal({
  open,
  onClose,
  onResetComplete,
}: EventResetModalProps) {
  const toast = useToast();
  const [mode, setMode] = useState<"empty" | "fixtures">("empty");
  const [confirmed, setConfirmed] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const handleClose = () => {
    if (submitting) return;
    setConfirmed(false);
    setError(null);
    onClose();
  };

  const handleConfirm = async () => {
    if (!confirmed) return;
    setError(null);
    setSubmitting(true);
    try {
      const res = await resetEvent({ confirm: true, mode });
      toast.success(
        mode === "fixtures"
          ? `Event reset to demo fixtures (${res.shifts_count} shifts, ${res.volunteers_count} volunteers).`
          : "Event cleared cleanly (0 shifts, 0 volunteers)."
      );
      setConfirmed(false);
      await onResetComplete();
      onClose();
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={handleClose}
      title="Reset Event Data"
      subtitle="Clear current shifts, volunteers, and assignments. Active login sessions are preserved."
      maxWidthClass="md:max-w-md"
      footer={
        <>
          <Button variant="ghost" disabled={submitting} onClick={handleClose}>
            Cancel
          </Button>
          <Button
            variant="danger"
            disabled={!confirmed}
            loading={submitting}
            leftIcon={<RotateCcw className="h-4 w-4" aria-hidden="true" />}
            onClick={() => void handleConfirm()}
          >
            Reset Event
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        <div className="flex items-start gap-2.5 rounded-[var(--radius-md)] border border-[var(--danger-border)] bg-[var(--danger-bg)] p-3 text-sm text-[var(--text)]">
          <AlertTriangle
            className="mt-0.5 h-5 w-5 shrink-0 text-[var(--danger-fg)]"
            strokeWidth={1.75}
            aria-hidden="true"
          />
          <p className="text-xs leading-relaxed">
            This action overwrites all shifts, volunteers, assignments, check-ins, and pending CSV import previews. It cannot be undone.
          </p>
        </div>

        <fieldset className="space-y-2">
          <legend className="text-sm font-semibold text-[var(--text)]">
            Reset target
          </legend>
          <label className="flex min-h-[44px] cursor-pointer items-start gap-2.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] p-3 text-sm">
            <input
              type="radio"
              name="event-reset-mode"
              checked={mode === "empty"}
              onChange={() => setMode("empty")}
              className="mt-1 h-4 w-4 accent-[var(--accent)]"
            />
            <span>
              <span className="block font-semibold text-[var(--text)]">
                Start empty
              </span>
              <span className="block text-xs text-[var(--text-muted)]">
                Removes all shifts and volunteers so you can import a fresh event.
              </span>
            </span>
          </label>
          <label className="flex min-h-[44px] cursor-pointer items-start gap-2.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] p-3 text-sm">
            <input
              type="radio"
              name="event-reset-mode"
              checked={mode === "fixtures"}
              onChange={() => setMode("fixtures")}
              className="mt-1 h-4 w-4 accent-[var(--accent)]"
            />
            <span>
              <span className="block font-semibold text-[var(--text)]">
                Restore demo fixtures
              </span>
              <span className="block text-xs text-[var(--text-muted)]">
                Reloads the default sample shifts and volunteers for testing.
              </span>
            </span>
          </label>
        </fieldset>

        <label className="flex min-h-[44px] cursor-pointer items-center gap-2.5 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] px-3 py-2 text-sm text-[var(--text)]">
          <input
            type="checkbox"
            checked={confirmed}
            onChange={(e) => setConfirmed(e.target.checked)}
            className="h-4 w-4 accent-[var(--accent)]"
          />
          <span>I understand this will reset the current event data.</span>
        </label>
      </div>
    </Modal>
  );
}
