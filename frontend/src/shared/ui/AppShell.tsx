import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  BookOpen,
  Calendar,
  CalendarCheck,
  CheckSquare,
  ClipboardList,
  Compass,
  HelpCircle,
  LogIn,
  LogOut,
  Radio,
  Scale,
  ShieldCheck,
  Sparkles,
  Upload,
} from "lucide-react";
import {
  ONBOARDING_DISMISSED_KEY,
  OnboardingGuideModal,
} from "../../features/community";
import { getSystemMode } from "../api/endpoints";
import { useAuth } from "../auth/AuthContext";
import { useActiveEvent } from "../auth/EventContext";
import type { Role } from "../types/api";

interface NavItem {
  to: string;
  label: string;
  icon: ReactNode;
}

const NAV_BY_ROLE: Record<Role | "public", NavItem[]> = {
  admin: [
    {
      to: "/admin/accounts",
      label: "Accounts",
      icon: <ShieldCheck className="h-4 w-4" />,
    },
    {
      to: "/events",
      label: "Events",
      icon: <Compass className="h-4 w-4" />,
    },
    {
      to: "/trainings",
      label: "Trainings",
      icon: <BookOpen className="h-4 w-4" />,
    },
    {
      to: "/charter",
      label: "Charter",
      icon: <Scale className="h-4 w-4" />,
    },
    {
      to: "/schedule",
      label: "Schedule",
      icon: <Calendar className="h-4 w-4" />,
    },
  ],
  organizer: [
    {
      to: "/events",
      label: "Events",
      icon: <Compass className="h-4 w-4" />,
    },
    { to: "/import", label: "Import", icon: <Upload className="h-4 w-4" /> },
    {
      to: "/shifts",
      label: "Shifts",
      icon: <ClipboardList className="h-4 w-4" />,
    },
    {
      to: "/checkin",
      label: "Check-in",
      icon: <CheckSquare className="h-4 w-4" />,
    },
    {
      to: "/schedule",
      label: "Schedule",
      icon: <Calendar className="h-4 w-4" />,
    },
  ],
  coordinator: [
    {
      to: "/events",
      label: "Events",
      icon: <Compass className="h-4 w-4" />,
    },
    {
      to: "/checkin",
      label: "Check-in",
      icon: <CheckSquare className="h-4 w-4" />,
    },
    {
      to: "/trainings",
      label: "Trainings",
      icon: <BookOpen className="h-4 w-4" />,
    },
    {
      to: "/charter",
      label: "Charter",
      icon: <Scale className="h-4 w-4" />,
    },
    {
      to: "/schedule",
      label: "Schedule",
      icon: <Calendar className="h-4 w-4" />,
    },
  ],
  volunteer: [
    {
      to: "/events",
      label: "Events",
      icon: <Compass className="h-4 w-4" />,
    },
    {
      to: "/my-schedule",
      label: "My Shifts",
      icon: <CalendarCheck className="h-4 w-4" />,
    },
    {
      to: "/community",
      label: "Community",
      icon: <Sparkles className="h-4 w-4" />,
    },
    {
      to: "/trainings",
      label: "Trainings",
      icon: <BookOpen className="h-4 w-4" />,
    },
    {
      to: "/schedule",
      label: "Schedule",
      icon: <Calendar className="h-4 w-4" />,
    },
  ],
  public: [
    {
      to: "/events",
      label: "Events",
      icon: <Compass className="h-4 w-4" />,
    },
    {
      to: "/trainings",
      label: "Trainings",
      icon: <BookOpen className="h-4 w-4" />,
    },
    {
      to: "/charter",
      label: "Charter",
      icon: <Scale className="h-4 w-4" />,
    },
    {
      to: "/schedule",
      label: "Schedule",
      icon: <Calendar className="h-4 w-4" />,
    },
    { to: "/login", label: "Sign In", icon: <LogIn className="h-4 w-4" /> },
  ],
};

const ORGANIZER_EXTRA_NAV: NavItem[] = [
  {
    to: "/trainings",
    label: "Trainings",
    icon: <BookOpen className="h-4 w-4" />,
  },
  {
    to: "/charter",
    label: "Charter",
    icon: <Scale className="h-4 w-4" />,
  },
];

