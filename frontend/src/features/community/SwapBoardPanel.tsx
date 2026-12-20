import { useCallback, useEffect, useState } from "react";
import { ArrowLeftRight, RefreshCw, Trash2, UserCheck } from "lucide-react";
import { ApiError } from "../../shared/api/client";
import {
  acceptSwapRequest,
  cancelSwapRequest,
  listSwapRequests,
} from "../../shared/api/endpoints";
import type { SwapRequestItem } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { useToast } from "../../shared/ui/ToastProvider";
import { formatRelativeTime } from "../../shared/utils/format";

export function SwapBoardPanel() {
  const toast = useToast();

  const [items, setItems] = useState<SwapRequestItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    else setRefreshing(true);
    setError(null);
    try {
      const res = await listSwapRequests();
      setItems(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleAccept = async (item: SwapRequestItem) => {
    setError(null);
    setBusyId(item.id);
    try {
      const res = await acceptSwapRequest(item.id);
      toast.success(
        `You took over shift ${res.shift_id} (${item.post_name}).`
      );
      await load(true);
    } catch (err) {
      if (err instanceof ApiError && err.code === "SWAP_REQUEST_CLOSED") {
        setError(
          "This swap request was already taken or cancelled. The list has been refreshed."
        );
        await load(true);
      } else if (err instanceof ApiError && err.code === "SHIFT_OVERLAP") {
        setError(
          "SHIFT_OVERLAP: This shift overlaps with another shift on your schedule."
        );
      } else if (err instanceof ApiError && err.code === "NOT_AVAILABLE") {
        setError(
          "NOT_AVAILABLE: Your availability windows do not cover this shift."
        );
      } else {
        setError(err);
      }
      toast.error(extractErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const handleCancel = async (item: SwapRequestItem) => {
    setError(null);
    setBusyId(item.id);
    try {
      await cancelSwapRequest(item.id);
      toast.info(`Cancelled your swap request for shift ${item.shift_id}.`);
      await load(true);
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
      if (err instanceof ApiError && err.code === "SWAP_REQUEST_CLOSED") {
        await load(true);
      }
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-bold text-[var(--text)]">
            Open Swap Requests ({total})
          </h2>
          <p className="text-xs text-[var(--text-muted)]">
            Pick up a teammate&apos;s shift in one tap or cancel your own open
            request.
          </p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          loading={refreshing}
          leftIcon={<RefreshCw className="h-4 w-4" aria-hidden="true" />}
          onClick={() => void load(true)}
        >
          Refresh
        </Button>
      </div>

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load()}
      />

      {loading ? (
        <LoadingState label="Loading swap board..." variant="inline" />
      ) : items.length === 0 ? (
        <EmptyState
          icon={<ArrowLeftRight className="h-5 w-5" />}
          mascot={false}
          title="No open swap requests"
          description="When a volunteer asks for a replacement on an upcoming shift, it will appear here."
        />
      ) : (
        <div className="space-y-3">
          {items.map((item) => {
            const isBusy = busyId === item.id;
            return (
              <Card
                key={item.id}
                padding="md"
                accent={item.is_mine ? "info" : "warning"}
                className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-[var(--radius-sm)] bg-[var(--accent)] px-2 py-0.5 font-mono text-xs font-semibold tabular-nums text-[var(--accent-fg)]">
                      {item.start_time}–{item.end_time}
                    </span>
                    <span className="font-mono text-xs font-semibold text-[var(--text-subtle)]">
                      {item.shift_id}
                    </span>
                    <span className="text-xs font-medium uppercase text-[var(--text-muted)]">
                      {item.shift_day}
                    </span>
                    {item.is_mine && (
                      <span className="rounded-full border border-[var(--info-border)] bg-[var(--info-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--info)]">
                        Your Request
                      </span>
                    )}
                  </div>

                  <h3 className="text-base font-bold text-[var(--text)]">
                    {item.post_name}
                  </h3>

                  <p className="text-xs text-[var(--text-muted)]">
                    Posted by{" "}
                    <strong className="text-[var(--text)]">
                      {item.out_volunteer_name}
                    </strong>{" "}
                    · {formatRelativeTime(item.created_at)}
                  </p>

                  {item.reason && (
                    <p className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-1.5 text-xs text-[var(--text)]">
                      “{item.reason}”
                    </p>
                  )}
                </div>

                <div className="flex shrink-0 flex-wrap items-center gap-2">
                  {item.is_mine ? (
                    <Button
                      variant="danger"
                      size="sm"
                      loading={isBusy}
                      disabled={busyId !== null && !isBusy}
                      leftIcon={
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                      }
                      onClick={() => void handleCancel(item)}
                    >
                      Cancel Request
                    </Button>
                  ) : (
                    <Button
                      variant="primary"
                      size="sm"
                      loading={isBusy}
                      disabled={busyId !== null && !isBusy}
                      leftIcon={
                        <UserCheck className="h-4 w-4" aria-hidden="true" />
                      }
                      onClick={() => void handleAccept(item)}
                    >
                      Take Shift
                    </Button>
                  )}
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
