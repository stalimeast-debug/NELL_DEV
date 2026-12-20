import { useEffect, useState, type FormEvent } from "react";
import { Plus, Save } from "lucide-react";
import { createEvent, updateEvent } from "../../shared/api/endpoints";
import { useAuth } from "../../shared/auth/AuthContext";
import type { EventDetail, EventStatus, EventSummary } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Input, Select } from "../../shared/ui/Input";
import { Modal } from "../../shared/ui/Modal";
import { useToast } from "../../shared/ui/ToastProvider";

export interface EventEditorModalProps {
  open: boolean;
  /** Pass null for create mode, or an existing event for edit mode. */
  event: EventSummary | EventDetail | null;
  onClose: () => void;
  onSaved: (saved: EventDetail) => Promise<void> | void;
}

export function EventEditorModal({
  open,
  event,
  onClose,
  onSaved,
}: EventEditorModalProps) {
  const { user } = useAuth();
  const toast = useToast();
  const isEdit = event !== null;
  const isAdmin = user?.role === "admin";

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("");
  const [locationName, setLocationName] = useState("");
  const [address, setAddress] = useState("");
  const [assemblyPoint, setAssemblyPoint] = useState("");
  const [mapsQuery, setMapsQuery] = useState("");
  const [lat, setLat] = useState("");
  const [lng, setLng] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [beginnerFriendly, setBeginnerFriendly] = useState(true);
  const [status, setStatus] = useState<EventStatus>("draft");

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    if (event) {
      setTitle(event.title);
      setDescription(event.description ?? "");
      setCategory(event.category ?? "");
      setLocationName(event.location_name ?? "");
      setAddress(event.address ?? "");
      setAssemblyPoint(event.assembly_point ?? "");
      setMapsQuery(event.maps_query ?? "");
      setLat(event.lat !== null && event.lat !== undefined ? String(event.lat) : "");
      setLng(event.lng !== null && event.lng !== undefined ? String(event.lng) : "");
      setStartDate(event.start_date ?? "");
      setEndDate(event.end_date ?? "");
      setBeginnerFriendly(Boolean(event.beginner_friendly));
      setStatus(event.status);
    } else {
      setTitle("");
      setDescription("");
      setCategory("");
      setLocationName("");
      setAddress("");
      setAssemblyPoint("");
      setMapsQuery("");
      setLat("");
      setLng("");
      setStartDate("");
      setEndDate("");
      setBeginnerFriendly(true);
      setStatus("draft");
    }
  }, [open, event]);

  const handleClose = () => {
    if (submitting) return;
    onClose();
  };

  const parseOptionalNumber = (raw: string, label: string): number | null | "invalid" => {
    const trimmed = raw.trim();
    if (!trimmed) return null;
    const num = Number(trimmed);
    if (!Number.isFinite(num)) {
      setError(`${label} must be a valid number.`);
      return "invalid";
    }
    return num;
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    const trimmedTitle = title.trim();
    if (!trimmedTitle) {
      setError("Event title is required.");
      return;
    }

    if (startDate && endDate && startDate > endDate) {
      setError("Start date cannot be later than end date.");
      return;
    }

    const parsedLat = parseOptionalNumber(lat, "Latitude");
    if (parsedLat === "invalid") return;
    const parsedLng = parseOptionalNumber(lng, "Longitude");
    if (parsedLng === "invalid") return;

    const payload = {
      title: trimmedTitle,
      description: description.trim() || null,
      category: category.trim() || null,
      location_name: locationName.trim() || null,
      address: address.trim() || null,
      assembly_point: assemblyPoint.trim() || null,
      maps_query: mapsQuery.trim() || null,
      lat: parsedLat,
      lng: parsedLng,
      start_date: startDate || null,
      end_date: endDate || null,
      beginner_friendly: beginnerFriendly,
    };

    setSubmitting(true);
    try {
      const saved = isEdit && event
        ? await updateEvent(event.id, payload)
        : await createEvent({
            ...payload,
            status: isAdmin ? status : "draft",
          });
      toast.success(
        isEdit
          ? `Updated event "${saved.title}".`
          : `Created event "${saved.title}" (${saved.status}).`
      );
      await onSaved(saved);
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
      title={isEdit ? `Edit Event · ${event?.title}` : "Create Event"}
      subtitle={
        isEdit
          ? "Update details, venue location, and assembly point to improve completeness."
          : isAdmin
          ? "Create a new platform event as draft or publish right away."
          : "Organizer-created events start as drafts until approved by an admin."
      }
      maxWidthClass="md:max-w-xl"
      footer={
        <>
          <Button variant="ghost" disabled={submitting} onClick={handleClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="event-editor-form"
            variant="primary"
            loading={submitting}
            leftIcon={
              isEdit ? (
                <Save className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Plus className="h-4 w-4" aria-hidden="true" />
              )
            }
          >
            {isEdit ? "Save Event" : "Create Event"}
          </Button>
        </>
      }
    >
      <form
        id="event-editor-form"
        onSubmit={(e) => void handleSubmit(e)}
        className="space-y-4"
      >
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        <Input
          id="event-editor-title"
          label="Title *"
          required
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="e.g. City Hackathon 2027"
        />

        <div className="w-full">
          <label
            htmlFor="event-editor-description"
            className="mb-1.5 block text-sm font-medium text-[var(--text)]"
          >
            Description
          </label>
          <textarea
            id="event-editor-description"
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Brief overview for volunteers and visitors..."
            className="w-full rounded-[var(--radius-sm)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-2.5 text-base text-[var(--text)] placeholder:text-[var(--text-muted)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] focus-visible:ring-offset-1"
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Input
            id="event-editor-category"
            label="Category"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            placeholder="e.g. Community, Tech, Festival"
          />
          {!isEdit && isAdmin && (
            <Select
              id="event-editor-status"
              label="Initial status"
              value={status}
              onChange={(e) => setStatus(e.target.value as EventStatus)}
            >
              <option value="draft">Draft</option>
              <option value="published">Published</option>
              <option value="archived">Archived</option>
            </Select>
          )}
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Input
            id="event-editor-start-date"
            label="Start date"
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
          />
          <Input
            id="event-editor-end-date"
            label="End date"
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Input
            id="event-editor-location-name"
            label="Location / Venue name"
            value={locationName}
            onChange={(e) => setLocationName(e.target.value)}
            placeholder="e.g. Tekwill Center"
          />
          <Input
            id="event-editor-address"
            label="Street address"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="e.g. Str. Studenților 9/11"
          />
        </div>

        <Input
          id="event-editor-assembly-point"
          label="Assembly point"
          value={assemblyPoint}
          onChange={(e) => setAssemblyPoint(e.target.value)}
          placeholder="e.g. Main entrance desk near Reception"
          hint="Helps newcomers know exactly where to meet on arrival."
        />

        <Input
          id="event-editor-maps-query"
          label="Map search query (optional)"
          value={mapsQuery}
          onChange={(e) => setMapsQuery(e.target.value)}
          placeholder="e.g. Tekwill Chisinau"
        />

        <div className="grid grid-cols-2 gap-3">
          <Input
            id="event-editor-lat"
            label="Latitude (optional)"
            type="text"
            inputMode="decimal"
            value={lat}
            onChange={(e) => setLat(e.target.value)}
            placeholder="47.0616"
          />
          <Input
            id="event-editor-lng"
            label="Longitude (optional)"
            type="text"
            inputMode="decimal"
            value={lng}
            onChange={(e) => setLng(e.target.value)}
            placeholder="28.8675"
          />
        </div>

        <label className="flex min-h-[44px] cursor-pointer items-center gap-2.5 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] px-3 py-2 text-sm text-[var(--text)]">
          <input
            type="checkbox"
            checked={beginnerFriendly}
            onChange={(e) => setBeginnerFriendly(e.target.checked)}
            className="h-4 w-4 accent-[var(--accent)]"
          />
          <span>Beginner friendly (recommended for first-time volunteers)</span>
        </label>
      </form>
    </Modal>
  );
}
