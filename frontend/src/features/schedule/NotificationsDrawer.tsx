import { useCallback, useEffect, useState } from "react";
import { Bell, Check, CheckCheck, RefreshCw } from "lucide-react";
import {
  listEventLog,
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from "../../shared/api/endpoints";
import { useAuth } from "../../shared/auth/AuthContext";
import { useActiveEvent } from "../../shared/auth/EventContext";
import type {
  EventLogItem,
  NotificationCategory,
  NotificationItem,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Select } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Modal } from "../../shared/ui/Modal";
import { useToast } from "../../shared/ui/ToastProvider";
import { formatRelativeTime } from "../../shared/utils/format";

const POLL_INTERVAL_MS = 20_000;

type DrawerTab = "notifications" | "event_log";

const EVENT_TYPE_OPTIONS = [
  { value: "", label: "All events" },
  { value: "quick_swap", label: "Quick Swap" },
  { value: "volunteer_signup", label: "Volunteer Sign-up" },
  { value: "volunteer_drop", label: "Volunteer Drop" },
  { value: "availability_updated", label: "Availability Updated" },
  { value: "profile_claimed", label: "Profile Claimed" },
  { value: "walk_in_applied", label: "Walk-in Applied" },
  { value: "application_withdrawn", label: "Application Withdrawn" },
];

const NOTIFICATION_CATEGORY_OPTIONS: Array<{
  value: NotificationCategory | "";
  label: string;
}> = [
  { value: "", label: "All categories" },
  { value: "shift", label: "Shift" },
  { value: "confirmation", label: "Confirmation" },
  { value: "staffing_alert", label: "Staffing alert" },
  { value: "swap", label: "Swap" },
  { value: "training", label: "Training" },
  { value: "governance", label: "Governance" },
  { value: "system", label: "System" },
];

const CATEGORY_BADGE_STYLES: Record<NotificationCategory, string> = {
  shift:
    "border-[var(--neutral-border)] bg-[var(--neutral-bg)] text-[var(--neutral)]",
  confirmation:
    "border-[var(--info-border)] bg-[var(--info-bg)] text-[var(--info)]",
  staffing_alert:
    "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger)]",
  swap: "border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning)]",
  training:
    "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success)]",
  governance:
    "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]",
  system:
    "border-[var(--neutral-border)] bg-[var(--neutral-bg)] text-[var(--neutral)]",
};

const CATEGORY_LABELS: Record<NotificationCategory, string> = {
  shift: "Shift",
  confirmation: "Confirmation",
  staffing_alert: "Staffing alert",
  swap: "Swap",
  training: "Training",
  governance: "Governance",
  system: "System",
};

