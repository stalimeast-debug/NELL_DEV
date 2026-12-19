// M0 live-wired stub — replace/expand in feat/public-schedule
import { useEffect, useState } from "react";
import { getPublicSchedule } from "../../shared/api/endpoints";
import type { PublicScheduleResponse } from "../../shared/types/api";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { PageHeader } from "../../shared/ui/PageHeader";
import { StatusBadge } from "../../shared/ui/StatusBadge";

export function PublicSchedulePage() {
  const [data, setData] = useState<PublicScheduleResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    getPublicSchedule()
      .then(setData)
      .catch(setError)
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingState label="Loading public schedule..." />;

  const s = data?.summary;

  return (
    <div className="space-y-4">
      <PageHeader
        title="Public Schedule"
        subtitle="Live shift coverage and hours summary (no personal contact data)."
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {s && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-3.5">
            <p className="text-sm text-slate-500">Shifts covered</p>
            <p className="text-2xl font-bold">
              {s.covered_shifts}/{s.total_shifts}
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-3.5">
            <p className="text-sm text-slate-500">Planned hours</p>
            <p className="text-2xl font-bold">{s.total_planned_hours}h</p>
          </div>
          <div className="col-span-2 rounded-xl border border-slate-200 bg-white p-3.5 sm:col-span-1">
            <p className="text-sm text-slate-500">Worked hours</p>
            <p className="text-2xl font-bold">{s.total_worked_hours}h</p>
          </div>
        </div>
      )}

      <div className="space-y-2.5">
        {data?.shifts.map((shift) => (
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
                {shift.assigned_count}/{shift.min_volunteers} min
              </span>
              <StatusBadge status={shift.coverage_status} />
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
