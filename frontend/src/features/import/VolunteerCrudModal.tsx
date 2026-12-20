import { useEffect, useState, type FormEvent } from "react";
import { AlertTriangle, Trash2, UserPlus, Save } from "lucide-react";
import { ApiError } from "../../shared/api/client";
import {
  createVolunteer,
  deleteVolunteer,
  updateVolunteer,
} from "../../shared/api/endpoints";
import type { AvailabilitySlot, VolunteerDetail } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Input } from "../../shared/ui/Input";
import { Modal } from "../../shared/ui/Modal";
import { useToast } from "../../shared/ui/ToastProvider";
import { SlotEditor } from "./SlotEditor";

export interface VolunteerCrudModalProps {
  open: boolean;
  /** Pass null for Create mode, or an existing VolunteerDetail for Edit/Delete mode. */
  volunteer: VolunteerDetail | null;
  onClose: () => void;
  onSaved: () => Promise<void>;
}

interface ConflictBannerState {
  kind: "duplicate" | "active_shift" | "has_checkins_delete";
  message: string;
  shiftIds?: string[];
  existingVolunteerId?: string;
}

function readShiftIds(details: Record<string, unknown>): string[] {
  const raw = details.shift_ids ?? details.conflicting_shift_ids;
  return Array.isArray(raw) ? raw.map((x) => String(x)) : [];
}

