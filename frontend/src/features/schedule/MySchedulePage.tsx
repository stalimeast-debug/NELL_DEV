import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import QRCode from "qrcode";
import {
  Award,
  Calendar,
  Clock,
  Download,
  QrCode,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { getMySchedule } from "../../shared/api/endpoints";
import type {
  CheckinStatus,
  DayCode,
  MyScheduleResponse,
  MyScheduleShift,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card, type CardAccent } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Mascot } from "../../shared/ui/Mascot";
import { MetricCard } from "../../shared/ui/MetricCard";
import { PageHeader } from "../../shared/ui/PageHeader";
import { StatusBadge } from "../../shared/ui/StatusBadge";
import { useToast } from "../../shared/ui/ToastProvider";
import { formatHours, formatTime } from "../../shared/utils/format";
import { encodeVolunteerQr } from "../../shared/utils/qrPayload";

function shiftAccent(status: CheckinStatus): CardAccent {
  switch (status) {
    case "present":
      return "success";
    case "late":
      return "warning";
    case "absent":
      return "danger";
    case "pending":
      return "neutral";
  }
}

function getImpactBadge(workedHours: number): {
  title: string;
  subtitle: string;
} {
  if (workedHours >= 8) {
    return {
      title: "Event Hero Bee",
      subtitle: "8+ hours logged — leading the hive!",
    };
  }
  if (workedHours >= 4) {
    return {
      title: "Busy Bee",
      subtitle: "4+ hours logged — awesome impact!",
    };
  }
  if (workedHours > 0) {
    return {
      title: "Active Helper",
      subtitle: "First hours logged — keep it up!",
    };
  }
  return {
    title: "Ready to Help",
    subtitle: "Show your pass at check-in to start logging hours.",
  };
}

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("Could not load image"));
    img.src = src;
  });
}

