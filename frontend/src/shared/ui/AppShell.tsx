import { useEffect, useState, type ReactNode } from "react";
import {
  Link,
  NavLink,
  Outlet,
  useLocation,
  useNavigate,
} from "react-router-dom";
import {
  Bell,
  BookOpen,
  Calendar,
  CalendarCheck,
  CheckSquare,
  ClipboardList,
  Compass,
  Flag,
  HelpCircle,
  LogIn,
  LogOut,
  Scale,
  ShieldCheck,
  Snowflake,
  Sparkles,
  Sun,
  Upload,
} from "lucide-react";
import { getSystemMode } from "../api/endpoints";
import { useAuth } from "../auth/AuthContext";
import { useActiveEvent } from "../auth/EventContext";
import type { Role } from "../types/api";
import { AlmanacMark } from "./AlmanacMark";
import { CookieNotice } from "./CookieNotice";
import { NotificationsDrawer } from "./NotificationsDrawer";
import {
  ONBOARDING_DISMISSED_KEY,
  OnboardingGuideModal,
} from "./OnboardingGuideModal";
import { PageContainer } from "./PageContainer";
import { useTheme } from "./ThemeContext";

interface NavItem {
  to: string;
  label: string;
  matchPrefix?: string;
  icon: ReactNode;
}

const NAV_BY_ROLE: Record<Role | "public", NavItem[]> = {
  admin: [
    {
      to: "/admin/accounts",
      label: "Accounts",
      icon: <ShieldCheck className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/events",
      label: "Events",
      icon: <Compass className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/trainings",
      label: "Trainings",
      icon: <BookOpen className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/charter",
      label: "Charter",
      icon: <Scale className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/admin/complaints",
      label: "Complaints",
      icon: <Flag className="h-4 w-4" strokeWidth={1.75} />,
    },
  ],
  organizer: [
    {
      to: "/events",
      label: "Events",
      icon: <Compass className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/import",
      label: "Import",
      icon: <Upload className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/shifts",
      label: "Shifts",
      icon: <ClipboardList className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/checkin",
      matchPrefix: "/checkin",
      label: "Check-in",
      icon: <CheckSquare className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/schedule",
      label: "Schedule",
      icon: <Calendar className="h-4 w-4" strokeWidth={1.75} />,
    },
  ],
  coordinator: [
    {
      to: "/events",
      label: "Events",
      icon: <Compass className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/checkin",
      matchPrefix: "/checkin",
      label: "Check-in",
      icon: <CheckSquare className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/trainings",
      label: "Trainings",
      icon: <BookOpen className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/charter",
      label: "Charter",
      icon: <Scale className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/schedule",
      label: "Schedule",
      icon: <Calendar className="h-4 w-4" strokeWidth={1.75} />,
    },
  ],
  volunteer: [
    {
      to: "/events",
      label: "Events",
      icon: <Compass className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/my-schedule",
      label: "My Shifts",
      icon: <CalendarCheck className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/community",
      label: "Community",
      icon: <Sparkles className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/trainings",
      label: "Trainings",
      icon: <BookOpen className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/schedule",
      label: "Schedule",
      icon: <Calendar className="h-4 w-4" strokeWidth={1.75} />,
    },
  ],
  public: [
    {
      to: "/events",
      label: "Events",
      icon: <Compass className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/trainings",
      label: "Trainings",
      icon: <BookOpen className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/charter",
      label: "Charter",
      icon: <Scale className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/schedule",
      label: "Schedule",
      icon: <Calendar className="h-4 w-4" strokeWidth={1.75} />,
    },
    {
      to: "/login",
      label: "Sign In",
      icon: <LogIn className="h-4 w-4" strokeWidth={1.75} />,
    },
  ],
};

const ROLE_LABELS: Record<Role | "public", string> = {
  admin: "Admin",
  organizer: "Organizer",
  coordinator: "Coordinator",
  volunteer: "Volunteer",
  public: "Public",
};

