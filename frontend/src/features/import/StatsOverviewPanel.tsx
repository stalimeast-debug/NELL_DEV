import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { getStatsOverview } from "../../shared/api/endpoints";
import type { StatsOverviewResponse } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { MetricCard } from "../../shared/ui/MetricCard";
import { formatHours } from "../../shared/utils/format";

export interface StatsOverviewPanelProps {
  refreshToken?: number;
}

export function StatsOverviewPanel({ refreshToken = 0 }: StatsOverviewPanelProps) {
  const [stats, setStats] = useState<StatsOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    else setRefreshing(true);
    setError(null);
    try {
      const res = await getStatsOverview();
      setStats(res);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void load(stats !== null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshToken]);

  if (loading && !stats) {
    return <LoadingState label="Loading event statistics..." />;
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-[var(--text)]">
            Organizer Stats Overview
          </h2>
          <p className="text-sm text-[var(--text-muted)]">
            Live coverage, attendance totals, and workload balance across all posts.
          </p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          loading={refreshing}
          leftIcon={<RefreshCw className="h-4 w-4" aria-hidden="true" />}
          onClick={() => void load(true)}
        >
          Refresh stats
        </Button>
      </div>

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load()}
      />

      {stats && (
        <>
          <section
            aria-label="Key shift and volunteer metrics"
            className="grid grid-cols-2 gap-3 lg:grid-cols-4"
          >
            <MetricCard
              label="Covered shifts"
              value={`${stats.covered_shifts}/${stats.total_shifts}`}
              hint={
                stats.uncovered_shifts > 0
                  ? `${stats.uncovered_shifts} uncovered`
                  : "All shifts covered"
              }
              tone={stats.uncovered_shifts > 0 ? "warning" : "success"}
            />
            <MetricCard
              label="Understaffed live"
              value={stats.understaffed_live_shifts}
              hint="Active below minimum"
              tone={stats.understaffed_live_shifts > 0 ? "danger" : "neutral"}
            />
            <MetricCard
              label="Worked / Planned"
              value={formatHours(stats.total_worked_hours)}
              hint={`of ${formatHours(stats.total_planned_hours)} planned`}
              tone="success"
            />
            <MetricCard
              label="Action required"
              value={stats.action_required_volunteers}
              hint={`of ${stats.total_volunteers} volunteers`}
              tone={stats.action_required_volunteers > 0 ? "warning" : "neutral"}
            />
          </section>

          <section
            aria-label="Volunteer workload and attendance"
            className="grid gap-3 md:grid-cols-2"
          >
            <Card padding="md" className="space-y-3">
              <h3 className="text-sm font-semibold text-[var(--text)]">
                Attendance breakdown
              </h3>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                <div className="rounded-[var(--radius-sm)] border border-[var(--success-border)] bg-[var(--success-bg)] p-2.5 text-center">
                  <p className="text-lg font-bold tabular-nums text-[var(--success-fg)]">
                    {stats.attendance_breakdown.present}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">Present</p>
                </div>
                <div className="rounded-[var(--radius-sm)] border border-[var(--warning-border)] bg-[var(--warning-bg)] p-2.5 text-center">
                  <p className="text-lg font-bold tabular-nums text-[var(--warning-fg)]">
                    {stats.attendance_breakdown.late}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">Late</p>
                </div>
                <div className="rounded-[var(--radius-sm)] border border-[var(--danger-border)] bg-[var(--danger-bg)] p-2.5 text-center">
                  <p className="text-lg font-bold tabular-nums text-[var(--danger-fg)]">
                    {stats.attendance_breakdown.absent}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">Absent</p>
                </div>
                <div className="rounded-[var(--radius-sm)] border border-[var(--neutral-border)] bg-[var(--neutral-bg)] p-2.5 text-center">
                  <p className="text-lg font-bold tabular-nums text-[var(--text)]">
                    {stats.attendance_breakdown.pending}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">Pending</p>
                </div>
              </div>
            </Card>

            <Card padding="md" className="space-y-3">
              <h3 className="text-sm font-semibold text-[var(--text)]">
                Volunteer allocation
              </h3>
              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] p-2.5">
                  <p className="text-lg font-bold tabular-nums text-[var(--text)]">
                    {stats.total_volunteers}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">Total</p>
                </div>
                <div className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] p-2.5">
                  <p className="text-lg font-bold tabular-nums text-[var(--warning-fg)]">
                    {stats.unassigned_volunteers}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">Unassigned</p>
                </div>
                <div className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] p-2.5">
                  <p className="text-lg font-bold tabular-nums text-[var(--info-fg)]">
                    {stats.overloaded_volunteers}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">3+ shifts</p>
                </div>
              </div>
            </Card>
          </section>

          <Card padding="md" className="space-y-3">
            <h3 className="text-sm font-semibold text-[var(--text)]">
              Coverage by post ({stats.coverage_by_post.length})
            </h3>
            {stats.coverage_by_post.length === 0 ? (
              <p className="text-sm text-[var(--text-muted)]">
                No shifts loaded yet.
              </p>
            ) : (
              <div className="divide-y divide-[var(--border)] overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)]">
                {stats.coverage_by_post.map((post) => (
                  <div
                    key={post.post_key}
                    className="flex flex-col gap-2 bg-[var(--surface)] p-3.5 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-[var(--text)]">
                        {post.post_name}
                      </p>
                      <p className="text-xs text-[var(--text-muted)]">
                        {post.covered_shifts}/{post.total_shifts} shifts covered
                        {post.understaffed_live_shifts > 0
                          ? ` · ${post.understaffed_live_shifts} understaffed live`
                          : ""}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-3 text-xs tabular-nums">
                      <span className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-1 font-medium text-[var(--text)]">
                        Active {post.active_count}/{post.min_required} min (max {post.max_capacity})
                      </span>
                      <span className="font-semibold text-[var(--success-fg)]">
                        {formatHours(post.worked_hours)}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
