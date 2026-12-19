// M0 live-wired stub — replace/expand in feat/mobile-checkin
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { listShifts } from "../../shared/api/endpoints";
import type { ShiftsResponse } from "../../shared/types/api";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { PageHeader } from "../../shared/ui/PageHeader";
import { StatusBadge } from "../../shared/ui/StatusBadge";

export function CheckinShiftsPage() {
  const [data, setData] = useState<ShiftsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    listShifts()
      .then(setData)
      .catch(setError)
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingState label="Loading shifts for check-in..." />;

  return (
    <div className="space-y-4">
      <PageHeader
        title="Mobile Check-in"
        subtitle="Select a shift to mark volunteer attendance."
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      <div className="space-y-2.5">
        {data?.items.map((shift) => (
          <Link
            key={shift.id}
            to={`/checkin/${shift.id}`}
            className="flex min-h-[64px] items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4 hover:border-slate-400"
          >
            <div>
              <p className="text-base font-semibold text-slate-900">
                {shift.id} · {shift.post_name}
              </p>
              <p className="text-sm text-slate-600">
                {shift.day_label} {shift.start_time}–{shift.end_time} ·{" "}
                {shift.assigned_count} assigned
              </p>
            </div>
            <StatusBadge status={shift.coverage_status} />
          </Link>
        ))}
      </div>
    </div>
  );
}
