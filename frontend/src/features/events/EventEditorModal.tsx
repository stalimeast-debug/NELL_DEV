import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from "react";
import { Image as ImageIcon, Plus, Save, Trash2, Upload } from "lucide-react";
import { ApiError } from "../../shared/api/client";
import {
  createEvent,
  deleteEventCover,
  updateEvent,
  uploadEventCover,
} from "../../shared/api/endpoints";
import { useAuth } from "../../shared/auth/AuthContext";
import {
  EVENT_CATEGORIES,
  EVENT_COVER_PRESETS,
  formatCategoryLabel,
  normalizeCategoryValue,
  resolveEventCoverUrl,
} from "../../shared/constants/categories";
import type {
  EventDetail,
  EventStatus,
  EventSummary,
  SocialLinks,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Input, Select } from "../../shared/ui/Input";
import { Modal } from "../../shared/ui/Modal";
import {
  SocialLinksEditor,
  normalizeSocialLinksPayload,
  validateSocialLinksMap,
} from "../../shared/ui/SocialLinksRow";
import { useToast } from "../../shared/ui/ToastProvider";

const MAX_COVER_BYTES = 2 * 1024 * 1024;
const ALLOWED_COVER_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);

function isSafeCoverUrl(raw: string): boolean {
  const trimmed = raw.trim();
  if (!trimmed) return true;
  if (trimmed.includes("..")) return false;
  if (
    trimmed.startsWith("/events/covers/") ||
    /^\/api\/v1\/events\/[A-Za-z0-9_-]+\/cover(?:\?v=[0-9]+)?$/.test(trimmed)
  ) {
    return true;
  }
  return trimmed.startsWith("https://");
}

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
  const [category, setCategory] = useState("general");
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
  const [coverImageUrl, setCoverImageUrl] = useState("");
  const [socialLinks, setSocialLinks] = useState<SocialLinks>({});
  const [pendingCoverFile, setPendingCoverFile] = useState<File | null>(null);
  const [pendingPreviewUrl, setPendingPreviewUrl] = useState<string | null>(null);
  const [uploadingCover, setUploadingCover] = useState(false);
  const [removingCover, setRemovingCover] = useState(false);
  const [previewBroken, setPreviewBroken] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    return () => {
      if (pendingPreviewUrl) {
        URL.revokeObjectURL(pendingPreviewUrl);
      }
    };
  }, [pendingPreviewUrl]);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setPendingCoverFile(null);
    setPendingPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
    setPreviewBroken(false);
    if (event) {
      setTitle(event.title);
      setDescription(event.description ?? "");
      const rawCat = (event.category ?? "").trim();
      const normCat = normalizeCategoryValue(rawCat);
      const isCanonical = EVENT_CATEGORIES.some((c) => c.value === normCat);
      setCategory(!rawCat ? "general" : isCanonical ? normCat : rawCat);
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
      setCoverImageUrl(event.cover_image_url ?? "");
      setSocialLinks(event.social_links ?? {});
    } else {
      setTitle("");
      setDescription("");
      setCategory("general");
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
      setCoverImageUrl("");
      setSocialLinks({});
    }
  }, [open, event]);

  const hasCustomCategoryOption =
    Boolean(category.trim()) &&
    !EVENT_CATEGORIES.some((c) => c.value === category);
  const hasExplicitCover = Boolean(pendingPreviewUrl || coverImageUrl.trim());
  const effectivePreviewUrl =
    pendingPreviewUrl || resolveEventCoverUrl(coverImageUrl, category);
  const isDefaultCoverPreview = !hasExplicitCover;

  const busy = submitting || uploadingCover || removingCover;

  const handleClose = () => {
    if (busy) return;
    onClose();
  };

  const handlePresetClick = (presetUrl: string) => {
    setError(null);
    setPendingCoverFile(null);
    setPendingPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
    setPreviewBroken(false);
    setCoverImageUrl(presetUrl);
  };

  const handleFileChange = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setError(null);

    if (!ALLOWED_COVER_TYPES.has(file.type)) {
      setError("Cover image must be JPEG, PNG, or WebP.");
      return;
    }
    if (file.size > MAX_COVER_BYTES) {
      setError("Cover image must be 2 MB or smaller.");
      return;
    }

    if (isEdit && event) {
      setUploadingCover(true);
      try {
        const updated = await uploadEventCover(event.id, file);
        setCoverImageUrl(updated.cover_image_url ?? "");
        setPreviewBroken(false);
        await onSaved(updated);
        toast.success("Event cover uploaded.");
      } catch (err) {
        setError(err);
        toast.error(extractErrorMessage(err));
      } finally {
        setUploadingCover(false);
      }
      return;
    }

    const nextUrl = URL.createObjectURL(file);
    setPendingCoverFile(file);
    setPendingPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return nextUrl;
    });
    setPreviewBroken(false);
  };

  const handleRemoveCover = async () => {
    setError(null);
    if (isEdit && event && event.cover_image_url) {
      setRemovingCover(true);
      try {
        const updated = await deleteEventCover(event.id);
        setCoverImageUrl(updated.cover_image_url ?? "");
        setPreviewBroken(false);
        await onSaved(updated);
        toast.info("Event cover removed.");
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          setCoverImageUrl("");
          setPreviewBroken(false);
        } else {
          setError(err);
          toast.error(extractErrorMessage(err));
        }
      } finally {
        setRemovingCover(false);
      }
      return;
    }
    setPendingCoverFile(null);
    setPendingPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return null;
    });
    setCoverImageUrl("");
    setPreviewBroken(false);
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

    if (!isSafeCoverUrl(coverImageUrl)) {
      setError(
        "Cover image URL must be an https:// link or a built-in /events/covers/ preset."
      );
      return;
    }

    const socialError = validateSocialLinksMap(socialLinks);
    if (socialError) {
      setError(socialError);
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
      cover_image_url: pendingCoverFile ? undefined : coverImageUrl.trim(),
      social_links: normalizeSocialLinksPayload(socialLinks),
      beginner_friendly: beginnerFriendly,
    };

    setSubmitting(true);
    try {
      let saved = isEdit && event
        ? await updateEvent(event.id, payload)
        : await createEvent({
            ...payload,
            status: isAdmin ? status : "draft",
          });
      if (!isEdit && pendingCoverFile) {
        try {
          saved = await uploadEventCover(saved.id, pendingCoverFile);
        } catch (uploadErr) {
          toast.error(
            `Event created, but cover upload failed: ${extractErrorMessage(uploadErr)}`
          );
        }
      }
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
          <Button variant="ghost" disabled={busy} onClick={handleClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="event-editor-form"
            variant="primary"
            loading={submitting}
            disabled={uploadingCover || removingCover}
            leftIcon={
              isEdit ? (
                <Save className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
              ) : (
                <Plus className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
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
          <Select
            id="event-editor-category"
            label="Category"
            value={category}
            disabled={busy}
            onChange={(e) => setCategory(e.target.value)}
          >
            {EVENT_CATEGORIES.map((cat) => (
              <option key={cat.value} value={cat.value}>
                {cat.label}
              </option>
            ))}
            {hasCustomCategoryOption && (
              <option value={category}>
                {formatCategoryLabel(category)} (custom)
              </option>
            )}
          </Select>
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

        {/* Optional Cover Image Section */}
        <div className="space-y-3 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <ImageIcon
                className="h-4 w-4 text-[var(--accent)]"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <span className="text-sm font-semibold text-[var(--text)]">
                Cover image (optional)
              </span>
            </div>
            {hasExplicitCover && (
              <Button
                variant="ghost"
                size="sm"
                loading={removingCover}
                disabled={busy}
                leftIcon={
                  <Trash2
                    className="h-3.5 w-3.5"
                    strokeWidth={1.75}
                    aria-hidden="true"
                  />
                }
                onClick={() => void handleRemoveCover()}
              >
                Remove cover
              </Button>
            )}
          </div>

          <div className="overflow-hidden rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface)]">
            {previewBroken && hasExplicitCover ? (
              <div className="flex aspect-[16/9] w-full items-center justify-center px-4 text-center text-xs text-[var(--text-muted)]">
                Preview could not be loaded from this URL.
              </div>
            ) : (
              <img
                src={effectivePreviewUrl}
                alt={
                  isDefaultCoverPreview
                    ? `Default ${formatCategoryLabel(category)} category cover preview`
                    : "Selected event cover preview"
                }
                className="aspect-[16/9] w-full object-cover"
                onError={() => {
                  if (hasExplicitCover) setPreviewBroken(true);
                }}
              />
            )}
            {isDefaultCoverPreview && (
              <div className="border-t border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-medium text-[var(--text-muted)]">
                Default category cover ({formatCategoryLabel(category)})
              </div>
            )}
          </div>

          <div className="space-y-1.5">
            <p className="text-xs font-medium text-[var(--text-muted)]">
              Built-in presets (offline SVG)
            </p>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {EVENT_COVER_PRESETS.map((preset) => {
                const active =
                  !pendingPreviewUrl && coverImageUrl.trim() === preset.url;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    disabled={busy}
                    onClick={() => handlePresetClick(preset.url)}
                    className={`overflow-hidden rounded-[var(--radius-sm)] border text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] ${
                      active
                        ? "border-[var(--accent)] ring-2 ring-[var(--accent)]"
                        : "border-[var(--border-strong)] hover:border-[var(--accent)]"
                    }`}
                  >
                    <img
                      src={preset.url}
                      alt=""
                      className="aspect-[16/9] w-full object-cover"
                    />
                    <span className="block bg-[var(--surface)] px-2 py-1 text-center text-[11px] font-semibold text-[var(--text)]">
                      {preset.label}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={(e) => void handleFileChange(e)}
              className="sr-only"
              aria-label="Upload cover image"
            />
            <Button
              variant="secondary"
              size="sm"
              loading={uploadingCover}
              disabled={busy}
              leftIcon={
                <Upload
                  className="h-4 w-4"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
              }
              onClick={() => fileInputRef.current?.click()}
            >
              Upload image
            </Button>
            <span className="text-xs text-[var(--text-muted)]">
              JPEG, PNG, or WebP · max 2 MB
            </span>
          </div>

          <Input
            id="event-editor-cover-url"
            label="Cover image URL (optional)"
            value={coverImageUrl}
            disabled={busy}
            onChange={(e) => {
              setPendingCoverFile(null);
              setPendingPreviewUrl((prev) => {
                if (prev) URL.revokeObjectURL(prev);
                return null;
              });
              setPreviewBroken(false);
              setCoverImageUrl(e.target.value);
            }}
            placeholder="https://... or /events/covers/festival.svg"
            hint="Optional external https:// image URL or built-in preset path."
          />
        </div>

        <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5">
          <SocialLinksEditor
            idPrefix="event-social"
            value={socialLinks}
            onChange={setSocialLinks}
            disabled={busy}
            helperText="Public https:// links shown on the event page (optional)."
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
