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
  login as apiLogin,
  volunteerLogin,
} from "../../shared/api/endpoints";
import { homePathForRole, useAuth } from "../../shared/auth/AuthContext";
import type { DemoVolunteerOption, Role } from "../../shared/types/api";
import {
  Button,
  Card,
  ErrorBanner,
  extractErrorMessage,
  Input,
  LoadingState,
  Mascot,
  PageContainer,
  Select,
  StatusBadge,
  useToast,
} from "../../shared/ui";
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
    tone: "ok" as const,
    description: "Platform accounts, event approvals, staff curation",
    icon: ShieldCheck,
  },
  {
    username: "organizer",
    password: "organizer123",
    title: "Organizer",
    badge: "Scoped PII",
    tone: "warn" as const,
    description: "CSV import, volunteer directory, shift assignment, check-in",
    icon: Shield,
  },
  {
    username: "coordinator",
    password: "coordinator123",
    title: "Coordinator",
    badge: "Zero PII",
    tone: "ok" as const,
    description: "Mobile shift roster, instant 1-tap attendance & QR scan",
    icon: Smartphone,
  },
  {
    username: "volunteer",
    password: "volunteer123",
    title: "Volunteer",
    badge: "Personal pass",
    tone: "info" as const,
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

  // Initialized false so clean mode never flashes demo controls before /system/mode resolves.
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
          setDemoEnabled(false);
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
    return (
      <PageContainer className="py-8">
        <LoadingState label="Checking your session..." variant="inline" />
      </PageContainer>
    );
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

  const signInWith = async (
    userCred: string,
    passCred: string,
    key: string,
    volunteerId?: string
  ) => {
    setError(null);
    setSubmittingRole(key);
    try {
      if (volunteerId) {
        const res = await apiLogin({
          username: userCred,
          password: passCred,
          volunteer_id: volunteerId,
        });
        applySession(res.token, res.user);
        toast.success(`Signed in as ${res.user.display_name}.`);
        navigateAfterLogin(res.user.role);
      } else {
        const authenticated = await login(userCred, passCred);
        toast.success(`Signed in as ${authenticated.display_name}.`);
        navigateAfterLogin(authenticated.role);
      }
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
      setError(
        "Please enter the email address or phone number on your profile."
      );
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
  const noDemoVolunteers =
    !loadingDemoVolunteers && demoVolunteers.length === 0;
  const selectedVolunteer = demoVolunteers.find(
    (v) => v.id === selectedDemoVolunteerId
  );

  return (
    <PageContainer className="animate-ui-in py-6 md:py-10 md:pb-14">
      <div className="mx-auto w-full max-w-4xl space-y-6 sm:space-y-8">
        <div className="flex flex-col items-center gap-4 border-b border-[var(--border)] pb-6 text-center sm:flex-row sm:justify-between sm:text-left">
          <div className="min-w-0 max-w-lg space-y-2">
            <h1 className="font-display text-[length:var(--text-h1)] font-semibold leading-[var(--leading-heading)] tracking-[var(--tracking-heading)] text-[var(--text)]">
              Sign in to Volunteer Coordinator
            </h1>
            <p className="text-base text-[var(--text-muted)]">
              {modeResolved && demoEnabled
                ? "Demo seed mode backed by live SQLite. Pick a role, sign in with credentials, claim your volunteer profile, or apply as a walk-in."
                : "Sign in with your staff account, claim your volunteer profile by email or phone, or apply as a walk-in."}
            </p>
          </div>
          <Mascot pose="welcome" size="lg" interactive />
        </div>

        {modeResolved && demoEnabled && (
          <section aria-labelledby="demo-roles-heading" className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2
                id="demo-roles-heading"
                className="text-lg font-semibold text-[var(--text)]"
              >
                Demo role accounts
              </h2>
              <Button
                variant="ghost"
                size="sm"
                loading={resetting}
                disabled={isBusy}
                leftIcon={
                  <RotateCcw
                    className="h-3.5 w-3.5"
                    strokeWidth={1.75}
                    aria-hidden="true"
                  />
                }
                onClick={() => void handleResetDemo()}
              >
                Reset demo data
              </Button>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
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
                      void signInWith(
                        role.username,
                        role.password,
                        role.username,
                        role.username === "volunteer"
                          ? selectedDemoVolunteerId || undefined
                          : undefined
                      )
                    }
                    className="flex flex-col justify-between gap-3 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)] p-4 text-left transition-colors hover:border-[var(--border-strong)] hover:bg-[var(--surface-hover)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] disabled:cursor-not-allowed disabled:opacity-55"
                  >
                    <div className="space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <span className="inline-flex h-9 w-9 items-center justify-center rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] text-[var(--accent)]">
                          <Icon
                            className="h-4 w-4"
                            strokeWidth={1.75}
                            aria-hidden="true"
                          />
                        </span>
                        <StatusBadge tone={role.tone}>{role.badge}</StatusBadge>
                      </div>
                      <p className="text-base font-bold text-[var(--text)]">
                        {loadingThis ? "Signing in..." : role.title}
                      </p>
                      <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
                        {volunteerBlocked
                          ? "No active volunteers in the database. Apply as a walk-in or reset demo data."
                          : role.description}
                      </p>
                    </div>
                    <span className="inline-flex min-w-0 max-w-full items-center gap-1 text-xs font-semibold text-[var(--accent)]">
                      <span className="truncate">
                        Enter as{" "}
                        {role.username === "volunteer" && selectedVolunteer
                          ? selectedVolunteer.full_name
                          : role.title}
                      </span>
                      <ArrowRight
                        className="h-3.5 w-3.5 shrink-0"
                        strokeWidth={1.75}
                        aria-hidden="true"
                      />
                    </span>
                  </button>
                );
              })}
            </div>

            {demoVolunteers.length > 0 && (
              <Card
                variant="subtle"
                padding="sm"
                className="mx-auto w-full max-w-lg space-y-2"
              >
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
                  Selecting a volunteer above signs you directly into their profile when you click the Volunteer card.
                </p>
              </Card>
            )}
          </section>
        )}

        <Card
          variant="operate"
          padding="lg"
          className="mx-auto w-full max-w-lg space-y-5"
        >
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
              className={`min-h-[44px] rounded-[var(--radius-sm)] border px-3 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] ${
                tab === "demo"
                  ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                  : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
              }`}
            >
              {modeResolved && demoEnabled ? "Staff Sign In" : "Staff Sign In"}
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "volunteer_contact"}
              onClick={() => {
                setError(null);
                setTab("volunteer_contact");
              }}
              className={`min-h-[44px] rounded-[var(--radius-sm)] border px-3 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] ${
                tab === "volunteer_contact"
                  ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                  : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-secondary)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
              }`}
            >
              Volunteer Contact
            </button>
          </div>

          <ErrorBanner error={error} onDismiss={() => setError(null)} />

          {tab === "demo" ? (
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
                    className="inline-flex h-11 w-11 items-center justify-center rounded-[var(--radius-sm)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]"
                  >
                    {showPassword ? (
                      <EyeOff className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                    ) : (
                      <Eye className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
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
          ) : (
            <section aria-label="Volunteer contact login" className="space-y-4">
              <Card variant="subtle" padding="sm">
                <p className="text-sm text-[var(--text-secondary)]">
                  Enter the email address or phone number associated with your volunteer profile to access your shifts, availability, and QR pass.
                </p>
              </Card>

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
                  leftIcon={<Mail className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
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
              leftIcon={
                <UserPlus className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
              }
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
                <ArrowRight className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
              </Link>
            </div>
          </div>
        </Card>
      </div>

      <WalkInApplyModal
        open={walkInOpen}
        onClose={() => setWalkInOpen(false)}
        onSuccess={() => {
          setWalkInOpen(false);
          navigate("/my-schedule", { replace: true });
        }}
      />
    </PageContainer>
  );
}
