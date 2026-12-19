import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  Calendar,
  CheckCircle2,
  Compass,
  MapPin,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  Sparkles,
} from "lucide-react";
import { ApiError, DEFAULT_EVENT_ID } from "../../shared/api/client";
import {
  enrollInEvent,
  listEvents,
  unenrollFromEvent,
} from "../../shared/api/endpoints";
import { useAuth } from "../../shared/auth/AuthContext";
import { useActiveEvent } from "../../shared/auth/EventContext";
import type {
  DayCode,
  EventStatus,
  EventSummary,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Input, Select } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { PageHeader } from "../../shared/ui/PageHeader";
import { useToast } from "../../shared/ui/ToastProvider";
import { ALL_DAY_CODES, formatDayShort } from "../../shared/utils/format";
import { EventEditorModal } from "./EventEditorModal";

const STATUS_BADGE_STYLES: Record<EventStatus, string> = {
  published:
    "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success)]",
  draft:
    "border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning)]",
  archived:
    "border-[var(--neutral-border)] bg-[var(--neutral-bg)] text-[var(--neutral)]",
};

const STATUS_LABELS: Record<EventStatus, string> = {
  published: "Published",
  draft: "Draft",
  archived: "Archived",
};

function formatDateRange(
  start?: string | null,
  end?: string | null
): string | null {
  if (start && end && start !== end) return `${start} – ${end}`;
  return start || end || null;
}

