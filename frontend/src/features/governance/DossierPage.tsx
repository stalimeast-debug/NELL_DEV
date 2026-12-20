import { useCallback, useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  ArrowLeft,
  Award,
  BookOpen,
  Calendar,
  FileBadge2,
  Mail,
  Phone,
  RefreshCw,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import { getVolunteerDossier } from "../../shared/api/endpoints";
import { useAuth } from "../../shared/auth/AuthContext";
import type {
  ExperienceTier,
  VolunteerDossier,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { MetricCard } from "../../shared/ui/MetricCard";
import { PageContainer } from "../../shared/ui/PageContainer";
import { PageHeader } from "../../shared/ui/PageHeader";
import {
  SocialLinksRow,
  countSafeSocialLinks,
} from "../../shared/ui/SocialLinksRow";
import { StatusBadge } from "../../shared/ui/StatusBadge";
import { formatHours } from "../../shared/utils/format";

const TIER_LABELS: Record<ExperienceTier, string> = {
  newcomer: "Newcomer",
  active: "Active Volunteer",
  mentor: "Mentor",
};

const TIER_TONES: Record<ExperienceTier, "neutral" | "info" | "ok"> = {
  newcomer: "neutral",
  active: "info",
  mentor: "ok",
};

function formatDate(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString();
}

export function DossierPage() {
  const { volunteerId = "me" } = useParams<{ volunteerId: string }>();
  const [searchParams] = useSearchParams();
  const queryEventId = searchParams.get("event_id") || undefined;
  const { user } = useAuth();

  const [dossier, setDossier] = useState<VolunteerDossier | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      else setRefreshing(true);
      setError(null);
      try {
        const res = await getVolunteerDossier(
          volunteerId,
          queryEventId ? { event_id: queryEventId } : undefined
        );
        setDossier(res);
      } catch (err) {
        setError(err);
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [volunteerId, queryEventId]
  );

  useEffect(() => {
    void load();
  }, [load]);

  const isOwnVolunteerDossier =
    user?.role === "volunteer" &&
    (volunteerId === "me" ||
      (dossier !== null && dossier.volunteer_id === user.volunteer_id));

  if (loading) return <LoadingState label="Loading volunteer dossier..." />;

  const orgContext =
    dossier?.scope === "organizer" ? dossier.organizer_event_context : undefined;

  return (
    <PageContainer className="animate-ui-in space-y-5 py-6 sm:py-8">
      <PageHeader
        title={dossier ? dossier.display_name : "Volunteer Dossier"}
        subtitle={
          dossier
            ? "Cross-event participation summary with neutral experience tiers."
            : "View verified volunteer experience and opted-in training badges."
        }
        actions={
          <>
            <Link
              to={user?.role === "volunteer" ? "/my-schedule" : "/schedule"}
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              <span>Back</span>
            </Link>
            <Button
              variant="secondary"
              size="sm"
              loading={refreshing}
              leftIcon={<RefreshCw className="h-4 w-4" aria-hidden="true" />}
              onClick={() => void load(true)}
            >
              Refresh
            </Button>
          </>
        }
      />

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load()}
      />

      {dossier && (
        <>
          <Card padding="md" className="space-y-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-center gap-3">
                <div
                  className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                  aria-hidden="true"
                >
                  {dossier.avatar_url ? (
                    <img
                      src={dossier.avatar_url}
                      alt=""
                      className="h-12 w-12 rounded-full object-cover"
                    />
                  ) : (
                    <UserRound className="h-6 w-6" />
                  )}
                </div>
                <div className="min-w-0">
                  <h2 className="truncate text-lg font-bold text-[var(--text)]">
                    {dossier.display_name}
                  </h2>
                  <p className="font-mono text-xs text-[var(--text-muted)]">
                    {dossier.volunteer_id}
                    {dossier.account_id ? " · Linked account" : " · Guest entry"}
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge
                  tone={TIER_TONES[dossier.experience_tier]}
                  icon={<Award className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />}
                >
                  {TIER_LABELS[dossier.experience_tier]}
                </StatusBadge>
                <StatusBadge
                  tone="neutral"
                  icon={<ShieldCheck className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />}
                >
                  {dossier.scope === "organizer"
                    ? "Organizer Event View"
                    : "Peer View"}
                </StatusBadge>
              </div>
            </div>

            {dossier.skills && dossier.skills.length > 0 && (
              <div className="space-y-2 border-t border-[var(--border)] pt-3">
                <p className="text-xs font-semibold text-[var(--text-muted)]">
                  Declared Skills
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {dossier.skills.map((skill) => (
                    <span
                      key={skill}
                      className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-1 text-xs font-medium text-[var(--text)]"
                    >
                      {skill}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {isOwnVolunteerDossier && (
              <div className="flex flex-wrap items-center gap-2 border-t border-[var(--border)] pt-3">
                <Link
                  to="/certificate"
                  className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--radius-md)] bg-[var(--accent)] px-4 text-sm font-semibold text-[var(--accent-fg)] transition-colors hover:bg-[var(--accent-hover)]"
                >
                  <FileBadge2 className="h-4 w-4" aria-hidden="true" />
                  <span>Hours Certificate</span>
                </Link>
                <Link
                  to="/my-schedule"
                  className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-4 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]"
                >
                  <Calendar className="h-4 w-4" aria-hidden="true" />
                  <span>My Shifts</span>
                </Link>
              </div>
            )}
          </Card>

          {dossier.social_links &&
            countSafeSocialLinks(dossier.social_links) > 0 && (
              <Card padding="md" className="space-y-2.5">
                <div className="flex items-center gap-2">
                  <ShieldCheck
                    className="h-4 w-4 text-[var(--accent)]"
                    aria-hidden="true"
                  />
                  <h2 className="text-base font-bold text-[var(--text)]">
                    Social Links (Private)
                  </h2>
                </div>
                <SocialLinksRow links={dossier.social_links} />
              </Card>
            )}

          <section
            aria-label="Verified experience summary"
            className="grid grid-cols-1 gap-3 sm:grid-cols-3"
          >
            <MetricCard
              label="Verified hours"
              value={formatHours(dossier.total_verified_hours)}
              tone="success"
            />
            <MetricCard
              label="Events participated"
              value={dossier.events_count}
              tone="info"
            />
            <MetricCard
              label="Completed shifts"
              value={dossier.completed_shifts_count}
            />
          </section>

          <Card padding="md" className="space-y-3">
            <div className="flex items-center gap-2">
              <BookOpen
                className="h-4 w-4 text-[var(--accent)]"
                aria-hidden="true"
              />
              <h2 className="text-base font-bold text-[var(--text)]">
                Completed Trainings (Opted-in)
              </h2>
            </div>

            {dossier.opted_in_trainings.length === 0 ? (
              <p className="text-sm text-[var(--text-muted)]">
                No training badges are publicly shared on this dossier.
                Training completion is voluntary and private by default.
              </p>
            ) : (
              <div className="grid gap-2.5 sm:grid-cols-2">
                {dossier.opted_in_trainings.map((badge) => (
                  <Link
                    key={badge.training_id}
                    to={`/trainings/${encodeURIComponent(badge.training_id)}`}
                    className="flex min-h-[44px] flex-col justify-center rounded-[var(--radius-md)] border border-[var(--success-border)] bg-[var(--success-bg)] p-3 transition-colors hover:brightness-95"
                  >
                    <p className="text-sm font-semibold text-[var(--text)]">
                      {badge.title}
                    </p>
                    <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                      {badge.category} · Completed{" "}
                      {formatDate(badge.completed_at)}
                    </p>
                  </Link>
                ))}
              </div>
            )}
          </Card>

          {/* Strictly gated organizer-only event context */}
          {orgContext && (
            <Card padding="md" variant="operate" className="space-y-4">
              <div>
                <h2 className="text-base font-bold text-[var(--text)]">
                  Organizer Event Context ({orgContext.event_id})
                </h2>
                <p className="text-xs text-[var(--text-muted)]">
                  Visible strictly to organizers assigned to this event. Foreign
                  event notes are excluded.
                </p>
              </div>

              {orgContext.preferred_post && (
                <p className="text-sm text-[var(--text)]">
                  <span className="text-[var(--text-muted)]">
                    Preferred post:
                  </span>{" "}
                  <strong>{orgContext.preferred_post}</strong>
                </p>
              )}

              {orgContext.pii && (
                <div className="rounded-[var(--radius-md)] border border-[var(--info-border)] bg-[var(--info-bg)] p-3.5 text-sm">
                  <p className="text-xs font-semibold text-[var(--info-fg)]">
                    Contact information (Organizer only)
                  </p>
                  <dl className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <div>
                      <dt className="text-xs text-[var(--text-muted)]">Email</dt>
                      <dd className="flex items-center gap-1.5 break-all font-medium text-[var(--text)]">
                        <Mail className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span>{orgContext.pii.email ?? "Not provided"}</span>
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs text-[var(--text-muted)]">Phone</dt>
                      <dd className="flex items-center gap-1.5 font-medium text-[var(--text)]">
                        <Phone className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span>{orgContext.pii.phone ?? "Not provided"}</span>
                      </dd>
                    </div>
                    <div>
                      <dt className="text-xs text-[var(--text-muted)]">Age</dt>
                      <dd className="font-medium text-[var(--text)]">
                        {orgContext.pii.age ?? "Not provided"}
                      </dd>
                    </div>
                    {orgContext.pii.all_emails.length > 1 && (
                      <div>
                        <dt className="text-xs text-[var(--text-muted)]">
                          All emails
                        </dt>
                        <dd className="break-all font-medium text-[var(--text)]">
                          {orgContext.pii.all_emails.join(", ")}
                        </dd>
                      </div>
                    )}
                  </dl>
                </div>
              )}

              <div className="space-y-1.5">
                <h3 className="text-xs font-semibold text-[var(--text-muted)]">
                  Event notes
                </h3>
                {orgContext.notes.length === 0 ? (
                  <p className="text-sm text-[var(--text-muted)]">
                    No notes recorded for this event.
                  </p>
                ) : (
                  <ul className="list-disc space-y-1 pl-5 text-sm text-[var(--text)]">
                    {orgContext.notes.map((note, idx) => (
                      <li key={idx}>{note}</li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="space-y-2">
                <h3 className="text-xs font-semibold text-[var(--text-muted)]">
                  Shifts in this event ({orgContext.shifts_in_event.length})
                </h3>
                {orgContext.shifts_in_event.length === 0 ? (
                  <p className="text-sm text-[var(--text-muted)]">
                    No shifts assigned in this event.
                  </p>
                ) : (
                  <div className="divide-y divide-[var(--border)] overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)]">
                    {orgContext.shifts_in_event.map((shift) => (
                      <div
                        key={shift.shift_id}
                        className="flex flex-wrap items-center justify-between gap-2 bg-[var(--surface)] px-3.5 py-2.5 text-sm"
                      >
                        <div className="min-w-0">
                          <p className="font-semibold text-[var(--text)]">
                            {shift.shift_id} · {shift.post_name}
                          </p>
                          <p className="text-xs tabular-nums text-[var(--text-muted)]">
                            {shift.day} · {shift.start_time}–{shift.end_time}
                          </p>
                        </div>
                        <div className="flex items-center gap-2 text-xs">
                          <span className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-0.5 font-medium text-[var(--text)]">
                            {shift.checkin_status}
                          </span>
                          <span className="font-semibold tabular-nums text-[var(--text)]">
                            {formatHours(shift.worked_hours)}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </Card>
          )}
        </>
      )}
    </PageContainer>
  );
}
