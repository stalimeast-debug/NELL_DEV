import { useCallback, useEffect, useMemo, useState } from "react";
import { Search, Star, UserPlus, Users } from "lucide-react";
import { assignVolunteer, getCandidates } from "../../shared/api/endpoints";
import type {
  CandidateVolunteer,
  ShiftWithAssignments,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Input } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Modal } from "../../shared/ui/Modal";
import { useToast } from "../../shared/ui/ToastProvider";

export interface CandidatePickerModalProps {
  shift: ShiftWithAssignments | null;
  onClose: () => void;
  onAssigned: () => Promise<void>;
}

export function CandidatePickerModal({
  shift,
  onClose,
  onAssigned,
}: CandidatePickerModalProps) {
  const toast = useToast();

  const [candidates, setCandidates] = useState<CandidateVolunteer[]>([]);
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState("");
  const [assigningId, setAssigningId] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);

  const loadCandidates = useCallback(async (shiftId: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await getCandidates(shiftId);
      setCandidates(res.items);
    } catch (err) {
      setError(err);
      setCandidates([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!shift) {
      setCandidates([]);
      setSearch("");
      setError(null);
      return;
    }
    void loadCandidates(shift.id);
  }, [shift, loadCandidates]);

  const sortedFiltered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = q
      ? candidates.filter(
          (c) =>
            c.full_name.toLowerCase().includes(q) ||
            (c.preferred_post?.toLowerCase().includes(q) ?? false) ||
            (c.pii?.email?.toLowerCase().includes(q) ?? false)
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

  const handleAssign = async (candidate: CandidateVolunteer) => {
    if (!shift) return;
    setError(null);
    setAssigningId(candidate.id);
    try {
      await assignVolunteer(shift.id, candidate.id);
      toast.success(`Assigned ${candidate.full_name} to ${shift.id}.`);
      await onAssigned();
      await loadCandidates(shift.id);
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setAssigningId(null);
    }
  };

  const isFull = shift ? shift.coverage_status === "full" : false;

  return (
    <Modal
      open={shift !== null}
      onClose={onClose}
      title={shift ? `Add volunteer · ${shift.id}` : "Add volunteer"}
      subtitle={
        shift
          ? `${shift.post_name} · ${shift.day_label} ${shift.start_time}–${shift.end_time} (${shift.assigned_count}/${shift.max_volunteers} assigned)`
          : undefined
      }
      footer={
        <Button variant="secondary" onClick={onClose}>
          Done
        </Button>
      }
    >
      <div className="space-y-4">
        <ErrorBanner
          error={error}
          onDismiss={() => setError(null)}
          onRetry={shift ? () => void loadCandidates(shift.id) : undefined}
        />

        {isFull && (
          <div className="rounded-[var(--radius-md)] border border-[var(--info-border)] bg-[var(--info-bg)] px-3.5 py-2.5 text-sm font-medium text-[var(--info)]">
            This shift has reached maximum capacity. Remove or swap a volunteer first.
          </div>
        )}

        <Input
          id="candidate-search"
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Filter eligible volunteers by name or post..."
          aria-label="Filter eligible volunteers"
          leftIcon={<Search className="h-4 w-4" />}
        />

        {loading ? (
          <LoadingState label="Finding eligible candidates..." />
        ) : sortedFiltered.length === 0 ? (
          <EmptyState
            icon={<Users className="h-5 w-5" />}
            title="No eligible candidates"
            description="Only available, non-overlapping volunteers who are not already on this shift are listed here."
          />
        ) : (
          <div className="divide-y divide-[var(--border)] overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)]">
            {sortedFiltered.map((candidate) => {
              const busy = assigningId === candidate.id;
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
                      {candidate.pii?.phone ? ` · ${candidate.pii.phone}` : ""}
                    </p>
                  </div>

                  <Button
                    variant="primary"
                    size="sm"
                    disabled={isFull || assigningId !== null}
                    loading={busy}
                    leftIcon={<UserPlus className="h-4 w-4" aria-hidden="true" />}
                    onClick={() => void handleAssign(candidate)}
                    className="shrink-0"
                  >
                    Add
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
