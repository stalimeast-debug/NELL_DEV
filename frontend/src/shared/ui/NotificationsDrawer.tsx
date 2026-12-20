import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  Bell,
  Check,
  CheckCheck,
  Clock,
  Flag,
  Info,
  Mail,
  RefreshCw,
  Repeat2,
} from "lucide-react";
import {
  listEventLog,
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from "../api/endpoints";
import { useAuth } from "../auth/AuthContext";
import { useActiveEvent } from "../auth/EventContext";
import type {
  EventLogItem,
  NotificationCategory,
  NotificationItem,
} from "../types/api";
import { formatRelativeTime } from "../utils/format";
import { Button } from "./Button";
import { Drawer } from "./Drawer";
import { ErrorBanner, extractErrorMessage } from "./ErrorBanner";
import { SelectField } from "./Input";
import { LoadingState } from "./LoadingState";
import { Mascot } from "./Mascot";
import { StatusBadge, type BadgeTone } from "./StatusBadge";
import { useToast } from "./ToastProvider";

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
  { value: "shift_invitation", label: "Shift invitation" },
  { value: "shift_removed", label: "Shift removed" },
  { value: "confirmation", label: "Confirmation" },
  { value: "staffing_alert", label: "Staffing alert" },
  { value: "swap", label: "Swap" },
  { value: "training", label: "Training" },
  { value: "governance", label: "Governance" },
  { value: "system", label: "System" },
];

const CATEGORY_TONES: Record<NotificationCategory, BadgeTone> = {
  shift: "neutral",
  shift_invitation: "info",
  shift_removed: "danger",
  confirmation: "info",
  staffing_alert: "danger",
  swap: "warn",
  training: "ok",
  governance: "info",
  system: "neutral",
};

const CATEGORY_LABELS: Record<NotificationCategory, string> = {
  shift: "Shift",
  shift_invitation: "Shift invitation",
  shift_removed: "Shift removed",
  confirmation: "Confirmation",
  staffing_alert: "Staffing alert",
  swap: "Swap",
  training: "Training",
  governance: "Governance",
  system: "System",
};

export interface NotificationsDrawerProps {
  open: boolean;
  onClose: () => void;
  hideMascot?: boolean;
  onUnreadCountChange?: (count: number) => void;
}