export function AppShell() {
  const { user, logout } = useAuth();
  const { activeEventId, activeEventTitle, isDefaultEvent } = useActiveEvent();
  const { themeMode, toggleThemeMode } = useTheme();
  const location = useLocation();
  const navigate = useNavigate();

  const roleKey: Role | "public" = user ? user.role : "public";
  const items = NAV_BY_ROLE[roleKey];

  const isCheckinRoute =
    location.pathname === "/checkin" ||
    location.pathname.startsWith("/checkin/");
  const [guideOpen, setGuideOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [storageDetailsOpen, setStorageDetailsOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const [demoEnabled, setDemoEnabled] = useState(false);

  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const res = await getSystemMode();
        if (active) {
          setDemoEnabled(res.demo_enabled);
        }
      } catch {
        // Leave demoEnabled false if mode check is unavailable.
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (isCheckinRoute) {
      setGuideOpen(false);
      setStorageDetailsOpen(false);
      return;
    }
    if (user?.role !== "volunteer") return;
    try {
      if (localStorage.getItem(ONBOARDING_DISMISSED_KEY) !== "1") {
        setGuideOpen(true);
      }
    } catch {
      // Ignore storage errors.
    }
  }, [user?.role, isCheckinRoute]);

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="flex min-h-screen flex-col bg-[var(--bg)] text-[var(--text)]">
      {/* Architectural Masthead — fixed height (56px mobile / 64px desktop), zero shift */}
      <header className="almanac-masthead no-print sticky top-0 z-[var(--z-header)] w-full">
        <div className="mx-auto flex h-full w-full max-w-[var(--container-max)] items-center justify-between gap-2 px-3 sm:px-6 lg:gap-4">
          {/* Left: Brand emblem + wordmark + subtle mode/event badges */}
          <div className="flex min-w-0 items-center gap-2">
            <Link
              to="/events"
              className="flex min-h-[44px] min-w-0 items-center gap-2 rounded-[var(--radius-sm)] text-[var(--masthead-fg)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring-hero)]"
            >
              <AlmanacMark className="h-7 w-7 shrink-0" />
              <span className="truncate font-display text-[15px] font-semibold tracking-tight whitespace-nowrap sm:text-[18px]">
                <span className="sm:hidden">Almanac</span>
                <span className="hidden sm:inline">Winter Almanac</span>
              </span>
            </Link>
            <span className="hidden shrink-0 rounded-full border border-[var(--masthead-border)] bg-[var(--masthead-surface)] px-2 py-0.5 text-[11px] font-medium text-[var(--masthead-muted)] sm:inline-flex">
              {ROLE_LABELS[roleKey]}
            </span>
            {demoEnabled && (
              <span
                title="Demo mode: backed by live SQLite with demo seed accounts"
                className="hidden shrink-0 rounded-full border border-[var(--lantern-border)] bg-[var(--lantern-soft)] px-2 py-0.5 text-[11px] font-semibold text-[var(--lantern-soft-fg)] md:inline-flex"
              >
                Demo
              </span>
            )}
            {!isDefaultEvent && (
              <Link
                to="/events"
                title={`Active event: ${activeEventTitle ?? activeEventId} (click to switch)`}
                className="hidden max-w-[136px] shrink-0 truncate rounded-full border border-[var(--masthead-border)] bg-[var(--masthead-surface)] px-2.5 py-0.5 text-[11px] font-medium text-[var(--masthead-accent)] hover:bg-[var(--masthead-hover)] xl:inline-flex"
              >
                {activeEventTitle ?? activeEventId}
              </Link>
            )}
          </div>

          {/* Center: Full-height stable navigation (lg+ prevents 768px tablet collisions) */}
          <nav
            aria-label="Primary navigation"
            className="hidden h-full items-center lg:flex"
          >
            {items.map((item) => {
              const active = item.matchPrefix
                ? location.pathname.startsWith(item.matchPrefix)
                : location.pathname === item.to;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  aria-current={active ? "page" : undefined}
                  className="almanac-nav-link"
                >
                  <span>{item.label}</span>
                </NavLink>
              );
            })}
          </nav>

          {/* Right: Fixed-geometry utility cluster (all controls >= 44px) */}
          <div className="flex shrink-0 items-center gap-1.5">
            <button
              type="button"
              onClick={toggleThemeMode}
              aria-label={
                themeMode === "newyear"
                  ? "Switch to Standard daylight mode"
                  : "Switch to Winter Almanac mode"
              }
              title={
                themeMode === "newyear"
                  ? "Winter Mode (click for Standard)"
                  : "Standard Mode (click for Winter)"
              }
              className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-[var(--radius-sm)] border border-[var(--masthead-border)] bg-[var(--masthead-surface)] text-[var(--masthead-fg)] transition-colors hover:bg-[var(--masthead-hover)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring-hero)]"
            >
              {themeMode === "newyear" ? (
                <Snowflake
                  className="h-4 w-4 text-[var(--masthead-accent)]"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
              ) : (
                <Sun
                  className="h-4 w-4 text-[var(--masthead-accent)]"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
              )}
            </button>

            <button
              type="button"
              onClick={() => setNotifOpen(true)}
              aria-label={`Open notifications (${unreadCount} unread)`}
              className="relative inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-[var(--radius-sm)] border border-[var(--masthead-border)] bg-[var(--masthead-surface)] text-[var(--masthead-fg)] transition-colors hover:bg-[var(--masthead-hover)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring-hero)]"
            >
              <Bell className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
              {user && unreadCount > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[var(--lantern)] px-1 text-[10px] font-bold text-[var(--lantern-fg)] tabular-nums">
                  {unreadCount > 99 ? "99+" : unreadCount}
                </span>
              )}
            </button>

            {/* Identical slot width on /checkin* so utility icons NEVER shift */}
            {!isCheckinRoute ? (
              <button
                type="button"
                onClick={() => setGuideOpen(true)}
                aria-label="Open quick guide"
                title="Volunteer quick guide"
                className="hidden h-11 w-11 shrink-0 items-center justify-center rounded-[var(--radius-sm)] border border-[var(--masthead-border)] bg-[var(--masthead-surface)] text-[var(--masthead-fg)] transition-colors hover:bg-[var(--masthead-hover)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring-hero)] sm:inline-flex"
              >
                <HelpCircle className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
              </button>
            ) : (
              <span
                className="hidden h-11 w-11 shrink-0 sm:inline-block"
                aria-hidden="true"
              />
            )}

            {user ? (
              <button
                type="button"
                onClick={() => void handleLogout()}
                aria-label="Sign Out"
                className="inline-flex h-11 shrink-0 items-center justify-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--masthead-border)] bg-[var(--masthead-surface)] px-3 text-sm font-semibold text-[var(--masthead-fg)] transition-colors hover:bg-[var(--masthead-hover)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring-hero)]"
              >
                <LogOut className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                <span className="hidden sm:inline">Sign Out</span>
              </button>
            ) : (
              <Link
                to="/login"
                aria-label="Sign In"
                className="inline-flex h-11 shrink-0 items-center justify-center gap-1.5 rounded-[var(--radius-sm)] bg-[var(--lantern)] px-3 text-sm font-semibold text-[var(--lantern-fg)] transition-colors hover:bg-[var(--lantern-hover)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring-hero)]"
              >
                <LogIn className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                <span className="hidden sm:inline">Sign In</span>
              </Link>
            )}
          </div>
        </div>
      </header>

      <main className="w-full flex-1">
        <Outlet />
      </main>

      {!isCheckinRoute && (
        <footer className="no-print border-t border-[var(--border)] bg-[var(--surface)] pb-20 lg:pb-0">
          <PageContainer className="flex flex-wrap items-center justify-between gap-4 py-5 text-sm text-[var(--text-muted)]">
            <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
              <span className="font-display font-semibold text-[var(--text)]">
                Winter Almanac
              </span>
              <Link to="/events" className="hover:text-[var(--text)] hover:underline">
                Events
              </Link>
              <Link to="/schedule" className="hover:text-[var(--text)] hover:underline">
                Public Schedule
              </Link>
              <Link to="/trainings" className="hover:text-[var(--text)] hover:underline">
                Trainings
              </Link>
              <Link to="/charter" className="hover:text-[var(--text)] hover:underline">
                Charter
              </Link>
              {user && (
                <Link
                  to={user.role === "admin" ? "/admin/complaints" : "/complaints"}
                  className="hover:text-[var(--text)] hover:underline"
                >
                  Complaints
                </Link>
              )}
              <button
                type="button"
                onClick={() => setStorageDetailsOpen(true)}
                className="inline-flex min-h-[44px] items-center hover:text-[var(--text)] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] rounded-[var(--radius-xs)] sm:min-h-[36px]"
              >
                Cookies &amp; Storage
              </button>
            </div>
            <button
              type="button"
              onClick={toggleThemeMode}
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface)] px-3 text-xs font-semibold text-[var(--text-secondary)] transition-colors hover:bg-[var(--surface-subtle)] hover:text-[var(--text)] sm:min-h-[36px]"
            >
              {themeMode === "newyear" ? (
                <>
                  <Snowflake
                    className="h-3.5 w-3.5 text-[var(--accent)]"
                    strokeWidth={1.75}
                    aria-hidden="true"
                  />
                  <span>Winter Mode</span>
                </>
              ) : (
                <>
                  <Sun
                    className="h-3.5 w-3.5 text-[var(--lantern)]"
                    strokeWidth={1.75}
                    aria-hidden="true"
                  />
                  <span>Standard Mode</span>
                </>
              )}
            </button>
          </PageContainer>
        </footer>
      )}

      {isCheckinRoute && <div className="h-20 lg:hidden" aria-hidden="true" />}

      {/* Mobile & tablet bottom bar (< 1024px) — fixed 5 clean slots */}
      <nav
        aria-label="Mobile navigation"
        className="no-print fixed inset-x-0 bottom-0 z-[var(--z-header)] border-t border-[var(--border)] bg-[var(--surface)] lg:hidden"
      >
        <div
          className="grid"
          style={{
            gridTemplateColumns: `repeat(${items.length}, minmax(0, 1fr))`,
          }}
        >
          {items.map((item) => {
            const active = item.matchPrefix
              ? location.pathname.startsWith(item.matchPrefix)
              : location.pathname === item.to;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                aria-current={active ? "page" : undefined}
                className={`flex min-h-[60px] flex-col items-center justify-center gap-1 px-0.5 text-center text-xs font-medium transition-colors ${
                  active
                    ? "bg-[var(--accent-soft)] font-semibold text-[var(--accent-soft-fg)]"
                    : "text-[var(--text-muted)] hover:text-[var(--text)]"
                }`}
              >
                <span aria-hidden="true">{item.icon}</span>
                <span className="max-w-full truncate">{item.label}</span>
              </NavLink>
            );
          })}
        </div>
      </nav>

      <NotificationsDrawer
        open={notifOpen}
        onClose={() => setNotifOpen(false)}
        hideMascot={isCheckinRoute}
        onUnreadCountChange={setUnreadCount}
      />

      {!isCheckinRoute && (
        <>
          <CookieNotice
            detailsOpen={storageDetailsOpen}
            onOpenDetails={() => setStorageDetailsOpen(true)}
            onCloseDetails={() => setStorageDetailsOpen(false)}
          />
          <OnboardingGuideModal
            open={guideOpen}
            onClose={() => setGuideOpen(false)}
          />
        </>
      )}
    </div>
  );
}
