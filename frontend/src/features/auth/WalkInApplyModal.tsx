import { useState, type FormEvent } from "react";
import { Plus, Trash2, UserPlus } from "lucide-react";
import { applyWalkIn } from "../../shared/api/endpoints";
import { useAuth } from "../../shared/auth/AuthContext";
import type { AvailabilitySlot, DayCode } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Input, Select } from "../../shared/ui/Input";
import { Modal } from "../../shared/ui/Modal";
import { useToast } from "../../shared/ui/ToastProvider";
import { ALL_DAY_CODES, formatDayShort } from "../../shared/utils/format";

export interface WalkInApplyModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

const QUICK_PRESETS: Array<{ label: string; slot: AvailabilitySlot }> = [
  { label: "Sat 09–13", slot: { day: "sat", start_time: "09:00", end_time: "13:00" } },
  { label: "Sat 13–18", slot: { day: "sat", start_time: "13:00", end_time: "18:00" } },
  { label: "Sun 09–13", slot: { day: "sun", start_time: "09:00", end_time: "13:00" } },
  { label: "Sun 13–18", slot: { day: "sun", start_time: "13:00", end_time: "18:00" } },
];

type AvailabilityMode = "slots" | "raw";

export function WalkInApplyModal({
  open,
  onClose,
  onSuccess,
}: WalkInApplyModalProps) {
  const { applySession } = useAuth();
  const toast = useToast();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [age, setAge] = useState("");
  const [preferredPost, setPreferredPost] = useState("");
  const [notes, setNotes] = useState("");
  const [availMode, setAvailMode] = useState<AvailabilityMode>("slots");
  const [availabilityRaw, setAvailabilityRaw] = useState("");
  const [slots, setSlots] = useState<AvailabilitySlot[]>([
    { day: "sat", start_time: "09:00", end_time: "13:00" },
  ]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const resetForm = () => {
    setFullName("");
    setEmail("");
    setPhone("");
    setAge("");
    setPreferredPost("");
    setNotes("");
    setAvailMode("slots");
    setAvailabilityRaw("");
    setSlots([{ day: "sat", start_time: "09:00", end_time: "13:00" }]);
    setError(null);
  };

  const handleClose = () => {
    if (submitting) return;
    setError(null);
    onClose();
  };

  const addSlot = (preset?: AvailabilitySlot) => {
    if (slots.length >= 28) return;
    const next = preset ?? { day: "sat" as DayCode, start_time: "09:00", end_time: "13:00" };
    const exists = slots.some(
      (s) =>
        s.day === next.day &&
        s.start_time === next.start_time &&
        s.end_time === next.end_time
    );
    if (preset && exists) return;
    setSlots((prev) => [...prev, next]);
  };

  const updateSlot = (index: number, patch: Partial<AvailabilitySlot>) => {
    setSlots((prev) =>
      prev.map((slot, idx) => (idx === index ? { ...slot, ...patch } : slot))
    );
  };

  const removeSlot = (index: number) => {
    setSlots((prev) => prev.filter((_, idx) => idx !== index));
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);

    const trimmedName = fullName.trim();
    if (!trimmedName) {
      setError("Please enter your full name.");
      return;
    }

    let parsedAge: number | undefined;
    if (age.trim()) {
      const n = Number(age.trim());
      if (!Number.isInteger(n) || n < 1 || n > 120) {
        setError("Age must be a whole number between 1 and 120.");
        return;
      }
      parsedAge = n;
    }

    setSubmitting(true);
    try {
      const res = await applyWalkIn({
        full_name: trimmedName,
        email: email.trim() || undefined,
        phone: phone.trim() || undefined,
        age: parsedAge,
        preferred_post: preferredPost.trim() || undefined,
        notes: notes.trim() || undefined,
        availability_slots: availMode === "slots" ? slots : undefined,
        availability_raw:
          availMode === "raw" ? availabilityRaw.trim() || undefined : undefined,
      });

      applySession(res.token, res.user);
      if (res.claimed_existing) {
        toast.success(
          `Welcome back, ${res.user.display_name}! Your existing volunteer profile (${res.volunteer_id}) was claimed.`
        );
      } else {
        toast.success(
          `Application submitted! Signed in as ${res.user.display_name} (${res.volunteer_id}).`
        );
      }
      resetForm();
      onSuccess();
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
      title="Apply as Walk-in Volunteer"
      subtitle="Join the event roster or claim an existing profile with your email or phone."
      maxWidthClass="md:max-w-lg"
      footer={
        <>
          <Button variant="ghost" disabled={submitting} onClick={handleClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="walk-in-apply-form"
            variant="primary"
            loading={submitting}
            leftIcon={<UserPlus className="h-4 w-4" aria-hidden="true" />}
          >
            Submit &amp; Sign In
          </Button>
        </>
      }
    >
      <form
        id="walk-in-apply-form"
        onSubmit={(e) => void handleSubmit(e)}
        className="space-y-4"
      >
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        <Input
          id="walkin-full-name"
          label="Full name *"
          required
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
          placeholder="e.g. Elena Popescu"
          autoComplete="name"
        />

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Input
            id="walkin-email"
            label="Email (optional)"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="elena@example.com"
            autoComplete="email"
          />
          <Input
            id="walkin-phone"
            label="Phone (optional)"
            type="tel"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            placeholder="+373 60 000 000"
            autoComplete="tel"
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Input
            id="walkin-age"
            label="Age (optional)"
            type="number"
            min={1}
            max={120}
            step={1}
            value={age}
            onChange={(e) => setAge(e.target.value)}
            placeholder="e.g. 20"
          />
          <Input
            id="walkin-preferred-post"
            label="Preferred post (optional)"
            value={preferredPost}
            onChange={(e) => setPreferredPost(e.target.value)}
            placeholder="e.g. Înregistrare"
          />
        </div>

        <div className="space-y-3 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-semibold text-[var(--text)]">
              Availability
            </span>
            <div className="flex gap-1.5" role="tablist" aria-label="Availability input mode">
              <button
                type="button"
                role="tab"
                aria-selected={availMode === "slots"}
                onClick={() => setAvailMode("slots")}
                className={`min-h-[44px] rounded-[var(--radius-sm)] border px-3 text-xs font-semibold transition-colors ${
                  availMode === "slots"
                    ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                    : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-muted)]"
                }`}
              >
                Time slots
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={availMode === "raw"}
                onClick={() => setAvailMode("raw")}
                className={`min-h-[44px] rounded-[var(--radius-sm)] border px-3 text-xs font-semibold transition-colors ${
                  availMode === "raw"
                    ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                    : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-muted)]"
                }`}
              >
                Free text
              </button>
            </div>
          </div>

          {availMode === "slots" ? (
            <div className="space-y-2.5">
              <div className="flex flex-wrap gap-1.5">
                {QUICK_PRESETS.map((preset) => (
                  <button
                    key={preset.label}
                    type="button"
                    onClick={() => addSlot(preset.slot)}
                    className="min-h-[44px] rounded-[var(--radius-sm)] border border-[var(--border-strong)] bg-[var(--surface)] px-2.5 text-xs font-medium text-[var(--text)] hover:bg-[var(--accent-soft)]"
                  >
                    + {preset.label}
                  </button>
                ))}
              </div>

              {slots.length === 0 ? (
                <p className="text-xs text-[var(--text-muted)]">
                  No time slots added. You can add slots now or later from My Shifts.
                </p>
              ) : (
                <div className="space-y-2">
                  {slots.map((slot, index) => (
                    <div
                      key={`${index}-${slot.day}`}
                      className="grid grid-cols-1 gap-2 rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface)] p-2 sm:grid-cols-12 sm:items-end"
                    >
                      <div className="sm:col-span-4">
                        <Select
                          id={`walkin-slot-day-${index}`}
                          aria-label={`Slot ${index + 1} day`}
                          value={slot.day}
                          onChange={(e) =>
                            updateSlot(index, { day: e.target.value as DayCode })
                          }
                        >
                          {ALL_DAY_CODES.map((day) => (
                            <option key={day} value={day}>
                              {formatDayShort(day)}
                            </option>
                          ))}
                        </Select>
                      </div>
                      <div className="grid grid-cols-2 gap-2 sm:col-span-6">
                        <Input
                          id={`walkin-slot-start-${index}`}
                          aria-label={`Slot ${index + 1} start time`}
                          type="time"
                          value={slot.start_time}
                          onChange={(e) =>
                            updateSlot(index, { start_time: e.target.value })
                          }
                        />
                        <Input
                          id={`walkin-slot-end-${index}`}
                          aria-label={`Slot ${index + 1} end time`}
                          type="time"
                          value={slot.end_time}
                          onChange={(e) =>
                            updateSlot(index, { end_time: e.target.value })
                          }
                        />
                      </div>
                      <div className="flex justify-end sm:col-span-2">
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={`Remove slot ${index + 1}`}
                          onClick={() => removeSlot(index)}
                        >
                          <Trash2 className="h-4 w-4" aria-hidden="true" />
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <Button
                variant="secondary"
                size="sm"
                disabled={slots.length >= 28}
                leftIcon={<Plus className="h-4 w-4" aria-hidden="true" />}
                onClick={() => addSlot()}
              >
                Add slot
              </Button>
            </div>
          ) : (
            <Input
              id="walkin-availability-raw"
              label="Describe your availability"
              value={availabilityRaw}
              onChange={(e) => setAvailabilityRaw(e.target.value)}
              placeholder="e.g. Sambata 09:00-13:00, Duminica 13:00-18:00"
              hint="If left empty or unrecognized, an organizer can confirm your slots later."
            />
          )}
        </div>

        <Input
          id="walkin-notes"
          label="Notes (optional)"
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          placeholder="Any languages, experience, or constraints"
        />
      </form>
    </Modal>
  );
}
