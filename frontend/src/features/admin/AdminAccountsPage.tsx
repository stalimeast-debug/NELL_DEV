import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Ban,
  CheckCircle2,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Upload,
  UserCheck,
} from "lucide-react";
import { ApiError } from "../../shared/api/client";
import { listAccounts, updateAccount } from "../../shared/api/endpoints";
import type {
  AccountStatus,
  PlatformAccount,
  Role,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Input, Select } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { MetricCard } from "../../shared/ui/MetricCard";
import { Modal } from "../../shared/ui/Modal";
import { PageHeader } from "../../shared/ui/PageHeader";
import { useToast } from "../../shared/ui/ToastProvider";
import { AccountCrudModal } from "./AccountCrudModal";
import { AccountsCsvImportModal } from "./AccountsCsvImportModal";
import { PromoteGuestModal } from "./PromoteGuestModal";

export function AdminAccountsPage() {
  const toast = useToast();

  const [accounts, setAccounts] = useState<PlatformAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [endpointUnavailable, setEndpointUnavailable] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<Role | "">("");
  const [statusFilter, setStatusFilter] = useState<AccountStatus | "">("");

  const [crudOpen, setCrudOpen] = useState(false);
  const [editingAccount, setEditingAccount] =
    useState<PlatformAccount | null>(null);
  const [csvOpen, setCsvOpen] = useState(false);
  const [promoteOpen, setPromoteOpen] = useState(false);
  const [toggleTarget, setToggleTarget] = useState<PlatformAccount | null>(
    null
  );
  const [toggling, setToggling] = useState(false);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(search.trim());
    }, 200);
    return () => window.clearTimeout(timer);
  }, [search]);

  const load = useCallback(
    async (silent = false) => {
      if (!silent) setLoading(true);
      else setRefreshing(true);
      setError(null);
      setEndpointUnavailable(false);
      try {
        const res = await listAccounts({
          search: debouncedSearch || undefined,
          role: roleFilter || undefined,
          status: statusFilter || undefined,
          limit: 500,
        });
        setAccounts(res.items);
      } catch (err) {
        if (err instanceof ApiError && err.status === 404) {
          setEndpointUnavailable(true);
          setAccounts([]);
        } else {
          setError(err);
        }
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [debouncedSearch, roleFilter, statusFilter]
  );

  useEffect(() => {
    void load(false);
  }, [load]);

  const metrics = useMemo(() => {
    let active = 0;
    let suspended = 0;
    let organizers = 0;
    for (const acc of accounts) {
      if (acc.status === "suspended") suspended += 1;
      else active += 1;
      if (acc.role === "organizer") organizers += 1;
    }
    return { total: accounts.length, active, suspended, organizers };
  }, [accounts]);

  const handleConfirmToggle = async () => {
    if (!toggleTarget) return;
    const nextStatus: AccountStatus =
      toggleTarget.status === "suspended" ? "active" : "suspended";
    setError(null);
    setToggling(true);
    try {
      await updateAccount(toggleTarget.id, { status: nextStatus });
      toast.success(
        nextStatus === "suspended"
          ? `Suspended "${toggleTarget.username}" and revoked active sessions.`
          : `Reactivated "${toggleTarget.username}".`
      );
      setToggleTarget(null);
      await load(true);
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setToggling(false);
    }
  };

  const hasFilters = Boolean(search.trim() || roleFilter || statusFilter);

  return (
    <div className="animate-ui-in space-y-5">
      <PageHeader
        title="Platform Accounts"
        subtitle="Exclusive admin governance for platform accounts, roles, suspensions, bulk CSV import, and guest promotion."
        actions={
          <>
            <Button
              variant="secondary"
              size="sm"
              loading={refreshing}
              leftIcon={<RefreshCw className="h-4 w-4" aria-hidden="true" />}
              onClick={() => void load(true)}
            >
              Refresh
            </Button>
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<UserCheck className="h-4 w-4" aria-hidden="true" />}
              onClick={() => setPromoteOpen(true)}
            >
              Promote Guest
            </Button>
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<Upload className="h-4 w-4" aria-hidden="true" />}
              onClick={() => setCsvOpen(true)}
            >
              Import CSV
            </Button>
            <Button
              variant="primary"
              size="sm"
              leftIcon={<Plus className="h-4 w-4" aria-hidden="true" />}
              onClick={() => {
                setEditingAccount(null);
                setCrudOpen(true);
              }}
            >
              Create Account
            </Button>
          </>
        }
      />

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load(false)}
      />

      <section
        aria-label="Account summary metrics"
        className="grid grid-cols-2 gap-3 sm:grid-cols-4"
      >
        <MetricCard label="Total" value={metrics.total} />
        <MetricCard label="Active" value={metrics.active} tone="success" />
        <MetricCard
          label="Suspended"
          value={metrics.suspended}
          tone={metrics.suspended > 0 ? "danger" : "neutral"}
        />
        <MetricCard
          label="Organizers"
          value={metrics.organizers}
          tone="info"
        />
      </section>

      <Card padding="sm" className="grid gap-2.5 md:grid-cols-12">
        <div className="md:col-span-6">
          <Input
            id="admin-accounts-search"
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search display name or username..."
            aria-label="Search accounts"
            leftIcon={<Search className="h-4 w-4" />}
          />
        </div>
        <div className="md:col-span-3">
          <Select
            id="admin-accounts-role"
            aria-label="Filter by role"
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value as Role | "")}
          >
            <option value="">All roles</option>
            <option value="admin">Admin</option>
            <option value="organizer">Organizer</option>
            <option value="coordinator">Coordinator</option>
            <option value="volunteer">Volunteer</option>
          </Select>
        </div>
        <div className="md:col-span-3">
          <Select
            id="admin-accounts-status"
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) =>
              setStatusFilter(e.target.value as AccountStatus | "")
            }
          >
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="suspended">Suspended</option>
          </Select>
        </div>
      </Card>

      {loading ? (
        <LoadingState label="Loading platform accounts..." />
      ) : endpointUnavailable ? (
        <EmptyState
          icon={<ShieldCheck className="h-5 w-5" />}
          title="Admin accounts endpoint is not available yet"
          description="GET /api/v1/admin/accounts returned 404 on this server. Once the V3 Wave 1 Accounts backend is merged and running, accounts will load here."
        />
      ) : accounts.length === 0 ? (
        <EmptyState
          icon={<ShieldCheck className="h-5 w-5" />}
          title="No accounts found"
          description={
            hasFilters
              ? "Try clearing your search or role/status filters."
              : "Create a platform account or import a CSV batch to get started."
          }
          action={
            hasFilters ? (
              <Button
                variant="secondary"
                onClick={() => {
                  setSearch("");
                  setRoleFilter("");
                  setStatusFilter("");
                }}
              >
                Clear filters
              </Button>
            ) : (
              <Button
                variant="primary"
                onClick={() => {
                  setEditingAccount(null);
                  setCrudOpen(true);
                }}
              >
                Create Account
              </Button>
            )
          }
        />
      ) : (
        <div className="space-y-2.5">
          {accounts.map((acc) => {
            const isSuspended = acc.status === "suspended";
            return (
              <Card
                key={acc.id}
                padding="md"
                accent={isSuspended ? "danger" : "success"}
                className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-base font-bold text-[var(--text)]">
                      {acc.display_name}
                    </p>
                    <span className="rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] px-2.5 py-0.5 text-xs font-semibold capitalize text-[var(--accent)]">
                      {acc.role}
                    </span>
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize ${
                        isSuspended
                          ? "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger)]"
                          : "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success)]"
                      }`}
                    >
                      {acc.status}
                    </span>
                    {acc.is_super_admin && (
                      <span className="rounded-full border border-[var(--info-border)] bg-[var(--info-bg)] px-2 py-0.5 text-xs font-semibold text-[var(--info)]">
                        Super Admin
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-[var(--text-muted)]">
                    <span className="font-mono font-medium text-[var(--text)]">
                      {acc.username}
                    </span>
                    {" · "}
                    <span className="font-mono">{acc.id}</span>
                    {acc.experience_tier ? ` · Tier: ${acc.experience_tier}` : ""}
                  </p>
                  {acc.bio && (
                    <p className="text-xs text-[var(--text-muted)]">{acc.bio}</p>
                  )}
                </div>

                <div className="flex shrink-0 flex-wrap items-center gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    leftIcon={<Pencil className="h-4 w-4" aria-hidden="true" />}
                    onClick={() => {
                      setEditingAccount(acc);
                      setCrudOpen(true);
                    }}
                  >
                    Edit
                  </Button>
                  <Button
                    variant={isSuspended ? "secondary" : "danger"}
                    size="sm"
                    leftIcon={
                      isSuspended ? (
                        <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                      ) : (
                        <Ban className="h-4 w-4" aria-hidden="true" />
                      )
                    }
                    onClick={() => setToggleTarget(acc)}
                  >
                    {isSuspended ? "Reactivate" : "Suspend"}
                  </Button>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      <AccountCrudModal
        open={crudOpen}
        account={editingAccount}
        onClose={() => setCrudOpen(false)}
        onSaved={() => load(true)}
      />

      <AccountsCsvImportModal
        open={csvOpen}
        onClose={() => setCsvOpen(false)}
        onImported={() => load(true)}
      />

      <PromoteGuestModal
        open={promoteOpen}
        onClose={() => setPromoteOpen(false)}
        onPromoted={() => load(true)}
      />

      <Modal
        open={toggleTarget !== null}
        onClose={() => {
          if (!toggling) setToggleTarget(null);
        }}
        title={
          toggleTarget?.status === "suspended"
            ? `Reactivate "${toggleTarget.username}"?`
            : `Suspend "${toggleTarget?.username ?? ""}"?`
        }
        maxWidthClass="md:max-w-md"
        footer={
          <>
            <Button
              variant="ghost"
              disabled={toggling}
              onClick={() => setToggleTarget(null)}
            >
              Cancel
            </Button>
            <Button
              variant={
                toggleTarget?.status === "suspended" ? "primary" : "danger"
              }
              loading={toggling}
              onClick={() => void handleConfirmToggle()}
            >
              {toggleTarget?.status === "suspended"
                ? "Confirm Reactivate"
                : "Confirm Suspend"}
            </Button>
          </>
        }
      >
        <p className="text-sm text-[var(--text-muted)]">
          {toggleTarget?.status === "suspended"
            ? "Reactivating restores sign-in access for this account."
            : "Suspending immediately revokes all active sessions for this account and blocks sign-in until reactivated."}
        </p>
      </Modal>
    </div>
  );
}