export function VolunteerCrudModal({
  open,
  volunteer,
  onClose,
  onSaved,
}: VolunteerCrudModalProps) {
  const toast = useToast();
  const isEdit = volunteer !== null;

  const [fullName, setFullName] = useState("");
  const [preferredPost, setPreferredPost] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [age, setAge] = useState("");
  const [notesText, setNotesText] = useState("");
  const [availabilityRaw, setAvailabilityRaw] = useState("");
  const [slots, setSlots] = useState<AvailabilitySlot[]>([]);

  const [submitting, setSubmitting] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [conflict, setConflict] = useState<ConflictBannerState | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setConflict(null);
    setConfirmDelete(false);
    if (volunteer) {
      setFullName(volunteer.full_name);
      setPreferredPost(volunteer.preferred_post ?? "");
      setEmail(volunteer.pii?.email ?? "");
      setPhone(volunteer.pii?.phone ?? "");
      setAge(volunteer.pii?.age !== null && volunteer.pii?.age !== undefined ? String(volunteer.pii.age) : "");
      setNotesText(volunteer.notes.join("\n"));
      setAvailabilityRaw(volunteer.availability_raw ?? "");
      setSlots(volunteer.availability_slots);
    } else {
      setFullName("");
      setPreferredPost("");
      setEmail("");
      setPhone("");
      setAge("");
      setNotesText("");
      setAvailabilityRaw("");
      setSlots([]);
    }
  }, [open, volunteer]);

  const busy = submitting || deleting;

  const handleClose = () => {
    if (busy) return;
    onClose();
  };

  const buildAge = (): number | null | "invalid" => {
    const trimmed = age.trim();
    if (!trimmed) return null;
    const n = Number(trimmed);
    if (!Number.isInteger(n) || n < 1 || n > 120) return "invalid";
    return n;
  };

  const handleSave = async (options?: {
    allowDuplicate?: boolean;
    forceUnassign?: boolean;
  }) => {
    setError(null);
    const trimmedName = fullName.trim();
    if (!trimmedName) {
      setError("Full name is required.");
      return;
    }

    const parsedAge = buildAge();
    if (parsedAge === "invalid") {
      setError("Age must be a whole number between 1 and 120.");
      return;
    }

    const notes = notesText
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);

    const pii = {
      email: email.trim() || null,
      phone: phone.trim() || null,
      age: parsedAge,
    };

    setSubmitting(true);
    try {
      if (isEdit && volunteer) {
        await updateVolunteer(
          volunteer.id,
          {
            full_name: trimmedName,
            preferred_post: preferredPost.trim() || null,
            notes,
            availability_raw: availabilityRaw.trim() || null,
            availability_slots: slots,
            pii,
          },
          options?.forceUnassign
            ? { force_unassign_conflicting: true }
            : undefined
        );
        toast.success(`Updated volunteer ${trimmedName}.`);
      } else {
        await createVolunteer(
          {
            full_name: trimmedName,
            preferred_post: preferredPost.trim() || null,
            notes,
            availability_raw: availabilityRaw.trim() || null,
            availability_slots: slots,
            pii,
            allow_duplicate: Boolean(options?.allowDuplicate),
          },
          options?.allowDuplicate ? { allow_duplicate: true } : undefined
        );
        toast.success(`Created volunteer ${trimmedName}.`);
      }
      setConflict(null);
      await onSaved();
      onClose();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        if (err.code === "DUPLICATE_CONTACT") {
          setConflict({
            kind: "duplicate",
            message: err.message,
            existingVolunteerId:
              typeof err.details.existing_volunteer_id === "string"
                ? err.details.existing_volunteer_id
                : undefined,
          });
          return;
        }
        if (err.code === "ACTIVE_SHIFT_CONFLICT") {
          setConflict({
            kind: "active_shift",
            message: err.message,
            shiftIds: readShiftIds(err.details),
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
    if (!volunteer) return;
    setError(null);
    setDeleting(true);
    try {
      const res = await deleteVolunteer(
        volunteer.id,
        archiveIfCheckedIn ? { archive_if_checked_in: true } : undefined
      );
      toast.success(
        res.archived
          ? `Archived ${volunteer.full_name} (${res.preserved_checkins} check-in record(s) preserved).`
          : `Deleted ${volunteer.full_name}.`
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
      title={isEdit ? `Edit Volunteer · ${volunteer?.id}` : "Add Volunteer"}
      subtitle={
        isEdit
          ? "Update contact details, notes, or availability slots. Manual slots override CSV imports on merge."
          : "Add a volunteer manually to the event roster."
      }
      maxWidthClass="md:max-w-xl"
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
              form="volunteer-crud-form"
              variant="primary"
              loading={submitting}
              disabled={deleting}
              leftIcon={
                isEdit ? (
                  <Save className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <UserPlus className="h-4 w-4" aria-hidden="true" />
                )
              }
            >
              {isEdit ? "Save Changes" : "Create Volunteer"}
            </Button>
          </div>
        </div>
      }
    >
      <div className="space-y-4">
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        {confirmDelete && volunteer && (
          <div
            role="alert"
            className="space-y-2.5 rounded-[var(--radius-md)] border border-[var(--danger-border)] bg-[var(--danger-bg)] p-3 text-sm"
          >
            <p className="font-semibold text-[var(--text)]">
              Delete {volunteer.full_name}?
            </p>
            <p className="text-xs text-[var(--text-muted)]">
              If this volunteer has check-in history, you will be prompted to archive them to preserve worked hours.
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
                  {conflict.kind === "duplicate"
                    ? "Duplicate contact detected"
                    : conflict.kind === "active_shift"
                    ? "Active shift conflict"
                    : "Volunteer has check-in history"}
                </p>
                <p className="text-xs text-[var(--text-muted)]">
                  {conflict.message}
                  {conflict.shiftIds && conflict.shiftIds.length > 0
                    ? ` Conflicting shifts: ${conflict.shiftIds.join(", ")}.`
                    : ""}
                  {conflict.existingVolunteerId
                    ? ` Existing ID: ${conflict.existingVolunteerId}.`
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
              {conflict.kind === "duplicate" && (
                <Button
                  variant="danger"
                  size="sm"
                  loading={submitting}
                  onClick={() => void handleSave({ allowDuplicate: true })}
                >
                  Create Anyway
                </Button>
              )}
              {conflict.kind === "active_shift" && (
                <Button
                  variant="danger"
                  size="sm"
                  loading={submitting}
                  onClick={() => void handleSave({ forceUnassign: true })}
                >
                  Confirm Unassign &amp; Save
                </Button>
              )}
              {conflict.kind === "has_checkins_delete" && (
                <Button
                  variant="danger"
                  size="sm"
                  loading={deleting}
                  onClick={() => void handleDelete(true)}
                >
                  Archive Volunteer
                </Button>
              )}
            </div>
          </div>
        )}

        <form
          id="volunteer-crud-form"
          onSubmit={handleSubmit}
          className="space-y-4"
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Input
              id="vol-crud-name"
              label="Full name *"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="e.g. Ion Popa"
            />
            <Input
              id="vol-crud-post"
              label="Preferred post"
              value={preferredPost}
              onChange={(e) => setPreferredPost(e.target.value)}
              placeholder="e.g. Înregistrare"
            />
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <Input
              id="vol-crud-email"
              label="Email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="ion@example.com"
            />
            <Input
              id="vol-crud-phone"
              label="Phone"
              type="tel"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+373..."
            />
            <Input
              id="vol-crud-age"
              label="Age"
              type="number"
              min={1}
              max={120}
              step={1}
              value={age}
              onChange={(e) => setAge(e.target.value)}
              placeholder="e.g. 19"
            />
          </div>

          <Input
            id="vol-crud-raw-avail"
            label="Raw availability text (optional)"
            value={availabilityRaw}
            onChange={(e) => setAvailabilityRaw(e.target.value)}
            placeholder="Kept verbatim from CSV or manual note"
          />

          <div className="space-y-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3">
            <p className="text-sm font-semibold text-[var(--text)]">
              Availability slots
            </p>
            <SlotEditor
              idPrefix="vol-crud-slot"
              slots={slots}
              disabled={busy}
              onChange={setSlots}
            />
          </div>

          <div className="w-full">
            <label
              htmlFor="vol-crud-notes"
              className="mb-1.5 block text-sm font-medium text-[var(--text)]"
            >
              Notes (one per line)
            </label>
            <textarea
              id="vol-crud-notes"
              rows={3}
              value={notesText}
              onChange={(e) => setNotesText(e.target.value)}
              placeholder="Organizer notes..."
              className="w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-2.5 text-base text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            />
          </div>
        </form>
      </div>
    </Modal>
  );
}
