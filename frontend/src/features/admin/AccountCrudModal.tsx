import { useEffect, useState, type FormEvent } from "react";
import { AlertTriangle, Ban, CheckCircle2, Save, UserPlus } from "lucide-react";
import { createAccount, updateAccount } from "../../shared/api/endpoints";
import type {
  AccountStatus,
  PlatformAccount,
  Role,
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

export interface AccountCrudModalProps {
  open: boolean;
  /** Pass null for create mode, or an existing account for edit mode. */
  account: PlatformAccount | null;
  onClose: () => void;
  onSaved: () => Promise<void>;
}

export function AccountCrudModal({
  open,
  account,
  onClose,
  onSaved,
}: AccountCrudModalProps) {
  const toast = useToast();
  const isEdit = account !== null;

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Role>("volunteer");
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [bio, setBio] = useState("");
  const [avatarUrl, setAvatarUrl] = useState("");
  const [socialLinks, setSocialLinks] = useState<SocialLinks>({});
  const [isSuperAdmin, setIsSuperAdmin] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [togglingStatus, setTogglingStatus] = useState(false);
  const [confirmToggleOpen, setConfirmToggleOpen] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setConfirmToggleOpen(false);
    if (account) {
      setUsername(account.username);
      setPassword("");
      setRole(account.role);
      setDisplayName(account.display_name);
      setEmail(account.email ?? account.email_norm ?? "");
      setPhone(account.phone ?? account.phone_norm ?? "");
      setBio(account.bio ?? "");
      setAvatarUrl(account.avatar_url ?? "");
      setSocialLinks(account.social_links ?? {});
      setIsSuperAdmin(Boolean(account.is_super_admin));
    } else {
      setUsername("");
      setPassword("");
      setRole("volunteer");
      setDisplayName("");
      setEmail("");
      setPhone("");
      setBio("");
      setAvatarUrl("");
      setSocialLinks({});
      setIsSuperAdmin(false);
    }
  }, [open, account]);

  const busy = submitting || togglingStatus;

  const handleClose = () => {
    if (busy) return;
    onClose();
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);

    const trimmedDisplay = displayName.trim();
    if (!trimmedDisplay) {
      setError("Display name is required.");
      return;
    }

    if (!isEdit) {
      const trimmedUsername = username.trim();
      if (!trimmedUsername) {
        setError("Username is required.");
        return;
      }
      if (password.length < 6) {
        setError("Password must be at least 6 characters.");
        return;
      }
    }

    const socialError = validateSocialLinksMap(socialLinks);
    if (socialError) {
      setError(socialError);
      return;
    }

    setSubmitting(true);
    try {
      const isStaffRole = role !== "volunteer";
      const normalizedSocial = normalizeSocialLinksPayload(socialLinks);
      if (isEdit && account) {
        await updateAccount(account.id, {
          role,
          display_name: trimmedDisplay,
          email: email.trim() || null,
          phone: phone.trim() || null,
          social_links: normalizedSocial,
          ...(isStaffRole
            ? {
                bio: bio.trim() || null,
                avatar_url: avatarUrl.trim() || null,
              }
            : {}),
        });
        toast.success(`Updated account "${account.username}".`);
      } else {
        await createAccount({
          username: username.trim(),
          password,
          role,
          display_name: trimmedDisplay,
          email: email.trim() || null,
          phone: phone.trim() || null,
          bio: isStaffRole ? bio.trim() || null : null,
          avatar_url: isStaffRole ? avatarUrl.trim() || null : null,
          is_super_admin: role === "admin" ? isSuperAdmin : false,
          social_links: normalizedSocial,
        });
        toast.success(`Created account "${username.trim()}".`);
      }
      await onSaved();
      onClose();
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleStatus = async () => {
    if (!account) return;
    const nextStatus: AccountStatus =
      account.status === "suspended" ? "active" : "suspended";
    setError(null);
    setTogglingStatus(true);
    try {
      await updateAccount(account.id, { status: nextStatus });
      toast.success(
        nextStatus === "suspended"
          ? `Suspended "${account.username}" and revoked active sessions.`
          : `Reactivated "${account.username}".`
      );
      setConfirmToggleOpen(false);
      await onSaved();
      onClose();
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setTogglingStatus(false);
    }
  };

  const isSuspended = account?.status === "suspended";

  return (
    <Modal
      open={open}
      onClose={handleClose}
      title={isEdit ? `Edit Account · ${account?.username}` : "Create Account"}
      subtitle={
        isEdit
          ? "Update role, profile details, or account activation status."
          : "Only admins can create or modify platform accounts."
      }
      maxWidthClass="md:max-w-lg"
      footer={
        <div className="flex w-full flex-wrap items-center justify-between gap-2">
          <div>
            {isEdit && account && !confirmToggleOpen && (
              <Button
                variant={isSuspended ? "secondary" : "danger"}
                size="sm"
                disabled={busy}
                leftIcon={
                  isSuspended ? (
                    <CheckCircle2 className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                  ) : (
                    <Ban className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                  )
                }
                onClick={() => setConfirmToggleOpen(true)}
              >
                {isSuspended ? "Reactivate" : "Suspend"}
              </Button>
            )}
          </div>
          <div className="flex items-center gap-2">
            <Button variant="ghost" disabled={busy} onClick={handleClose}>
              Cancel
            </Button>
            <Button
              type="submit"
              form="account-crud-form"
              variant="primary"
              loading={submitting}
              disabled={togglingStatus}
              leftIcon={
                isEdit ? (
                  <Save className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                ) : (
                  <UserPlus className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                )
              }
            >
              {isEdit ? "Save Changes" : "Create Account"}
            </Button>
          </div>
        </div>
      }
    >
      <div className="space-y-4">
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        {confirmToggleOpen && account && (
          <div
            role="alert"
            className="space-y-2.5 rounded-[var(--radius-md)] border border-[var(--warning-border)] bg-[var(--warning-bg)] p-3 text-sm"
          >
            <p className="flex items-center gap-1.5 font-semibold text-[var(--text)]">
              <AlertTriangle
                className="h-4 w-4 shrink-0 text-[var(--warning-fg)]"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <span>
                {isSuspended
                  ? `Reactivate "${account.username}"?`
                  : `Suspend "${account.username}"?`}
              </span>
            </p>
            <p className="text-xs text-[var(--text-muted)]">
              {isSuspended
                ? "This allows the account to sign in again immediately."
                : "Suspending immediately invalidates all active sessions for this account and blocks sign-in."}
            </p>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={togglingStatus}
                onClick={() => setConfirmToggleOpen(false)}
              >
                Cancel
              </Button>
              <Button
                variant={isSuspended ? "primary" : "danger"}
                size="sm"
                loading={togglingStatus}
                onClick={() => void handleToggleStatus()}
              >
                {isSuspended ? "Confirm Reactivate" : "Confirm Suspend"}
              </Button>
            </div>
          </div>
        )}

        <form
          id="account-crud-form"
          onSubmit={(e) => void handleSubmit(e)}
          className="space-y-4"
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Input
              id="account-username"
              label="Username *"
              required
              disabled={isEdit}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="e.g. ana.popa"
            />
            <Select
              id="account-role"
              label="Role *"
              value={role}
              onChange={(e) => setRole(e.target.value as Role)}
            >
              <option value="volunteer">Volunteer</option>
              <option value="coordinator">Coordinator</option>
              <option value="organizer">Organizer</option>
              <option value="admin">Admin</option>
            </Select>
          </div>

          {!isEdit && (
            <Input
              id="account-password"
              label="Password * (min 6 characters)"
              type="password"
              required
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter initial password"
            />
          )}

          <Input
            id="account-display-name"
            label="Display name *"
            required
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            placeholder="e.g. Ana Popa"
          />

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Input
              id="account-email"
              label="Email (optional)"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="ana@example.com"
            />
            <Input
              id="account-phone"
              label="Phone (optional)"
              type="tel"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+373..."
            />
          </div>

          {role !== "volunteer" && (
            <>
              <Input
                id="account-avatar-url"
                label="Avatar URL (optional)"
                value={avatarUrl}
                onChange={(e) => setAvatarUrl(e.target.value)}
                placeholder="https://..."
              />

              <div className="w-full">
                <label
                  htmlFor="account-bio"
                  className="mb-1.5 block text-sm font-medium text-[var(--text)]"
                >
                  Bio (optional)
                </label>
                <textarea
                  id="account-bio"
                  rows={2}
                  value={bio}
                  onChange={(e) => setBio(e.target.value)}
                  placeholder="Short role bio shown on staff profiles..."
                  className="w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-2.5 text-base text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
                />
              </div>
            </>
          )}

          <details className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3">
            <summary className="cursor-pointer select-none text-sm font-semibold text-[var(--text)]">
              Social links (optional)
            </summary>
            <div className="pt-3">
              <SocialLinksEditor
                idPrefix="account-social"
                value={socialLinks}
                onChange={setSocialLinks}
                disabled={busy}
                helperText="Optional https:// links for any role (volunteer links stay private)."
              />
            </div>
          </details>

          {!isEdit && role === "admin" && (
            <label className="flex min-h-[44px] cursor-pointer items-center gap-2.5 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] px-3 py-2 text-sm text-[var(--text)]">
              <input
                type="checkbox"
                checked={isSuperAdmin}
                onChange={(e) => setIsSuperAdmin(e.target.checked)}
                className="h-4 w-4 accent-[var(--accent)]"
              />
              <span>Grant super-admin privileges</span>
            </label>
          )}
        </form>
      </div>
    </Modal>
  );
}