export function EventsCatalogPage() {
  const { user } = useAuth();
  const { activeEventId, isDefaultEvent, setActiveEvent, resetActiveEvent } =
    useActiveEvent();
  const toast = useToast();

  const isAdmin = user?.role === "admin";
  const isOrganizer = user?.role === "organizer";
  const isCoordinator = user?.role === "coordinator";
  const isVolunteer = user?.role === "volunteer";
  const canManage = isAdmin || isOrganizer;
  const canSwitchActive = isOrganizer || isCoordinator;

  const [events, setEvents] = useState<EventSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [endpointUnavailable, setEndpointUnavailable] = useState(false);
  const [error, setError] = useState<unknown>(null);

  // Filters
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [location, setLocation] = useState("");
  const [day, setDay] = useState<DayCode | "">("");
  const [category, setCategory] = useState("");
  const [beginnerOnly, setBeginnerOnly] = useState(false);
  const [statusFilter, setStatusFilter] = useState<EventStatus | "">("");

  // Mutations & create modal
  const [editorOpen, setEditorOpen] = useState(false);
  const [busyEventId, setBusyEventId] = useState<string | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(search.trim());
    }, 200);
    return () => window.clearTimeout(timer);
  }, [search]);

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      else setRefreshing(true);
      setError(null);
      setEndpointUnavailable(false);
      try {
        const res = await listEvents({
          search: debouncedSearch || undefined,
          location: location.trim() || undefined,
          day: day || undefined,
          category: category.trim() || undefined,
          beginner_friendly: beginnerOnly ? true : undefined,
          status: canManage && statusFilter ? statusFilter : undefined,
        });
        setEvents(res.items);
        setTotal(res.total);
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          setEndpointUnavailable(true);
          setEvents([]);
          setTotal(0);
        } else {
          setError(err);
        }
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [debouncedSearch, location, day, category, beginnerOnly, statusFilter, canManage]
  );

  useEffect(() => {
    void load(false);
  }, [load]);

  const hasFilters = Boolean(
    search.trim() ||
      location.trim() ||
      day ||
      category.trim() ||
      beginnerOnly ||
      (canManage && statusFilter)
  );

  const handleResetFilters = () => {
    setSearch("");
    setLocation("");
    setDay("");
    setCategory("");
    setBeginnerOnly(false);
    setStatusFilter("");
  };

  const handleEnrollToggle = async (event: EventSummary) => {
    setError(null);
    setBusyEventId(event.id);
    try {
      if (event.is_enrolled) {
        await unenrollFromEvent(event.id);
        toast.info(`Left event "${event.title}".`);
      } else {
        await enrollInEvent(event.id);
        toast.success(`Enrolled in "${event.title}".`);
      }
      await load(true);
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
      if (err instanceof ApiError && (err.status === 409 || err.status === 404)) {
        await load(true);
      }
    } finally {
      setBusyEventId(null);
    }
  };

  const handleSetActive = (event: EventSummary) => {
    setActiveEvent(event.id, event.title);
    toast.success(`Active event switched to "${event.title}" (${event.id}).`);
  };

  const handleResetActive = () => {
    resetActiveEvent();
    toast.info(`Active event reset to default (${DEFAULT_EVENT_ID}).`);
  };

  return (
    <div className="animate-ui-in space-y-5">
      <PageHeader
        title="Events Catalog"
        subtitle={
          canManage
            ? "Browse, create, and curate platform events or switch the active event workspace."
            : "Discover open volunteer events and enroll with one tap."
        }
        actions={
          <>
            {canSwitchActive && !isDefaultEvent && (
              <Button
                variant="secondary"
                size="sm"
                leftIcon={<RotateCcw className="h-4 w-4" aria-hidden="true" />}
                onClick={handleResetActive}
              >
                Use Default Event
              </Button>
            )}
            <Button
              variant="secondary"
              size="sm"
              loading={refreshing}
              leftIcon={<RefreshCw className="h-4 w-4" aria-hidden="true" />}
              onClick={() => void load(true)}
            >
              Refresh
            </Button>
            {canManage && (
              <Button
                variant="primary"
                size="sm"
                leftIcon={<Plus className="h-4 w-4" aria-hidden="true" />}
                onClick={() => setEditorOpen(true)}
              >
                Create Event
              </Button>
            )}
          </>
        }
      />

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load(false)}
      />

      {/* Filter Bar */}
      <Card padding="sm" className="space-y-3">
        <div className="grid gap-2.5 sm:grid-cols-12">
          <div className="sm:col-span-5">
            <Input
              id="events-search"
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search title or description..."
              aria-label="Search events"
              leftIcon={<Search className="h-4 w-4" />}
            />
          </div>
          <div className="sm:col-span-4">
            <Input
              id="events-location"
              type="text"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder="City or venue..."
              aria-label="Filter by location"
              leftIcon={<MapPin className="h-4 w-4" />}
            />
          </div>
          <div className="sm:col-span-3">
            <Input
              id="events-category"
              type="text"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="Category..."
              aria-label="Filter by category"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="w-full sm:w-40">
            <Select
              id="events-day-filter"
              aria-label="Filter by day"
              value={day}
              onChange={(e) => setDay(e.target.value as DayCode | "")}
            >
              <option value="">All days</option>
              {ALL_DAY_CODES.map((code) => (
                <option key={code} value={code}>
                  {formatDayShort(code)}
                </option>
              ))}
            </Select>
          </div>

          {canManage && (
            <div className="w-full sm:w-40">
              <Select
                id="events-status-filter"
                aria-label="Filter by status"
                value={statusFilter}
                onChange={(e) =>
                  setStatusFilter(e.target.value as EventStatus | "")
                }
              >
                <option value="">All statuses</option>
                <option value="published">Published</option>
                <option value="draft">Draft</option>
                <option value="archived">Archived</option>
              </Select>
            </div>
          )}

          <button
            type="button"
            aria-pressed={beginnerOnly}
            onClick={() => setBeginnerOnly((prev) => !prev)}
            className={`inline-flex min-h-[44px] items-center gap-2 rounded-[var(--radius-md)] border px-3.5 text-sm font-semibold transition-colors ${
              beginnerOnly
                ? "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success)]"
                : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-subtle)]"
            }`}
          >
            <Sparkles className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>Beginner friendly</span>
          </button>

          {hasFilters && (
            <Button variant="ghost" size="sm" onClick={handleResetFilters}>
              Clear filters
            </Button>
          )}
        </div>
      </Card>

      {loading ? (
        <LoadingState label="Loading events..." />
      ) : endpointUnavailable ? (
        <EmptyState
          icon={<Compass className="h-5 w-5" />}
          title="Events backend endpoint is not available yet"
          description="GET /api/v1/events returned 404 on this server. Once the V3 Wave 1 Events backend is merged and running, events will appear here automatically."
          action={
            <Link
              to="/schedule"
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] bg-[var(--accent)] px-4 text-sm font-semibold text-[var(--accent-fg)]"
            >
              <span>Go to Schedule</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          }
        />
      ) : events.length === 0 ? (
        <EmptyState
          icon={<Compass className="h-5 w-5" />}
          title="No events found"
          description={
            hasFilters
              ? "Try clearing your search or filters to see all available events."
              : canManage
              ? "Create your first event to start planning shifts and assigning staff."
              : "Check back later for newly published volunteer events."
          }
          action={
            hasFilters ? (
              <Button variant="secondary" onClick={handleResetFilters}>
                Reset filters
              </Button>
            ) : canManage ? (
              <Button variant="primary" onClick={() => setEditorOpen(true)}>
                Create Event
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="space-y-3">
          <p className="px-1 text-xs font-semibold uppercase tracking-wide text-[var(--text-subtle)]">
            Showing {events.length} of {total} event{total === 1 ? "" : "s"}
          </p>

          <div className="grid gap-4 md:grid-cols-2">
            {events.map((event) => {
              const dateRange = formatDateRange(
                event.start_date,
                event.end_date
              );
              const isActive = activeEventId === event.id;
              const isBusy = busyEventId === event.id;
              const pct = Math.max(
                0,
                Math.min(100, Math.round(event.completeness_percent ?? 0))
              );
              const missingCount = event.missing_fields?.length ?? 0;

              return (
                <Card
                  key={event.id}
                  padding="md"
                  accent={isActive ? "info" : event.status === "published" ? "success" : event.status === "draft" ? "warning" : "neutral"}
                  className="flex flex-col justify-between gap-4"
                >
                  <div className="space-y-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${STATUS_BADGE_STYLES[event.status]}`}
                      >
                        {STATUS_LABELS[event.status]}
                      </span>
                      {event.beginner_friendly && (
                        <span className="inline-flex items-center gap-1 rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] px-2.5 py-0.5 text-xs font-semibold text-[var(--accent)]">
                          <Sparkles className="h-3 w-3" aria-hidden="true" />
                          <span>Beginner friendly</span>
                        </span>
                      )}
                      {isActive && (
                        <span className="rounded-full border border-[var(--info-border)] bg-[var(--info-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--info)]">
                          Active workspace
                        </span>
                      )}
                      {event.category && (
                        <span className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] px-2 py-0.5 text-xs font-medium text-[var(--text-muted)]">
                          {event.category}
                        </span>
                      )}
                    </div>

                    <div>
                      <h2 className="text-lg font-bold tracking-tight text-[var(--text)]">
                        {event.title}
                      </h2>
                      <p className="font-mono text-xs text-[var(--text-subtle)]">
                        {event.id}
                      </p>
                    </div>

                    {event.description && (
                      <p className="text-sm leading-snug text-[var(--text-muted)]">
                        {event.description}
                      </p>
                    )}

                    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-[var(--text-muted)]">
                      {dateRange && (
                        <span className="inline-flex items-center gap-1">
                          <Calendar className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span>{dateRange}</span>
                        </span>
                      )}
                      {(event.location_name || event.address) && (
                        <span className="inline-flex items-center gap-1">
                          <MapPin className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span>{event.location_name || event.address}</span>
                        </span>
                      )}
                    </div>

                    {canManage && (
                      <div className="space-y-1 pt-1">
                        <div className="flex items-center justify-between gap-2 text-xs">
                          <span className="font-medium text-[var(--text-muted)]">
                            Completeness
                          </span>
                          <span className="font-semibold tabular-nums text-[var(--text)]">
                            {pct}%
                            {missingCount > 0
                              ? ` · ${missingCount} missing`
                              : " · Complete"}
                          </span>
                        </div>
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]">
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
                      </div>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-2 border-t border-[var(--border)] pt-3">
                    <Link
                      to={`/events/${encodeURIComponent(event.id)}`}
                      className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]"
                    >
                      <span>Open Event</span>
                      <ArrowRight className="h-4 w-4" aria-hidden="true" />
                    </Link>

                    {canSwitchActive && (
                      <Button
                        variant={isActive ? "secondary" : "primary"}
                        size="sm"
                        disabled={isActive}
                        leftIcon={
                          isActive ? (
                            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                          ) : undefined
                        }
                        onClick={() => handleSetActive(event)}
                      >
                        {isActive ? "Active" : "Set Active"}
                      </Button>
                    )}

                    {isVolunteer && event.status === "published" && (
                      <Button
                        variant={event.is_enrolled ? "danger" : "primary"}
                        size="sm"
                        loading={isBusy}
                        disabled={busyEventId !== null && !isBusy}
                        onClick={() => void handleEnrollToggle(event)}
                      >
                        {event.is_enrolled ? "Leave Event" : "Enroll"}
                      </Button>
                    )}
                  </div>
                </Card>
              );
            })}
          </div>
        </div>
      )}

      <EventEditorModal
        open={editorOpen}
        event={null}
        onClose={() => setEditorOpen(false)}
        onSaved={async () => {
          await load(true);
        }}
      />
    </div>
  );
}
