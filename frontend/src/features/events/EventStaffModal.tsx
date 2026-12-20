import { useCallback, useEffect, useMemo, useState } from "react";
import { Plus, Save, Trash2, Users } from "lucide-react";
import { ApiError } from "../../shared/api/client";
import { listAccounts, setEventStaff } from "../../shared/api/endpoints";
import type {
  EventDetail,
  EventStaffMember,
  EventStaffRole,
  PlatformAccount,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Input, Select } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Modal } from "../../shared/ui/Modal";
import { useToast } from "../../shared/ui/ToastProvider";

export interface EventStaffModalProps {
  open: boolean;
  event: EventDetail;
  onClose: () => void;
  onSaved: (updated: EventDetail) => void;
}

interface StaffDraftRow {
  account_id: string;
  staff_role: EventStaffRole;
  post_key: string;
}

export function EventStaffModal({
  open,
  event,
  onClose,
  onSaved,
}: EventStaffModalProps) {
  const toast = useToast();

  const [accounts, setAccounts] = useState<PlatformAccount[]>([]);
  const [loadingAccounts, setLoadingAccounts] = useState(false);
  const [accountsUnavailable, setAccountsUnavailable] = useState(false);

  const [rows, setRows] = useState<StaffDraftRow[]>([]);
  const [newAccountId, setNewAccountId] = useState("");
  const [newRole, setNewRole] = useState<EventStaffRole>("coordinator");
  const [newPostKey, setNewPostKey] = useState("");

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const fetchStaffAccounts = useCallback(async () => {
    setLoadingAccounts(true);
    setAccountsUnavailable(false);
    try {
      const res = await listAccounts({ limit: 500 });
      const staffCandidates = res.items.filter(
        (acc) => acc.role === "organizer" || acc.role === "coordinator"
      );
      setAccounts(staffCandidates);
      setNewAccountId((prev) =>
        prev || staffCandidates[0]?.id || ""
      );
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setAccountsUnavailable(true);
        setAccounts([]);
      } else {
        setError(err);
      }
    } finally {
      setLoadingAccounts(false);
    }
  }, []);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setNewPostKey("");
    setRows(
      (event.staff ?? []).map((member: EventStaffMember) => ({
        account_id: member.account_id,
        staff_role: member.staff_role,
        post_key: member.post_key ?? "",
      }))
    );
    void fetchStaffAccounts();
  }, [open, event, fetchStaffAccounts]);

  const accountLabelById = useMemo(() => {
    const map = new Map<string, string>();
    for (const acc of accounts) {
      map.set(acc.id, `${acc.display_name} (${acc.username})`);
    }
    for (const member of event.staff ?? []) {
      if (!map.has(member.account_id) && (member.display_name || member.username)) {
        map.set(
          member.account_id,
          member.display_name || member.username || member.account_id
        );
      }
    }
    return map;
  }, [accounts, event.staff]);

  const handleClose = () => {
    if (saving) return;
    onClose();
  };

  const handleAddRow = () => {
    const id = newAccountId.trim();
    if (!id) {
      setError("Please select or enter a staff account ID.");
      return;
    }
    const exists = rows.some(
      (r) => r.account_id === id && r.staff_role === newRole
    );
    if (exists) {
      setError(`Account "${id}" is already assigned as ${newRole}.`);
      return;
    }
    setError(null);
    setRows((prev) => [
      ...prev,
      {
        account_id: id,
        staff_role: newRole,
        post_key: newPostKey.trim(),
      },
    ]);
    setNewPostKey("");
  };

  const handleRemoveRow = (index: number) => {
    setRows((prev) => prev.filter((_, idx) => idx !== index));
  };

  const handleSave = async () => {
    setError(null);
    setSaving(true);
    try {
      const updated = await setEventStaff(event.id, {
        staff: rows.map((r) => ({
          account_id: r.account_id,
          staff_role: r.staff_role,
          post_key: r.post_key.trim() || null,
        })),
      });
      toast.success(`Updated staff assignments for "${event.title}".`);
      onSaved(updated);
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
      title={`Manage Staff · ${event.title}`}
      subtitle="Assign organizers and coordinators who are allowed to curate and check in this event."
      maxWidthClass="md:max-w-xl"
      footer={
        <>
          <Button variant="ghost" disabled={saving} onClick={handleClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            loading={saving}
            leftIcon={<Save className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
            onClick={() => void handleSave()}
          >
            Save Staff
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <div className="shrink-0 space-y-4">
          <ErrorBanner error={error} onDismiss={() => setError(null)} />

          {loadingAccounts ? (
            <LoadingState label="Loading organizer & coordinator accounts..." variant="inline" />
          ) : (
            <div className="space-y-3 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5">
            <p className="text-sm font-semibold text-[var(--text)]">
              Add staff member
            </p>

            {accountsUnavailable && (
              <p className="text-xs text-[var(--text-muted)]">
                Admin accounts endpoint is not available yet — enter an account ID directly (e.g.{" "}
                <span className="font-mono">acc_demo_coordinator</span>).
              </p>
            )}

            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-12">
              <div className="sm:col-span-5">
                {!accountsUnavailable && accounts.length > 0 ? (
                  <Select
                    id="event-staff-account"
                    label="Account"
                    value={newAccountId}
                    onChange={(e) => setNewAccountId(e.target.value)}
                  >
                    {accounts.map((acc) => (
                      <option key={acc.id} value={acc.id}>
                        {acc.display_name} ({acc.role})
                      </option>
                    ))}
                  </Select>
                ) : (
                  <Input
                    id="event-staff-account-manual"
                    label="Account ID"
                    value={newAccountId}
                    onChange={(e) => setNewAccountId(e.target.value)}
                    placeholder="acc_demo_coordinator"
                  />
                )}
              </div>

              <div className="sm:col-span-3">
                <Select
                  id="event-staff-role"
                  label="Staff role"
                  value={newRole}
                  onChange={(e) => setNewRole(e.target.value as EventStaffRole)}
                >
                  <option value="coordinator">Coordinator</option>
                  <option value="organizer">Organizer</option>
                </Select>
              </div>

              <div className="sm:col-span-4">
                <Input
                  id="event-staff-post-key"
                  label="Post key (opt.)"
                  value={newPostKey}
                  onChange={(e) => setNewPostKey(e.target.value)}
                  placeholder="e.g. inregistrare"
                />
              </div>
            </div>

            <Button
              variant="secondary"
              size="sm"
              disabled={saving}
              leftIcon={<Plus className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
              onClick={handleAddRow}
            >
              Add to List
            </Button>
          </div>
        )}
        </div>

        <div className="space-y-2">
          <p className="text-xs font-semibold text-[var(--text-muted)]">
            Assigned staff ({rows.length})
          </p>

          {rows.length === 0 ? (
            <div className="flex items-center gap-2 rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] p-3.5 text-sm text-[var(--text-muted)]">
              <Users className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span>No staff members assigned yet.</span>
            </div>
          ) : (
            <div className="max-h-[38vh] divide-y divide-[var(--border)] overflow-y-auto rounded-[var(--radius-md)] border border-[var(--border)]">
              {rows.map((row, idx) => (
                <div
                  key={`${row.account_id}-${row.staff_role}`}
                  className="flex items-center justify-between gap-2 bg-[var(--surface)] px-3.5 py-2.5"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-[var(--text)]">
                      {accountLabelById.get(row.account_id) ?? row.account_id}
                    </p>
                    <p className="text-xs text-[var(--text-muted)]">
                      <span className="capitalize">{row.staff_role}</span>
                      {row.post_key ? ` · Post: ${row.post_key}` : ""}
                      {" · "}
                      <span className="font-mono">{row.account_id}</span>
                    </p>
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={saving}
                    aria-label={`Remove ${row.account_id}`}
                    onClick={() => handleRemoveRow(idx)}
                  >
                    <Trash2 className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                  </Button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </Modal>
  );
}