export function MySchedulePage() {
  const toast = useToast();

  const [data, setData] = useState<MyScheduleResponse | null>(null);
  const [qrDataUrl, setQrDataUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [savingPass, setSavingPass] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [selectedDay, setSelectedDay] = useState<DayCode | "">("");

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    else setRefreshing(true);
    setError(null);
    try {
      const res = await getMySchedule();
      setData(res);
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

  const qrPayload = useMemo(
    () => (data ? encodeVolunteerQr(data.volunteer_id) : ""),
    [data]
  );

  useEffect(() => {
    if (!qrPayload) {
      setQrDataUrl(null);
      return;
    }
    let active = true;
    QRCode.toDataURL(qrPayload, {
      width: 260,
      margin: 2,
      color: { dark: "#0f3d36", light: "#ffffff" },
    })
      .then((url) => {
        if (active) setQrDataUrl(url);
      })
      .catch(() => {
        if (active) setQrDataUrl(null);
      });
    return () => {
      active = false;
    };
  }, [qrPayload]);

  const handleSavePassPng = async () => {
    if (!data || !qrDataUrl) return;
    setSavingPass(true);
    try {
      const canvas = document.createElement("canvas");
      canvas.width = 640;
      canvas.height = 840;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      // Background card
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      // Header band
      ctx.fillStyle = "#0f3d36";
      ctx.fillRect(0, 0, canvas.width, 112);

      ctx.fillStyle = "#ffffff";
      ctx.font = "700 22px system-ui, sans-serif";
      ctx.fillText("VOLUNTEER CHECK-IN PASS", 36, 66);

      ctx.fillStyle = "#e7f3f0";
      ctx.font = "600 18px monospace";
      ctx.textAlign = "right";
      ctx.fillText(data.volunteer_id, 604, 65);
      ctx.textAlign = "left";

      // Bee mascot emblem (best-effort)
      try {
        const beeImg = await loadImage("/mascot/mascot-welcome.jpg");
        ctx.drawImage(beeImg, 250, 134, 140, 140);
      } catch {
        // Proceed cleanly even if mascot image fails to draw.
      }

      // Volunteer name & shift count (strictly no PII)
      ctx.textAlign = "center";
      ctx.fillStyle = "#161817";
      ctx.font = "700 32px system-ui, sans-serif";
      ctx.fillText(data.full_name, 320, 320);

      ctx.fillStyle = "#525754";
      ctx.font = "500 18px system-ui, sans-serif";
      ctx.fillText(
        `${data.shifts.length} shifts · ${formatHours(
          data.total_worked_hours
        )} worked / ${formatHours(data.total_planned_hours)} planned`,
        320,
        356
      );

      // Dashed divider
      ctx.strokeStyle = "#cfccc1";
      ctx.lineWidth = 2;
      ctx.setLineDash([8, 8]);
      ctx.beginPath();
      ctx.moveTo(48, 392);
      ctx.lineTo(592, 392);
      ctx.stroke();
      ctx.setLineDash([]);

      // QR Code
      const qrImg = await loadImage(qrDataUrl);
      ctx.drawImage(qrImg, 190, 424, 260, 260);

      // Payload text & privacy footer
      ctx.fillStyle = "#0f3d36";
      ctx.font = "600 22px monospace";
      ctx.fillText(qrPayload, 320, 728);

      ctx.fillStyle = "#747a76";
      ctx.font = "500 15px system-ui, sans-serif";
      ctx.fillText(
        "ID-only pass · Present at shift check-in · Contains no personal contact data",
        320,
        782
      );

      // Border frame
      ctx.strokeStyle = "#e4e2da";
      ctx.lineWidth = 4;
      ctx.strokeRect(2, 2, canvas.width - 4, canvas.height - 4);

      const url = canvas.toDataURL("image/png");
      const link = document.createElement("a");
      link.href = url;
      link.download = `volunteer-pass-${data.volunteer_id}.png`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      toast.success(`Saved volunteer-pass-${data.volunteer_id}.png for offline check-in.`);
    } catch {
      toast.error("Could not generate pass image. Please try again.");
    } finally {
      setSavingPass(false);
    }
  };

  const { days, nextUpcoming } = useMemo(() => {
    const dayMap = new Map<DayCode, string>();
    let upcoming: MyScheduleShift | null = null;
    for (const shift of data?.shifts ?? []) {
      if (!dayMap.has(shift.day)) dayMap.set(shift.day, shift.day_label);
      if (!upcoming && shift.checkin_status === "pending") {
        upcoming = shift;
      }
    }
    return {
      days: Array.from(dayMap.entries()).map(([code, label]) => ({
        code,
        label,
      })),
      nextUpcoming: upcoming,
    };
  }, [data]);

  const groupedShifts = useMemo(() => {
    const list = (data?.shifts ?? []).filter(
      (s) => !selectedDay || s.day === selectedDay
    );
    const groups: Array<{
      day: DayCode;
      dayLabel: string;
      shifts: MyScheduleShift[];
    }> = [];
    const map = new Map<DayCode, number>();

    for (const shift of list) {
      const idx = map.get(shift.day);
      if (idx !== undefined) {
        groups[idx].shifts.push(shift);
      } else {
        map.set(shift.day, groups.length);
        groups.push({
          day: shift.day,
          dayLabel: shift.day_label,
          shifts: [shift],
        });
      }
    }
    return groups;
  }, [data, selectedDay]);

  if (loading) return <LoadingState label="Loading your shifts..." />;

  const hoursPct =
    data && data.total_planned_hours > 0
      ? Math.min(
          100,
          Math.round((data.total_worked_hours / data.total_planned_hours) * 100)
        )
      : 0;
  const impact = getImpactBadge(data?.total_worked_hours ?? 0);

  return (
    <div className="animate-ui-in space-y-5">
      <PageHeader
        title="My Shifts"
        subtitle={
          data
            ? `Personal schedule and event pass for ${data.full_name}`
            : "Your assigned event shifts and check-in pass."
        }
        actions={
          <Button
            variant="secondary"
            size="sm"
            loading={refreshing}
            leftIcon={<RefreshCw className="h-4 w-4" aria-hidden="true" />}
            onClick={() => void load(true)}
          >
            Refresh
          </Button>
        }
      />

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load()}
      />

      {/* Upcoming shift notification banner */}
      {nextUpcoming && (
        <div
          role="status"
          className="flex items-start gap-3 rounded-[var(--radius-lg)] border border-[var(--accent-border)] bg-[var(--accent-soft)] p-4"
        >
          <Clock
            className="mt-0.5 h-5 w-5 shrink-0 text-[var(--accent)]"
            aria-hidden="true"
          />
          <div className="min-w-0 text-sm">
            <p className="font-bold text-[var(--text)]">
              Next upcoming shift: {nextUpcoming.id} · {nextUpcoming.post_name}
            </p>
            <p className="mt-0.5 text-[var(--text-muted)]">
              {nextUpcoming.day_label} ·{" "}
              <span className="font-mono font-medium text-[var(--text)]">
                {nextUpcoming.start_time}–{nextUpcoming.end_time}
              </span>{" "}
              ({formatHours(nextUpcoming.duration_hours)}) · Present your
              Volunteer Pass below at check-in.
            </p>
          </div>
        </div>
      )}

      {/* Volunteer Pass Badge + Hours Summary & Impact Milestone */}
      {data && (
        <div className="grid gap-4 md:grid-cols-12">
          {/* Festival / Event Volunteer Pass */}
          <Card
            padding="none"
            className="overflow-hidden md:order-2 md:col-span-5"
          >
            <div className="flex items-center justify-between bg-[var(--accent)] px-4 py-3 text-[var(--accent-fg)]">
              <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider">
                <QrCode className="h-4 w-4" aria-hidden="true" />
                <span>Volunteer Check-in Pass</span>
              </div>
              <span className="rounded bg-white/15 px-2 py-0.5 font-mono text-xs font-semibold">
                {data.volunteer_id}
              </span>
            </div>

            <div className="space-y-4 p-5 text-center">
              <div className="flex flex-col items-center gap-2">
                <Mascot
                  pose={data.total_worked_hours > 0 ? "success" : "welcome"}
                  size="sm"
                  interactive
                  tips={[
                    `${impact.title}: ${impact.subtitle}`,
                    "Save your pass PNG for instant offline check-in!",
                    "Thank you for volunteering with us!",
                  ]}
                />
                <div>
                  <p className="text-lg font-bold tracking-tight text-[var(--text)]">
                    {data.full_name}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">
                    {data.shifts.length} assigned shift
                    {data.shifts.length === 1 ? "" : "s"} ·{" "}
                    {formatHours(data.total_worked_hours)} logged
                  </p>
                </div>
              </div>

              <div className="border-t border-dashed border-[var(--border-strong)] pt-4">
                {qrDataUrl ? (
                  <img
                    src={qrDataUrl}
                    alt={`Check-in QR pass for ${data.full_name}`}
                    width={184}
                    height={184}
                    className="mx-auto rounded-[var(--radius-md)] border border-[var(--border)] bg-white p-2"
                  />
                ) : (
                  <div className="mx-auto flex h-[184px] w-[184px] items-center justify-center rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] text-xs text-[var(--text-muted)]">
                    Generating QR...
                  </div>
                )}
              </div>

              <div className="space-y-2.5">
                <p className="inline-block rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] px-3 py-1 font-mono text-xs font-semibold text-[var(--text)]">
                  {qrPayload}
                </p>

                <Button
                  variant="secondary"
                  size="sm"
                  fullWidth
                  loading={savingPass}
                  disabled={!qrDataUrl}
                  leftIcon={<Download className="h-4 w-4" aria-hidden="true" />}
                  onClick={() => void handleSavePassPng()}
                >
                  Save Pass PNG
                </Button>

                <p className="flex items-center justify-center gap-1 text-[11px] text-[var(--text-subtle)]">
                  <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>ID-only QR pass · No personal contact data</span>
                </p>
              </div>
            </div>
          </Card>

          {/* Hours Summary & Bee Impact Milestone Column */}
          <div className="space-y-3 md:order-1 md:col-span-7">
            <div className="grid grid-cols-2 gap-3">
              <MetricCard
                label="Worked hours"
                value={formatHours(data.total_worked_hours)}
                tone="success"
                footer={
                  <div className="space-y-1">
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]">
                      <div
                        className="h-full rounded-full bg-[var(--success)] transition-all"
                        style={{ width: `${hoursPct}%` }}
                      />
                    </div>
                    <p className="text-[11px] font-medium tabular-nums text-[var(--text-subtle)]">
                      {hoursPct}% completed
                    </p>
                  </div>
                }
              />
              <MetricCard
                label="Planned hours"
                value={formatHours(data.total_planned_hours)}
                hint={`${data.shifts.length} assigned shift${
                  data.shifts.length === 1 ? "" : "s"
                }`}
              />
            </div>

            <Card
              padding="md"
              accent="success"
              className="flex items-center gap-3.5"
            >
              <div
                className="flex h-11 w-11 shrink-0 items-center justify-center rounded-[var(--radius-md)] border border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning)]"
                aria-hidden="true"
              >
                <Award className="h-5 w-5" />
              </div>
              <div className="min-w-0">
                <p className="text-xs font-bold uppercase tracking-wider text-[var(--text-subtle)]">
                  Volunteer Impact Rank
                </p>
                <p className="text-base font-bold text-[var(--text)]">
                  {impact.title}
                </p>
                <p className="text-xs text-[var(--text-muted)]">
                  {impact.subtitle}
                </p>
              </div>
            </Card>
          </div>
        </div>
      )}

      {/* Day filter pills */}
      {days.length > 1 && (
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setSelectedDay("")}
            className={`min-h-[44px] rounded-[var(--radius-md)] border px-3.5 text-sm font-semibold transition-colors ${
              selectedDay === ""
                ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]"
            }`}
          >
            All days
          </button>
          {days.map((d) => (
            <button
              key={d.code}
              type="button"
              onClick={() => setSelectedDay(d.code)}
              className={`min-h-[44px] rounded-[var(--radius-md)] border px-3.5 text-sm font-semibold transition-colors ${
                selectedDay === d.code
                  ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                  : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]"
              }`}
            >
              {d.label}
            </button>
          ))}
        </div>
      )}

      {/* Shift Timeline */}
      {data && data.shifts.length === 0 ? (
        <EmptyState
          icon={<Calendar className="h-5 w-5" />}
          title="No shifts assigned yet"
          description="Once an organizer assigns you to shifts, they will show up here with your worked hours."
          action={
            <Link
              to="/schedule"
              className="inline-flex min-h-[44px] items-center rounded-[var(--radius-md)] bg-[var(--accent)] px-4 text-sm font-semibold text-[var(--accent-fg)]"
            >
              View Public Schedule
            </Link>
          }
        />
      ) : (
        <div className="space-y-6">
          {groupedShifts.map((group) => (
            <section key={group.day} className="space-y-3">
              <div className="flex items-center gap-3">
                <h2 className="shrink-0 text-xs font-bold uppercase tracking-wider text-[var(--text-subtle)]">
                  {group.dayLabel} · {group.shifts.length} shift
                  {group.shifts.length === 1 ? "" : "s"}
                </h2>
                <div
                  className="h-px flex-1 bg-[var(--border)]"
                  aria-hidden="true"
                />
              </div>

              <div className="space-y-3">
                {group.shifts.map((shift) => {
                  const checkedAt = formatTime(shift.checked_in_at);
                  return (
                    <Card
                      key={shift.id}
                      padding="md"
                      accent={shiftAccent(shift.checkin_status)}
                    >
                      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="rounded-[var(--radius-sm)] bg-[var(--accent)] px-2 py-0.5 font-mono text-xs font-semibold tabular-nums text-[var(--accent-fg)]">
                              {shift.start_time}–{shift.end_time}
                            </span>
                            <span className="font-mono text-xs font-semibold text-[var(--text-subtle)]">
                              {shift.id}
                            </span>
                            <span className="text-xs text-[var(--text-muted)]">
                              {formatHours(shift.duration_hours)} planned
                            </span>
                          </div>

                          <h3 className="mt-1.5 text-base font-bold text-[var(--text)]">
                            {shift.post_name}
                          </h3>

                          {(checkedAt || shift.late_minutes > 0) && (
                            <p className="mt-1 text-xs tabular-nums text-[var(--text-muted)]">
                              {checkedAt ? `Checked in at ${checkedAt}` : ""}
                              {checkedAt && shift.late_minutes > 0 ? " · " : ""}
                              {shift.late_minutes > 0
                                ? `Late by ${shift.late_minutes} min`
                                : ""}
                            </p>
                          )}
                        </div>

                        <div className="flex items-center justify-between gap-2 border-t border-[var(--border)] pt-2.5 sm:flex-col sm:items-end sm:border-t-0 sm:pt-0">
                          <StatusBadge status={shift.checkin_status} />
                          <span className="text-sm font-bold tabular-nums text-[var(--text)]">
                            {formatHours(shift.worked_hours)} worked
                          </span>
                        </div>
                      </div>
                    </Card>
                  );
                })}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