export function NotificationsDrawerButton() {
  const { user } = useAuth();
  const { activeEventId, activeEventTitle } = useActiveEvent();
  const toast = useToast();
  const isOrganizer = user?.role === "organizer";

  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<DrawerTab>("notifications");
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loadingNotifs, setLoadingNotifs] = useState(false);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [markingAll, setMarkingAll] = useState(false);
  const [categoryFilter, setCategoryFilter] = useState<
    NotificationCategory | ""
  >("");
  const [activeEventOnly, setActiveEventOnly] = useState(true);

  const [eventLog, setEventLog] = useState<EventLogItem[]>([]);
  const [eventTypeFilter, setEventTypeFilter] = useState("");
  const [loadingLog, setLoadingLog] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const fetchNotifications = useCallback(
    async (silent = false) => {
      if (!user) return;
      if (!silent) setLoadingNotifs(true);
      try {
        const res = await listNotifications({
          limit: 50,
          category: categoryFilter || undefined,
          event_id: activeEventOnly ? activeEventId : undefined,
          all_events: activeEventOnly ? undefined : true,
        });
        setNotifications(res.items);
        setUnreadCount(res.unread_count);
        if (!silent) setError(null);
      } catch (err) {
        if (!silent) setError(err);
      } finally {
        setLoadingNotifs(false);
      }
    },
    [user, categoryFilter, activeEventOnly, activeEventId]
  );

  const fetchEventLog = useCallback(
    async (silent = false) => {
      if (!isOrganizer) return;
      if (!silent) setLoadingLog(true);
      try {
        const res = await listEventLog({
          event_type: eventTypeFilter || undefined,
          limit: 100,
        });
        setEventLog(res.items);
        if (!silent) setError(null);
      } catch (err) {
        if (!silent) setError(err);
      } finally {
        setLoadingLog(false);
      }
    },
    [isOrganizer, eventTypeFilter]
  );

  useEffect(() => {
    if (!user) return;
    void fetchNotifications(true);
  }, [user, fetchNotifications]);

  // 20-second visibility-aware polling for unread count badge
  useEffect(() => {
    if (!user) return;
    const intervalId = window.setInterval(() => {
      if (!document.hidden) {
        void fetchNotifications(true);
      }
    }, POLL_INTERVAL_MS);

    const handleVisibility = () => {
      if (!document.hidden) {
        void fetchNotifications(true);
      }
    };
    document.addEventListener("visibilitychange", handleVisibility);

    return () => {
      window.clearInterval(intervalId);
      document.removeEventListener("visibilitychange", handleVisibility);
    };
  }, [user, fetchNotifications]);

  useEffect(() => {
    if (!open) return;
    void fetchNotifications(false);
    if (isOrganizer && tab === "event_log") {
      void fetchEventLog(false);
    }
  }, [open, tab, isOrganizer, fetchNotifications, fetchEventLog]);

  if (!user) return null;

  const handleMarkRead = async (item: NotificationItem) => {
    if (item.is_read) return;
    setBusyId(item.id);
    setError(null);
    try {
      const updated = await markNotificationRead(item.id, item.event_id);
      setNotifications((prev) =>
        prev.map((n) => (n.id === item.id ? updated : n))
      );
      setUnreadCount((prev) => Math.max(0, prev - 1));
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setBusyId(null);
    }
  };

  const handleMarkAllRead = async () => {
    if (unreadCount === 0) return;
    setMarkingAll(true);
    setError(null);
    try {
      await markAllNotificationsRead();
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
      setUnreadCount(0);
      toast.success("All notifications marked as read.");
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setMarkingAll(false);
    }
  };

  return (
    <>
      <Button
        variant="secondary"
        size="sm"
        aria-label={
          unreadCount > 0
            ? `Notifications (${unreadCount} unread)`
            : "Notifications"
        }
        leftIcon={<Bell className="h-4 w-4" aria-hidden="true" />}
        onClick={() => setOpen(true)}
      >
        <span>Alerts</span>
        {unreadCount > 0 && (
          <span className="ml-1 inline-flex min-w-[20px] items-center justify-center rounded-full bg-[var(--danger)] px-1.5 py-0.5 text-[11px] font-bold leading-none text-white">
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        )}
      </Button>

      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title={isOrganizer ? "Alerts & Event Log" : "Notifications"}
        subtitle={
          unreadCount > 0
            ? `${unreadCount} unread update${unreadCount === 1 ? "" : "s"}`
            : "You are all caught up."
        }
        maxWidthClass="md:max-w-xl"
        footer={
          <div className="flex w-full flex-wrap items-center justify-between gap-2">
            <Button
              variant="secondary"
              size="sm"
              loading={loadingNotifs || loadingLog}
              leftIcon={<RefreshCw className="h-4 w-4" aria-hidden="true" />}
              onClick={() => {
                void fetchNotifications(false);
                if (isOrganizer && tab === "event_log") {
                  void fetchEventLog(false);
                }
              }}
            >
              Refresh
            </Button>
            <div className="flex items-center gap-2">
              {tab === "notifications" && unreadCount > 0 && (
                <Button
                  variant="secondary"
                  size="sm"
                  loading={markingAll}
                  leftIcon={
                    <CheckCheck className="h-4 w-4" aria-hidden="true" />
                  }
                  onClick={() => void handleMarkAllRead()}
                >
                  Mark all read
                </Button>
              )}
              <Button variant="primary" size="sm" onClick={() => setOpen(false)}>
                Close
              </Button>
            </div>
          </div>
        }
      >
        <div className="space-y-4">
          {isOrganizer && (
            <div
              role="tablist"
              aria-label="Alerts sections"
              className="grid grid-cols-2 gap-2"
            >
              <button
                type="button"
                role="tab"
                aria-selected={tab === "notifications"}
                onClick={() => setTab("notifications")}
                className={`min-h-[44px] rounded-[var(--radius-md)] border px-3 text-sm font-semibold transition-colors ${
                  tab === "notifications"
                    ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                    : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)]"
                }`}
              >
                Notifications ({unreadCount})
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === "event_log"}
                onClick={() => setTab("event_log")}
                className={`min-h-[44px] rounded-[var(--radius-md)] border px-3 text-sm font-semibold transition-colors ${
                  tab === "event_log"
                    ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                    : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)]"
                }`}
              >
                Event Log
              </button>
            </div>
          )}

          <ErrorBanner error={error} onDismiss={() => setError(null)} />

          {tab === "notifications" ? (
            <div className="space-y-3">
              <div className="grid gap-2 sm:grid-cols-2 sm:items-end">
                <Select
                  id="notifications-category-filter"
                  label="Category"
                  value={categoryFilter}
                  onChange={(e) =>
                    setCategoryFilter(
                      e.target.value as NotificationCategory | ""
                    )
                  }
                >
                  {NOTIFICATION_CATEGORY_OPTIONS.map((opt) => (
                    <option key={opt.label} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </Select>
                <button
                  type="button"
                  aria-pressed={activeEventOnly}
                  onClick={() => setActiveEventOnly((prev) => !prev)}
                  className={`inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-[var(--radius-md)] border px-3 text-sm font-semibold transition-colors ${
                    activeEventOnly
                      ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]"
                      : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-subtle)]"
                  }`}
                >
                  <span className="truncate">
                    Active event only ({activeEventTitle ?? activeEventId})
                  </span>
                </button>
              </div>

              {loadingNotifs && notifications.length === 0 ? (
                <LoadingState label="Loading notifications..." variant="inline" />
              ) : notifications.length === 0 ? (
                <EmptyState
                  icon={<Bell className="h-5 w-5" />}
                  mascot={false}
                  title="No notifications yet"
                  description="Shift swaps, sign-ups, drops, and live staffing alerts will appear here."
                />
              ) : (
                <div className="space-y-2.5">
                  {notifications.map((item) => (
                    <Card
                      key={item.id}
                      padding="sm"
                      accent={item.is_read ? "none" : "info"}
                      className={
                        item.is_read ? "opacity-80" : "bg-[var(--surface)]"
                      }
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0 space-y-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <p className="text-sm font-semibold text-[var(--text)]">
                              {item.title}
                            </p>
                            {item.category && (
                              <span
                                className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${
                                  CATEGORY_BADGE_STYLES[item.category] ??
                                  "border-[var(--neutral-border)] bg-[var(--neutral-bg)] text-[var(--neutral)]"
                                }`}
                              >
                                {CATEGORY_LABELS[item.category] ?? item.category}
                              </span>
                            )}
                            {!item.is_read && (
                              <span className="rounded-full border border-[var(--info-border)] bg-[var(--info-bg)] px-2 py-0.5 text-[11px] font-semibold text-[var(--info)]">
                                New
                              </span>
                            )}
                          </div>
                          <p className="text-xs leading-relaxed text-[var(--text-muted)]">
                            {item.message}
                          </p>
                          <p className="text-[11px] text-[var(--text-subtle)]">
                            {formatRelativeTime(item.created_at)}
                            {item.shift_id ? ` · Shift: ${item.shift_id}` : ""}
                          </p>
                        </div>
                        {!item.is_read && (
                          <Button
                            variant="ghost"
                            size="sm"
                            loading={busyId === item.id}
                            aria-label={`Mark notification "${item.title}" as read`}
                            leftIcon={
                              <Check className="h-4 w-4" aria-hidden="true" />
                            }
                            onClick={() => void handleMarkRead(item)}
                            className="shrink-0"
                          >
                            Read
                          </Button>
                        )}
                      </div>
                    </Card>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-3">
              <Select
                id="event-log-type-filter"
                label="Filter by event type"
                value={eventTypeFilter}
                onChange={(e) => setEventTypeFilter(e.target.value)}
              >
                {EVENT_TYPE_OPTIONS.map((opt) => (
                  <option key={opt.label} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </Select>

              {loadingLog && eventLog.length === 0 ? (
                <LoadingState label="Loading event log..." variant="inline" />
              ) : eventLog.length === 0 ? (
                <EmptyState
                  mascot={false}
                  title="No event log entries"
                  description="Operational actions will be recorded here chronologically without any personal contact details."
                />
              ) : (
                <div className="divide-y divide-[var(--border)] overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)]">
                  {eventLog.map((entry) => (
                    <div
                      key={entry.id}
                      className="space-y-1 bg-[var(--surface)] p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2 py-0.5 font-mono font-semibold text-[var(--text)]">
                          {entry.event_type}
                        </span>
                        <span className="text-[var(--text-subtle)]">
                          {formatRelativeTime(entry.created_at)}
                        </span>
                      </div>
                      <p className="text-[var(--text)]">{entry.summary}</p>
                      <p className="text-[var(--text-subtle)]">
                        {entry.shift_id ? `Shift: ${entry.shift_id}` : "Event-level"}
                        {entry.actor_role ? ` · Actor: ${entry.actor_role}` : ""}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </Modal>
    </>
  );
}
