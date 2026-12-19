import { useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, Save } from "lucide-react";
import { ApiError } from "../../shared/api/client";
import { updateVolunteer } from "../../shared/api/endpoints";
import type { AvailabilitySlot, Volunteer } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { StatusBadge } from "../../shared/ui/StatusBadge";
import { useToast } from "../../shared/ui/ToastProvider";
import { SlotEditor } from "./SlotEditor";

export interface ActionRequiredTabProps {
  volunteers: Volunteer[];
  loading: boolean;
  onUpdated: () => Promise<void>;
}

interface ConflictState {
  volunteerId: string;
  shiftIds: string[];
  message: string;
}

const ACTION_REQUIRED_STATUSES = new Set(["unknown", "empty", "out_of_event"]);

function readShiftIds(details: Record<string, unknown>): string[] {
  const raw = details.shift_ids ?? details.conflicting_shift_ids;
  return Array.isArray(raw) ? raw.map((x) => String(x)) : [];
}

export function ActionRequiredTab({
  volunteers,
  loading,
  onUpdated,
}: ActionRequiredTabProps) {
  const toast = useToast();
  const [draftSlotsById, setDraftSlotsById] = useState<
    Record<string, AvailabilitySlot[]>
  >({});
  const [savingId, setSavingId] = useState<string | null>(null);
  const [errorById, setErrorById] = useState<Record<string, unknown>>({});
  const [conflict, setConflict] = useState<ConflictState | null>(null);

  const pendingVolunteers = useMemo(
    () =>
      volunteers.filter((v) =>
        ACTION_REQUIRED_STATUSES.has(v.availability_status)
      ),
    [volunteers]
  );

  const getDraftSlots = (v: Volunteer): AvailabilitySlot[] => {
    return draftSlotsById[v.id] ?? v.availability_slots;
  };

  const setDraftSlots = (volunteerId: string, slots: AvailabilitySlot[]) => {
    setDraftSlotsById((prev) => ({ ...prev, [volunteerId]: slots }));
  };

  const saveSlots = async (
    volunteer: Volunteer,
    slots: AvailabilitySlot[],
    forceUnassign = false
  ) => {
    if (slots.length === 0) {
      setErrorById((prev) => ({
        ...prev,
        [volunteer.id]: "Add at least one availability slot to mark this volunteer as valid.",
      }));
      return;
    }

    setErrorById((prev) => {
      const next = { ...prev };
      delete next[volunteer.id];
      return next;
    });
    if (conflict?.volunteerId === volunteer.id && forceUnassign) {
      setConflict(null);
    }

    setSavingId(volunteer.id);
    try {
      await updateVolunteer(
        volunteer.id,
        { availability_slots: slots },
        forceUnassign ? { force_unassign_conflicting: true } : undefined
      );
      setDraftSlotsById((prev) => {
        const next = { ...prev };
        delete next[volunteer.id];
        return next;
      });
      setConflict(null);
      toast.success(
        `Updated availability for ${volunteer.full_name} — promoted to valid.`
      );
      await onUpdated();
    } catch (err) {
      if (
        err instanceof ApiError &&
        err.status === 409 &&
        err.code === "ACTIVE_SHIFT_CONFLICT"
      ) {
        setConflict({
          volunteerId: volunteer.id,
          shiftIds: readShiftIds(err.details),
          message: err.message,
        });
      } else {
        setErrorById((prev) => ({ ...prev, [volunteer.id]: err }));
        toast.error(extractErrorMessage(err));
      }
    } finally {
      setSavingId(null);
    }
  };

  if (loading) {
    return <LoadingState label="Loading volunteers needing attention..." />;
  }

  if (pendingVolunteers.length === 0) {
    return (
      <EmptyState
        mascot="success"
        icon={<CheckCircle2 className="h-5 w-5" />}
        title="Action Required queue is empty"
        description="Every active volunteer has valid availability slots parsed or set manually."
      />
    );
  }

  return (
    <div className="space-y-4">
      <Card padding="sm" accent="warning">
        <div className="flex items-start gap-2.5 text-sm">
          <AlertTriangle
            className="mt-0.5 h-5 w-5 shrink-0 text-[var(--warning)]"
            aria-hidden="true"
          />
          <div>
            <p className="font-semibold text-[var(--text)]">
              {pendingVolunteers.length} volunteer
              {pendingVolunteers.length === 1 ? "" : "s"} need manual availability review
            </p>
            <p className="mt-0.5 text-xs text-[var(--text-muted)]">
              Tap a preset slot and click &ldquo;Save Availability&rdquo; to promote a volunteer to valid status in two clicks.
            </p>
          </div>
        </div>
      </Card>

      <div className="space-y-3">
        {pendingVolunteers.map((v) => {
          const slots = getDraftSlots(v);
          const isSaving = savingId === v.id;
          const rowError = errorById[v.id];
          const rowConflict =
            conflict?.volunteerId === v.id ? conflict : null;

          return (
            <Card key={v.id} padding="md" className="space-y-3.5">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-base font-semibold text-[var(--text)]">
                      {v.full_name}
                    </span>
                    <span className="font-mono text-xs text-[var(--text-subtle)]">
                      {v.id}
                    </span>
                    <StatusBadge status={v.availability_status} />
                    {v.is_minor === true && (
                      <span className="rounded-full border border-[var(--warning-border)] bg-[var(--warning-bg)] px-2 py-0.5 text-xs font-semibold text-[var(--warning)]">
                        &lt; 18
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-[var(--text-muted)]">
                    Raw availability:{" "}
                    <span className="font-medium text-[var(--text)]">
                      {v.availability_raw ?? "Empty"}
                    </span>
                  </p>
                  {v.preferred_post && (
                    <p className="text-xs text-[var(--text-muted)]">
                      Preferred post:{" "}
                      <span className="font-medium text-[var(--text)]">
                        {v.preferred_post}
                      </span>
                    </p>
                  )}
                </div>

                <Button
                  variant="primary"
                  size="sm"
                  loading={isSaving}
                  disabled={savingId !== null && !isSaving}
                  leftIcon={<Save className="h-4 w-4" aria-hidden="true" />}
                  onClick={() => void saveSlots(v, slots, false)}
                >
                  Save Availability
                </Button>
              </div>

              <ErrorBanner
                error={rowError}
                onDismiss={() =>
                  setErrorById((prev) => {
                    const next = { ...prev };
                    delete next[v.id];
                    return next;
                  })
                }
              />

              {rowConflict && (
                <div
                  role="alert"
                  className="space-y-2.5 rounded-[var(--radius-md)] border border-[var(--warning-border)] bg-[var(--warning-bg)] p-3 text-sm"
                >
                  <p className="font-semibold text-[var(--text)]">
                    Shift conflict detected
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">
                    {rowConflict.message}
                    {rowConflict.shiftIds.length > 0
                      ? ` Conflicting shifts: ${rowConflict.shiftIds.join(", ")}.`
                      : ""}
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={isSaving}
                      onClick={() => setConflict(null)}
                    >
                      Cancel
                    </Button>
                    <Button
                      variant="danger"
                      size="sm"
                      loading={isSaving}
                      onClick={() => void saveSlots(v, slots, true)}
                    >
                      Confirm &amp; Unassign Conflicting
                    </Button>
                  </div>
                </div>
              )}

              <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3">
                <SlotEditor
                  idPrefix={`action-req-${v.id}`}
                  slots={slots}
                  disabled={isSaving}
                  onChange={(next) => setDraftSlots(v.id, next)}
                />
              </div>
            </Card>
          );
        })}
      </div>
    </div>
  );
}
