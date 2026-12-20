import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  AlertTriangle,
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
import type { EventDetail, EventStatus } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Modal } from "../../shared/ui/Modal";
import { PageHeader } from "../../shared/ui/PageHeader";
import { useToast } from "../../shared/ui/ToastProvider";
import { EventEditorModal } from "./EventEditorModal";
import { EventStaffModal } from "./EventStaffModal";
import { EventMapSection } from "../maps";
import { EditMyProfileModal } from "../staff";

const STATUS_BADGE_STYLES: Record<EventStatus, string> = {
  published:
    "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success)]",
  draft:
    "border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning)]",
  archived:
    "border-[var(--neutral-border)] bg-[var(--neutral-bg)] text-[var(--neutral)]",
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
      if (err instanceof ApiError && (err.status === 409 || err.status === 404)) {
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
    return <LoadingState label="Loading event details..." />;
  }

  if (notFound || !event) {
    return (
      <div className="space-y-4">
        <PageHeader
          title={`Event ${eventId}`}
          actions={
            <Link
              to="/events"
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] hover:bg-[var(--surface-subtle)]"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              <span>Back to Events</span>
            </Link>
          }
        />
        <ErrorBanner error={error} onDismiss={() => setError(null)} />
        <EmptyState
          icon={<Compass className="h-5 w-5" />}
          title="Event not found or endpoint unavailable"
          description="This event does not exist, or the V3 Wave 1 Events backend endpoint is not yet active on this server."
          action={
            <Link
              to="/events"
              className="inline-flex min-h-[44px] items-center rounded-[var(--radius-md)] bg-[var(--accent)] px-4 text-sm font-semibold text-[var(--accent-fg)]"
            >
              Return to Catalog
            </Link>
          }
        />
      </div>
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
    <div className="animate-ui-in space-y-5">
      <PageHeader
        title={event.title}
        subtitle={`ID: ${event.id}${event.category ? ` · ${event.category}` : ""}`}
        actions={
          <>
            <Link
              to="/events"
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] hover:bg-[var(--surface-subtle)]"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              <span>All Events</span>
            </Link>

            {canSwitchActive && (
              <Button
                variant={isActive ? "secondary" : "primary"}
                size="sm"
                disabled={isActive || busyAny}
                leftIcon={
                  isActive ? (
                    <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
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
                variant={event.is_enrolled ? "danger" : "primary"}
                size="sm"
                loading={enrolling}
                onClick={() => void handleEnrollToggle()}
              >
                {event.is_enrolled ? "Leave Event" : "Enroll"}
              </Button>
            )}

            {canManage && (
              <Button
                variant="secondary"
                size="sm"
                disabled={busyAny}
                leftIcon={<Pencil className="h-4 w-4" aria-hidden="true" />}
                onClick={() => setEditorOpen(true)}
              >
                Edit Event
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

      {/* Status badges strip */}
      <div className="flex flex-wrap items-center gap-2">
        <span
          className={`rounded-full border px-3 py-1 text-xs font-semibold capitalize ${STATUS_BADGE_STYLES[event.status]}`}
        >
          {event.status}
        </span>
        {event.beginner_friendly && (
          <span className="inline-flex items-center gap-1 rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] px-3 py-1 text-xs font-semibold text-[var(--accent)]">
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Beginner friendly</span>
          </span>
        )}
        {isActive && (
          <span className="rounded-full border border-[var(--info-border)] bg-[var(--info-bg)] px-3 py-1 text-xs font-semibold text-[var(--info)]">
            Active workspace
          </span>
        )}
      </div>

      {/* Completeness Checklist Panel (Admin & Organizer) */}
      {canManage && (
        <Card
          padding="md"
          accent={missingFields.length === 0 ? "success" : "warning"}
          className="space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-[var(--text)]">
                Event Completeness
              </h2>
              <p className="text-xs text-[var(--text-muted)]">
                {missingFields.length === 0
                  ? "All checklist items are complete and ready for participants."
                  : `${missingFields.length} item${missingFields.length === 1 ? "" : "s"} need attention before publishing.`}
              </p>
            </div>
            <span className="text-2xl font-bold tabular-nums text-[var(--text)]">
              {pct}%
            </span>
          </div>

          <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]">
            <div
              className={`h-full rounded-full transition-all ${
                pct >= 100
                  ? "bg-[var(--success)]"
                  : pct >= 50
                  ? "bg-[var(--warning)]"
                  : "bg-[var(--danger)]"
              }`}
              style={{ width: `${pct}%` }}
            />
          </div>

          {missingFields.length > 0 && (
            <ul className="space-y-2">
              {missingFields.map((field) => (
                <li
                  key={field}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-md)] border border-[var(--warning-border)] bg-[var(--warning-bg)] px-3 py-2 text-sm"
                >
                  <span className="inline-flex items-center gap-2 font-medium text-[var(--text)]">
                    <AlertTriangle
                      className="h-4 w-4 shrink-0 text-[var(--warning)]"
                      aria-hidden="true"
                    />
                    <span>{formatMissingField(field)}</span>
                  </span>

                  {field === "assigned_coordinator" && isAdmin ? (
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
                    ) : null
                  ) : (
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => setEditorOpen(true)}
                    >
                      Edit Event
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}

          <div className="flex flex-wrap gap-2">
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<Pencil className="h-4 w-4" aria-hidden="true" />}
              onClick={() => setEditorOpen(true)}
            >
              Edit Event
            </Button>
            {isAdmin && (
              <Button
                variant="secondary"
                size="sm"
                leftIcon={<Users className="h-4 w-4" aria-hidden="true" />}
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
                  <ClipboardList className="h-4 w-4" aria-hidden="true" />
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
      <Card padding="md" className="space-y-4">
        <h2 className="text-base font-bold text-[var(--text)]">
          Event Overview
        </h2>

        {event.description ? (
          <p className="text-sm leading-relaxed text-[var(--text)]">
            {event.description}
          </p>
        ) : (
          <p className="text-sm text-[var(--text-muted)]">
            No description added yet.
          </p>
        )}

        <dl className="grid grid-cols-1 gap-4 border-t border-[var(--border)] pt-4 text-sm sm:grid-cols-2">
          <div>
            <dt className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[var(--text-subtle)]">
              <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Dates</span>
            </dt>
            <dd className="mt-1 font-medium text-[var(--text)]">
              {event.start_date && event.end_date
                ? event.start_date === event.end_date
                  ? event.start_date
                  : `${event.start_date} – ${event.end_date}`
                : event.start_date || event.end_date || "Not set"}
            </dd>
          </div>

          <div>
            <dt className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-[var(--text-subtle)]">
              <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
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
            <dt className="text-xs font-semibold uppercase tracking-wide text-[var(--text-subtle)]">
              Assembly Point
            </dt>
            <dd className="mt-1 font-medium text-[var(--text)]">
              {event.assembly_point || "Not specified yet"}
            </dd>
          </div>

          <div>
            <dt className="text-xs font-semibold uppercase tracking-wide text-[var(--text-subtle)]">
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

      {/* Venue & Post Maps (Zero-Key Google Maps Iframe + Offline Fallback) */}
      <EventMapSection
        eventId={event.id}
        canEditPosts={canManage}
        staffOptions={staffList}
      />

      {/* Curated Staff Summary (zero volunteer data) */}
      <Card padding="md" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-bold text-[var(--text)]">
            Event Staff ({staffList.length})
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            {(isOrganizer || isCoordinator) && (
              <Button
                variant="secondary"
                size="sm"
                leftIcon={<Pencil className="h-4 w-4" aria-hidden="true" />}
                onClick={() => setProfileOpen(true)}
              >
                Edit My Profile
              </Button>
            )}
            {isAdmin && (
              <Button
                variant="secondary"
                size="sm"
                leftIcon={<Users className="h-4 w-4" aria-hidden="true" />}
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
                className="flex min-h-[56px] items-center justify-between gap-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] px-3.5 py-2.5 transition-colors hover:border-[var(--accent-border)] hover:bg-[var(--accent-soft)]/50"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-[var(--text)]">
                    {member.display_name || member.username || member.account_id}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">
                    <span className="capitalize">{member.staff_role}</span>
                    {member.post_key ? ` · Post: ${member.post_key}` : ""}
                  </p>
                </div>
                <span className="shrink-0 rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] px-2.5 py-0.5 text-xs font-semibold capitalize text-[var(--accent)]">
                  {member.staff_role}
                </span>
              </Link>
            ))}
          </div>
        )}
      </Card>

      {/* Admin Approval Controls */}
      {isAdmin && (
        <Card padding="md" className="space-y-3">
          <div className="flex items-center gap-2">
            <ShieldCheck
              className="h-5 w-5 text-[var(--accent)]"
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

      {/* Safe Delete / Archive */}
      {canManage && (
        <Card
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
            variant="danger"
            size="sm"
            disabled={busyAny}
            leftIcon={<Trash2 className="h-4 w-4" aria-hidden="true" />}
            onClick={() => setDeleteOpen(true)}
          >
            Delete / Archive
          </Button>
        </Card>
      )}

      {/* Editor Modal */}
      <EventEditorModal
        open={editorOpen}
        event={event}
        onClose={() => setEditorOpen(false)}
        onSaved={(updated) => setEvent(updated)}
      />

      {/* Staff Modal */}
      {isAdmin && (
        <EventStaffModal
          open={staffOpen}
          event={event}
          onClose={() => setStaffOpen(false)}
          onSaved={(updated) => setEvent(updated)}
        />
      )}

      {/* Self-service Staff Profile Editor */}
      {(isOrganizer || isCoordinator) && (
        <EditMyProfileModal
          open={profileOpen}
          initialDisplayName={user?.display_name ?? ""}
          onClose={() => setProfileOpen(false)}
          onSaved={() => load()}
        />
      )}

      {/* Delete / Archive Confirmation Modal */}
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
        <p className="text-sm text-[var(--text-muted)]">
          If this event has any recorded check-ins (or is the protected default event), it will be moved to{" "}
          <strong className="text-[var(--text)]">archived</strong> status. Otherwise it will be removed permanently.
        </p>
      </Modal>
    </div>
  );
}
