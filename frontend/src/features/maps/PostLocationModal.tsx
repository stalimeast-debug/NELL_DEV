import { useEffect, useState, type FormEvent } from "react";
import { Save } from "lucide-react";
import { updatePostLocation } from "../../shared/api/endpoints";
import type {
  EventPostMapItem,
  EventStaffMember,
  PostLocationUpdateResponse,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Input, Select } from "../../shared/ui/Input";
import { Modal } from "../../shared/ui/Modal";
import { useToast } from "../../shared/ui/ToastProvider";

export interface PostLocationModalProps {
  open: boolean;
  eventId: string;
  post: EventPostMapItem | null;
  staffOptions: EventStaffMember[];
  onClose: () => void;
  onSaved: (saved: PostLocationUpdateResponse) => Promise<void> | void;
}

export function PostLocationModal({
  open,
  eventId,
  post,
  staffOptions,
  onClose,
  onSaved,
}: PostLocationModalProps) {
  const toast = useToast();

  const [postName, setPostName] = useState("");
  const [description, setDescription] = useState("");
  const [assemblyPoint, setAssemblyPoint] = useState("");
  const [mapsQuery, setMapsQuery] = useState("");
  const [lat, setLat] = useState("");
  const [lng, setLng] = useState("");
  const [coordinatorAccountId, setCoordinatorAccountId] = useState("");

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (!open || !post) return;
    setError(null);
    setPostName(post.post_name ?? "");
    setDescription(post.description ?? "");
    setAssemblyPoint(post.assembly_point ?? "");
    setMapsQuery(post.maps_query ?? "");
    setLat(post.lat !== null && post.lat !== undefined ? String(post.lat) : "");
    setLng(post.lng !== null && post.lng !== undefined ? String(post.lng) : "");
    setCoordinatorAccountId(post.coordinator_account_id ?? "");
  }, [open, post]);

  const handleClose = () => {
    if (saving) return;
    onClose();
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!post) return;
    setError(null);

    const latTrim = lat.trim();
    const lngTrim = lng.trim();
    if ((latTrim && !lngTrim) || (!latTrim && lngTrim)) {
      setError("Both latitude and longitude must be entered together (or leave both blank).");
      return;
    }

    let parsedLat: number | null = null;
    let parsedLng: number | null = null;
    if (latTrim && lngTrim) {
      parsedLat = Number(latTrim);
      parsedLng = Number(lngTrim);
      if (!Number.isFinite(parsedLat) || !Number.isFinite(parsedLng)) {
        setError("Latitude and longitude must be valid numbers.");
        return;
      }
      if (parsedLat < -90 || parsedLat > 90) {
        setError("Latitude must be between -90 and 90.");
        return;
      }
      if (parsedLng < -180 || parsedLng > 180) {
        setError("Longitude must be between -180 and 180.");
        return;
      }
    }

    setSaving(true);
    try {
      const saved = await updatePostLocation(eventId, post.post_key, {
        post_name: postName.trim() || null,
        description: description.trim() || null,
        assembly_point: assemblyPoint.trim() || null,
        maps_query: mapsQuery.trim() || null,
        lat: parsedLat,
        lng: parsedLng,
        coordinator_account_id: coordinatorAccountId.trim() || null,
      });
      toast.success(`Updated location for post "${saved.post_name}".`);
      await onSaved(saved);
      onClose();
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open && post !== null}
      onClose={handleClose}
      title={post ? `Edit Post Location · ${post.post_name}` : "Edit Post Location"}
      subtitle={
        post
          ? `Key: ${post.post_key} · Leave optional fields blank to clear them.`
          : undefined
      }
      maxWidthClass="md:max-w-lg"
      footer={
        <>
          <Button variant="ghost" disabled={saving} onClick={handleClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="post-location-form"
            variant="primary"
            loading={saving}
            leftIcon={<Save className="h-4 w-4" aria-hidden="true" />}
          >
            Save Location
          </Button>
        </>
      }
    >
      <form
        id="post-location-form"
        onSubmit={(e) => void handleSubmit(e)}
        className="space-y-4"
      >
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        <Input
          id="post-loc-name"
          label="Post name"
          disabled={saving}
          value={postName}
          onChange={(e) => setPostName(e.target.value)}
          placeholder="e.g. Info Point"
        />

        <div className="w-full">
          <label
            htmlFor="post-loc-desc"
            className="mb-1.5 block text-sm font-medium text-[var(--text)]"
          >
            Description (optional)
          </label>
          <textarea
            id="post-loc-desc"
            rows={2}
            disabled={saving}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Brief landmarks or duties for volunteers arriving at this post."
            className="w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-2 text-sm text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
          />
        </div>

        <Input
          id="post-loc-assembly"
          label="Assembly point (optional)"
          disabled={saving}
          value={assemblyPoint}
          onChange={(e) => setAssemblyPoint(e.target.value)}
          placeholder="e.g. North entrance next to banner"
        />

        <Input
          id="post-loc-query"
          label="Google Maps search query (optional)"
          disabled={saving}
          value={mapsQuery}
          onChange={(e) => setMapsQuery(e.target.value)}
          placeholder="e.g. Stefan cel Mare 1, Chisinau"
        />

        <div className="grid grid-cols-2 gap-3">
          <Input
            id="post-loc-lat"
            label="Latitude (optional)"
            inputMode="decimal"
            disabled={saving}
            value={lat}
            onChange={(e) => setLat(e.target.value)}
            placeholder="47.0245"
          />
          <Input
            id="post-loc-lng"
            label="Longitude (optional)"
            inputMode="decimal"
            disabled={saving}
            value={lng}
            onChange={(e) => setLng(e.target.value)}
            placeholder="28.8322"
          />
        </div>

        <div className="space-y-2">
          {staffOptions.length > 0 && (
            <Select
              id="post-loc-coord-select"
              label="Assign coordinator (optional)"
              disabled={saving}
              value={
                staffOptions.some((s) => s.account_id === coordinatorAccountId)
                  ? coordinatorAccountId
                  : ""
              }
              onChange={(e) => setCoordinatorAccountId(e.target.value)}
            >
              <option value="">Select event staff or clear...</option>
              {staffOptions.map((member) => (
                <option
                  key={`${member.account_id}-${member.staff_role}`}
                  value={member.account_id}
                >
                  {member.display_name || member.username || member.account_id} ({member.staff_role})
                </option>
              ))}
            </Select>
          )}
          <Input
            id="post-loc-coord-id"
            label="Coordinator account ID (optional)"
            disabled={saving}
            value={coordinatorAccountId}
            onChange={(e) => setCoordinatorAccountId(e.target.value)}
            placeholder="Leave blank to clear"
          />
        </div>
      </form>
    </Modal>
  );
}
