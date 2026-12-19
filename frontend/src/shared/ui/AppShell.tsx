import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import type { Role } from "../types/api";

interface NavItem {
  to: string;
  label: string;
}

const NAV_BY_ROLE: Record<Role | "public", NavItem[]> = {
  organizer: [
    { to: "/import", label: "Import" },
    { to: "/shifts", label: "Shifts" },
    { to: "/checkin", label: "Check-in" },
    { to: "/schedule", label: "Public" },
  ],
  coordinator: [
    { to: "/checkin", label: "Check-in" },
    { to: "/schedule", label: "Public" },
  ],
  volunteer: [
    { to: "/my-schedule", label: "My Shifts" },
    { to: "/schedule", label: "Public" },
  ],
  public: [
    { to: "/schedule", label: "Public Schedule" },
    { to: "/login", label: "Sign In" },
  ],
};

const ROLE_LABELS: Record<Role | "public", string> = {
  organizer: "Organizer",
  coordinator: "Coordinator",
  volunteer: "Volunteer",
  public: "Public",
};

export function AppShell() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const roleKey: Role | "public" = user ? user.role : "public";
  const items = NAV_BY_ROLE[roleKey];

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-4 py-2">
          <div className="flex min-w-0 items-center gap-3">
            <Link
              to="/schedule"
              className="flex min-h-[44px] items-center text-base font-bold tracking-tight text-slate-900"
            >
              Event Shifts
            </Link>
            <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
              {ROLE_LABELS[roleKey]}
            </span>
          </div>

          <nav
            aria-label="Primary"
            className="hidden items-center gap-1 md:flex"
          >
            {items.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `inline-flex min-h-[44px] items-center rounded-lg px-3 text-base font-medium transition ${
                    isActive
                      ? "bg-slate-900 text-white"
                      : "text-slate-700 hover:bg-slate-100"
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>

          <div className="flex items-center gap-2">
            {user ? (
              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex min-h-[44px] items-center rounded-lg border border-slate-300 bg-white px-3 text-base font-medium text-slate-800 hover:bg-slate-100"
              >
                Sign Out
              </button>
            ) : (
              <Link
                to="/login"
                className="inline-flex min-h-[44px] items-center rounded-lg bg-slate-900 px-4 text-base font-medium text-white hover:bg-slate-800"
              >
                Sign In
              </Link>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-4 py-6 pb-24 md:pb-8">
        <Outlet />
      </main>

      <nav
        aria-label="Mobile navigation"
        className="fixed inset-x-0 bottom-0 z-20 border-t border-slate-200 bg-white md:hidden"
      >
        <div
          className="grid"
          style={{ gridTemplateColumns: `repeat(${items.length}, minmax(0, 1fr))` }}
        >
          {items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `flex min-h-[52px] items-center justify-center px-1 text-center text-sm font-medium transition ${
                  isActive
                    ? "bg-slate-100 text-slate-900 font-semibold"
                    : "text-slate-600 hover:text-slate-900"
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </div>
      </nav>
    </div>
  );
}
