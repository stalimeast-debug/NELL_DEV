import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  CalendarDays,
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
import {
  DEFAULT_EVENT_COVER_URL,
  EVENT_CATEGORIES,
  formatCategoryLabel,
  normalizeCategoryValue,
  resolveEventCoverUrl,
} from "../../shared/constants/categories";
import type {
  DayCode,
  EventStatus,
  EventSummary,
} from "../../shared/types/api";
import {
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  extractErrorMessage,
  LoadingState,
  Mascot,
  PageContainer,
  SelectField,
  StatusBadge,
  countSafeSocialLinks,
  TextInput,
  useToast,
  WinterGarlandHero,
} from "../../shared/ui";
import { ALL_DAY_CODES, formatDayShort } from "../../shared/utils/format";
import { EventEditorModal } from "./EventEditorModal";

const STATUS_LABELS: Record<EventStatus, string> = {
  published: "Published",
  draft: "Draft",
  archived: "Archived",
};

const STATUS_TONE: Record<EventStatus, "ok" | "warn" | "neutral"> = {
  published: "ok",
  draft: "warn",
  archived: "neutral",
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
  const {
    activeEventId,
    activeEventTitle,
    isDefaultEvent,
    setActiveEvent,
    resetActiveEvent,
  } = useActiveEvent();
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

  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [location, setLocation] = useState("");
  const [day, setDay] = useState<DayCode | "">("");
  const [category, setCategory] = useState("");
  const [post, setPost] = useState("");
  const [debouncedPost, setDebouncedPost] = useState("");
  const [beginnerOnly, setBeginnerOnly] = useState(false);
  const [statusFilter, setStatusFilter] = useState<EventStatus | "">("");

  const [editorOpen, setEditorOpen] = useState(false);
  const [busyEventId, setBusyEventId] = useState<string | null>(null);
  const [coverFailures, setCoverFailures] = useState<
    Record<string, 1 | 2 | undefined>
  >({});

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(search.trim());
    }, 200);
    return () => window.clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedPost(post.trim());
    }, 200);
    return () => window.clearTimeout(timer);
  }, [post]);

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
          post: debouncedPost || undefined,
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
    [
      debouncedSearch,
      location,
      day,
      category,
      debouncedPost,
      beginnerOnly,
      statusFilter,
      canManage,
    ]
  );

  useEffect(() => {
    void load(false);
  }, [load]);

  const hasFilters = Boolean(
    search.trim() ||
      location.trim() ||
      day ||
      category.trim() ||
      post.trim() ||
      beginnerOnly ||
      (canManage && statusFilter)
  );

  const eventCategoryOptions = useMemo(() => {
    const options = EVENT_CATEGORIES.map((c) => ({
      value: c.value,
      label: c.label,
    }));
    const known = new Set(options.map((c) => c.value));
    const extras = new Map<string, string>();
    for (const ev of events) {
      const norm = normalizeCategoryValue(ev.category);
      if (norm && !known.has(norm) && !extras.has(norm)) {
        extras.set(norm, formatCategoryLabel(ev.category));
      }
    }
    const activeNorm = normalizeCategoryValue(category);
    if (activeNorm && !known.has(activeNorm) && !extras.has(activeNorm)) {
      extras.set(activeNorm, formatCategoryLabel(category));
    }
    return [
      ...options,
      ...Array.from(extras.entries())
        .sort((a, b) => a[1].localeCompare(b[1]))
        .map(([value, label]) => ({ value, label })),
    ];
  }, [events, category]);

  const publishedCount = useMemo(
    () => events.filter((e) => e.status === "published").length,
    [events]
  );
  const beginnerCount = useMemo(
    () => events.filter((e) => e.beginner_friendly).length,
    [events]
  );

  const handleResetFilters = () => {
    setSearch("");
    setLocation("");
    setDay("");
    setCategory("");
    setPost("");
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
      if (
        err instanceof ApiError &&
        (err.status === 409 || err.status === 404)
      ) {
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

  const secondaryHeroTarget = isVolunteer
    ? "/my-schedule"
    : isCoordinator
    ? "/checkin"
    : isOrganizer
    ? "/shifts"
    : "/login";
  const secondaryHeroLabel = isVolunteer
    ? "Open My Shifts"
    : isCoordinator
    ? "Open Check-in"
    : isOrganizer
    ? "Open Shifts"
    : "Sign In";

  return (
    <div className="animate-ui-in pb-12">
      <WinterGarlandHero fullBleed>
        <div className="grid gap-8 lg:grid-cols-[minmax(0,1.25fr)_minmax(260px,0.75fr)] lg:items-center">
          <div className="max-w-2xl space-y-5">
            <h1 className="font-display text-[length:var(--text-display)] font-semibold leading-[var(--leading-display)] tracking-[var(--tracking-display)] text-[var(--hero-fg)]">
              Find a winter shift where you belong
            </h1>
            <p className="max-w-xl text-base leading-relaxed text-[var(--hero-muted)] sm:text-lg">
              {canManage
                ? "Browse, create, and curate platform events or switch the active event workspace."
                : "Browse upcoming volunteer events with clear assembly points, beginner-friendly pairing, and schedules that never expose personal data."}
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link
                to="/schedule"
                className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-[var(--radius-sm)] bg-[var(--lantern)] px-5 text-base font-semibold text-[var(--lantern-fg)] transition-colors hover:bg-[var(--lantern-hover)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring-hero)]"
              >
                <span>Public Schedule</span>
                <ArrowRight
                  className="h-4 w-4"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
              </Link>
              {canManage ? (
                <Button
                  variant="hero-outline"
                  size="lg"
                  leftIcon={
                    <Plus
                      className="h-4 w-4"
                      strokeWidth={1.75}
                      aria-hidden="true"
                    />
                  }
                  onClick={() => setEditorOpen(true)}
                >
                  Create Event
                </Button>
              ) : (
                <Link
                  to={secondaryHeroTarget}
                  className="inline-flex min-h-[48px] items-center justify-center gap-2 rounded-[var(--radius-sm)] border border-[var(--hero-border)] bg-[var(--hero-surface-soft)] px-5 text-base font-medium text-[var(--hero-fg)] transition-colors hover:bg-[var(--hero-surface)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring-hero)]"
                >
                  <span>{secondaryHeroLabel}</span>
                </Link>
              )}
            </div>

            <dl className="flex flex-wrap gap-x-8 gap-y-4 border-t border-[var(--hero-border)] pt-5 text-sm text-[var(--hero-muted)]">
              <div className="flex flex-col-reverse">
                <dt>Published events</dt>
                <dd className="font-display text-2xl font-semibold text-[var(--hero-fg)] tabular-nums">
                  {publishedCount}
                </dd>
              </div>
              <div className="flex flex-col-reverse">
                <dt>Beginner friendly</dt>
                <dd className="font-display text-2xl font-semibold text-[var(--hero-fg)] tabular-nums">
                  {beginnerCount}
                </dd>
              </div>
              <div className="flex flex-col-reverse">
                <dt>Public PII fields</dt>
                <dd className="font-display text-2xl font-semibold text-[var(--hero-fg)] tabular-nums">
                  0
                </dd>
              </div>
            </dl>
          </div>

          <div className="rounded-[var(--radius-md)] border border-[var(--hero-border)] bg-[var(--hero-surface-soft)] p-5 text-[var(--hero-fg)]">
            <div className="flex items-center justify-between gap-2 border-b border-[var(--hero-border)] pb-3 text-xs font-medium text-[var(--hero-muted)]">
              <span className="truncate">
                {activeEventTitle ?? activeEventId}
              </span>
              <span className="shrink-0 font-mono tabular-nums">
                {total} total
              </span>
            </div>
            {events.length === 0 ? (
              <p className="py-4 text-sm text-[var(--hero-muted)]">
                {loading
                  ? "Loading live event catalog..."
                  : "No matching events in the current view."}
              </p>
            ) : (
              <ul className="divide-y divide-dashed divide-[var(--hero-border)]">
                {events.slice(0, 4).map((ev) => (
                  <li
                    key={ev.id}
                    className="flex items-center justify-between gap-3 py-2.5 text-sm last:pb-0"
                  >
                    <Link
                      to={`/events/${encodeURIComponent(ev.id)}`}
                      className="flex min-w-0 items-center gap-2.5 hover:underline"
                    >
                      <span
                        className="h-2 w-2 shrink-0 rounded-full bg-[var(--hero-beacon)]"
                        aria-hidden="true"
                      />
                      <span className="truncate font-medium">{ev.title}</span>
                    </Link>
                    <span className="shrink-0 font-mono text-xs text-[var(--hero-muted)] tabular-nums">
                      {STATUS_LABELS[ev.status]}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </WinterGarlandHero>

      <PageContainer className="mt-8 space-y-6">
        <ErrorBanner
          error={error}
          onDismiss={() => setError(null)}
          onRetry={() => void load(false)}
        />

        {/* Filter Bar on birch paper */}
        <Card variant="operate" padding="md" className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <TextInput
                id="events-search"
                label="Search events"
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search title or description..."
                leadingIcon={
                  <Search className="h-4 w-4" strokeWidth={1.75} />
                }
              />
            </div>
            <div>
              <TextInput
                id="events-location"
                label="Location"
                type="text"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="City or venue..."
                leadingIcon={
                  <MapPin className="h-4 w-4" strokeWidth={1.75} />
                }
              />
            </div>
            <div>
              <SelectField
                id="events-category"
                label="Category"
                value={normalizeCategoryValue(category)}
                onChange={(e) => setCategory(e.target.value)}
              >
                <option value="">All categories</option>
                {eventCategoryOptions.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </SelectField>
            </div>
            <div>
              <TextInput
                id="events-post"
                label="Post"
                type="text"
                value={post}
                onChange={(e) => setPost(e.target.value)}
                placeholder="e.g. Registration, Logistics"
              />
            </div>
          </div>

          <div
            role="group"
            aria-label="Quick filter by category"
            className="flex flex-wrap items-center gap-2 border-t border-[var(--border)] pt-3"
          >
            <button
              type="button"
              aria-pressed={normalizeCategoryValue(category) === ""}
              onClick={() => setCategory("")}
              className={`inline-flex min-h-[44px] items-center rounded-full border px-3.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] sm:min-h-[36px] ${
                normalizeCategoryValue(category) === ""
                  ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                  : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
              }`}
            >
              All
            </button>
            {EVENT_CATEGORIES.map((cat) => {
              const selected = normalizeCategoryValue(category) === cat.value;
              return (
                <button
                  key={cat.value}
                  type="button"
                  aria-pressed={selected}
                  onClick={() => setCategory(selected ? "" : cat.value)}
                  className={`inline-flex min-h-[44px] items-center rounded-full border px-3.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] sm:min-h-[36px] ${
                    selected
                      ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                      : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
                  }`}
                >
                  {cat.label}
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-end gap-2.5">
            <div className="w-full sm:w-40">
              <SelectField
                id="events-day-filter"
                label="Day"
                value={day}
                onChange={(e) => setDay(e.target.value as DayCode | "")}
              >
                <option value="">All days</option>
                {ALL_DAY_CODES.map((code) => (
                  <option key={code} value={code}>
                    {formatDayShort(code)}
                  </option>
                ))}
              </SelectField>
            </div>

            {canManage && (
              <div className="w-full sm:w-40">
                <SelectField
                  id="events-status-filter"
                  label="Status"
                  value={statusFilter}
                  onChange={(e) =>
                    setStatusFilter(e.target.value as EventStatus | "")
                  }
                >
                  <option value="">All statuses</option>
                  <option value="published">Published</option>
                  <option value="draft">Draft</option>
                  <option value="archived">Archived</option>
                </SelectField>
              </div>
            )}

            <button
              type="button"
              aria-pressed={beginnerOnly}
              onClick={() => setBeginnerOnly((prev) => !prev)}
              className={`inline-flex min-h-[44px] items-center gap-2 rounded-full border px-4 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] ${
                beginnerOnly
                  ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                  : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-hover)]"
              }`}
            >
              <Sparkles
                className="h-4 w-4 shrink-0"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <span>Beginner friendly</span>
            </button>

            <Button
              variant="secondary"
              size="md"
              loading={refreshing}
              leftIcon={
                <RefreshCw
                  className="h-4 w-4"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
              }
              onClick={() => void load(true)}
            >
              Refresh
            </Button>

            {canSwitchActive && !isDefaultEvent && (
              <Button
                variant="secondary"
                size="md"
                leftIcon={
                  <RotateCcw
                    className="h-4 w-4"
                    strokeWidth={1.75}
                    aria-hidden="true"
                  />
                }
                onClick={handleResetActive}
              >
                Use Default Event
              </Button>
            )}

            {hasFilters && (
              <Button variant="ghost" size="md" onClick={handleResetFilters}>
                Clear filters
              </Button>
            )}
          </div>
        </Card>

        {loading ? (
          <LoadingState label="Loading events..." />
        ) : endpointUnavailable ? (
          <EmptyState
            icon={<Compass className="h-5 w-5" strokeWidth={1.75} />}
            title="Events backend endpoint is not available yet"
            description="GET /api/v1/events returned 404 on this server."
            action={
              <Link
                to="/schedule"
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-sm)] bg-[var(--accent)] px-4 text-sm font-semibold text-[var(--accent-fg)] hover:bg-[var(--accent-hover)]"
              >
                <span>Go to Schedule</span>
                <ArrowRight
                  className="h-4 w-4"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
              </Link>
            }
          />
        ) : events.length === 0 ? (
          <Card
            variant="operate"
            padding="lg"
            className="flex flex-col items-center gap-4 text-center"
          >
            <Mascot pose="empty" size="md" />
            <div className="max-w-md space-y-1">
              <h2 className="font-display text-xl font-semibold text-[var(--text)]">
                No events match your current filters
              </h2>
              <p className="text-sm text-[var(--text-muted)]">
                {hasFilters
                  ? "Clear filters or try a different search phrase to see all available events."
                  : canManage
                  ? "Create your first event to start planning shifts and assigning staff."
                  : "Check back later for newly published volunteer events."}
              </p>
            </div>
            {hasFilters ? (
              <Button variant="secondary" onClick={handleResetFilters}>
                Reset filters
              </Button>
            ) : canManage ? (
              <Button variant="primary" onClick={() => setEditorOpen(true)}>
                Create Event
              </Button>
            ) : null}
          </Card>
        ) : (
          <div className="space-y-4">
            <p className="text-sm text-[var(--text-muted)] tabular-nums">
              Showing {events.length} of {total} event{total === 1 ? "" : "s"}
            </p>

            <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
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
                const missingFields = event.missing_fields ?? [];

                const primaryCoverUrl = resolveEventCoverUrl(
                  event.cover_image_url,
                  event.category
                );
                const coverKey = `${event.id}:${primaryCoverUrl}`;
                const failStage: 0 | 1 | 2 = coverFailures[coverKey] ?? 0;
                const coverUrl =
                  failStage === 0
                    ? primaryCoverUrl
                    : failStage === 1 &&
                      primaryCoverUrl !== DEFAULT_EVENT_COVER_URL
                    ? DEFAULT_EVENT_COVER_URL
                    : "";
                const showCover = Boolean(coverUrl && failStage < 2);

                return (
                  <Card
                    key={event.id}
                    variant="ticket"
                    padding="none"
                    className="flex flex-col overflow-hidden hover:-translate-y-0.5"
                  >
                    {showCover && (
                      <div className="aspect-[16/9] w-full overflow-hidden border-b border-[var(--border)] bg-[var(--surface-subtle)]">
                        <img
                          src={coverUrl}
                          alt=""
                          loading="lazy"
                          className="h-full w-full object-cover"
                          onError={() =>
                            setCoverFailures((prev) => ({
                              ...prev,
                              [coverKey]:
                                prev[coverKey] === 1 ||
                                primaryCoverUrl === DEFAULT_EVENT_COVER_URL
                                  ? 2
                                  : 1,
                            }))
                          }
                        />
                      </div>
                    )}
                    <div className="flex flex-1 flex-col justify-between p-6">
                    <div className="space-y-4">
                      <div className="flex flex-wrap items-center gap-2">
                        <StatusBadge tone={STATUS_TONE[event.status]}>
                          {STATUS_LABELS[event.status]}
                        </StatusBadge>
                        {event.beginner_friendly && (
                          <StatusBadge
                            tone="info"
                            icon={
                              <Compass
                                className="h-3 w-3"
                                strokeWidth={1.75}
                              />
                            }
                          >
                            Beginner friendly
                          </StatusBadge>
                        )}
                        {isActive && (
                          <StatusBadge tone="lantern">Active</StatusBadge>
                        )}
                        {event.category && (
                          <StatusBadge tone="neutral">
                            {formatCategoryLabel(event.category)}
                          </StatusBadge>
                        )}
                        {(() => {
                          const linkCount = countSafeSocialLinks(event.social_links);
                          if (linkCount === 0) return null;
                          return (
                            <span className="inline-flex items-center rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-0.5 text-xs font-medium text-[var(--text-muted)] tabular-nums">
                              {linkCount} {linkCount === 1 ? "link" : "links"}
                            </span>
                          );
                        })()}
                      </div>

                      <div>
                        <h2 className="font-display text-[22px] font-semibold leading-snug text-[var(--text)]">
                          {event.title}
                        </h2>
                        <p className="mt-0.5 font-mono text-xs text-[var(--text-muted)]">
                          {event.id}
                        </p>
                        {event.description && (
                          <p className="mt-2 line-clamp-3 text-sm leading-relaxed text-[var(--text-secondary)]">
                            {event.description}
                          </p>
                        )}
                      </div>

                      <div className="space-y-2 text-sm text-[var(--text-secondary)]">
                        {dateRange && (
                          <p className="flex items-center gap-2 tabular-nums">
                            <CalendarDays
                              className="h-4 w-4 shrink-0 text-[var(--accent)]"
                              strokeWidth={1.75}
                              aria-hidden="true"
                            />
                            <span>{dateRange}</span>
                          </p>
                        )}
                        {(event.location_name || event.address) && (
                          <p className="flex items-start gap-2">
                            <MapPin
                              className="mt-0.5 h-4 w-4 shrink-0 text-[var(--lantern)]"
                              strokeWidth={1.75}
                              aria-hidden="true"
                            />
                            <span>
                              {event.location_name || event.address}
                              {event.assembly_point && (
                                <span className="block text-xs text-[var(--text-muted)]">
                                  Meet at: {event.assembly_point}
                                </span>
                              )}
                            </span>
                          </p>
                        )}
                      </div>

                      {canManage && (
                        <div className="space-y-1.5 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] p-3 text-xs">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-[var(--text)]">
                              Completeness
                            </span>
                            <span className="font-semibold tabular-nums text-[var(--text)]">
                              {pct}%
                            </span>
                          </div>
                          <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--border)]">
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
                            <p className="text-[var(--warning-fg)]">
                              Missing: {missingFields.slice(0, 2).join(" · ")}
                              {missingFields.length > 2
                                ? ` +${missingFields.length - 2}`
                                : ""}
                            </p>
                          )}
                        </div>
                      )}
                    </div>

                    <div className="ticket-divider mt-5 pt-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <Link
                            to={`/events/${encodeURIComponent(event.id)}`}
                            className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--border-strong)] bg-[var(--surface)] px-3 text-[13px] font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-hover)] sm:min-h-[36px]"
                          >
                            <span>Open Event</span>
                            <ArrowRight
                              className="h-4 w-4"
                              strokeWidth={1.75}
                              aria-hidden="true"
                            />
                          </Link>

                          {canSwitchActive && (
                            <Button
                              variant={isActive ? "secondary" : "primary"}
                              size="sm"
                              disabled={isActive}
                              leftIcon={
                                isActive ? (
                                  <CheckCircle2
                                    className="h-4 w-4 text-[var(--success-fg)]"
                                    strokeWidth={1.75}
                                    aria-hidden="true"
                                  />
                                ) : undefined
                              }
                              onClick={() => handleSetActive(event)}
                            >
                              {isActive ? "Selected" : "Set Active"}
                            </Button>
                          )}

                          {isVolunteer && event.status === "published" && (
                            <Button
                              variant={
                                event.is_enrolled ? "danger-outline" : "primary"
                              }
                              size="sm"
                              loading={isBusy}
                              disabled={busyEventId !== null && !isBusy}
                              onClick={() => void handleEnrollToggle(event)}
                            >
                              {event.is_enrolled ? "Leave Event" : "Enroll"}
                            </Button>
                          )}
                        </div>
                      </div>
                    </div>
                    </div>
                  </Card>
                );
              })}
            </div>
          </div>
        )}
      </PageContainer>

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
