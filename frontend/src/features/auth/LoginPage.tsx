import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { homePathForRole, useAuth } from "../../shared/auth/AuthContext";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { PageHeader } from "../../shared/ui/PageHeader";

interface LocationState {
  from?: { pathname?: string };
}

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const state = location.state as LocationState | null;

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const signInWith = async (user: string, pass: string) => {
    setError(null);
    setSubmitting(true);
    try {
      const authenticated = await login(user, pass);
      const fromPath = state?.from?.pathname;
      const target =
        fromPath && fromPath !== "/login"
          ? fromPath
          : homePathForRole(authenticated.role);
      navigate(target, { replace: true });
    } catch (err) {
      setError(err);
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    void signInWith(username.trim(), password);
  };

  return (
    <div className="mx-auto max-w-md">
      <PageHeader
        title="Sign In"
        subtitle="Use your account or pick a one-click demo role below."
      />

      <div className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        <div className="space-y-2.5">
          <p className="text-sm font-semibold uppercase tracking-wide text-slate-500">
            Quick demo access
          </p>
          <button
            type="button"
            disabled={submitting}
            onClick={() => void signInWith("organizer", "organizer123")}
            className="flex min-h-[48px] w-full items-center justify-between rounded-xl border border-slate-300 bg-slate-900 px-4 text-base font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
          >
            <span>Organizer</span>
            <span className="text-xs font-normal text-slate-300">
              Import, Shifts, Check-in
            </span>
          </button>
          <button
            type="button"
            disabled={submitting}
            onClick={() => void signInWith("coordinator", "coordinator123")}
            className="flex min-h-[48px] w-full items-center justify-between rounded-xl border border-emerald-700 bg-emerald-600 px-4 text-base font-semibold text-white hover:bg-emerald-700 disabled:opacity-60"
          >
            <span>Coordinator</span>
            <span className="text-xs font-normal text-emerald-100">
              Mobile Check-in (no PII)
            </span>
          </button>
          <button
            type="button"
            disabled={submitting}
            onClick={() => void signInWith("volunteer", "volunteer123")}
            className="flex min-h-[48px] w-full items-center justify-between rounded-xl border border-blue-700 bg-blue-600 px-4 text-base font-semibold text-white hover:bg-blue-700 disabled:opacity-60"
          >
            <span>Volunteer</span>
            <span className="text-xs font-normal text-blue-100">
              My Shifts (Gheorghe Railean)
            </span>
          </button>
        </div>

        <div className="border-t border-slate-200 pt-4">
          <form onSubmit={handleSubmit} className="space-y-3">
            <div>
              <label
                htmlFor="username"
                className="mb-1 block text-sm font-medium text-slate-700"
              >
                Username
              </label>
              <input
                id="username"
                type="text"
                autoComplete="username"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="min-h-[44px] w-full rounded-lg border border-slate-300 px-3 text-base focus:border-slate-900 focus:outline-none"
                placeholder="organizer"
              />
            </div>
            <div>
              <label
                htmlFor="password"
                className="mb-1 block text-sm font-medium text-slate-700"
              >
                Password
              </label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="min-h-[44px] w-full rounded-lg border border-slate-300 px-3 text-base focus:border-slate-900 focus:outline-none"
                placeholder="••••••••"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="min-h-[44px] w-full rounded-lg border border-slate-300 bg-white px-4 text-base font-semibold text-slate-900 hover:bg-slate-100 disabled:opacity-60"
            >
              {submitting ? "Signing in..." : "Sign in with credentials"}
            </button>
          </form>
        </div>

        <div className="text-center">
          <Link
            to="/schedule"
            className="inline-flex min-h-[44px] items-center text-base font-medium text-blue-700 hover:underline"
          >
            View public schedule without signing in
          </Link>
        </div>
      </div>
    </div>
  );
}
