// M0 live-wired stub — replace/expand in feat/mobile-checkin
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { checkin, listShifts } from "../../shared/api/endpoints";
import type { CheckinStatus, ShiftWithAssignments } from "../../shared/types/api";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { PageHeader } from "../../shared/ui/PageHeader";
import { StatusBadge } from "../../shared/ui/StatusBadge";

export function CheckinDetailPage() {
  const { shiftId = "" } = useParams();
  const [shift, setShift] = useState<ShiftWithAssignments | null>(null);
  const [eventHours, setEventHours] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async () => {
    try {
      const res = await listShifts();
      setShift(res.items.find((s) => s.id === shiftId) ?? null);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [shiftId]);

  useEffect(() => {
    void load();
  }, [load]);

  const mark = async (volunteerId: string, status: CheckinStatus) => {
    setError(null);
    setBusyId(volunteerId);
    try {
      const payload =
        status === "late"
          ? { checkin_status: status, late_minutes: 15 }
          : { checkin_status: status };
      const res = await checkin(shiftId, volunteerId, payload);
      setEventHours(res.event_total_worked_hours);
      setShift((prev) =>
        prev
          ? {
              ...prev,
              assignments: prev.assignments.map((a) =>
                a.volunteer_id === volunteerId ? res.assignment : a
              ),
            }
          : prev
      );
    } catch (err) {
      setError(err);
    } finally {
      setBusyId(null);
    }
  };

  if (loading) return <LoadingState label="Loading shift roster..." />;

  return (
    <div className="space-y-4">
      <PageHeader
        title={shift ? `${shift.id} · ${shift.post_name}` : `Shift ${shiftId}`}
        subtitle={
          shift
            ? `${shift.day_label} ${shift.start_time}–${shift.end_time} (${shift.duration_hours}h)`
            : "Shift not found."
        }
        actions={
          <Link to="/checkin" className="inline-flex min-h-[44px] items-center rounded-lg border border-slate-300 bg-white px-4 text-base font-medium text-slate-800 hover:bg-slate-100">
            All shifts
          </Link>
        }
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      {eventHours !== null && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-base text-emerald-900">
          Updated event worked hours: <strong>{eventHours}h</strong>
        </div>
      )}
      {shift && shift.assignments.length === 0 && (
        <p className="rounded-xl border border-slate-200 bg-white p-4 text-base text-slate-600">
          No volunteers assigned to this shift yet.
        </p>
      )}
      <div className="space-y-3">
        {shift?.assignments.map((a) => (
          <div key={a.volunteer_id} className="space-y-3 rounded-xl border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between gap-2">
              <div>
                <p className="text-base font-semibold text-slate-900">{a.volunteer_name}</p>
                <p className="text-sm text-slate-600">
                  Worked: {a.worked_hours}h{a.late_minutes > 0 ? ` (late ${a.late_minutes} min)` : ""}
                </p>
              </div>
              <StatusBadge status={a.checkin_status} />
            </div>
            <div className="grid grid-cols-3 gap-2">
              <button type="button" disabled={busyId === a.volunteer_id} onClick={() => void mark(a.volunteer_id, "present")} className="min-h-[44px] rounded-lg bg-emerald-600 px-2 text-base font-semibold text-white hover:bg-emerald-700 disabled:opacity-60">
                Present
              </button>
              <button type="button" disabled={busyId === a.volunteer_id} onClick={() => void mark(a.volunteer_id, "late")} className="min-h-[44px] rounded-lg bg-amber-500 px-2 text-base font-semibold text-white hover:bg-amber-600 disabled:opacity-60">
                Late (15m)
              </button>
              <button type="button" disabled={busyId === a.volunteer_id} onClick={() => void mark(a.volunteer_id, "absent")} className="min-h-[44px] rounded-lg bg-rose-600 px-2 text-base font-semibold text-white hover:bg-rose-700 disabled:opacity-60">
                Absent
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
