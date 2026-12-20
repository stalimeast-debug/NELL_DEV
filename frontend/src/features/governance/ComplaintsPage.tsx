import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  CheckCircle2,
  Flag,
  Lock,
  RefreshCw,
  Scale,
  Send,
} from "lucide-react";
import { ApiError } from "../../shared/api/client";
import {
  listAdminComplaints,
  listComplaintTargets,
  submitComplaint,
  updateAdminComplaint,
} from "../../shared/api/endpoints";
import { useAuth } from "../../shared/auth/AuthContext";
import type {
  ComplaintCategory,
  ComplaintCreateResponse,
  ComplaintItem,
  ComplaintStatus,
  ComplaintTarget,
  ComplaintTargetRole,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { InlineAlert } from "../../shared/ui/InlineAlert";
import { Input, Select } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Modal } from "../../shared/ui/Modal";
import { PageContainer } from "../../shared/ui/PageContainer";
import { PageHeader } from "../../shared/ui/PageHeader";
import { useToast } from "../../shared/ui/ToastProvider";

export interface ComplaintsPageProps {
  initialTab?: "submit" | "moderation";
}

interface ComplaintsLocationState {
  prefillCategory?: string;
  prefillText?: string;
}

const VALID_COMPLAINT_CATEGORIES = new Set<ComplaintCategory>([
  "conduct",
  "fairness",
  "safety",
  "abuse_of_power",
  "other",
]);

const CATEGORY_OPTIONS: Array<{ value: ComplaintCategory; label: string }> = [
  { value: "conduct", label: "Conduct" },
  { value: "fairness", label: "Fairness" },
  { value: "safety", label: "Safety" },
  { value: "abuse_of_power", label: "Abuse of power" },
  { value: "other", label: "Other" },
];

const STATUS_OPTIONS: Array<{ value: ComplaintStatus; label: string }> = [
  { value: "open", label: "Open" },
  { value: "reviewing", label: "Reviewing" },
  { value: "resolved", label: "Resolved" },
];

const STATUS_STYLES: Record<ComplaintStatus, string> = {
  open: "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-fg)]",
  reviewing:
    "border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning-fg)]",
  resolved:
    "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success-fg)]",
};

const ROLE_LABELS: Record<ComplaintTargetRole, string> = {
  organizer: "Organizer",
  coordinator: "Coordinator",
  admin: "Admin",
};

function formatDateTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString();
}

