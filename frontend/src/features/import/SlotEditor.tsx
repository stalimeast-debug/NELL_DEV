import { Plus, Trash2 } from "lucide-react";
import type { AvailabilitySlot, DayCode } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Input, Select } from "../../shared/ui/Input";
import { ALL_DAY_CODES, formatDayShort } from "../../shared/utils/format";

export interface SlotEditorProps {
  idPrefix: string;
  slots: AvailabilitySlot[];
  onChange: (slots: AvailabilitySlot[]) => void;
  disabled?: boolean;
  maxSlots?: number;
}

const PRESET_SLOTS: Array<{ label: string; slot: AvailabilitySlot }> = [
  { label: "Sat 09:00–13:00", slot: { day: "sat", start_time: "09:00", end_time: "13:00" } },
  { label: "Sat 13:00–18:00", slot: { day: "sat", start_time: "13:00", end_time: "18:00" } },
  { label: "Sun 09:00–13:00", slot: { day: "sun", start_time: "09:00", end_time: "13:00" } },
  { label: "Sun 13:00–18:00", slot: { day: "sun", start_time: "13:00", end_time: "18:00" } },
  { label: "Sat 09:00–18:00", slot: { day: "sat", start_time: "09:00", end_time: "18:00" } },
  { label: "Sun 09:00–18:00", slot: { day: "sun", start_time: "09:00", end_time: "18:00" } },
];

export function SlotEditor({
  idPrefix,
  slots,
  onChange,
  disabled = false,
  maxSlots = 28,
}: SlotEditorProps) {
  const addSlot = (preset?: AvailabilitySlot) => {
    if (disabled || slots.length >= maxSlots) return;
    const candidate = preset ?? {
      day: "sat" as DayCode,
      start_time: "09:00",
      end_time: "13:00",
    };
    const alreadyExists = slots.some(
      (s) =>
        s.day === candidate.day &&
        s.start_time === candidate.start_time &&
        s.end_time === candidate.end_time
    );
    if (preset && alreadyExists) return;
    onChange([...slots, candidate]);
  };

  const updateSlot = (index: number, patch: Partial<AvailabilitySlot>) => {
    onChange(
      slots.map((slot, idx) => (idx === index ? { ...slot, ...patch } : slot))
    );
  };

  const removeSlot = (index: number) => {
    onChange(slots.filter((_, idx) => idx !== index));
  };

  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap gap-1.5">
        {PRESET_SLOTS.map((preset) => (
          <button
            key={preset.label}
            type="button"
            disabled={disabled || slots.length >= maxSlots}
            onClick={() => addSlot(preset.slot)}
            className="min-h-[44px] rounded-[var(--radius-sm)] border border-[var(--border-strong)] bg-[var(--surface)] px-2.5 text-xs font-medium text-[var(--text)] transition-colors hover:bg-[var(--accent-soft)] disabled:opacity-50"
          >
            + {preset.label}
          </button>
        ))}
      </div>

      {slots.length === 0 ? (
        <p className="rounded-[var(--radius-sm)] border border-dashed border-[var(--border-strong)] px-3 py-2.5 text-xs text-[var(--text-muted)]">
          No slots configured. Tap a preset above or click &ldquo;Add slot&rdquo;.
        </p>
      ) : (
        <div className="space-y-2">
          {slots.map((slot, index) => (
            <div
              key={`${idPrefix}-${index}`}
              className="grid grid-cols-1 gap-2 rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface)] p-2.5 sm:grid-cols-12 sm:items-end"
            >
              <div className="sm:col-span-4">
                <Select
                  id={`${idPrefix}-day-${index}`}
                  aria-label={`Slot ${index + 1} day`}
                  disabled={disabled}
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
                  id={`${idPrefix}-start-${index}`}
                  aria-label={`Slot ${index + 1} start time`}
                  type="time"
                  disabled={disabled}
                  value={slot.start_time}
                  onChange={(e) =>
                    updateSlot(index, { start_time: e.target.value })
                  }
                />
                <Input
                  id={`${idPrefix}-end-${index}`}
                  aria-label={`Slot ${index + 1} end time`}
                  type="time"
                  disabled={disabled}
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
                  disabled={disabled}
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
        disabled={disabled || slots.length >= maxSlots}
        leftIcon={<Plus className="h-4 w-4" aria-hidden="true" />}
        onClick={() => addSlot()}
      >
        Add slot
      </Button>
    </div>
  );
}
