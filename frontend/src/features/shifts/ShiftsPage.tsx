// M0 live-wired stub — replace/expand in feat/shift-assignment
import { useCallback, useEffect, useState } from "react";
import { autoAssign, listShifts } from "../../shared/api/endpoints";
import type { AutoAssignResult, ShiftsResponse } from "../../shared/types/api";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { PageHeader } from "../../shared/ui/PageHeader";
import { StatusBadge } from "../../shared/ui/StatusBadge";

export function ShiftsPage() {
  const [data, setData] = useState<ShiftsResponse | null>(null);
  const [lastRun, setLastRun] = useState<AutoAssignResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async () => {
    try {
      const result = await listShifts();
      setData(result);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleAutoAssign = async () => {
    setError(null);
    setRunning(true);
    try {
      const result = await autoAssign({ reset_existing: false });
      setLastRun(result);
      await load();
    } catch (err) {
      setError(err);
    } finally {
      setRunning(false);
    }
  };

  if (loading) return <LoadingState label="Loading shifts..." />;

  return (
    <div className="space-y-4">
      <PageHeader
        title="Shifts & Assignments"
        subtitle={
          data
            ? `${data.summary.uncovered_shifts} of ${data.summary.total_shifts} shifts need more volunteers`
            : undefined
        }
        actions={
          <button
            type="button"
            disabled={running}
            onClick={() => void handleAutoAssign()}
            className="min-h-[44px] rounded-lg bg-slate-900 px-4 text-base font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
          >
            {running ? "Assigning..." : "Auto-Assign"}
          </button>
        }
      />

      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {lastRun && (
        <div className="rounded-xl border border-blue-200 bg-blue-50 px-4 py-3 text-base text-blue-900">
          Created {lastRun.assigned_total} assignments. Remaining uncovered
          shifts: {lastRun.uncovered_shifts_count}.
        </div>
      )}

      <div className="space-y-2.5">
        {data?.items.map((shift) => (
          <div
            key={shift.id}
            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white p-4"
          >
            <div>
              <p className="text-base font-semibold text-slate-900">
                {shift.id} · {shift.post_name}
              </p>
              <p className="text-sm text-slate-600">
                {shift.day_label} {shift.start_time}–{shift.end_time} (
                {shift.duration_hours}h)
              </p>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-medium text-slate-700">
                {shift.assigned_count}/{shift.min_volunteers} min (max{" "}
                {shift.max_volunteers})
              </span>
              <StatusBadge status={shift.coverage_status} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
