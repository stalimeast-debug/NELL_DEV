import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Eye,
  EyeOff,
  Mail,
  RotateCcw,
  Shield,
  ShieldCheck,
  Smartphone,
  User,
  UserPlus,
} from "lucide-react";
import {
  devReset,
  getSystemMode,
  listDemoVolunteers,
  volunteerLogin,
} from "../../shared/api/endpoints";
import { homePathForRole, useAuth } from "../../shared/auth/AuthContext";
import type { DemoVolunteerOption, Role } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Input, Select } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Mascot } from "../../shared/ui/Mascot";
import { useToast } from "../../shared/ui/ToastProvider";
import { WalkInApplyModal } from "./WalkInApplyModal";

interface LocationState {
  from?: { pathname?: string };
}

type AuthTab = "demo" | "volunteer_contact";

const DEMO_ROLES = [
  {
    username: "admin",
    password: "admin123",
    title: "Admin",
    badge: "Governance",
    description: "Platform accounts, event approvals, staff curation",
    icon: ShieldCheck,
  },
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
  const { user, loading: authLoading, login, applySession } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const state = location.state as LocationState | null;

  const [demoEnabled, setDemoEnabled] = useState(false);
  const [modeResolved, setModeResolved] = useState(false);

  const [tab, setTab] = useState<AuthTab>("demo");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const [contactIdentifier, setContactIdentifier] = useState("");
  const [demoVolunteers, setDemoVolunteers] = useState<DemoVolunteerOption[]>(
    []
  );
  const [loadingDemoVolunteers, setLoadingDemoVolunteers] = useState(false);
  const [selectedDemoVolunteerId, setSelectedDemoVolunteerId] = useState("");
  const [walkInOpen, setWalkInOpen] = useState(false);

  const [submittingRole, setSubmittingRole] = useState<string | null>(null);
  const [resetting, setResetting] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const loadDemoVolunteers = useCallback(async () => {
    setLoadingDemoVolunteers(true);
    try {
      const res = await listDemoVolunteers();
      setDemoVolunteers(res.items);
      setSelectedDemoVolunteerId((prev) =>
        res.items.some((v) => v.id === prev) ? prev : res.items[0]?.id ?? ""
      );
    } catch {
      setDemoVolunteers([]);
      setSelectedDemoVolunteerId("");
    } finally {
      setLoadingDemoVolunteers(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    void (async () => {
      try {
        const res = await getSystemMode();
        if (active) {
          setDemoEnabled(res.demo_enabled);
        }
      } catch {
        if (active) {
          setDemoEnabled(true);
        }
      } finally {
        if (active) {
          setModeResolved(true);
        }
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (authLoading || user || !modeResolved) {
      return;
    }
    if (demoEnabled) {
      void loadDemoVolunteers();
    } else {
      setDemoVolunteers([]);
      setSelectedDemoVolunteerId("");
    }
  }, [authLoading, user, modeResolved, demoEnabled, loadDemoVolunteers]);

  if (authLoading) {
    return <LoadingState label="Checking your session..." variant="inline" />;
  }

  if (user) {
    return <Navigate to={homePathForRole(user.role)} replace />;
  }

  const navigateAfterLogin = (role: Role) => {
    const fromPath = state?.from?.pathname;
    const target =
      fromPath && fromPath !== "/login" ? fromPath : homePathForRole(role);
    navigate(target, { replace: true });
  };

  const signInWith = async (userCred: string, passCred: string, key: string) => {
    setError(null);
    setSubmittingRole(key);
    try {
      const authenticated = await login(userCred, passCred);
      toast.success(`Signed in as ${authenticated.display_name}.`);
      navigateAfterLogin(authenticated.role);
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

  const handleContactSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const cleaned = contactIdentifier.trim();
    if (!cleaned) {
      setError("Please enter the email address or phone number on your profile.");
      return;
    }
    setError(null);
    setSubmittingRole("volunteer_contact");
    try {
      const res = await volunteerLogin({ identifier: cleaned });
      applySession(res.token, res.user);
      toast.success(`Signed in as ${res.user.display_name}.`);
      navigateAfterLogin(res.user.role);
    } catch (err) {
      // Display uniform error from server without disclosing account existence.
      setError(err);
    } finally {
      setSubmittingRole(null);
    }
  };

  const handleResetDemo = async () => {
    setError(null);
    setResetting(true);
    try {
      await devReset();
      await loadDemoVolunteers();
      toast.success("Demo data reset to initial fixtures.");
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setResetting(false);
    }
  };

  const isBusy = submittingRole !== null;
  const noDemoVolunteers = !loadingDemoVolunteers && demoVolunteers.length === 0;
  const selectedVolunteer = demoVolunteers.find(
    (v) => v.id === selectedDemoVolunteerId
  );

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
          {modeResolved && demoEnabled
            ? "Volunteer Event Coordinator · Demo seed mode backed by live SQLite. Pick a role, claim your profile, or apply as a walk-in."
            : "Volunteer Event Coordinator · Sign in with your staff account, claim your volunteer profile, or apply as a walk-in."}
        </p>
      </div>

      <Card padding="lg" className="space-y-5">
        <div
          role="tablist"
          aria-label="Sign-in method"
          className="grid grid-cols-2 gap-2"
        >
          <button
            type="button"
            role="tab"
            aria-selected={tab === "demo"}
            onClick={() => {
              setError(null);
              setTab("demo");
            }}
            className={`min-h-[44px] rounded-[var(--radius-md)] border px-3 text-sm font-semibold transition-colors ${
              tab === "demo"
                ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]"
            }`}
          >
            {demoEnabled ? "Demo & Staff" : "Staff Sign In"}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "volunteer_contact"}
            onClick={() => {
              setError(null);
              setTab("volunteer_contact");
            }}
            className={`min-h-[44px] rounded-[var(--radius-md)] border px-3 text-sm font-semibold transition-colors ${
              tab === "volunteer_contact"
                ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]"
            }`}
          >
            Volunteer Contact
          </button>
        </div>

        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        {tab === "demo" ? (
          <>
            {modeResolved && demoEnabled && (
              <>
                <section aria-label="Quick demo access" className="space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-xs font-bold uppercase tracking-wider text-[var(--text-subtle)]">
                      Demo seed accounts · Live SQLite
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
                      const volunteerBlocked =
                        role.username === "volunteer" && noDemoVolunteers;

                      return (
                        <button
                          key={role.username}
                          type="button"
                          disabled={isBusy || volunteerBlocked}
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
                                {loadingThis
                                  ? `Signing in as ${role.title}...`
                                  : role.title}
                              </span>
                              <span className="rounded-full border border-[var(--neutral-border)] bg-[var(--neutral-bg)] px-2 py-0.5 text-xs font-medium text-[var(--neutral)]">
                                {role.badge}
                              </span>
                            </span>
                            <span className="mt-0.5 block text-xs text-[var(--text-muted)]">
                              {volunteerBlocked
                                ? "No active volunteers in the database. Apply as a walk-in or reset demo data."
                                : role.description}
                            </span>
                          </span>
                        </button>
                      );
                    })}
                  </div>

                  {demoVolunteers.length > 0 && (
                    <div className="space-y-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3">
                      <Select
                        id="demo-volunteer-picker"
                        label={`Loaded volunteers (${demoVolunteers.length})`}
                        value={selectedDemoVolunteerId}
                        onChange={(e) => setSelectedDemoVolunteerId(e.target.value)}
                      >
                        {demoVolunteers.map((vol) => (
                          <option key={vol.id} value={vol.id}>
                            {vol.full_name} ({vol.id})
                          </option>
                        ))}
                      </Select>
                      <p className="text-xs text-[var(--text-muted)]">
                        Demo volunteer login signs in using the first active volunteer profile.
                        {selectedVolunteer
                          ? ` To open ${selectedVolunteer.full_name} specifically, use the Volunteer Contact tab with their email or phone.`
                          : ""}
                      </p>
                    </div>
                  )}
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
              </>
            )}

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
          </>
        ) : (
          <section aria-label="Volunteer contact login" className="space-y-4">
            <div className="rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5 text-sm text-[var(--text-muted)]">
              Enter the email address or phone number associated with your volunteer profile to access your shifts, availability, and QR pass.
            </div>

            <form
              onSubmit={(e) => void handleContactSubmit(e)}
              className="space-y-4"
            >
              <Input
                id="volunteer-contact-identifier"
                label="Email or phone number"
                type="text"
                autoComplete="email"
                required
                value={contactIdentifier}
                onChange={(e) => setContactIdentifier(e.target.value)}
                placeholder="name@example.com or +373..."
                leftIcon={<Mail className="h-4 w-4" aria-hidden="true" />}
              />

              <Button
                type="submit"
                variant="primary"
                size="lg"
                fullWidth
                loading={submittingRole === "volunteer_contact"}
                disabled={isBusy}
              >
                Claim &amp; Sign In
              </Button>
            </form>
          </section>
        )}

        <div className="space-y-2 border-t border-[var(--border)] pt-4">
          <Button
            variant="secondary"
            fullWidth
            disabled={isBusy}
            leftIcon={<UserPlus className="h-4 w-4" aria-hidden="true" />}
            onClick={() => setWalkInOpen(true)}
          >
            Apply as Walk-in Volunteer
          </Button>

          <div className="text-center">
            <Link
              to="/schedule"
              className="inline-flex min-h-[44px] items-center gap-1.5 text-sm font-semibold text-[var(--accent)] hover:underline"
            >
              <span>View public schedule without signing in</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </Card>

      <WalkInApplyModal
        open={walkInOpen}
        onClose={() => setWalkInOpen(false)}
        onSuccess={() => {
          setWalkInOpen(false);
          navigate("/my-schedule", { replace: true });
        }}
      />
    </div>
  );
}