export function NotificationsDrawer({
  open,
  onClose,
  hideMascot = false,
  onUnreadCountChange,
}: NotificationsDrawerProps) {
  const { user } = useAuth();
  const { activeEventId, activeEventTitle } = useActiveEvent();
  const navigate = useNavigate();
  const toast = useToast();
  const isOrganizer = user?.role === "organizer";
  const canAccessNotifications = Boolean(user && user.role !== "admin");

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

  useEffect(() => {
    onUnreadCountChange?.(user ? unreadCount : 0);
  }, [unreadCount, user, onUnreadCountChange]);

  const fetchNotifications = useCallback(
    async (silent = false) => {
      if (!canAccessNotifications) return;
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
    [canAccessNotifications, categoryFilter, activeEventOnly, activeEventId]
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
    if (!canAccessNotifications) {
      setNotifications([]);
      setUnreadCount(0);
      setEventLog([]);
      setError(null);
      return;
    }
    void fetchNotifications(true);
  }, [canAccessNotifications, fetchNotifications]);

  // Single global 20-second visibility-aware polling loop for roles with access.
  useEffect(() => {
    if (!canAccessNotifications) return;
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
  }, [canAccessNotifications, fetchNotifications]);

  useEffect(() => {
    if (!open || !canAccessNotifications) return;
    void fetchNotifications(false);
    if (isOrganizer && tab === "event_log") {
      void fetchEventLog(false);
    }
  }, [open, canAccessNotifications, tab, isOrganizer, fetchNotifications, fetchEventLog]);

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
    <Drawer
      open={open}
      onClose={onClose}
      title={isOrganizer ? "Alerts & Event Log" : "Notifications"}
      subtitle={
        !user
          ? "Sign in to receive shift updates"
          : !canAccessNotifications
          ? "Scoped to event staff and volunteers"
          : unreadCount > 0
          ? `${unreadCount} unread update${unreadCount === 1 ? "" : "s"}`
          : "You are all caught up."
      }
      headerAction={
        canAccessNotifications && tab === "notifications" && unreadCount > 0 ? (
          <Button
            variant="ghost"
            size="sm"
            loading={markingAll}
            leftIcon={<CheckCheck className="h-4 w-4" strokeWidth={1.75} />}
            onClick={() => void handleMarkAllRead()}
          >
            Read all
          </Button>
        ) : undefined
      }
    >
      {!user ? (
        <div className="flex flex-col items-center gap-3 py-8 text-center">
          {hideMascot ? (
            <span
              className="flex h-12 w-12 items-center justify-center rounded-full bg-[var(--surface-subtle)] text-[var(--text-muted)]"
              aria-hidden="true"
            >
              <Bell className="h-5 w-5" strokeWidth={1.75} />
            </span>
          ) : (
            <Mascot pose="empty" size="md" />
          )}
          <p className="text-base font-semibold text-[var(--text)]">
            Sign in for live alerts
          </p>
          <p className="max-w-xs text-sm text-[var(--text-muted)]">
            Shift confirmations, swaps, and staffing alerts are shown here once you sign in.
          </p>
        </div>
      ) : !canAccessNotifications ? (
        <div className="flex flex-col items-center gap-3 py-8 text-center">
          <span
            className="flex h-12 w-12 items-center justify-center rounded-full bg-[var(--surface-subtle)] text-[var(--text-muted)]"
            aria-hidden="true"
          >
            <Bell className="h-5 w-5" strokeWidth={1.75} />
          </span>
          <p className="text-base font-semibold text-[var(--text)]">
            No event shift alerts for Admin
          </p>
          <p className="max-w-xs text-sm text-[var(--text-muted)]">
            Live shift notifications are scoped to Organizer, Coordinator, and Volunteer accounts.
          </p>
        </div>
      ) : (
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
                className={`min-h-[44px] rounded-[var(--radius-sm)] border px-3 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] ${
                  tab === "notifications"
                    ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                    : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-secondary)] hover:bg-[var(--surface-subtle)]"
                }`}
              >
                Notifications ({unreadCount})
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === "event_log"}
                onClick={() => setTab("event_log")}
                className={`min-h-[44px] rounded-[var(--radius-sm)] border px-3 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] ${
                  tab === "event_log"
                    ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                    : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-secondary)] hover:bg-[var(--surface-subtle)]"
                }`}
              >
                Event Log
              </button>
            </div>
          )}

          <ErrorBanner error={error} onDismiss={() => setError(null)} />

          {tab === "notifications" ? (
            <div className="space-y-3">
              <div className="grid gap-2 sm:grid-cols-1">
                <SelectField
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
                </SelectField>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    aria-pressed={activeEventOnly}
                    onClick={() => setActiveEventOnly((prev) => !prev)}
                    className={`inline-flex min-h-[44px] flex-1 items-center justify-center rounded-[var(--radius-sm)] border px-3 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] ${
                      activeEventOnly
                        ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent-soft-fg)]"
                        : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-subtle)]"
                    }`}
                  >
                    <span className="truncate">
                      Active event only ({activeEventTitle ?? activeEventId})
                    </span>
                  </button>
                  <Button
                    variant="secondary"
                    size="sm"
                    loading={loadingNotifs}
                    aria-label="Refresh notifications"
                    leftIcon={
                      <RefreshCw className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                    }
                    onClick={() => void fetchNotifications(false)}
                  >
                    Refresh
                  </Button>
                </div>
              </div>

              {loadingNotifs && notifications.length === 0 ? (
                <LoadingState label="Loading notifications..." variant="inline" />
              ) : notifications.length === 0 ? (
                <div className="flex flex-col items-center gap-3 py-8 text-center">
                  {hideMascot ? (
                    <span
                      className="flex h-12 w-12 items-center justify-center rounded-full bg-[var(--surface-subtle)] text-[var(--text-muted)]"
                      aria-hidden="true"
                    >
                      <Bell className="h-5 w-5" strokeWidth={1.75} />
                    </span>
                  ) : (
                    <Mascot pose="empty" size="md" />
                  )}
                  <p className="text-base font-semibold text-[var(--text)]">
                    No notifications right now
                  </p>
                  <p className="max-w-xs text-sm text-[var(--text-muted)]">
                    Shift swaps, sign-ups, drops, and live staffing alerts will appear here.
                  </p>
                </div>
              ) : (
                <div className="divide-y divide-[var(--border)]">
                  {notifications.map((item) => {
                    const Icon =
                      item.category === "staffing_alert" ||
                      item.category === "shift_removed"
                        ? AlertTriangle
                        : item.category === "shift_invitation"
                        ? Mail
                        : item.category === "confirmation"
                        ? Clock
                        : item.category === "swap"
                        ? Repeat2
                        : Info;

                    return (
                      <div
                        key={item.id}
                        className={`py-4 first:pt-1 ${item.is_read ? "opacity-75" : ""}`}
                      >
                        <div className="flex items-start gap-2.5">
                          <span
                            className={`mt-0.5 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-[var(--radius-sm)] ${
                              item.category === "staffing_alert" ||
                              item.category === "shift_removed"
                                ? "bg-[var(--danger-bg)] text-[var(--danger-fg)]"
                                : item.category === "confirmation"
                                ? "bg-[var(--warning-bg)] text-[var(--warning-fg)]"
                                : "bg-[var(--accent-soft)] text-[var(--accent-soft-fg)]"
                            }`}
                            aria-hidden="true"
                          >
                            <Icon className="h-4 w-4" strokeWidth={1.75} />
                          </span>
                          <div className="min-w-0 flex-1">
                            <p className="text-sm font-semibold text-[var(--text)]">
                              {item.title}
                            </p>
                            <p className="mt-1 text-sm leading-relaxed text-[var(--text-secondary)]">
                              {item.message}
                            </p>
                            <div className="mt-2 flex flex-wrap items-center gap-2">
                              <span className="text-xs text-[var(--text-muted)] tabular-nums">
                                {formatRelativeTime(item.created_at)}
                                {item.shift_id ? ` · Shift: ${item.shift_id}` : ""}
                              </span>
                              {item.category && (
                                <StatusBadge tone={CATEGORY_TONES[item.category] ?? "neutral"}>
                                  {CATEGORY_LABELS[item.category] ?? item.category}
                                </StatusBadge>
                              )}
                              {!item.is_read && (
                                <StatusBadge
                                  tone="lantern"
                                  icon={<Bell className="h-3 w-3" strokeWidth={1.75} />}
                                >
                                  New
                                </StatusBadge>
                              )}
                            </div>
                            {item.category === "shift_removed" && (
                              <div className="mt-2.5 flex flex-wrap gap-2">
                                <Button
                                  variant="secondary"
                                  size="sm"
                                  className="min-h-[44px]"
                                  leftIcon={
                                    <ArrowRight
                                      className="h-4 w-4"
                                      strokeWidth={1.75}
                                      aria-hidden="true"
                                    />
                                  }
                                  onClick={() => {
                                    onClose();
                                    navigate("/my-schedule#open-shifts");
                                  }}
                                >
                                  Find replacement shift
                                </Button>
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  className="min-h-[44px]"
                                  leftIcon={
                                    <Flag
                                      className="h-4 w-4"
                                      strokeWidth={1.75}
                                      aria-hidden="true"
                                    />
                                  }
                                  onClick={() => {
                                    onClose();
                                    navigate("/complaints", {
                                      state: {
                                        prefillCategory: "removal_dispute",
                                        prefillText: `Disputing shift removal${
                                          item.shift_id
                                            ? ` (${item.shift_id})`
                                            : ""
                                        }: ${item.message}`,
                                      },
                                    });
                                  }}
                                >
                                  Contest removal
                                </Button>
                              </div>
                            )}
                            {!item.is_read && (
                              <div className="mt-2.5">
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  loading={busyId === item.id}
                                  aria-label={`Mark notification "${item.title}" as read`}
                                  leftIcon={
                                    <Check className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                                  }
                                  onClick={() => void handleMarkRead(item)}
                                >
                                  Mark as read
                                </Button>
                              </div>
                            )}
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap items-end gap-2">
                <div className="min-w-0 flex-1">
                  <SelectField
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
                  </SelectField>
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  loading={loadingLog}
                  aria-label="Refresh event log"
                  leftIcon={
                    <RefreshCw className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                  }
                  onClick={() => void fetchEventLog(false)}
                >
                  Refresh
                </Button>
              </div>

              {loadingLog && eventLog.length === 0 ? (
                <LoadingState label="Loading event log..." variant="inline" />
              ) : eventLog.length === 0 ? (
                <div className="flex flex-col items-center gap-2 py-8 text-center">
                  <p className="text-base font-semibold text-[var(--text)]">
                    No event log entries
                  </p>
                  <p className="max-w-xs text-sm text-[var(--text-muted)]">
                    Operational actions will be recorded here chronologically without personal contact details.
                  </p>
                </div>
              ) : (
                <div className="divide-y divide-[var(--border)] overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)]">
                  {eventLog.map((entry) => (
                    <div key={entry.id} className="space-y-1 p-3 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="rounded bg-[var(--surface-subtle)] px-2 py-0.5 font-mono font-semibold text-[var(--text)]">
                          {entry.event_type}
                        </span>
                        <span className="text-[var(--text-muted)] tabular-nums">
                          {formatRelativeTime(entry.created_at)}
                        </span>
                      </div>
                      <p className="text-sm text-[var(--text)]">{entry.summary}</p>
                      <p className="text-[var(--text-muted)]">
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
      )}
    </Drawer>
  );
}
