import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  Calendar,
  CheckCircle2,
  ClipboardList,
  Compass,
  MapPin,
  Pencil,
  ShieldCheck,
  Sparkles,
  Trash2,
  Users,
} from "lucide-react";
import { ApiError } from "../../shared/api/client";
import {
  approveEvent,
  deleteEvent,
  enrollInEvent,
  getEvent,
  unenrollFromEvent,
} from "../../shared/api/endpoints";
import { useAuth } from "../../shared/auth/AuthContext";
import { useActiveEvent } from "../../shared/auth/EventContext";
import {
  DEFAULT_EVENT_COVER_URL,
  formatCategoryLabel,
  resolveEventCoverUrl,
} from "../../shared/constants/categories";
import type { EventDetail, EventStatus } from "../../shared/types/api";
import {
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  extractErrorMessage,
  InlineAlert,
  LoadingState,
  Modal,
  PageContainer,
  SocialLinksRow,
  StatusBadge,
  countSafeSocialLinks,
  useToast,
  WinterGarlandHero,
} from "../../shared/ui";
import { EventMapSection } from "../maps";
import { EditMyProfileModal } from "../staff";
import { EventEditorModal } from "./EventEditorModal";
import { EventStaffModal } from "./EventStaffModal";

const STATUS_TONE: Record<EventStatus, "ok" | "warn" | "neutral"> = {
  published: "ok",
  draft: "warn",
  archived: "neutral",
};

const MISSING_FIELD_LABELS: Record<string, string> = {
  description: "Missing event description",
  location: "Missing venue name or address",
  dates: "Missing or invalid start/end dates",
  assembly_point: "Missing assembly point",
  map_location: "Missing map query or coordinates",
  assigned_coordinator: "No coordinator assigned",
  shifts_defined: "No shifts defined yet",
  all_shifts_covered: "Uncovered shifts remain",
};

function formatMissingField(key: string): string {
  if (MISSING_FIELD_LABELS[key]) return MISSING_FIELD_LABELS[key];
  return key
    .replace(/_/g, " ")
    .replace(/^\w/, (ch) => ch.toUpperCase());
}