export function ComplaintsPage({ initialTab = "submit" }: ComplaintsPageProps) {
  const { user } = useAuth();
  const location = useLocation();
  const toast = useToast();
  const isAdmin = user?.role === "admin";
  const isOrganizer = user?.role === "organizer";
  const prefillAppliedRef = useRef(false);

  const [tab, setTab] = useState<"submit" | "moderation">(
    isAdmin ? initialTab : "submit"
  );

  useEffect(() => {
    setTab(isAdmin ? initialTab : "submit");
  }, [initialTab, isAdmin]);

  // --- Submission State ---
  const [targets, setTargets] = useState<ComplaintTarget[]>([]);
  const [loadingTargets, setLoadingTargets] = useState(true);
  const [targetsError, setTargetsError] = useState<unknown>(null);

  const [targetRole, setTargetRole] = useState<ComplaintTargetRole>("organizer");
  const [targetAccountId, setTargetAccountId] = useState("");
  const [category, setCategory] = useState<ComplaintCategory>("conduct");
  const [body, setBody] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<unknown>(null);
  const [receipt, setReceipt] = useState<ComplaintCreateResponse | null>(null);

  useEffect(() => {
    if (prefillAppliedRef.current) return;
    const state = location.state as ComplaintsLocationState | null;
    if (!state || (!state.prefillCategory && !state.prefillText)) return;
    prefillAppliedRef.current = true;
    setTab("submit");
    if (state.prefillCategory) {
      if (VALID_COMPLAINT_CATEGORIES.has(state.prefillCategory as ComplaintCategory)) {
        setCategory(state.prefillCategory as ComplaintCategory);
      } else {
        // Map "removal_dispute" and any unrecognized hint to backend-supported "fairness".
        setCategory("fairness");
      }
    }
    if (state.prefillText && state.prefillText.trim()) {
      setBody(state.prefillText.trim());
    }
  }, [location.state]);

  // --- Admin Moderation State ---
  const [complaints, setComplaints] = useState<ComplaintItem[]>([]);
  const [totalComplaints, setTotalComplaints] = useState(0);
  const [loadingQueue, setLoadingQueue] = useState(false);
  const [queueError, setQueueError] = useState<unknown>(null);
  const [statusFilter, setStatusFilter] = useState<ComplaintStatus | "">("");
  const [roleFilter, setRoleFilter] = useState<ComplaintTargetRole | "">("");
  const [eventIdFilter, setEventIdFilter] = useState("");

  const [editingItem, setEditingItem] = useState<ComplaintItem | null>(null);
  const [editStatus, setEditStatus] = useState<ComplaintStatus>("reviewing");
  const [editNote, setEditNote] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);
  const [editError, setEditError] = useState<unknown>(null);

  const allowedTargetRoles = useMemo<ComplaintTargetRole[]>(() => {
    if (isOrganizer) return ["organizer", "coordinator", "admin"];
    return ["organizer", "coordinator"];
  }, [isOrganizer]);

  const loadTargets = useCallback(async () => {
    setLoadingTargets(true);
    setTargetsError(null);
    try {
      const res = await listComplaintTargets();
      setTargets(res.items);
    } catch (err) {
      setTargetsError(err);
    } finally {
      setLoadingTargets(false);
    }
  }, []);

  useEffect(() => {
    void loadTargets();
  }, [loadTargets]);

  const filteredTargets = useMemo(() => {
    const seen = new Set<string>();
    const list: ComplaintTarget[] = [];
    for (const item of targets) {
      if (item.role !== targetRole) continue;
      const key = `${item.role}:${item.account_id}:${item.event_id ?? ""}`;
      if (seen.has(key)) continue;
      seen.add(key);
      list.push(item);
    }
    return list;
  }, [targets, targetRole]);

  useEffect(() => {
    if (filteredTargets.length === 0) {
      setTargetAccountId("");
      return;
    }
    const stillValid = filteredTargets.some(
      (t) => t.account_id === targetAccountId
    );
    if (!stillValid) {
      setTargetAccountId(filteredTargets[0].account_id);
    }
  }, [filteredTargets, targetAccountId]);

  const selectedTarget = useMemo(
    () =>
      filteredTargets.find((t) => t.account_id === targetAccountId) ?? null,
    [filteredTargets, targetAccountId]
  );

  const loadQueue = useCallback(async () => {
    if (!isAdmin) return;
    setLoadingQueue(true);
    setQueueError(null);
    try {
      const res = await listAdminComplaints({
        status: statusFilter || undefined,
        target_role: roleFilter || undefined,
        event_id: eventIdFilter.trim() || undefined,
        limit: 100,
      });
      setComplaints(res.items);
      setTotalComplaints(res.total);
    } catch (err) {
      setQueueError(err);
    } finally {
      setLoadingQueue(false);
    }
  }, [isAdmin, statusFilter, roleFilter, eventIdFilter]);

  useEffect(() => {
    if (isAdmin && tab === "moderation") {
      void loadQueue();
    }
  }, [isAdmin, tab, loadQueue]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitError(null);

    if (!targetAccountId) {
      setSubmitError("Please select a recipient before submitting.");
      return;
    }
    const trimmedBody = body.trim();
    if (trimmedBody.length < 10) {
      setSubmitError("Please provide at least 10 characters of detail.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await submitComplaint({
        target_role: targetRole,
        target_account_id: targetAccountId,
        event_id: selectedTarget?.event_id ?? null,
        category,
        body: trimmedBody,
      });
      setReceipt(res);
      setBody("");
      toast.success(`Anonymous complaint #${res.complaint_id} submitted.`);
    } catch (err) {
      setSubmitError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  const openModerationModal = (item: ComplaintItem) => {
    setEditingItem(item);
    setEditStatus(item.status);
    setEditNote(item.resolution_note ?? "");
    setEditError(null);
  };

  const handleSaveModeration = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingItem) return;
    setEditError(null);
    setSavingEdit(true);
    try {
      const updated = await updateAdminComplaint(editingItem.id, {
        status: editStatus,
        resolution_note: editNote.trim() || null,
      });
      setComplaints((prev) =>
        prev.map((c) => (c.id === updated.id ? updated : c))
      );
      setEditingItem(null);
      toast.success(`Complaint #${updated.id} updated to ${updated.status}.`);
    } catch (err) {
      if (err instanceof ApiError && err.code === "SELF_MODERATION_FORBIDDEN") {
        setEditError(
          "SELF_MODERATION_FORBIDDEN: You cannot view or moderate a complaint filed against yourself."
        );
      } else {
        setEditError(err);
      }
      toast.error(extractErrorMessage(err));
    } finally {
      setSavingEdit(false);
    }
  };

  return (
    <PageContainer className="animate-ui-in space-y-5 py-6 sm:py-8">
      <PageHeader
        title={tab === "moderation" ? "Complaint Moderation" : "Anonymous Complaints"}
        subtitle={
          tab === "moderation"
            ? "Review anonymized reports. Complaints filed against you are physically excluded."
            : "Report conduct, fairness, safety, or abuse concerns anonymously."
        }
        actions={
          <Link
            to="/charter"
            className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]"
          >
            <Scale className="h-4 w-4" aria-hidden="true" />
            <span>Read Charter</span>
          </Link>
        }
      />

      {isAdmin && (
        <div
          role="tablist"
          aria-label="Complaints views"
          className="grid grid-cols-2 gap-2"
        >
          <button
            type="button"
            role="tab"
            aria-selected={tab === "submit"}
            onClick={() => setTab("submit")}
            className={`min-h-[44px] rounded-[var(--radius-md)] border px-3 text-sm font-semibold transition-colors ${
              tab === "submit"
                ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)]"
            }`}
          >
            Submit Complaint
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "moderation"}
            onClick={() => setTab("moderation")}
            className={`min-h-[44px] rounded-[var(--radius-md)] border px-3 text-sm font-semibold transition-colors ${
              tab === "moderation"
                ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)]"
            }`}
          >
            Moderation Queue
          </button>
        </div>
      )}

      {tab === "submit" ? (
        <div className="space-y-4">
          <InlineAlert tone="info" title="Your submission is anonymous">
            Reporter identity is never stored or displayed in review queues.
            Complaints targeting an <strong>admin</strong> are restricted to
            organizers, saved <strong>append-only</strong>, and hidden from
            the targeted admin.
          </InlineAlert>

          <ErrorBanner
            error={targetsError}
            onDismiss={() => setTargetsError(null)}
            onRetry={() => void loadTargets()}
          />

          {receipt ? (
            <Card padding="lg" variant="operate" className="space-y-4">
              <div className="flex items-start gap-3">
                <CheckCircle2
                  className="mt-0.5 h-6 w-6 shrink-0 text-[var(--success-fg)]"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
                <div className="min-w-0 space-y-1">
                  <h2 className="text-lg font-bold text-[var(--text)]">
                    Complaint submitted anonymously
                  </h2>
                  <p className="text-sm text-[var(--text-muted)]">
                    Reference ID:{" "}
                    <span className="font-mono font-semibold text-[var(--text)]">
                      #{receipt.complaint_id}
                    </span>{" "}
                    · Status:{" "}
                    <span className="font-semibold text-[var(--text)]">
                      {receipt.status}
                    </span>
                  </p>
                  {receipt.is_append_only && (
                    <span className="inline-flex items-center gap-1 rounded-full border border-[var(--warning-border)] bg-[var(--warning-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--warning-fg)]">
                      <Lock className="h-3 w-3" strokeWidth={1.75} aria-hidden="true" />
                      Append-only (hidden from targeted admin)
                    </span>
                  )}
                </div>
              </div>
              <Button
                variant="secondary"
                onClick={() => {
                  setReceipt(null);
                  setSubmitError(null);
                }}
              >
                Submit another complaint
              </Button>
            </Card>
          ) : (
            <Card padding="md">
              <form
                onSubmit={(e) => void handleSubmit(e)}
                className="space-y-4"
              >
                <ErrorBanner
                  error={submitError}
                  onDismiss={() => setSubmitError(null)}
                />

                {loadingTargets ? (
                  <LoadingState
                    label="Loading available recipients..."
                    variant="inline"
                  />
                ) : (
                  <div className="grid gap-3 sm:grid-cols-2">
                    <Select
                      id="complaint-target-role"
                      label="Target role *"
                      value={targetRole}
                      onChange={(e) =>
                        setTargetRole(e.target.value as ComplaintTargetRole)
                      }
                    >
                      {allowedTargetRoles.map((role) => (
                        <option key={role} value={role}>
                          {ROLE_LABELS[role]}
                        </option>
                      ))}
                    </Select>

                    <Select
                      id="complaint-target-account"
                      label="Recipient *"
                      value={targetAccountId}
                      disabled={filteredTargets.length === 0}
                      onChange={(e) => setTargetAccountId(e.target.value)}
                    >
                      {filteredTargets.length === 0 ? (
                        <option value="">No recipients available</option>
                      ) : (
                        filteredTargets.map((t) => (
                          <option
                            key={`${t.account_id}:${t.event_id ?? ""}`}
                            value={t.account_id}
                          >
                            {t.display_name}
                            {t.event_id ? ` (${t.event_id})` : ""}
                          </option>
                        ))
                      )}
                    </Select>
                  </div>
                )}

                {targetRole === "admin" && isOrganizer && (
                  <InlineAlert tone="warn" title="Append-only admin complaint">
                    Admin complaints cannot be deleted or edited after submission, and the targeted admin cannot view or moderate them.
                  </InlineAlert>
                )}

                <Select
                  id="complaint-category"
                  label="Category *"
                  value={category}
                  onChange={(e) =>
                    setCategory(e.target.value as ComplaintCategory)
                  }
                >
                  {CATEGORY_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </Select>

                <div className="w-full">
                  <label
                    htmlFor="complaint-body"
                    className="mb-1.5 block text-sm font-medium text-[var(--text)]"
                  >
                    Describe the issue *
                  </label>
                  <textarea
                    id="complaint-body"
                    rows={5}
                    required
                    minLength={10}
                    maxLength={4000}
                    disabled={submitting}
                    value={body}
                    onChange={(e) => setBody(e.target.value)}
                    placeholder="Share factual details (what happened, when, and which event/shift if relevant). Do not include your own name if you wish to stay anonymous."
                    className="w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-2.5 text-base text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
                  />
                  <p className="mt-1 text-xs tabular-nums text-[var(--text-muted)]">
                    {body.trim().length} / 4000 characters (minimum 10)
                  </p>
                </div>

                <Button
                  type="submit"
                  variant="primary"
                  loading={submitting}
                  disabled={loadingTargets || !targetAccountId}
                  leftIcon={<Send className="h-4 w-4" aria-hidden="true" />}
                >
                  Submit Anonymous Complaint
                </Button>
              </form>
            </Card>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          <InlineAlert tone="warn" title="Anti-self-moderation enforced">
            Any complaint targeting your own admin account is excluded from this queue and returns{" "}
            <code className="font-mono">SELF_MODERATION_FORBIDDEN</code>.
          </InlineAlert>

          <Card padding="sm" className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-4 sm:items-end">
              <Select
                id="complaints-filter-status"
                label="Status"
                value={statusFilter}
                onChange={(e) =>
                  setStatusFilter(e.target.value as ComplaintStatus | "")
                }
              >
                <option value="">All statuses</option>
                {STATUS_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </Select>
              <Select
                id="complaints-filter-role"
                label="Target role"
                value={roleFilter}
                onChange={(e) =>
                  setRoleFilter(e.target.value as ComplaintTargetRole | "")
                }
              >
                <option value="">All roles</option>
                <option value="organizer">Organizer</option>
                <option value="coordinator">Coordinator</option>
                <option value="admin">Admin</option>
              </Select>
              <Input
                id="complaints-filter-event"
                label="Event ID"
                value={eventIdFilter}
                onChange={(e) => setEventIdFilter(e.target.value)}
                placeholder="Optional event ID"
              />
              <Button
                variant="secondary"
                loading={loadingQueue}
                leftIcon={<RefreshCw className="h-4 w-4" aria-hidden="true" />}
                onClick={() => void loadQueue()}
              >
                Refresh
              </Button>
            </div>
          </Card>

          <ErrorBanner
            error={queueError}
            onDismiss={() => setQueueError(null)}
            onRetry={() => void loadQueue()}
          />

          {loadingQueue && complaints.length === 0 ? (
            <LoadingState label="Loading complaints queue..." />
          ) : complaints.length === 0 ? (
            <EmptyState
              icon={<Flag className="h-5 w-5" />}
              mascot={false}
              title="No complaints match your filters"
              description="Submitted anonymous reports visible to your account will appear here."
            />
          ) : (
            <div className="space-y-3">
              <p className="text-xs font-semibold tabular-nums text-[var(--text-muted)]">
                Showing {complaints.length} of {totalComplaints}
              </p>
              {complaints.map((item) => (
                <Card
                  key={item.id}
                  padding="md"
                  variant="operate"
                  className="space-y-3"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-[var(--text-muted)]">
                          #{item.id}
                        </span>
                        <span
                          className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${STATUS_STYLES[item.status]}`}
                        >
                          {item.status}
                        </span>
                        <span className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-0.5 text-xs font-medium text-[var(--text)]">
                          {item.category}
                        </span>
                        {item.is_append_only && (
                          <span className="inline-flex items-center gap-1 rounded-full border border-[var(--warning-border)] bg-[var(--warning-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--warning-fg)]">
                            <Lock className="h-3 w-3" strokeWidth={1.75} aria-hidden="true" />
                            Append-only
                          </span>
                        )}
                      </div>
                      <p className="text-sm font-semibold text-[var(--text)]">
                        Target: {item.target_display_name ?? item.target_account_id}{" "}
                        <span className="font-normal text-[var(--text-muted)]">
                          ({ROLE_LABELS[item.target_role]}
                          {item.event_id ? ` · ${item.event_id}` : ""})
                        </span>
                      </p>
                    </div>
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => openModerationModal(item)}
                    >
                      Update Status / Note
                    </Button>
                  </div>

                  <p className="whitespace-pre-wrap break-words rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3 text-sm text-[var(--text)]">
                    {item.body}
                  </p>

                  {item.resolution_note && (
                    <div className="rounded-[var(--radius-md)] border border-[var(--info-border)] bg-[var(--info-bg)] p-3 text-xs text-[var(--text)]">
                      <span className="font-semibold text-[var(--info-fg)]">
                        Resolution note:
                      </span>{" "}
                      {item.resolution_note}
                    </div>
                  )}

                  <p className="text-xs text-[var(--text-muted)]">
                    Created {formatDateTime(item.created_at)} · Updated{" "}
                    {formatDateTime(item.updated_at)}
                  </p>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Admin Moderation Modal */}
      <Modal
        open={editingItem !== null}
        onClose={() => {
          if (!savingEdit) setEditingItem(null);
        }}
        title={
          editingItem
            ? `Moderate Complaint #${editingItem.id}`
            : "Moderate Complaint"
        }
        subtitle={
          editingItem?.is_append_only
            ? "Append-only complaint: original report text cannot be altered or deleted."
            : "Update review status and optional internal resolution note."
        }
        maxWidthClass="md:max-w-lg"
        footer={
          <>
            <Button
              variant="ghost"
              disabled={savingEdit}
              onClick={() => setEditingItem(null)}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              form="complaint-moderate-form"
              variant="primary"
              loading={savingEdit}
            >
              Save Update
            </Button>
          </>
        }
      >
        <form
          id="complaint-moderate-form"
          onSubmit={(e) => void handleSaveModeration(e)}
          className="space-y-4"
        >
          <ErrorBanner error={editError} onDismiss={() => setEditError(null)} />

          <Select
            id="complaint-edit-status"
            label="Status"
            disabled={savingEdit}
            value={editStatus}
            onChange={(e) => setEditStatus(e.target.value as ComplaintStatus)}
          >
            {STATUS_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </Select>

          <div className="w-full">
            <label
              htmlFor="complaint-edit-note"
              className="mb-1.5 block text-sm font-medium text-[var(--text)]"
            >
              Resolution note (optional)
            </label>
            <textarea
              id="complaint-edit-note"
              rows={4}
              disabled={savingEdit}
              value={editNote}
              onChange={(e) => setEditNote(e.target.value)}
              placeholder="Leave blank to clear the resolution note."
              className="w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-2.5 text-sm text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            />
          </div>
        </form>
      </Modal>
    </PageContainer>
  );
}
