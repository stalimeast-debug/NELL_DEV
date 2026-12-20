import { useEffect, useState, type FormEvent } from "react";
import { AlertTriangle, GitMerge } from "lucide-react";
import { ApiError } from "../../shared/api/client";
import { mergeVolunteers } from "../../shared/api/endpoints";
import type { Volunteer } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Select } from "../../shared/ui/Input";
import { Modal } from "../../shared/ui/Modal";
import { useToast } from "../../shared/ui/ToastProvider";

export interface ManualMergeModalProps {
  open: boolean;
  volunteers: Volunteer[];
  initialPrimaryId?: string | null;
  onClose: () => void;
  onMerged: () => Promise<void>;
}

interface OverlapPair {
  primary_shift_id: string;
  secondary_shift_id: string;
  reason: string;
}

export function ManualMergeModal({
  open,
  volunteers,
  initialPrimaryId,
  onClose,
  onMerged,
}: ManualMergeModalProps) {
  const toast = useToast();
  const [primaryId, setPrimaryId] = useState("");
  const [secondaryId, setSecondaryId] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [overlapConflicts, setOverlapConflicts] = useState<OverlapPair[]>([]);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setOverlapConflicts([]);
    const defaultPrimary = initialPrimaryId ?? volunteers[0]?.id ?? "";
    const defaultSecondary =
      volunteers.find((v) => v.id !== defaultPrimary)?.id ?? "";
    setPrimaryId(defaultPrimary);
    setSecondaryId(defaultSecondary);
  }, [open, initialPrimaryId, volunteers]);

  const handleClose = () => {
    if (submitting) return;
    onClose();
  };

  const primaryVol = volunteers.find((v) => v.id === primaryId);
  const secondaryVol = volunteers.find((v) => v.id === secondaryId);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setOverlapConflicts([]);

    if (!primaryId || !secondaryId || primaryId === secondaryId) {
      setError("Please select two different volunteers to merge.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await mergeVolunteers({
        primary_id: primaryId,
        secondary_id: secondaryId,
      });
      toast.success(
        `Merged ${res.merged_secondary_id} into ${res.primary.full_name} (${res.transferred_assignments} shift(s) transferred).`
      );
      await onMerged();
      onClose();
    } catch (err) {
      if (
        err instanceof ApiError &&
        err.status === 409 &&
        err.code === "MERGE_OVERLAP_CONFLICT"
      ) {
        const raw = err.details.conflicts;
        if (Array.isArray(raw)) {
          setOverlapConflicts(
            raw.map((item) => {
              const obj = item as Record<string, unknown>;
              return {
                primary_shift_id: String(obj.primary_shift_id ?? ""),
                secondary_shift_id: String(obj.secondary_shift_id ?? ""),
                reason: String(obj.reason ?? "overlap"),
              };
            })
          );
        }
      }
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
      title="Merge Duplicate Volunteers"
      subtitle="Combine notes, emails, contact details, availability slots, and non-conflicting shifts into the primary profile."
      maxWidthClass="md:max-w-lg"
      footer={
        <>
          <Button variant="ghost" disabled={submitting} onClick={handleClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="manual-merge-form"
            variant="primary"
            loading={submitting}
            disabled={!primaryId || !secondaryId || primaryId === secondaryId}
            leftIcon={<GitMerge className="h-4 w-4" aria-hidden="true" />}
          >
            Merge Volunteers
          </Button>
        </>
      }
    >
      <form
        id="manual-merge-form"
        onSubmit={(e) => void handleSubmit(e)}
        className="space-y-4"
      >
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        {overlapConflicts.length > 0 && (
          <div
            role="alert"
            className="space-y-2 rounded-[var(--radius-md)] border border-[var(--danger-border)] bg-[var(--danger-bg)] p-3 text-sm"
          >
            <p className="flex items-center gap-1.5 font-semibold text-[var(--text)]">
              <AlertTriangle
                className="h-4 w-4 shrink-0 text-[var(--danger-fg)]"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <span>Conflicting shifts must be resolved first</span>
            </p>
            <ul className="list-disc space-y-0.5 pl-5 text-xs text-[var(--text)]">
              {overlapConflicts.map((pair, idx) => (
                <li key={idx}>
                  {pair.primary_shift_id} vs {pair.secondary_shift_id} (
                  {pair.reason === "same_shift" ? "same shift" : "overlapping time"})
                </li>
              ))}
            </ul>
          </div>
        )}

        <Select
          id="merge-primary"
          label="Primary profile (kept)"
          value={primaryId}
          onChange={(e) => {
            setPrimaryId(e.target.value);
            setOverlapConflicts([]);
          }}
        >
          {volunteers.map((v) => (
            <option key={v.id} value={v.id}>
              {v.full_name} ({v.id})
            </option>
          ))}
        </Select>

        <Select
          id="merge-secondary"
          label="Secondary profile (merged into primary & removed)"
          value={secondaryId}
          onChange={(e) => {
            setSecondaryId(e.target.value);
            setOverlapConflicts([]);
          }}
        >
          {volunteers.map((v) => (
            <option key={v.id} value={v.id}>
              {v.full_name} ({v.id})
            </option>
          ))}
        </Select>

        {primaryVol && secondaryVol && primaryId !== secondaryId && (
          <div className="grid grid-cols-1 gap-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3 text-xs sm:grid-cols-2">
            <div>
              <p className="font-semibold text-[var(--text)]">
                Keep: {primaryVol.full_name}
              </p>
              <p className="text-[var(--text-muted)]">
                {primaryVol.id} · {primaryVol.assigned_shift_ids.length} shift(s)
              </p>
            </div>
            <div>
              <p className="font-semibold text-[var(--text)]">
                Absorb: {secondaryVol.full_name}
              </p>
              <p className="text-[var(--text-muted)]">
                {secondaryVol.id} · {secondaryVol.assigned_shift_ids.length} shift(s)
              </p>
            </div>
          </div>
        )}
      </form>
    </Modal>
  );
}
