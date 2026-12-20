import { useCallback, useEffect, useMemo, useState } from "react";
import { Eye, Mail, RefreshCw, Send } from "lucide-react";
import { ApiError } from "../../shared/api/client";
import { listEmailOutbox, resendEmailOutbox } from "../../shared/api/endpoints";
import type { EmailOutboxItem, EmailOutboxStatus } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Select } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Modal } from "../../shared/ui/Modal";
import { StatusBadge, type BadgeTone } from "../../shared/ui/StatusBadge";
import { useToast } from "../../shared/ui/ToastProvider";
import { formatRelativeTime } from "../../shared/utils/format";

const STATUS_FILTERS: Array<{ value: EmailOutboxStatus | ""; label: string }> = [
  { value: "", label: "All" },
  { value: "outbox", label: "outbox" },
  { value: "sent", label: "sent" },
  { value: "failed", label: "failed" },
];

const STATUS_TONE: Record<EmailOutboxStatus, BadgeTone> = {
  outbox: "info",
  queued: "warn",
  sent: "ok",
  failed: "danger",
};

const BASE_CATEGORIES = [
  "shift_invitation",
  "shift_removed",
  "reminder",
  "system",
];

function formatTimestamp(iso: string | null): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString();
}

export function EmailOutboxPanel() {
  const toast = useToast();

  const [items, setItems] = useState<EmailOutboxItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [endpointUnavailable, setEndpointUnavailable] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const [statusFilter, setStatusFilter] = useState<EmailOutboxStatus | "">("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [resendingId, setResendingId] = useState<number | null>(null);
  const [previewItem, setPreviewItem] = useState<EmailOutboxItem | null>(null);

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      else setRefreshing(true);
      setError(null);
      setEndpointUnavailable(false);
      try {
        const res = await listEmailOutbox({
          status: statusFilter || undefined,
          category: categoryFilter || undefined,
          limit: 100,
        });
        setItems(res.items);
        setTotal(res.total);
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          setEndpointUnavailable(true);
          setItems([]);
          setTotal(0);
        } else {
          setError(err);
        }
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [statusFilter, categoryFilter]
  );

  useEffect(() => {
    void load(false);
  }, [load]);

  const categoryOptions = useMemo(() => {
    const set = new Set<string>(BASE_CATEGORIES);
    for (const item of items) {
      if (item.category) set.add(item.category);
    }
    return Array.from(set).sort();
  }, [items]);

  const handleResend = async (item: EmailOutboxItem) => {
    setError(null);
    setResendingId(item.id);
    try {
      const updated = await resendEmailOutbox(item.id);
      setItems((prev) => prev.map((it) => (it.id === updated.id ? updated : it)));
      setPreviewItem((prev) => (prev && prev.id === updated.id ? updated : prev));
      toast.success(`Email #${updated.id} re-sent (${updated.status}).`);
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setResendingId(null);
    }
  };

  return (
    <div className="space-y-4">
      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load(false)}
      />

      <Card padding="sm" variant="operate" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div
            role="group"
            aria-label="Filter emails by status"
            className="flex flex-wrap gap-2"
          >
            {STATUS_FILTERS.map((filter) => {
              const active = statusFilter === filter.value;
              return (
                <button
                  key={filter.label}
                  type="button"
                  aria-pressed={active}
                  onClick={() => setStatusFilter(filter.value)}
                  className={`min-h-[44px] rounded-full border px-4 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] ${
                    active
                      ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                      : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-hover)]"
                  }`}
                >
                  {filter.label}
                </button>
              );
            })}
          </div>

          <Button
            variant="secondary"
            size="sm"
            loading={refreshing}
            leftIcon={
              <RefreshCw
                className="h-4 w-4"
                strokeWidth={1.75}
                aria-hidden="true"
              />
            }
            onClick={() => void load(true)}
          >
            Refresh
          </Button>
        </div>

        <div className="grid gap-3 border-t border-[var(--border)] pt-3 sm:grid-cols-12 sm:items-end">
          <div className="sm:col-span-4">
            <Select
              id="email-outbox-category"
              label="Category"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
            >
              <option value="">All categories</option>
              {categoryOptions.map((cat) => (
                <option key={cat} value={cat}>
                  {cat.replace(/_/g, " ")}
                </option>
              ))}
            </Select>
          </div>
          <div className="sm:col-span-8">
            <p className="text-xs text-[var(--text-muted)] tabular-nums sm:pb-2.5 sm:text-right">
              Showing {items.length} of {total} message{total === 1 ? "" : "s"}
            </p>
          </div>
        </div>
      </Card>

      {loading ? (
        <LoadingState label="Loading email outbox..." />
      ) : endpointUnavailable ? (
        <EmptyState
          icon={<Mail className="h-5 w-5" strokeWidth={1.75} />}
          mascot={false}
          title="Email Outbox endpoint is not available yet"
          description="GET /api/v1/admin/email-outbox returned 404 on this server. Once the V4 backend hardening PR is merged and running, outbound email records will appear here."
        />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<Mail className="h-5 w-5" strokeWidth={1.75} />}
          mascot={false}
          title="No emails match your filters"
          description="Shift invitations, removals, and reminder digests recorded in the outbox will appear here."
          action={
            statusFilter || categoryFilter ? (
              <Button
                variant="secondary"
                onClick={() => {
                  setStatusFilter("");
                  setCategoryFilter("");
                }}
              >
                Clear filters
              </Button>
            ) : undefined
          }
        />
      ) : (
        <Card padding="none" variant="operate" className="overflow-hidden">
          <div className="max-h-[60vh] divide-y divide-[var(--border)] overflow-y-auto">
            {items.map((item) => {
              const isResending = resendingId === item.id;
              return (
                <div
                  key={item.id}
                  className="flex flex-col gap-3 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="truncate text-sm font-bold text-[var(--text)]">
                        {item.subject}
                      </span>
                      <StatusBadge tone={STATUS_TONE[item.status] ?? "neutral"}>
                        {item.status}
                      </StatusBadge>
                      <StatusBadge tone="neutral">
                        {item.category.replace(/_/g, " ")}
                      </StatusBadge>
                    </div>
                    <p className="text-xs text-[var(--text-secondary)]">
                      To: <span className="font-medium text-[var(--text)]">{item.recipient_name || "Recipient"}</span>{" "}
                      <span className="font-mono text-[var(--text-muted)]">
                        &lt;{item.recipient_email}&gt;
                      </span>
                    </p>
                    <p className="text-xs text-[var(--text-muted)] tabular-nums">
                      #{item.id} · {formatRelativeTime(item.created_at)}
                      {item.event_id ? ` · Event: ${item.event_id}` : ""}
                      {item.sent_at ? ` · Sent ${formatRelativeTime(item.sent_at)}` : ""}
                    </p>
                    {item.status === "failed" && item.error_message && (
                      <p className="text-xs font-medium text-[var(--danger-fg)]">
                        Error: {item.error_message}
                      </p>
                    )}
                  </div>

                  <div className="flex shrink-0 flex-wrap items-center gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      leftIcon={
                        <Eye
                          className="h-4 w-4"
                          strokeWidth={1.75}
                          aria-hidden="true"
                        />
                      }
                      onClick={() => setPreviewItem(item)}
                    >
                      Preview
                    </Button>
                    <Button
                      variant="primary"
                      size="sm"
                      loading={isResending}
                      disabled={resendingId !== null && !isResending}
                      leftIcon={
                        <Send
                          className="h-4 w-4"
                          strokeWidth={1.75}
                          aria-hidden="true"
                        />
                      }
                      onClick={() => void handleResend(item)}
                    >
                      Resend
                    </Button>
                  </div>
                </div>
              );
            })}
          </div>
        </Card>
      )}

      <Modal
        open={previewItem !== null}
        onClose={() => setPreviewItem(null)}
        title={previewItem ? previewItem.subject : "Email Preview"}
        subtitle={
          previewItem
            ? `Email #${previewItem.id} · ${previewItem.category.replace(/_/g, " ")}`
            : undefined
        }
        maxWidthClass="md:max-w-xl"
        footer={
          <>
            <Button variant="ghost" onClick={() => setPreviewItem(null)}>
              Close
            </Button>
            {previewItem && (
              <Button
                variant="primary"
                loading={resendingId === previewItem.id}
                disabled={resendingId !== null && resendingId !== previewItem.id}
                leftIcon={
                  <Send
                    className="h-4 w-4"
                    strokeWidth={1.75}
                    aria-hidden="true"
                  />
                }
                onClick={() => void handleResend(previewItem)}
              >
                Resend
              </Button>
            )}
          </>
        }
      >
        {previewItem && (
          <div className="space-y-4 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge tone={STATUS_TONE[previewItem.status] ?? "neutral"}>
                {previewItem.status}
              </StatusBadge>
              <StatusBadge tone="neutral">
                {previewItem.category.replace(/_/g, " ")}
              </StatusBadge>
              {previewItem.event_id && (
                <StatusBadge tone="info">{previewItem.event_id}</StatusBadge>
              )}
            </div>

            <dl className="grid gap-2 rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3 text-xs sm:grid-cols-2">
              <div>
                <dt className="font-medium text-[var(--text-muted)]">Recipient</dt>
                <dd className="mt-0.5 text-[var(--text)]">
                  {previewItem.recipient_name || "Recipient"} (
                  <span className="font-mono">{previewItem.recipient_email}</span>)
                </dd>
              </div>
              <div>
                <dt className="font-medium text-[var(--text-muted)]">Created</dt>
                <dd className="mt-0.5 text-[var(--text)] tabular-nums">
                  {formatTimestamp(previewItem.created_at)}
                </dd>
              </div>
              <div>
                <dt className="font-medium text-[var(--text-muted)]">Sent</dt>
                <dd className="mt-0.5 text-[var(--text)] tabular-nums">
                  {formatTimestamp(previewItem.sent_at)}
                </dd>
              </div>
              {previewItem.error_message && (
                <div className="sm:col-span-2">
                  <dt className="font-medium text-[var(--danger-fg)]">Error</dt>
                  <dd className="mt-0.5 text-[var(--danger-fg)]">
                    {previewItem.error_message}
                  </dd>
                </div>
              )}
            </dl>

            <div className="space-y-1.5">
              <p className="text-xs font-semibold text-[var(--text-muted)]">
                Message body (read-only)
              </p>
              <pre className="whitespace-pre-wrap break-words rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3 font-sans text-sm leading-relaxed text-[var(--text)]">
                {previewItem.body}
              </pre>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
