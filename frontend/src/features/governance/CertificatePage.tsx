import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowLeft,
  Award,
  BookOpen,
  Printer,
  ShieldCheck,
} from "lucide-react";
import { getMyCertificate } from "../../shared/api/endpoints";
import type {
  ExperienceTier,
  VolunteerCertificate,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { MetricCard } from "../../shared/ui/MetricCard";
import { PageContainer } from "../../shared/ui/PageContainer";
import { PageHeader } from "../../shared/ui/PageHeader";
import { StatusBadge } from "../../shared/ui/StatusBadge";
import { formatHours } from "../../shared/utils/format";

const TIER_LABELS: Record<ExperienceTier, string> = {
  newcomer: "Newcomer",
  active: "Active Volunteer",
  mentor: "Mentor",
};

function formatDate(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString();
}

export function CertificatePage() {
  const [cert, setCert] = useState<VolunteerCertificate | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getMyCertificate();
      setCert(res);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading) return <LoadingState label="Generating hours certificate..." />;

  return (
    <PageContainer className="animate-ui-in space-y-5 py-6 sm:py-8">
      <PageHeader
        title="Verified Hours Certificate"
        subtitle="Printable summary of your verified volunteer participation."
        actions={
          <>
            <Link
              to="/dossier/me"
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              <span>Back to Dossier</span>
            </Link>
            <Button
              variant="primary"
              disabled={!cert}
              leftIcon={<Printer className="h-4 w-4" aria-hidden="true" />}
              onClick={() => window.print()}
            >
              Print / Save PDF
            </Button>
          </>
        }
      />

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load()}
      />

      {cert && (
        <Card padding="lg" variant="ticket" className="print-break-avoid space-y-6">
          <div className="text-center">
            <div
              className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
              aria-hidden="true"
            >
              <Award className="h-6 w-6" strokeWidth={1.75} />
            </div>
            <p className="text-xs font-semibold text-[var(--text-muted)]">
              Certificate of Verified Volunteer Service
            </p>
            <h2 className="mt-2 font-display text-3xl font-semibold tracking-tight text-[var(--text)] sm:text-4xl">
              {cert.volunteer_name}
            </h2>
            <div className="mt-3 flex flex-wrap items-center justify-center gap-2 text-xs">
              <StatusBadge tone="ok">{TIER_LABELS[cert.experience_tier]}</StatusBadge>
              <span className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-3 py-0.5 font-mono text-[var(--text-muted)]">
                ID: {cert.certificate_id}
              </span>
              <span className="text-[var(--text-muted)]">
                Issued {formatDate(cert.generated_at)}
              </span>
            </div>
          </div>

          <div className="ticket-divider" aria-hidden="true" />

          <section
            aria-label="Certificate totals"
            className="grid grid-cols-1 gap-3 sm:grid-cols-3"
          >
            <MetricCard
              label="Total verified hours"
              value={formatHours(cert.total_verified_hours)}
              tone="success"
            />
            <MetricCard
              label="Events supported"
              value={cert.events_count}
              tone="info"
            />
            <MetricCard
              label="Shifts completed"
              value={cert.completed_shifts_count}
            />
          </section>

          <section className="space-y-2.5">
            <h3 className="text-xs font-semibold text-[var(--text-muted)]">
              Event Breakdown ({cert.events.length})
            </h3>
            {cert.events.length === 0 ? (
              <p className="rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] p-3.5 text-sm text-[var(--text-muted)]">
                No verified event hours recorded yet.
              </p>
            ) : (
              <div className="divide-y divide-[var(--border)] overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)]">
                {cert.events.map((ev) => (
                  <div
                    key={ev.event_id}
                    className="print-break-avoid flex flex-col gap-1 bg-[var(--surface)] px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="min-w-0">
                      <p className="font-semibold text-[var(--text)]">
                        {ev.event_title}
                      </p>
                      <p className="text-xs text-[var(--text-muted)]">
                        {ev.start_date || ev.end_date
                          ? `${ev.start_date ?? ""}${
                              ev.start_date &&
                              ev.end_date &&
                              ev.start_date !== ev.end_date
                                ? ` – ${ev.end_date}`
                                : ""
                            }`
                          : ev.event_id}
                      </p>
                    </div>
                    <div className="flex items-center gap-3 text-sm tabular-nums">
                      <span className="text-xs text-[var(--text-muted)]">
                        {ev.shifts_completed} shift
                        {ev.shifts_completed === 1 ? "" : "s"}
                      </span>
                      <span className="font-bold text-[var(--text)]">
                        {formatHours(ev.verified_hours)}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {cert.opted_in_trainings.length > 0 && (
            <section className="space-y-2.5">
              <h3 className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-muted)]">
                <BookOpen className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
                <span>Opted-in Completed Trainings</span>
              </h3>
              <ul className="space-y-1.5">
                {cert.opted_in_trainings.map((t) => (
                  <li
                    key={t.training_id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] px-3.5 py-2 text-sm"
                  >
                    <span className="font-medium text-[var(--text)]">
                      {t.title}
                    </span>
                    <span className="text-xs text-[var(--text-muted)]">
                      {formatDate(t.completed_at)}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <div className="flex items-center justify-center gap-1.5 border-t border-[var(--border)] pt-4 text-center text-xs text-[var(--text-muted)]">
            <ShieldCheck className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
            <span>
              Contains zero third-party personal data. Use Print / Save PDF to
              export this certificate.
            </span>
          </div>
        </Card>
      )}
    </PageContainer>
  );
}
