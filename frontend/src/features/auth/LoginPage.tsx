import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Eye,
  EyeOff,
  RotateCcw,
  Shield,
  Smartphone,
  User,
} from "lucide-react";
import { devReset } from "../../shared/api/endpoints";
import { homePathForRole, useAuth } from "../../shared/auth/AuthContext";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Input } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Mascot } from "../../shared/ui/Mascot";
import { useToast } from "../../shared/ui/ToastProvider";

interface LocationState {
  from?: { pathname?: string };
}

const DEMO_ROLES = [
  {
    username: "organizer",
    password: "organizer123",
    title: "Organizer",
    badge: "Full access + PII",
    description: "CSV import, volunteer directory, shift assignment, check-in",
    icon: Shield,
  },
  {
    username: "coordinator",
    password: "coordinator123",
    title: "Coordinator",
    badge: "No PII",
    description: "Mobile shift roster, instant 1-tap attendance & QR scan",
    icon: Smartphone,
  },
  {
    username: "volunteer",
    password: "volunteer123",
    title: "Volunteer",
    badge: "Personal pass",
    description: "My shifts, worked hours, and personal QR check-in pass",
    icon: User,
  },
] as const;

export function LoginPage() {
  const { user, loading: authLoading, login } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const state = location.state as LocationState | null;

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submittingRole, setSubmittingRole] = useState<string | null>(null);
  const [resetting, setResetting] = useState(false);
  const [error, setError] = useState<unknown>(null);

  if (authLoading) {
    return <LoadingState label="Checking your session..." variant="inline" />;
  }

  if (user) {
    return <Navigate to={homePathForRole(user.role)} replace />;
  }

  const signInWith = async (userCred: string, passCred: string, key: string) => {
    setError(null);
    setSubmittingRole(key);
    try {
      const authenticated = await login(userCred, passCred);
      const fromPath = state?.from?.pathname;
      const target =
        fromPath && fromPath !== "/login"
          ? fromPath
          : homePathForRole(authenticated.role);
      toast.success(`Signed in as ${authenticated.display_name}.`);
      navigate(target, { replace: true });
    } catch (err) {
      setError(err);
    } finally {
      setSubmittingRole(null);
    }
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    void signInWith(username.trim(), password, "form");
  };

  const handleResetDemo = async () => {
    setError(null);
    setResetting(true);
    try {
      await devReset();
      toast.success("Demo data reset to initial fixtures.");
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setResetting(false);
    }
  };

  const isBusy = submittingRole !== null;

  return (
    <div className="animate-ui-in mx-auto max-w-md space-y-5">
      {/* Branded Entrance Header with Interactive Volunteer Bee Mascot */}
      <div className="space-y-3 text-center">
        <div className="flex justify-center">
          <Mascot pose="welcome" size="lg" interactive />
        </div>
        <h1 className="text-2xl font-bold tracking-tight text-[var(--text)]">
          Sign In
        </h1>
        <p className="text-sm text-[var(--text-muted)]">
          Volunteer Event Coordinator · Pick a demo role or enter your credentials.
        </p>
      </div>

      <Card padding="lg" className="space-y-6">
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        <section aria-label="Quick demo access" className="space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-bold uppercase tracking-wider text-[var(--text-subtle)]">
              Quick demo access
            </p>
            <Button
              variant="ghost"
              size="sm"
              loading={resetting}
              disabled={isBusy}
              leftIcon={<RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => void handleResetDemo()}
              className="px-2 text-xs"
            >
              Reset demo data
            </Button>
          </div>

          <div className="space-y-2.5">
            {DEMO_ROLES.map((role) => {
              const Icon = role.icon;
              const loadingThis = submittingRole === role.username;
              return (
                <button
                  key={role.username}
                  type="button"
                  disabled={isBusy}
                  onClick={() =>
                    void signInWith(role.username, role.password, role.username)
                  }
                  className="flex min-h-[64px] w-full items-start gap-3 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-3 text-left transition-all hover:border-[var(--accent)] hover:bg-[var(--accent-soft)]/35 active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-60"
                >
                  <span
                    className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-[var(--radius-sm)] border border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                    aria-hidden="true"
                  >
                    <Icon className="h-4 w-4" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-base font-bold text-[var(--text)]">
                        {loadingThis ? `Signing in as ${role.title}...` : role.title}
                      </span>
                      <span className="rounded-full border border-[var(--neutral-border)] bg-[var(--neutral-bg)] px-2 py-0.5 text-xs font-medium text-[var(--neutral)]">
                        {role.badge}
                      </span>
                    </span>
                    <span className="mt-0.5 block text-xs text-[var(--text-muted)]">
                      {role.description}
                    </span>
                  </span>
                </button>
              );
            })}
          </div>
        </section>

        <div className="relative">
          <div className="absolute inset-0 flex items-center" aria-hidden="true">
            <div className="w-full border-t border-[var(--border)]" />
          </div>
          <div className="relative flex justify-center">
            <span className="bg-[var(--surface)] px-3 text-xs font-semibold uppercase tracking-wider text-[var(--text-subtle)]">
              Or sign in with credentials
            </span>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <Input
            id="username"
            label="Username"
            type="text"
            autoComplete="username"
            required
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="organizer"
          />

          <Input
            id="password"
            label="Password"
            type={showPassword ? "text" : "password"}
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Enter password"
            rightSlot={
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-[var(--radius-sm)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]"
              >
                {showPassword ? (
                  <EyeOff className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <Eye className="h-4 w-4" aria-hidden="true" />
                )}
              </button>
            }
          />

          <Button
            type="submit"
            variant="primary"
            size="lg"
            fullWidth
            loading={submittingRole === "form"}
            disabled={isBusy}
          >
            Sign in
          </Button>
        </form>

        <div className="border-t border-[var(--border)] pt-3 text-center">
          <Link
            to="/schedule"
            className="inline-flex min-h-[44px] items-center gap-1.5 text-sm font-semibold text-[var(--accent)] hover:underline"
          >
            <span>View public schedule without signing in</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </Card>
    </div>
  );
}
