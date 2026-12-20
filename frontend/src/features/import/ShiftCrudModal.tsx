import { useEffect, useState, type FormEvent } from "react";
import { AlertTriangle, Plus, Save, Trash2 } from "lucide-react";
import { ApiError } from "../../shared/api/client";
import {
  createShift,
  deleteShift,
  updateShift,
} from "../../shared/api/endpoints";
import type { DayCode, ShiftWithAssignments } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Input, Select } from "../../shared/ui/Input";
import { Modal } from "../../shared/ui/Modal";
import { useToast } from "../../shared/ui/ToastProvider";
import { ALL_DAY_CODES, formatDayShort } from "../../shared/utils/format";

export interface ShiftCrudModalProps {
  open: boolean;
  shift: ShiftWithAssignments | null;
  onClose: () => void;
  onSaved: () => Promise<void>;
}

interface ConflictState {
  kind: "shift_update" | "has_checkins_edit" | "has_checkins_delete";
  message: string;
  volunteerIds?: string[];
}

export function ShiftCrudModal({
  open,
  shift,
  onClose,
  onSaved,
}: ShiftCrudModalProps) {
  const toast = useToast();
  const isEdit = shift !== null;

  const [shiftId, setShiftId] = useState("");
  const [day, setDay] = useState<DayCode>("sat");
  const [startTime, setStartTime] = useState("09:00");
  const [endTime, setEndTime] = useState("13:00");
  const [postName, setPostName] = useState("");
  const [postKey, setPostKey] = useState("");
  const [minVolunteers, setMinVolunteers] = useState("2");
  const [maxVolunteers, setMaxVolunteers] = useState("4");

  const [submitting, setSubmitting] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [recalcFlag, setRecalcFlag] = useState(false);
  const [forceFlag, setForceFlag] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [conflict, setConflict] = useState<ConflictState | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setConflict(null);
    setConfirmDelete(false);
    setRecalcFlag(false);
    setForceFlag(false);
    if (shift) {
      setShiftId(shift.id);
      setDay(shift.day);
      setStartTime(shift.start_time);
      setEndTime(shift.end_time);
      setPostName(shift.post_name);
      setPostKey(shift.post_key);
      setMinVolunteers(String(shift.min_volunteers));
      setMaxVolunteers(String(shift.max_volunteers));
    } else {
      setShiftId("");
      setDay("sat");
      setStartTime("09:00");
      setEndTime("13:00");
      setPostName("");
      setPostKey("");
      setMinVolunteers("2");
      setMaxVolunteers("4");
    }
  }, [open, shift]);

  const busy = submitting || deleting;

  const handleClose = () => {
    if (busy) return;
    onClose();
  };

  const handleSave = async (overrides?: {
    recalculate_hours?: boolean;
    force_unassign_conflicting?: boolean;
  }) => {
    setError(null);

    const minV = Number(minVolunteers);
    const maxV = Number(maxVolunteers);
    if (!Number.isInteger(minV) || minV < 0 || !Number.isInteger(maxV) || maxV < 0) {
      setError("Min and max volunteers must be non-negative integers.");
      return;
    }
    if (minV > maxV) {
      setError("Minimum volunteers cannot exceed maximum volunteers.");
      return;
    }
    if (!postName.trim()) {
      setError("Post name is required.");
      return;
    }
    if (!isEdit && !shiftId.trim()) {
      setError("Shift ID is required.");
      return;
    }

    const useRecalc = overrides?.recalculate_hours ?? recalcFlag;
    const useForce = overrides?.force_unassign_conflicting ?? forceFlag;

    setSubmitting(true);
    try {
      if (isEdit && shift) {
        const res = await updateShift(
          shift.id,
          {
            day,
            start_time: startTime,
            end_time: endTime,
            post_name: postName.trim(),
            post_key: postKey.trim() || undefined,
            min_volunteers: minV,
            max_volunteers: maxV,
            recalculate_hours: useRecalc,
            force_unassign_conflicting: useForce,
          },
          {
            recalculate_hours: useRecalc,
            force_unassign_conflicting: useForce,
          }
        );
        const unassignedCount = res.unassigned_volunteer_ids?.length ?? 0;
        toast.success(
          unassignedCount > 0
            ? `Updated shift ${shift.id} (${unassignedCount} conflicting volunteer(s) unassigned).`
            : `Updated shift ${shift.id}.`
        );
      } else {
        await createShift({
          id: shiftId.trim(),
          day,
          start_time: startTime,
          end_time: endTime,
          post_name: postName.trim(),
          post_key: postKey.trim() || undefined,
          min_volunteers: minV,
          max_volunteers: maxV,
        });
        toast.success(`Created shift ${shiftId.trim()}.`);
      }
      setConflict(null);
      await onSaved();
      onClose();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        if (err.code === "SHIFT_UPDATE_CONFLICT") {
          const rawIds = err.details.conflicting_volunteer_ids;
          setConflict({
            kind: "shift_update",
            message: err.message,
            volunteerIds: Array.isArray(rawIds)
              ? rawIds.map((x) => String(x))
              : [],
          });
          return;
        }
        if (err.code === "HAS_CHECKINS") {
          setConflict({
            kind: "has_checkins_edit",
            message: err.message,
          });
          return;
        }
      }
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    void handleSave();
  };

  const handleDelete = async (archiveIfCheckedIn = false) => {
    if (!shift) return;
    setError(null);
    setDeleting(true);
    try {
      const res = await deleteShift(
        shift.id,
        archiveIfCheckedIn ? { archive_if_checked_in: true } : undefined
      );
      toast.success(
        res.archived
          ? `Archived shift ${shift.id} (${res.preserved_checkins} check-in(s) preserved).`
          : `Deleted shift ${shift.id}.`
      );
      setConflict(null);
      setConfirmDelete(false);
      await onSaved();
      onClose();
    } catch (err) {
      if (
        err instanceof ApiError &&
        err.status === 409 &&
        err.code === "HAS_CHECKINS"
      ) {
        setConflict({
          kind: "has_checkins_delete",
          message: err.message,
        });
      } else {
        setError(err);
        toast.error(extractErrorMessage(err));
      }
    } finally {
      setDeleting(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={handleClose}
      title={isEdit ? `Edit Shift · ${shift?.id}` : "Add Shift"}
      subtitle={
        isEdit
          ? "Modify schedule window, post, or capacity. Conflicts require explicit confirmation."
          : "Create a manual shift on the event schedule."
      }
      maxWidthClass="md:max-w-lg"
      footer={
        <div className="flex w-full flex-wrap items-center justify-between gap-2">
          <div>
            {isEdit && !confirmDelete && (
              <Button
                variant="danger"
                size="sm"
                disabled={busy}
                leftIcon={<Trash2 className="h-4 w-4" aria-hidden="true" />}
                onClick={() => setConfirmDelete(true)}
              >
                Delete
              </Button>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="ghost" disabled={busy} onClick={handleClose}>
              Cancel
            </Button>
            <Button
              type="submit"
              form="shift-crud-form"
              variant="primary"
              loading={submitting}
              disabled={deleting}
              leftIcon={
                isEdit ? (
                  <Save className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <Plus className="h-4 w-4" aria-hidden="true" />
                )
              }
            >
              {isEdit ? "Save Shift" : "Create Shift"}
            </Button>
          </div>
        </div>
      }
    >
      <div className="space-y-4">
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        {confirmDelete && shift && (
          <div
            role="alert"
            className="space-y-2.5 rounded-[var(--radius-md)] border border-[var(--danger-border)] bg-[var(--danger-bg)] p-3 text-sm"
          >
            <p className="font-semibold text-[var(--text)]">
              Delete shift {shift.id}?
            </p>
            <p className="text-xs text-[var(--text-muted)]">
              Shifts with check-in history can be archived safely without losing worked hours.
            </p>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={deleting}
                onClick={() => setConfirmDelete(false)}
              >
                Cancel
              </Button>
              <Button
                variant="danger"
                size="sm"
                loading={deleting}
                onClick={() => void handleDelete(false)}
              >
                Confirm Delete
              </Button>
            </div>
          </div>
        )}

        {conflict && (
          <div
            role="alert"
            className="space-y-2.5 rounded-[var(--radius-md)] border border-[var(--warning-border)] bg-[var(--warning-bg)] p-3 text-sm"
          >
            <div className="flex items-start gap-2">
              <AlertTriangle
                className="mt-0.5 h-4 w-4 shrink-0 text-[var(--warning-fg)]"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <div className="space-y-1">
                <p className="font-semibold text-[var(--text)]">
                  {conflict.kind === "shift_update"
                    ? "Shift update conflict"
                    : conflict.kind === "has_checkins_edit"
                    ? "Checked-in volunteers affected"
                    : "Shift has check-in history"}
                </p>
                <p className="text-xs text-[var(--text-muted)]">
                  {conflict.message}
                  {conflict.volunteerIds && conflict.volunteerIds.length > 0
                    ? ` Conflicting volunteer IDs: ${conflict.volunteerIds.join(", ")}.`
                    : ""}
                </p>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={busy}
                onClick={() => setConflict(null)}
              >
                Cancel
              </Button>
              {conflict.kind === "shift_update" && (
                <Button
                  variant="danger"
                  size="sm"
                  loading={submitting}
                  onClick={() => {
                    setForceFlag(true);
                    void handleSave({ force_unassign_conflicting: true });
                  }}
                >
                  Confirm Unassign Conflicting
                </Button>
              )}
              {conflict.kind === "has_checkins_edit" && (
                <Button
                  variant="danger"
                  size="sm"
                  loading={submitting}
                  onClick={() => {
                    setRecalcFlag(true);
                    void handleSave({ recalculate_hours: true });
                  }}
                >
                  Recalculate Worked Hours
                </Button>
              )}
              {conflict.kind === "has_checkins_delete" && (
                <Button
                  variant="danger"
                  size="sm"
                  loading={deleting}
                  onClick={() => void handleDelete(true)}
                >
                  Archive Shift
                </Button>
              )}
            </div>
          </div>
        )}

        <form id="shift-crud-form" onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Input
              id="shift-crud-id"
              label="Shift ID *"
              required
              disabled={isEdit}
              value={shiftId}
              onChange={(e) => setShiftId(e.target.value)}
              placeholder="e.g. T99"
            />
            <Select
              id="shift-crud-day"
              label="Day *"
              value={day}
              onChange={(e) => setDay(e.target.value as DayCode)}
            >
              {ALL_DAY_CODES.map((code) => (
                <option key={code} value={code}>
                  {formatDayShort(code)}
                </option>
              ))}
            </Select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <Input
              id="shift-crud-start"
              label="Start time *"
              type="time"
              required
              value={startTime}
              onChange={(e) => setStartTime(e.target.value)}
            />
            <Input
              id="shift-crud-end"
              label="End time *"
              type="time"
              required
              value={endTime}
              onChange={(e) => setEndTime(e.target.value)}
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Input
              id="shift-crud-post-name"
              label="Post name *"
              required
              value={postName}
              onChange={(e) => setPostName(e.target.value)}
              placeholder="e.g. Înregistrare"
            />
            <Input
              id="shift-crud-post-key"
              label="Post key (optional)"
              value={postKey}
              onChange={(e) => setPostKey(e.target.value)}
              placeholder="Auto-generated if empty"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <Input
              id="shift-crud-min"
              label="Min volunteers *"
              type="number"
              min={0}
              step={1}
              required
              value={minVolunteers}
              onChange={(e) => setMinVolunteers(e.target.value)}
            />
            <Input
              id="shift-crud-max"
              label="Max volunteers *"
              type="number"
              min={0}
              step={1}
              required
              value={maxVolunteers}
              onChange={(e) => setMaxVolunteers(e.target.value)}
            />
          </div>
        </form>
      </div>
    </Modal>
  );
}
