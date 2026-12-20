import { useCallback, useEffect, useMemo, useState } from "react";
import { Search, UserPlus, Users } from "lucide-react";
import { assignVolunteer, getCandidates } from "../../shared/api/endpoints";
import type {
  CandidateVolunteer,
  ShiftWithAssignments,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { InlineAlert } from "../../shared/ui/InlineAlert";
import { Input } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Modal } from "../../shared/ui/Modal";
import { StatusBadge } from "../../shared/ui/StatusBadge";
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

  const shiftId = shift?.id ?? null;

  const loadCandidates = useCallback(
    async (targetShiftId: string, silent = false) => {
      if (!silent) {
        setLoading(true);
        setError(null);
      }
      try {
        const res = await getCandidates(targetShiftId);
        setCandidates(res.items);
      } catch (err) {
        if (!silent) {
          setError(err);
          setCandidates([]);
        }
      } finally {
        if (!silent) setLoading(false);
      }
    },
    []
  );

  useEffect(() => {
    if (!shiftId) {
      setCandidates([]);
      setSearch("");
      setError(null);
      return;
    }
    void loadCandidates(shiftId, false);
  }, [shiftId, loadCandidates]);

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
      setCandidates((prev) => prev.filter((c) => c.id !== candidate.id));
      toast.success(`Assigned ${candidate.full_name} to ${shift.id}.`);
      await onAssigned();
      await loadCandidates(shift.id, true);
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
      <div className="flex flex-col gap-3">
        <div className="shrink-0 space-y-3">
          <ErrorBanner
            error={error}
            onDismiss={() => setError(null)}
            onRetry={
              shift ? () => void loadCandidates(shift.id, false) : undefined
            }
          />

          {isFull && (
            <InlineAlert tone="info" title="Shift at maximum capacity">
              Remove or swap a volunteer before adding another.
            </InlineAlert>
          )}

          <Input
            id="candidate-search"
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter eligible volunteers by name or post..."
            aria-label="Filter eligible volunteers"
            leftIcon={<Search className="h-4 w-4" strokeWidth={1.75} />}
          />
        </div>

        <div className="max-h-[45vh] overflow-y-auto">
          {loading ? (
            <LoadingState label="Finding eligible candidates..." />
          ) : sortedFiltered.length === 0 ? (
            <EmptyState
              icon={<Users className="h-5 w-5" strokeWidth={1.75} />}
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
                          <StatusBadge tone="ok">Preferred post</StatusBadge>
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
                      leftIcon={
                        <UserPlus
                          className="h-4 w-4"
                          strokeWidth={1.75}
                          aria-hidden="true"
                        />
                      }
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
      </div>
    </Modal>
  );
}
