import { AlertTriangle, CheckCircle2 } from "lucide-react";
import type {
  AvailabilityStatus,
  ImportReport,
  ImportShiftsReport,
} from "../../shared/types/api";
import { Card } from "../../shared/ui/Card";
import { Mascot } from "../../shared/ui/Mascot";
import { StatusBadge } from "../../shared/ui/StatusBadge";

export interface ImportReportCardProps {
  shiftsReport: ImportShiftsReport | null;
  volunteersReport: ImportReport | null;
}

function WarningsBox({ warnings }: { warnings: string[] }) {
  if (warnings.length === 0) {
    return (
      <p className="text-xs text-[var(--text-muted)]">
        No formatting warnings detected.
      </p>
    );
  }

  return (
    <div className="rounded-[var(--radius-md)] border border-[var(--warning-border)] bg-[var(--warning-bg)] p-3 text-[var(--warning-fg)]">
      <div className="flex items-center gap-1.5 text-xs font-semibold">
        <AlertTriangle className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
        <span>Warnings ({warnings.length})</span>
      </div>
      <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-[var(--text)]">
        {warnings.map((warning, idx) => (
          <li key={idx} className="break-words">
            {warning}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ImportReportCard({
  shiftsReport,
  volunteersReport,
}: ImportReportCardProps) {
  if (!shiftsReport && !volunteersReport) return null;

  return (
    <section aria-label="Import validation reports" className="space-y-4">
      {shiftsReport && (
        <Card padding="md" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <CheckCircle2
                className="h-5 w-5 text-[var(--success-fg)]"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <h3 className="text-base font-semibold text-[var(--text)]">
                Shifts CSV report
              </h3>
            </div>
            <span className="rounded-full border border-[var(--success-border)] bg-[var(--success-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--success-fg)]">
              {shiftsReport.shifts_count} shifts detected
            </span>
          </div>

          {shiftsReport.event_days.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 text-sm">
              <span className="text-xs font-medium text-[var(--text-muted)]">
                Event days:
              </span>
              {shiftsReport.event_days.map((day) => (
                <span
                  key={day}
                  className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] px-2 py-0.5 text-xs font-medium text-[var(--text)]"
                >
                  {day}
                </span>
              ))}
            </div>
          )}

          <WarningsBox warnings={shiftsReport.warnings} />
        </Card>
      )}

      {volunteersReport && (
        <Card padding="md" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <Mascot pose="success" size="sm" />
              <div>
                <div className="flex items-center gap-2">
                  <CheckCircle2
                    className="h-5 w-5 text-[var(--success-fg)]"
                    strokeWidth={1.75}
                    aria-hidden="true"
                  />
                  <h3 className="text-base font-semibold text-[var(--text)]">
                    Volunteers CSV report
                  </h3>
                </div>
                <p className="mt-0.5 text-xs font-medium text-[var(--text-muted)]">
                  {volunteersReport.raw_volunteer_rows} raw rows →{" "}
                  <strong className="text-[var(--text)]">
                    {volunteersReport.unique_volunteers} unique volunteers
                  </strong>
                </p>
              </div>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
            <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3">
              <p className="text-xs text-[var(--text-muted)]">Raw rows</p>
              <p className="mt-0.5 text-xl font-semibold text-[var(--text)]">
                {volunteersReport.raw_volunteer_rows}
              </p>
            </div>
            <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3">
              <p className="text-xs text-[var(--text-muted)]">Unique</p>
              <p className="mt-0.5 text-xl font-semibold text-[var(--success-fg)]">
                {volunteersReport.unique_volunteers}
              </p>
            </div>
            <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3">
              <p className="text-xs text-[var(--text-muted)]">Merged groups</p>
              <p className="mt-0.5 text-xl font-semibold text-[var(--text)]">
                {volunteersReport.merged_duplicate_groups}
              </p>
            </div>
            <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3">
              <p className="text-xs text-[var(--text-muted)]">Duplicates removed</p>
              <p className="mt-0.5 text-xl font-semibold text-[var(--text)]">
                {volunteersReport.duplicate_rows_removed}
              </p>
            </div>
          </div>

          <div className="space-y-2">
            <p className="text-xs font-semibold text-[var(--text-muted)]">
              Availability breakdown
            </p>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {(
                [
                  ["valid", volunteersReport.availability_breakdown.valid],
                  ["unknown", volunteersReport.availability_breakdown.unknown],
                  [
                    "out_of_event",
                    volunteersReport.availability_breakdown.out_of_event,
                  ],
                  ["empty", volunteersReport.availability_breakdown.empty],
                ] as Array<[AvailabilityStatus, number]>
              ).map(([status, count]) => (
                <div
                  key={status}
                  className="flex items-center justify-between gap-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)] px-3 py-2"
                >
                  <StatusBadge status={status} />
                  <span className="text-sm font-semibold text-[var(--text)]">
                    {count}
                  </span>
                </div>
              ))}
            </div>
          </div>

          <WarningsBox warnings={volunteersReport.warnings} />
        </Card>
      )}
    </section>
  );
}
