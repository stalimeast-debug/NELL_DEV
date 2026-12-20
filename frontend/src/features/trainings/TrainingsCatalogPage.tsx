import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  Award,
  BookOpen,
  CheckCircle2,
  Clock,
  Plus,
  RefreshCw,
  Search,
  Users,
} from "lucide-react";
import { listTrainings } from "../../shared/api/endpoints";
import { useAuth } from "../../shared/auth/AuthContext";
import {
  formatCategoryLabel,
  normalizeCategoryValue,
  TRAINING_CATEGORIES,
} from "../../shared/constants/categories";
import type { TrainingStatus, TrainingSummary } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { Input, Select } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { PageContainer } from "../../shared/ui/PageContainer";
import { PageHeader } from "../../shared/ui/PageHeader";
import { TrainingEditorModal } from "./TrainingEditorModal";

const STATUS_LABELS: Record<TrainingStatus, string> = {
  draft: "Draft",
  pending_approval: "Pending review",
  published: "Published",
  rejected: "Rejected",
};

const STATUS_STYLES: Record<TrainingStatus, string> = {
  draft:
    "border-[var(--neutral-border)] bg-[var(--neutral-bg)] text-[var(--neutral-fg)]",
  pending_approval:
    "border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning-fg)]",
  published:
    "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success-fg)]",
  rejected:
    "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-fg)]",
};

