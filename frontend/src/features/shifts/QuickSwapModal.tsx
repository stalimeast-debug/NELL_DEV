import { useCallback, useEffect, useMemo, useState } from "react";
import { ArrowLeftRight, Search, Star, Users } from "lucide-react";
import { ApiError } from "../../shared/api/client";
import {
  getSwapCandidates,
  swapShiftVolunteer,
} from "../../shared/api/endpoints";
import type {
  Assignment,
  ShiftWithAssignments,
  SwapCandidate,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Input } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Modal } from "../../shared/ui/Modal";
import { useToast } from "../../shared/ui/ToastProvider";

export interface QuickSwapTarget {
  shift: ShiftWithAssignments;
  assignment: Assignment;
}

export interface QuickSwapModalProps {
  target: QuickSwapTarget | null;
  onClose: () => void;
  onSwapped: () => Promise<void>;
}

export function QuickSwapModal({
  target,
  onClose,
  onSwapped,
}: QuickSwapModalProps) {
  const toast = useToast();

  const [candidates, setCandidates] = useState<SwapCandidate[]>([]);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState("");
  const [reason, setReason] = useState("");
  const [swappingId, setSwappingId] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);

  const loadCandidates = useCallback(async (shiftId: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await getSwapCandidates(shiftId);
      setCandidates(res.items);
    } catch (err) {
      setError(err);
      setCandidates([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!target) {
      setCandidates([]);
      setSearch("");
      setReason("");
      setError(null);
      return;
    }
    void loadCandidates(target.shift.id);
  }, [target, loadCandidates]);

  const sortedFiltered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = q
      ? candidates.filter(
          (c) =>
            c.full_name.toLowerCase().includes(q) ||
            (c.preferred_post?.toLowerCase().includes(q) ?? false)
        )
      : candidates;

    return [...list].sort((a, b) => {
      if (a.matches_preferred_post !== b.matches_preferred_post) {
        return a.matches_preferred_post ? -1 : 1;
      }
      if (a.current_shifts_count !== b.current_shifts_count) {
        return a.current_shifts_count - b.current_shifts_count;
      }
      return a.full_name.localeCompare(b.full_name);
    });
  }, [candidates, search]);

  const handleSwap = async (replacement: SwapCandidate) => {
    if (!target) return;
    const { shift, assignment } = target;
    setError(null);
    setSwappingId(replacement.id);

    try {
      const res = await swapShiftVolunteer(shift.id, {
        out_volunteer_id: assignment.volunteer_id,
        in_volunteer_id: replacement.id,
        reason: reason.trim() || undefined,
      });

      await onSwapped();
      toast.success(
        `Swapped ${assignment.volunteer_name} with ${res.assigned_volunteer_name} on ${shift.id}.`
      );
      onClose();
    } catch (err) {
      if (err instanceof ApiError && (err.status === 404 || err.status === 409)) {
        await onSwapped();
        const msg = `${extractErrorMessage(err)} Shift data was reloaded.`;
        setError(msg);
        toast.error(msg);
        await loadCandidates(shift.id);
      } else {
        setError(err);
        toast.error(extractErrorMessage(err));
      }
    } finally {
      setSwappingId(null);
    }
  };

  return (
    <Modal
      open={target !== null}
      onClose={onClose}
      title={target ? `Quick Swap · ${target.shift.id}` : "Quick Swap"}
      subtitle={
        target
          ? `Replace ${target.assignment.volunteer_name} on ${target.shift.post_name} (${target.shift.day_label} ${target.shift.start_time}–${target.shift.end_time})`
          : undefined
      }
      footer={
        <Button
          variant="secondary"
          disabled={swappingId !== null}
          onClick={onClose}
        >
          Cancel
        </Button>
      }
    >
      <div className="space-y-4">
        <ErrorBanner
          error={error}
          onDismiss={() => setError(null)}
          onRetry={target ? () => void loadCandidates(target.shift.id) : undefined}
        />

        <Input
          id="swap-reason"
          label="Reason (optional)"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          placeholder="e.g. Absent at check-in, requested replacement"
          maxLength={200}
        />

        <Input
          id="swap-candidate-search"
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search replacement volunteer..."
          aria-label="Search replacement volunteer"
          leftIcon={<Search className="h-4 w-4" />}
        />

        {loading ? (
          <LoadingState label="Loading eligible replacements..." />
        ) : sortedFiltered.length === 0 ? (
          <EmptyState
            icon={<Users className="h-5 w-5" />}
            title="No eligible replacements available"
            description="No other volunteers are available and conflict-free for this shift."
          />
        ) : (
          <div className="divide-y divide-[var(--border)] overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)]">
            {sortedFiltered.map((candidate) => {
              const busy = swappingId === candidate.id;
              return (
                <div
                  key={candidate.id}
                  className="flex flex-col gap-2.5 bg-[var(--surface)] p-3.5 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-[var(--text)]">
                        {candidate.full_name}
                      </span>
                      {candidate.matches_preferred_post && (
                        <span className="inline-flex items-center gap-1 rounded-full border border-[var(--success-border)] bg-[var(--success-bg)] px-2 py-0.5 text-xs font-medium text-[var(--success)]">
                          <Star className="h-3 w-3" aria-hidden="true" />
                          <span>Preferred post</span>
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-[var(--text-muted)]">
                      Current load: {candidate.current_shifts_count} shift
                      {candidate.current_shifts_count === 1 ? "" : "s"}
                      {candidate.preferred_post
                        ? ` · Pref: ${candidate.preferred_post}`
                        : ""}
                    </p>
                  </div>

                  <Button
                    variant="primary"
                    size="sm"
                    disabled={swappingId !== null}
                    loading={busy}
                    leftIcon={
                      <ArrowLeftRight className="h-4 w-4" aria-hidden="true" />
                    }
                    onClick={() => void handleSwap(candidate)}
                    className="shrink-0"
                  >
                    Swap in
                  </Button>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </Modal>
  );
}
