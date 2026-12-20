import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  Compass,
  MapPin,
  Pencil,
  ShieldCheck,
} from "lucide-react";
import { getStaffProfile } from "../../shared/api/endpoints";
import { useAuth } from "../../shared/auth/AuthContext";
import type { StaffProfile } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { PageHeader } from "../../shared/ui/PageHeader";
import { EditMyProfileModal, isSafeAvatarUrl } from "./EditMyProfileModal";

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "ST";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
}

export function StaffProfilePage() {
  const { accountId = "" } = useParams<{ accountId: string }>();
  const { user } = useAuth();
  const navigate = useNavigate();
  const isStaff = user?.role === "organizer" || user?.role === "coordinator";

  const [profile, setProfile] = useState<StaffProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [avatarFailed, setAvatarFailed] = useState(false);
  const [editOpen, setEditOpen] = useState(false);

  const load = useCallback(async () => {
    if (!accountId) return;
    setLoading(true);
    setError(null);
    setAvatarFailed(false);
    try {
      const data = await getStaffProfile(accountId);
      setProfile(data);
    } catch (err) {
      setError(err);
      setProfile(null);
    } finally {
      setLoading(false);
    }
  }, [accountId]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading) return <LoadingState label="Loading staff profile..." />;

  const safeAvatar =
    profile && !avatarFailed && isSafeAvatarUrl(profile.avatar_url)
      ? profile.avatar_url
      : null;

  return (
    <div className="animate-ui-in space-y-5">
      <PageHeader
        title={profile ? profile.display_name : "Staff Profile"}
        subtitle="Public event organizer & coordinator directory (zero private contact data)."
        actions={
          <>
            <Link
              to="/events"
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              <span>All Events</span>
            </Link>
            {isStaff && (
              <Button
                variant="primary"
                size="sm"
                leftIcon={<Pencil className="h-4 w-4" aria-hidden="true" />}
                onClick={() => setEditOpen(true)}
              >
                Edit My Profile
              </Button>
            )}
          </>
        }
      />

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load()}
      />

      {profile && (
        <>
          <Card padding="lg" className="space-y-4">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
              <div className="flex h-20 w-20 shrink-0 items-center justify-center overflow-hidden rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] text-xl font-bold text-[var(--accent)]">
                {safeAvatar ? (
                  <img
                    src={safeAvatar}
                    alt={`${profile.display_name} avatar`}
                    onError={() => setAvatarFailed(true)}
                    className="h-full w-full object-cover"
                  />
                ) : (
                  <span aria-hidden="true">
                    {getInitials(profile.display_name)}
                  </span>
                )}
              </div>

              <div className="min-w-0 space-y-1.5">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-xl font-bold text-[var(--text)]">
                    {profile.display_name}
                  </h2>
                  <span className="rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] px-3 py-0.5 text-xs font-semibold capitalize text-[var(--accent)]">
                    {profile.role}
                  </span>
                </div>
                {profile.bio ? (
                  <p className="text-sm leading-relaxed text-[var(--text-muted)]">
                    {profile.bio}
                  </p>
                ) : (
                  <p className="text-sm text-[var(--text-subtle)]">
                    No bio added yet.
                  </p>
                )}
                <p className="inline-flex items-center gap-1 text-xs text-[var(--text-subtle)]">
                  <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Public profile · Zero private contact details</span>
                </p>
              </div>
            </div>
          </Card>

          <Card padding="md" className="space-y-3">
            <div className="flex items-center gap-2">
              <MapPin
                className="h-4 w-4 text-[var(--accent)]"
                aria-hidden="true"
              />
              <h2 className="text-base font-bold text-[var(--text)]">
                Curated Posts ({profile.curated_posts.length})
              </h2>
            </div>
            {profile.curated_posts.length === 0 ? (
              <p className="text-sm text-[var(--text-muted)]">
                No specific posts assigned yet.
              </p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {profile.curated_posts.map((postKey) => (
                  <span
                    key={postKey}
                    className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-3 py-1 font-mono text-xs font-semibold text-[var(--text)]"
                  >
                    {postKey}
                  </span>
                ))}
              </div>
            )}
          </Card>

          <Card padding="md" className="space-y-3">
            <div className="flex items-center gap-2">
              <Compass
                className="h-4 w-4 text-[var(--accent)]"
                aria-hidden="true"
              />
              <h2 className="text-base font-bold text-[var(--text)]">
                Curated Events ({profile.curated_events.length})
              </h2>
            </div>

            {profile.curated_events.length === 0 ? (
              <p className="text-sm text-[var(--text-muted)]">
                Not assigned to any events yet.
              </p>
            ) : (
              <div className="divide-y divide-[var(--border)] overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)]">
                {profile.curated_events.map((ev) => (
                  <Link
                    key={`${ev.event_id}-${ev.staff_role}`}
                    to={`/events/${encodeURIComponent(ev.event_id)}`}
                    className="flex min-h-[56px] items-center justify-between gap-3 bg-[var(--surface)] px-4 py-3 transition-colors hover:bg-[var(--surface-subtle)]"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-[var(--text)]">
                        {ev.title}
                      </p>
                      <p className="text-xs text-[var(--text-muted)]">
                        <span className="capitalize">{ev.staff_role}</span>
                        {ev.post_key ? ` · Post: ${ev.post_key}` : ""} ·{" "}
                        <span className="capitalize">{ev.status}</span>
                      </p>
                    </div>
                    <ArrowRight
                      className="h-4 w-4 shrink-0 text-[var(--text-subtle)]"
                      aria-hidden="true"
                    />
                  </Link>
                ))}
              </div>
            )}
          </Card>
        </>
      )}

      {isStaff && (
        <EditMyProfileModal
          open={editOpen}
          initialDisplayName={
            profile && profile.role === user?.role
              ? profile.display_name
              : user?.display_name ?? ""
          }
          initialAvatarUrl={
            profile && profile.role === user?.role ? profile.avatar_url : ""
          }
          initialBio={profile && profile.role === user?.role ? profile.bio : ""}
          onClose={() => setEditOpen(false)}
          onSaved={(updated) => {
            setAvatarFailed(false);
            if (updated.account_id === accountId) {
              setProfile(updated);
            } else {
              navigate(`/staff/${encodeURIComponent(updated.account_id)}`);
            }
          }}
        />
      )}
    </div>
  );
}