export function TrainingsCatalogPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const isOrganizer = user?.role === "organizer";
  const canAuthor = isAdmin || isOrganizer;

  const [trainings, setTrainings] = useState<TrainingSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState<TrainingStatus | "">("");

  const [editorOpen, setEditorOpen] = useState(false);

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
      try {
        const res = await listTrainings({
          search: debouncedSearch || undefined,
          category: categoryFilter || undefined,
          status: canAuthor && statusFilter ? statusFilter : undefined,
        });
        setTrainings(res.items);
        setTotal(res.total);
      } catch (err) {
        setError(err);
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [debouncedSearch, categoryFilter, statusFilter, canAuthor]
  );

  useEffect(() => {
    void load();
  }, [load]);

  const categories = useMemo(() => {
    const known = new Set<string>(TRAINING_CATEGORIES.map((c) => c.value));
    const options = TRAINING_CATEGORIES.map((c) => ({
      value: c.value,
      label: c.label,
    }));
    const extras = new Map<string, string>();
    for (const t of trainings) {
      const norm = normalizeCategoryValue(t.category);
      if (norm && !known.has(norm) && !extras.has(norm)) {
        extras.set(norm, formatCategoryLabel(t.category));
      }
    }
    const activeNorm = normalizeCategoryValue(categoryFilter);
    if (activeNorm && !known.has(activeNorm) && !extras.has(activeNorm)) {
      extras.set(activeNorm, formatCategoryLabel(categoryFilter));
    }
    return [
      ...options,
      ...Array.from(extras.entries())
        .sort((a, b) => a[1].localeCompare(b[1]))
        .map(([value, label]) => ({ value, label })),
    ];
  }, [trainings, categoryFilter]);

  return (
    <PageContainer className="animate-ui-in space-y-5 py-6 sm:py-8">
      <PageHeader
        title="Trainings"
        subtitle="Voluntary, anonymous learning modules. Badges appear on your dossier only if you opt in."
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
            {canAuthor && (
              <Button
                variant="primary"
                size="sm"
                leftIcon={<Plus className="h-4 w-4" aria-hidden="true" />}
                onClick={() => setEditorOpen(true)}
              >
                Create Training
              </Button>
            )}
          </>
        }
      />

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load()}
      />

      {/* Filters */}
      <Card padding="sm" className="space-y-3">
        <div className="grid gap-3 md:grid-cols-12">
          <div className={canAuthor ? "md:col-span-5" : "md:col-span-8"}>
            <Input
              id="trainings-search"
              type="search"
              aria-label="Search trainings"
              placeholder="Search training title or topic..."
              leftIcon={<Search className="h-4 w-4" />}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <div className={canAuthor ? "md:col-span-3" : "md:col-span-4"}>
            <Select
              id="trainings-category-filter"
              aria-label="Filter by category"
              value={normalizeCategoryValue(categoryFilter)}
              onChange={(e) => setCategoryFilter(e.target.value)}
            >
              <option value="">All categories</option>
              {categories.map((cat) => (
                <option key={cat.value} value={cat.value}>
                  {cat.label}
                </option>
              ))}
            </Select>
          </div>
          {canAuthor && (
            <div className="md:col-span-4">
              <Select
                id="trainings-status-filter"
                aria-label="Filter by status"
                value={statusFilter}
                onChange={(e) =>
                  setStatusFilter(e.target.value as TrainingStatus | "")
                }
              >
                <option value="">All statuses</option>
                <option value="published">Published</option>
                <option value="pending_approval">Pending review</option>
                <option value="draft">Draft</option>
                <option value="rejected">Rejected</option>
              </Select>
            </div>
          )}
        </div>

        {isAdmin && (
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              aria-pressed={statusFilter === "pending_approval"}
              onClick={() =>
                setStatusFilter((prev) =>
                  prev === "pending_approval" ? "" : "pending_approval"
                )
              }
              className={`min-h-[44px] rounded-[var(--radius-md)] border px-3.5 text-sm font-semibold transition-colors ${
                statusFilter === "pending_approval"
                  ? "border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning-fg)]"
                  : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-hover)]"
              }`}
            >
              Pending Review
            </button>
          </div>
        )}
      </Card>

      {loading ? (
        <LoadingState label="Loading trainings..." />
      ) : trainings.length === 0 ? (
        <EmptyState
          icon={<BookOpen className="h-5 w-5" />}
          mascot={false}
          title="No trainings found"
          description="Try clearing your filters or check back later for new volunteer modules."
          action={
            search || categoryFilter || statusFilter ? (
              <Button
                variant="secondary"
                onClick={() => {
                  setSearch("");
                  setCategoryFilter("");
                  setStatusFilter("");
                }}
              >
                Reset filters
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="space-y-3">
          <p className="text-xs font-semibold tabular-nums text-[var(--text-muted)]">
            {total} module{total === 1 ? "" : "s"}
          </p>
          <div className="grid gap-4 md:grid-cols-2">
            {trainings.map((item) => (
              <Card
                key={item.id}
                padding="md"
                variant="operate"
                className="flex flex-col justify-between gap-4"
              >
                <div className="space-y-2.5">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-0.5 text-xs font-medium text-[var(--text)]">
                      {formatCategoryLabel(item.category)}
                    </span>
                    {item.status !== "published" && (
                      <span
                        className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${STATUS_STYLES[item.status]}`}
                      >
                        {STATUS_LABELS[item.status]}
                      </span>
                    )}
                    {item.caller_completed && (
                      <span className="inline-flex items-center gap-1 rounded-full border border-[var(--success-border)] bg-[var(--success-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--success-fg)]">
                        <CheckCircle2 className="h-3 w-3" strokeWidth={1.75} aria-hidden="true" />
                        Completed
                      </span>
                    )}
                    {item.caller_show_badge && (
                      <span className="inline-flex items-center gap-1 rounded-full border border-[var(--info-border)] bg-[var(--info-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--info-fg)]">
                        <Award className="h-3 w-3" strokeWidth={1.75} aria-hidden="true" />
                        Badge visible
                      </span>
                    )}
                  </div>

                  <div>
                    <h2 className="text-base font-bold text-[var(--text)]">
                      {item.title}
                    </h2>
                    {item.description && (
                      <p className="mt-1 text-sm text-[var(--text-muted)]">
                        {item.description}
                      </p>
                    )}
                  </div>

                  {item.status === "rejected" && item.review_note && (
                    <p className="rounded-[var(--radius-sm)] border border-[var(--danger-border)] bg-[var(--danger-bg)] px-2.5 py-1.5 text-xs text-[var(--danger-fg)]">
                      Review note: {item.review_note}
                    </p>
                  )}

                  <div className="flex flex-wrap items-center gap-3 text-xs tabular-nums text-[var(--text-muted)]">
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
                      {item.duration_minutes} min
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <Users className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
                      {item.completion_count} completion
                      {item.completion_count === 1 ? "" : "s"}
                    </span>
                  </div>
                </div>

                <Link
                  to={`/trainings/${encodeURIComponent(item.id)}`}
                  className="inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-4 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--accent-soft)] hover:text-[var(--accent)]"
                >
                  <span>
                    {item.status === "pending_approval" && isAdmin
                      ? "Review Training"
                      : item.caller_completed
                      ? "Open Module"
                      : "Start Training"}
                  </span>
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
              </Card>
            ))}
          </div>
        </div>
      )}

      <TrainingEditorModal
        open={editorOpen}
        training={null}
        onClose={() => setEditorOpen(false)}
        onSaved={() => load(true)}
      />
    </PageContainer>
  );
}
