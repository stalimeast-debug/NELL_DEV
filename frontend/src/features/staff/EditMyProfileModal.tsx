import { useEffect, useState, type FormEvent } from "react";
import { Save } from "lucide-react";
import { updateMyStaffProfile } from "../../shared/api/endpoints";
import type { SocialLinks, StaffProfile } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Input } from "../../shared/ui/Input";
import { Modal } from "../../shared/ui/Modal";
import {
  SocialLinksEditor,
  normalizeSocialLinksPayload,
  validateSocialLinksMap,
} from "../../shared/ui/SocialLinksRow";
import { useToast } from "../../shared/ui/ToastProvider";

export function isSafeAvatarUrl(raw: string | null | undefined): boolean {
  if (!raw) return false;
  const trimmed = raw.trim();
  if (!trimmed) return false;
  if (trimmed.startsWith("/")) {
    return !trimmed.startsWith("//");
  }
  return trimmed.startsWith("https://") || trimmed.startsWith("http://");
}

export interface EditMyProfileModalProps {
  open: boolean;
  initialDisplayName?: string;
  initialAvatarUrl?: string | null;
  initialBio?: string | null;
  initialSocialLinks?: SocialLinks | null;
  onClose: () => void;
  onSaved: (profile: StaffProfile) => Promise<void> | void;
}

export function EditMyProfileModal({
  open,
  initialDisplayName = "",
  initialAvatarUrl = "",
  initialBio = "",
  initialSocialLinks = null,
  onClose,
  onSaved,
}: EditMyProfileModalProps) {
  const toast = useToast();

  const [displayName, setDisplayName] = useState("");
  const [avatarUrl, setAvatarUrl] = useState("");
  const [bio, setBio] = useState("");
  const [socialLinks, setSocialLinks] = useState<SocialLinks>({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setDisplayName(initialDisplayName);
    setAvatarUrl(initialAvatarUrl ?? "");
    setBio(initialBio ?? "");
    setSocialLinks(initialSocialLinks ?? {});
  }, [open, initialDisplayName, initialAvatarUrl, initialBio, initialSocialLinks]);

  const handleClose = () => {
    if (saving) return;
    onClose();
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    const trimmedName = displayName.trim();
    if (!trimmedName) {
      setError("Display name is required.");
      return;
    }

    const trimmedAvatar = avatarUrl.trim();
    if (trimmedAvatar && !isSafeAvatarUrl(trimmedAvatar)) {
      setError(
        "Avatar URL must start with https://, http://, or a single '/' relative path."
      );
      return;
    }

    const socialError = validateSocialLinksMap(socialLinks);
    if (socialError) {
      setError(socialError);
      return;
    }

    setSaving(true);
    try {
      const updated = await updateMyStaffProfile({
        display_name: trimmedName,
        avatar_url: trimmedAvatar || null,
        bio: bio.trim() || null,
        social_links: normalizeSocialLinksPayload(socialLinks),
      });
      toast.success("Your staff profile was updated.");
      await onSaved(updated);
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
      open={open}
      onClose={handleClose}
      title="Edit My Staff Profile"
      subtitle="Shown publicly on event and post cards so volunteers know who to approach."
      maxWidthClass="md:max-w-md"
      footer={
        <>
          <Button variant="ghost" disabled={saving} onClick={handleClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="edit-staff-profile-form"
            variant="primary"
            loading={saving}
            leftIcon={<Save className="h-4 w-4" aria-hidden="true" />}
          >
            Save Profile
          </Button>
        </>
      }
    >
      <form
        id="edit-staff-profile-form"
        onSubmit={(e) => void handleSubmit(e)}
        className="space-y-4"
      >
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        <Input
          id="staff-profile-name"
          label="Display name *"
          required
          disabled={saving}
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
          placeholder="e.g. Anna Coordinator"
        />

        <Input
          id="staff-profile-avatar"
          label="Avatar URL (optional)"
          disabled={saving}
          value={avatarUrl}
          onChange={(e) => setAvatarUrl(e.target.value)}
          placeholder="https://... or /avatars/anna.png"
          hint="Leave blank to clear. Only https://, http://, or single '/' paths are allowed."
        />

        <div className="w-full">
          <label
            htmlFor="staff-profile-bio"
            className="mb-1.5 block text-sm font-medium text-[var(--text)]"
          >
            Short bio (optional)
          </label>
          <textarea
            id="staff-profile-bio"
            rows={4}
            disabled={saving}
            value={bio}
            onChange={(e) => setBio(e.target.value)}
            placeholder="Share a quick hello and where volunteers can find you."
            className="w-full rounded-[var(--radius-sm)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-2.5 text-base text-[var(--text)] placeholder:text-[var(--text-muted)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] focus-visible:ring-offset-1"
          />
        </div>

        <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5">
          <SocialLinksEditor
            idPrefix="staff-social"
            value={socialLinks}
            onChange={setSocialLinks}
            disabled={saving}
            helperText="Shown publicly on your staff profile (https:// only)."
          />
        </div>
      </form>
    </Modal>
  );
}