const VOLUNTEER_EXTRA_NAV: NavItem[] = [
  {
    to: "/charter",
    label: "Charter",
    icon: <Scale className="h-4 w-4" />,
  },
];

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
  const location = useLocation();
  const navigate = useNavigate();
  const roleKey: Role | "public" = user ? user.role : "public";
  const items = NAV_BY_ROLE[roleKey];
  const extraMobileNav =
    roleKey === "organizer"
      ? ORGANIZER_EXTRA_NAV
      : roleKey === "volunteer"
      ? VOLUNTEER_EXTRA_NAV
      : [];
  const desktopItems =
    roleKey === "organizer"
      ? [...items.slice(0, 4), ...ORGANIZER_EXTRA_NAV, items[4]]
      : roleKey === "volunteer"
      ? [...items.slice(0, 4), ...VOLUNTEER_EXTRA_NAV, items[4]]
      : items;

  const isCheckinRoute =
    location.pathname === "/checkin" ||
    location.pathname.startsWith("/checkin/");
  const [guideOpen, setGuideOpen] = useState(false);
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
        // Leave demoEnabled false on unreachable/older backends in AppShell.
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (isCheckinRoute) {
      setGuideOpen(false);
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
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      <header className="no-print sticky top-0 z-30 border-b border-[var(--border)] bg-[var(--surface)]/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-2 px-3 py-2 sm:px-4">
          <div className="flex min-w-0 items-center gap-2.5">
            <Link
              to="/schedule"
              className="flex min-h-[44px] shrink-0 items-center gap-2 text-base font-bold tracking-tight text-[var(--text)]"
            >
              <span
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[var(--radius-sm)] bg-[var(--accent)] text-[var(--accent-fg)]"
                aria-hidden="true"
              >
                <Radio className="h-4 w-4" />
              </span>
              <span className="whitespace-nowrap">Event Shifts</span>
            </Link>
            <span className="shrink-0 rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] px-2.5 py-0.5 text-xs font-semibold text-[var(--accent)]">
              {ROLE_LABELS[roleKey]}
            </span>
            {demoEnabled && (
              <span
                title="Demo mode: backed by live SQLite with demo seed accounts"
                className="shrink-0 rounded-full border border-[var(--neutral-border)] bg-[var(--neutral-bg)] px-2 py-0.5 text-xs font-medium text-[var(--neutral)]"
              >
                Demo
              </span>
            )}
            {!isDefaultEvent && (
              <Link
                to="/events"
                title={`Active event: ${activeEventTitle ?? activeEventId} (click to switch)`}
                className="hidden max-w-[140px] shrink-0 truncate rounded-full border border-[var(--info-border)] bg-[var(--info-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--info)] hover:underline sm:inline-flex"
              >
                {activeEventTitle ?? activeEventId}
              </Link>
            )}
          </div>

          <nav
            aria-label="Primary"
            className="hidden items-center gap-1 md:flex"
          >
            {desktopItems.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] px-2.5 text-xs font-semibold transition-colors lg:px-3.5 lg:text-sm ${
                    isActive
                      ? "bg-[var(--accent)] text-[var(--accent-fg)]"
                      : "text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]"
                  }`
                }
              >
                <span aria-hidden="true">{item.icon}</span>
                <span>{item.label}</span>
              </NavLink>
            ))}
          </nav>

          <div className="flex shrink-0 items-center gap-2">
            {!isCheckinRoute && (
              <button
                type="button"
                aria-label="Open quick guide"
                title="Quick guide"
                onClick={() => setGuideOpen(true)}
                className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-muted)] transition-colors hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]"
              >
                <HelpCircle className="h-4 w-4" aria-hidden="true" />
              </button>
            )}
            {user ? (
              <button
                type="button"
                onClick={() => void handleLogout()}
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)] active:scale-[0.985]"
              >
                <LogOut className="h-4 w-4" aria-hidden="true" />
                <span>Sign Out</span>
              </button>
            ) : (
              <Link
                to="/login"
                className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] bg-[var(--accent)] px-3.5 text-sm font-semibold text-[var(--accent-fg)] transition-colors hover:bg-[var(--accent-hover)] active:scale-[0.985]"
              >
                <LogIn className="h-4 w-4" aria-hidden="true" />
                <span>Sign In</span>
              </Link>
            )}
          </div>
        </div>

        {extraMobileNav.length > 0 && (
          <nav
            aria-label="More links"
            className="border-t border-[var(--border)] bg-[var(--surface-subtle)]/70 px-3 md:hidden"
          >
            <div className="mx-auto flex max-w-5xl items-center gap-2">
              {extraMobileNav.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) =>
                    `inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-sm)] px-3 text-xs font-semibold transition-colors ${
                      isActive
                        ? "bg-[var(--accent)] text-[var(--accent-fg)]"
                        : "text-[var(--text-muted)] hover:bg-[var(--surface)] hover:text-[var(--text)]"
                    }`
                  }
                >
                  <span aria-hidden="true">{item.icon}</span>
                  <span>{item.label}</span>
                </NavLink>
              ))}
            </div>
          </nav>
        )}
      </header>

      <main className="mx-auto max-w-5xl px-3 py-5 pb-24 sm:px-4 md:py-7 md:pb-12">
        <Outlet />
      </main>

      <nav
        aria-label="Mobile navigation"
        className="no-print fixed inset-x-0 bottom-0 z-30 border-t border-[var(--border)] bg-[var(--surface)]/95 backdrop-blur-md md:hidden"
      >
        <div
          className="grid"
          style={{
            gridTemplateColumns: `repeat(${items.length}, minmax(0, 1fr))`,
          }}
        >
          {items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `relative flex min-h-[58px] flex-col items-center justify-center gap-1 px-1 text-center text-xs font-medium transition-colors ${
                  isActive
                    ? "bg-[var(--accent-soft)]/50 font-semibold text-[var(--accent)]"
                    : "text-[var(--text-muted)] hover:text-[var(--text)]"
                }`
              }
            >
              {({ isActive }) => (
                <>
                  {isActive && (
                    <span
                      className="absolute inset-x-3 top-0 h-0.5 rounded-b-full bg-[var(--accent)]"
                      aria-hidden="true"
                    />
                  )}
                  <span aria-hidden="true">{item.icon}</span>
                  <span className="truncate">{item.label}</span>
                </>
              )}
            </NavLink>
          ))}
        </div>
      </nav>

      {!isCheckinRoute && (
        <OnboardingGuideModal
          open={guideOpen}
          onClose={() => setGuideOpen(false)}
        />
      )}
    </div>
  );
}