export function EventDetailPage() {
  const { eventId = "" } = useParams();
  const { user } = useAuth();
  const { activeEventId, setActiveEvent } = useActiveEvent();
  const navigate = useNavigate();
  const toast = useToast();

  const isAdmin = user?.role === "admin";
  const isOrganizer = user?.role === "organizer";
  const isCoordinator = user?.role === "coordinator";
  const isVolunteer = user?.role === "volunteer";
  const canManage = isAdmin || isOrganizer;
  const canSwitchActive = isOrganizer || isCoordinator;

  const [event, setEvent] = useState<EventDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const [editorOpen, setEditorOpen] = useState(false);
  const [staffOpen, setStaffOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);

  const [approvingStatus, setApprovingStatus] = useState<EventStatus | null>(
    null
  );
  const [deleting, setDeleting] = useState(false);
  const [enrolling, setEnrolling] = useState(false);
  const [coverStage, setCoverStage] = useState<"primary" | "fallback" | "broken">("primary");

  useEffect(() => {
    setCoverStage("primary");
  }, [event?.cover_image_url, event?.category]);

  const load = useCallback(async () => {
    setLoading(true);
    setNotFound(false);
    setError(null);
    try {
      const detail = await getEvent(eventId);
      setEvent(detail);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setNotFound(true);
        setEvent(null);
      } else {
        setError(err);
      }
    } finally {
      setLoading(false);
    }
  }, [eventId]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleApprove = async (nextStatus: EventStatus) => {
    if (!event) return;
    setError(null);
    setApprovingStatus(nextStatus);
    try {
      const updated = await approveEvent(event.id, { status: nextStatus });
      setEvent(updated);
      toast.success(`Event status updated to ${nextStatus}.`);
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setApprovingStatus(null);
    }
  };

  const handleDelete = async () => {
    if (!event) return;
    setError(null);
    setDeleting(true);
    try {
      const res = await deleteEvent(event.id);
      setDeleteOpen(false);
      if (res.archived || res.status === "archived") {
        toast.info(
          `Event "${event.title}" was archived to preserve check-in history.`
        );
        await load();
      } else {
        toast.success(`Deleted event "${event.title}".`);
        navigate("/events", { replace: true });
      }
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setDeleting(false);
    }
  };

  const handleEnrollToggle = async () => {
    if (!event) return;
    setError(null);
    setEnrolling(true);
    try {
      if (event.is_enrolled) {
        await unenrollFromEvent(event.id);
        toast.info(`Left event "${event.title}".`);
      } else {
        await enrollInEvent(event.id);
        toast.success(`Enrolled in "${event.title}".`);
      }
      await load();
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
      if (
        err instanceof ApiError &&
        (err.status === 409 || err.status === 404)
      ) {
        await load();
      }
    } finally {
      setEnrolling(false);
    }
  };

  const handleGoToShifts = () => {
    if (!event) return;
    setActiveEvent(event.id, event.title);
    navigate("/shifts");
  };

  if (loading) {
    return (
      <PageContainer className="py-6 sm:py-8">
        <LoadingState label="Loading event details..." />
      </PageContainer>
    );
  }

  if (notFound || !event) {
    return (
      <PageContainer className="space-y-4 py-6 sm:py-8">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] pb-4">
          <h1 className="font-display text-[length:var(--text-h1)] font-semibold text-[var(--text)]">
            Event {eventId}
          </h1>
          <Link
            to="/events"
            className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] hover:bg-[var(--surface-hover)]"
          >
            <ArrowLeft className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
            <span>Back to Events</span>
          </Link>
        </div>
        <ErrorBanner error={error} onDismiss={() => setError(null)} />
        <EmptyState
          icon={<Compass className="h-5 w-5" strokeWidth={1.75} />}
          title="Event not found or endpoint unavailable"
          description="This event does not exist or could not be loaded from the server."
          action={
            <Link
              to="/events"
              className="inline-flex min-h-[44px] items-center rounded-[var(--radius-sm)] bg-[var(--accent)] px-4 text-sm font-semibold text-[var(--accent-fg)] hover:bg-[var(--accent-hover)]"
            >
              Return to Catalog
            </Link>
          }
        />
      </PageContainer>
    );
  }

  const isActive = activeEventId === event.id;
  const pct = Math.max(
    0,
    Math.min(100, Math.round(event.completeness_percent ?? 0))
  );
  const missingFields = event.missing_fields ?? [];
  const staffList = event.staff ?? [];
  const busyAny = approvingStatus !== null || deleting || enrolling;

  return (
    <div className="animate-ui-in pb-12">
      <WinterGarlandHero compact fullBleed>
        <div className="flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
          <div className="max-w-2xl space-y-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge tone={STATUS_TONE[event.status]}>
                {event.status.charAt(0).toUpperCase() + event.status.slice(1)}
              </StatusBadge>
              {event.beginner_friendly && (
                <StatusBadge
                  tone="info"
                  icon={<Sparkles className="h-3 w-3" strokeWidth={1.75} />}
                >
                  Beginner friendly
                </StatusBadge>
              )}
              {isActive && (
                <StatusBadge tone="lantern">Active workspace</StatusBadge>
              )}
            </div>
            <h1 className="font-display text-[length:var(--text-h1)] font-semibold leading-[var(--leading-heading)] tracking-[var(--tracking-heading)] text-[var(--hero-fg)]">
              {event.title}
            </h1>
            <p className="text-sm text-[var(--hero-muted)]">
              <span className="font-mono">{event.id}</span>
              {event.category ? ` · ${formatCategoryLabel(event.category)}` : ""}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Link
              to="/events"
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--hero-border)] bg-[var(--hero-surface-soft)] px-3.5 text-sm font-medium text-[var(--hero-fg)] transition-colors hover:bg-[var(--hero-surface)]"
            >
              <ArrowLeft className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
              <span>All Events</span>
            </Link>

            {canSwitchActive && (
              <Button
                variant={isActive ? "hero-outline" : "lantern"}
                size="md"
                disabled={isActive || busyAny}
                leftIcon={
                  isActive ? (
                    <CheckCircle2
                      className="h-4 w-4"
                      strokeWidth={1.75}
                      aria-hidden="true"
                    />
                  ) : undefined
                }
                onClick={() => {
                  setActiveEvent(event.id, event.title);
                  toast.success(`Switched active event to "${event.title}".`);
                }}
              >
                {isActive ? "Active Event" : "Set Active"}
              </Button>
            )}

            {isVolunteer && event.status === "published" && (
              <Button
                variant={event.is_enrolled ? "hero-outline" : "lantern"}
                size="md"
                loading={enrolling}
                onClick={() => void handleEnrollToggle()}
              >
                {event.is_enrolled ? "Leave Event" : "Enroll"}
              </Button>
            )}

            {canManage && (
              <Button
                variant="hero-outline"
                size="md"
                disabled={busyAny}
                leftIcon={
                  <Pencil className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                }
                onClick={() => setEditorOpen(true)}
              >
                Edit Event
              </Button>
            )}
          </div>
        </div>
      </WinterGarlandHero>

      <PageContainer className="mt-6 space-y-6">
        {(() => {
          const primaryCoverUrl = resolveEventCoverUrl(
            event.cover_image_url,
            event.category
          );
          const resolvedSrc =
            coverStage === "primary"
              ? primaryCoverUrl
              : coverStage === "fallback"
              ? DEFAULT_EVENT_COVER_URL
              : "";
          if (!resolvedSrc) return null;
          return (
            <div className="overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)]">
              <img
                src={resolvedSrc}
                alt={`${event.title} cover`}
                className="aspect-[16/9] max-h-[380px] w-full object-cover"
                onError={() =>
                  setCoverStage((prev) =>
                    prev === "primary" &&
                    primaryCoverUrl !== DEFAULT_EVENT_COVER_URL
                      ? "fallback"
                      : "broken"
                  )
                }
              />
            </div>
          );
        })()}

        <ErrorBanner
          error={error}
          onDismiss={() => setError(null)}
          onRetry={() => void load()}
        />

        {/* Completeness Checklist Panel (Admin & Organizer) */}
        {canManage && (
          <Card variant="operate" padding="md" className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-[var(--text)]">
                  Event Completeness
                </h2>
                <p className="text-sm text-[var(--text-muted)]">
                  {missingFields.length === 0
                    ? "All checklist items are complete and ready for participants."
                    : `${missingFields.length} item${missingFields.length === 1 ? "" : "s"} need attention before publishing.`}
                </p>
              </div>
              <span className="font-display text-2xl font-semibold tabular-nums text-[var(--text)]">
                {pct}%
              </span>
            </div>

            <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]">
              <div
                className={`h-full rounded-full transition-all ${
                  pct >= 100
                    ? "bg-[var(--success-solid)]"
                    : pct >= 50
                    ? "bg-[var(--warning-solid)]"
                    : "bg-[var(--danger-solid)]"
                }`}
                style={{ width: `${pct}%` }}
              />
            </div>

            {missingFields.length > 0 && (
              <div className="space-y-2">
                {missingFields.map((field) => (
                  <InlineAlert
                    key={field}
                    tone="warn"
                    title={formatMissingField(field)}
                    action={
                      field === "assigned_coordinator" && isAdmin ? (
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => setStaffOpen(true)}
                        >
                          Manage Staff
                        </Button>
                      ) : field === "shifts_defined" ||
                        field === "all_shifts_covered" ? (
                        isOrganizer ? (
                          <Button
                            variant="secondary"
                            size="sm"
                            onClick={handleGoToShifts}
                          >
                            Go to Shifts
                          </Button>
                        ) : undefined
                      ) : (
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => setEditorOpen(true)}
                        >
                          Edit Event
                        </Button>
                      )
                    }
                  />
                ))}
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                size="sm"
                leftIcon={
                  <Pencil className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                }
                onClick={() => setEditorOpen(true)}
              >
                Edit Event
              </Button>
              {isAdmin && (
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={
                    <Users className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                  }
                  onClick={() => setStaffOpen(true)}
                >
                  Manage Staff
                </Button>
              )}
              {isOrganizer && (
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={
                    <ClipboardList
                      className="h-4 w-4"
                      strokeWidth={1.75}
                      aria-hidden="true"
                    />
                  }
                  onClick={handleGoToShifts}
                >
                  Go to Shifts
                </Button>
              )}
            </div>
          </Card>
        )}

        {/* Event Details Card */}
        <Card variant="operate" padding="md" className="space-y-4">
          <h2 className="text-base font-bold text-[var(--text)]">
            Event Overview
          </h2>

          {event.description ? (
            <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
              {event.description}
            </p>
          ) : (
            <p className="text-sm text-[var(--text-muted)]">
              No description added yet.
            </p>
          )}

          {countSafeSocialLinks(event.social_links) > 0 && (
            <div className="space-y-1.5 border-t border-[var(--border)] pt-3">
              <p className="text-xs font-medium text-[var(--text-muted)]">
                Social Links
              </p>
              <SocialLinksRow links={event.social_links} />
            </div>
          )}

          <dl className="grid grid-cols-1 gap-4 border-t border-[var(--border)] pt-4 text-sm sm:grid-cols-2">
            <div>
              <dt className="flex items-center gap-1.5 text-xs font-medium text-[var(--text-muted)]">
                <Calendar className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
                <span>Dates</span>
              </dt>
              <dd className="mt-1 font-medium text-[var(--text)] tabular-nums">
                {event.start_date && event.end_date
                  ? event.start_date === event.end_date
                    ? event.start_date
                    : `${event.start_date} – ${event.end_date}`
                  : event.start_date || event.end_date || "Not set"}
              </dd>
            </div>

            <div>
              <dt className="flex items-center gap-1.5 text-xs font-medium text-[var(--text-muted)]">
                <MapPin className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
                <span>Location &amp; Address</span>
              </dt>
              <dd className="mt-1 font-medium text-[var(--text)]">
                {event.location_name || "Location not set"}
                {event.address && (
                  <span className="block text-xs font-normal text-[var(--text-muted)]">
                    {event.address}
                  </span>
                )}
              </dd>
            </div>

            <div>
              <dt className="text-xs font-medium text-[var(--text-muted)]">
                Assembly Point
              </dt>
              <dd className="mt-1 font-medium text-[var(--text)]">
                {event.assembly_point || "Not specified yet"}
              </dd>
            </div>

            <div>
              <dt className="text-xs font-medium text-[var(--text-muted)]">
                Map Reference
              </dt>
              <dd className="mt-1 font-medium text-[var(--text)]">
                {event.maps_query ||
                  (event.lat !== null &&
                  event.lat !== undefined &&
                  event.lng !== null &&
                  event.lng !== undefined
                    ? `${event.lat}, ${event.lng}`
                    : "Not specified yet")}
              </dd>
            </div>
          </dl>
        </Card>

        <EventMapSection
          eventId={event.id}
          canEditPosts={canManage}
          staffOptions={staffList}
        />

        {/* Curated Staff Summary */}
        <Card variant="operate" padding="md" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-bold text-[var(--text)]">
              Event Staff ({staffList.length})
            </h2>
            <div className="flex flex-wrap items-center gap-2">
              {(isOrganizer || isCoordinator) && (
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={
                    <Pencil className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                  }
                  onClick={() => setProfileOpen(true)}
                >
                  Edit My Profile
                </Button>
              )}
              {isAdmin && (
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={
                    <Users className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                  }
                  onClick={() => setStaffOpen(true)}
                >
                  Manage Staff
                </Button>
              )}
            </div>
          </div>

          {staffList.length === 0 ? (
            <p className="text-sm text-[var(--text-muted)]">
              No organizers or coordinators assigned to this event yet.
            </p>
          ) : (
            <div className="grid gap-2.5 sm:grid-cols-2">
              {staffList.map((member) => (
                <Link
                  key={`${member.account_id}-${member.staff_role}`}
                  to={`/staff/${encodeURIComponent(member.account_id)}`}
                  className="flex min-h-[56px] items-center justify-between gap-2 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] px-3.5 py-2.5 transition-colors hover:bg-[var(--accent-soft)]"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-[var(--text)]">
                      {member.display_name ||
                        member.username ||
                        member.account_id}
                    </p>
                    <p className="text-xs text-[var(--text-muted)]">
                      <span className="capitalize">{member.staff_role}</span>
                      {member.post_key ? ` · Post: ${member.post_key}` : ""}
                    </p>
                  </div>
                  <StatusBadge tone="info">
                    <span className="capitalize">{member.staff_role}</span>
                  </StatusBadge>
                </Link>
              ))}
            </div>
          )}
        </Card>

        {isAdmin && (
          <Card variant="operate" padding="md" className="space-y-3">
            <div className="flex items-center gap-2">
              <ShieldCheck
                className="h-5 w-5 text-[var(--accent)]"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <div>
                <h2 className="text-base font-bold text-[var(--text)]">
                  Admin Approval
                </h2>
                <p className="text-xs text-[var(--text-muted)]">
                  Control whether this event is visible in the public catalog.
                </p>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="primary"
                size="sm"
                loading={approvingStatus === "published"}
                disabled={busyAny || event.status === "published"}
                onClick={() => void handleApprove("published")}
              >
                Publish
              </Button>
              <Button
                variant="secondary"
                size="sm"
                loading={approvingStatus === "draft"}
                disabled={busyAny || event.status === "draft"}
                onClick={() => void handleApprove("draft")}
              >
                Move to Draft
              </Button>
              <Button
                variant="danger"
                size="sm"
                loading={approvingStatus === "archived"}
                disabled={busyAny || event.status === "archived"}
                onClick={() => void handleApprove("archived")}
              >
                Archive
              </Button>
            </div>
          </Card>
        )}

        {canManage && (
          <Card
            variant="operate"
            padding="md"
            className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"
          >
            <div>
              <p className="text-sm font-semibold text-[var(--text)]">
                Delete or archive event
              </p>
              <p className="text-xs text-[var(--text-muted)]">
                Events with check-in history are archived safely instead of being permanently deleted.
              </p>
            </div>
            <Button
              variant="danger-outline"
              size="sm"
              disabled={busyAny}
              leftIcon={
                <Trash2 className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
              }
              onClick={() => setDeleteOpen(true)}
            >
              Delete / Archive
            </Button>
          </Card>
        )}
      </PageContainer>

      <EventEditorModal
        open={editorOpen}
        event={event}
        onClose={() => setEditorOpen(false)}
        onSaved={(updated) => setEvent(updated)}
      />

      {isAdmin && (
        <EventStaffModal
          open={staffOpen}
          event={event}
          onClose={() => setStaffOpen(false)}
          onSaved={(updated) => setEvent(updated)}
        />
      )}

      {(isOrganizer || isCoordinator) && (
        <EditMyProfileModal
          open={profileOpen}
          initialDisplayName={user?.display_name ?? ""}
          onClose={() => setProfileOpen(false)}
          onSaved={() => load()}
        />
      )}

      <Modal
        open={deleteOpen}
        onClose={() => {
          if (!deleting) setDeleteOpen(false);
        }}
        title={`Delete / Archive "${event.title}"?`}
        subtitle="Check-in records are always preserved."
        maxWidthClass="md:max-w-md"
        footer={
          <>
            <Button
              variant="ghost"
              disabled={deleting}
              onClick={() => setDeleteOpen(false)}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              loading={deleting}
              onClick={() => void handleDelete()}
            >
              Confirm Delete / Archive
            </Button>
          </>
        }
      >
        <p className="text-sm text-[var(--text-secondary)]">
          If this event has any recorded check-ins (or is the protected default event), it will be moved to{" "}
          <strong className="text-[var(--text)]">archived</strong> status. Otherwise it will be removed permanently.
        </p>
      </Modal>
    </div>
  );
}
