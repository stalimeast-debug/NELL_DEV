import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  Compass,
  Download,
  FileSpreadsheet,
  Pencil,
  Plus,
  RotateCcw,
} from "lucide-react";
import {
  downloadTimesheetCsv,
  importShifts,
  importVolunteers,
  listShifts,
  listVolunteers,
} from "../../shared/api/endpoints";
import { useAuth } from "../../shared/auth/AuthContext";
import { useActiveEvent } from "../../shared/auth/EventContext";
import type {
  AvailabilityStatus,
  DayCode,
  ImportReport,
  ImportShiftsReport,
  ShiftWithAssignments,
  VolunteerDetail,
  VolunteersResponse,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { MetricCard } from "../../shared/ui/MetricCard";
import { PageHeader } from "../../shared/ui/PageHeader";
import { StatusBadge } from "../../shared/ui/StatusBadge";
import { useToast } from "../../shared/ui/ToastProvider";
import { formatHours } from "../../shared/utils/format";
import { ActionRequiredTab } from "./ActionRequiredTab";
import { CsvMergeModal } from "./CsvMergeModal";
import { CsvUploadPanel } from "./CsvUploadPanel";
import { EventResetModal } from "./EventResetModal";
import { ImportReportCard } from "./ImportReportCard";
import { ManualMergeModal } from "./ManualMergeModal";
import { ShiftCrudModal } from "./ShiftCrudModal";
import { StatsOverviewPanel } from "./StatsOverviewPanel";
import { VolunteerCrudModal } from "./VolunteerCrudModal";
import { VolunteersDirectory } from "./VolunteersDirectory";
import { NotificationsDrawerButton } from "../schedule/NotificationsDrawer";

type ConsoleTab = "directory" | "action_required" | "shifts" | "stats";

const ACTION_REQUIRED_STATUSES = new Set(["unknown", "empty", "out_of_event"]);

export function ImportPage() {
  const { user } = useAuth();
  const { activeEventId, activeEventTitle } = useActiveEvent();
  const toast = useToast();

  const [activeTab, setActiveTab] = useState<ConsoleTab>("directory");
  const [volunteersData, setVolunteersData] =
    useState<VolunteersResponse | null>(null);
  const [allVolunteers, setAllVolunteers] = useState<VolunteersResponse | null>(
    null
  );
  const [shiftsData, setShiftsData] = useState<ShiftWithAssignments[]>([]);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingShifts, setLoadingShifts] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [statsRefreshToken, setStatsRefreshToken] = useState(0);

  // Upload state
  const [uploadingShifts, setUploadingShifts] = useState(false);
  const [uploadingVolunteers, setUploadingVolunteers] = useState(false);
  const [shiftsReport, setShiftsReport] = useState<ImportShiftsReport | null>(
    null
  );
  const [volunteersReport, setVolunteersReport] = useState<ImportReport | null>(
    null
  );

  // Directory filters
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [availabilityStatus, setAvailabilityStatus] = useState<
    AvailabilityStatus | ""
  >("");
  const [selectedDay, setSelectedDay] = useState<DayCode | "">("");

  // M2 Modals
  const [mergeModalOpen, setMergeModalOpen] = useState(false);
  const [csvMergeOpen, setCsvMergeOpen] = useState(false);
  const [resetModalOpen, setResetModalOpen] = useState(false);
  const [exportingCsv, setExportingCsv] = useState(false);

  const [volModalOpen, setVolModalOpen] = useState(false);
  const [editingVolunteer, setEditingVolunteer] =
    useState<VolunteerDetail | null>(null);
  const [mergePrimaryId, setMergePrimaryId] = useState<string | null>(null);

  const [shiftModalOpen, setShiftModalOpen] = useState(false);
  const [editingShift, setEditingShift] = useState<ShiftWithAssignments | null>(
    null
  );

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(search.trim());
    }, 200);
    return () => window.clearTimeout(timer);
  }, [search]);

  const loadVolunteers = useCallback(async () => {
    setLoadingList(true);
    try {
      const res = await listVolunteers({
        search: debouncedSearch || undefined,
        availability_status: availabilityStatus || undefined,
        day: selectedDay || undefined,
      });
      setVolunteersData(res);
    } catch (err) {
      setError(err);
    } finally {
      setLoadingList(false);
    }
  }, [debouncedSearch, availabilityStatus, selectedDay, activeEventId]);

  const loadAllVolunteers = useCallback(async () => {
    try {
      const res = await listVolunteers();
      setAllVolunteers(res);
    } catch {
      // Directory fetch surfaces visible errors.
    }
  }, [activeEventId]);

  const loadShifts = useCallback(async () => {
    setLoadingShifts(true);
    try {
      const res = await listShifts();
      setShiftsData(res.items);
    } catch (err) {
      setError(err);
    } finally {
      setLoadingShifts(false);
    }
  }, [activeEventId]);

  const refreshAll = useCallback(async () => {
    await Promise.all([loadVolunteers(), loadAllVolunteers(), loadShifts()]);
    setStatsRefreshToken((prev) => prev + 1);
  }, [loadVolunteers, loadAllVolunteers, loadShifts]);

  useEffect(() => {
    void loadVolunteers();
  }, [loadVolunteers]);

  useEffect(() => {
    void loadAllVolunteers();
    void loadShifts();
  }, [loadAllVolunteers, loadShifts]);

  const handleUploadShifts = async (file: File) => {
    setError(null);
    setUploadingShifts(true);
    try {
      const report = await importShifts(file);
      setShiftsReport(report);
      toast.success(`Validated ${report.shifts_count} shifts from "${file.name}".`);
      await refreshAll();
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setUploadingShifts(false);
    }
  };

  const handleUploadVolunteers = async (file: File) => {
    setError(null);
    setUploadingVolunteers(true);
    try {
      const report = await importVolunteers(file);
      setVolunteersReport(report);
      toast.success(
        `Processed ${report.raw_volunteer_rows} rows into ${report.unique_volunteers} unique volunteers.`
      );
      await refreshAll();
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setUploadingVolunteers(false);
    }
  };

  const handleExportTimesheet = async () => {
    if (user?.role !== "organizer") return;
    setError(null);
    setExportingCsv(true);
    try {
      const { blob, filename } = await downloadTimesheetCsv();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename ?? "timesheet.csv";
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      toast.success(`Downloaded ${filename ?? "timesheet.csv"}.`);
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setExportingCsv(false);
    }
  };

  const metrics = useMemo(() => {
    const items = allVolunteers?.items ?? volunteersData?.items ?? [];
    return {
      total: allVolunteers?.total ?? volunteersData?.total ?? 0,
      valid: items.filter((v) => v.availability_status === "valid").length,
      actionRequired: items.filter((v) =>
        ACTION_REQUIRED_STATUSES.has(v.availability_status)
      ).length,
      merged: items.filter((v) => v.merged_count > 1).length,
    };
  }, [allVolunteers, volunteersData]);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Import & Volunteers"
        subtitle="Import CSVs safely, resolve availability exceptions, manage shifts and volunteers, and export timesheets."
        actions={
          <>
            <NotificationsDrawerButton />
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<FileSpreadsheet className="h-4 w-4" aria-hidden="true" />}
              onClick={() => setCsvMergeOpen(true)}
            >
              Preview &amp; Merge
            </Button>
            {user?.role === "organizer" && (
              <Button
                variant="secondary"
                size="sm"
                loading={exportingCsv}
                leftIcon={<Download className="h-4 w-4" aria-hidden="true" />}
                onClick={() => void handleExportTimesheet()}
              >
                Export Timesheet CSV
              </Button>
            )}
            <Button
              variant="danger"
              size="sm"
              leftIcon={<RotateCcw className="h-4 w-4" aria-hidden="true" />}
              onClick={() => setResetModalOpen(true)}
            >
              Reset Event
            </Button>
          </>
        }
      />

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void refreshAll()}
      />

      {/* Active Event Workspace Indicator */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] px-3.5 py-2 text-xs">
        <span className="inline-flex items-center gap-1.5 text-[var(--text-muted)]">
          <Compass className="h-3.5 w-3.5 shrink-0 text-[var(--accent)]" aria-hidden="true" />
          <span>Active event:</span>
          <strong className="text-[var(--text)]">
            {activeEventTitle ?? activeEventId}
          </strong>
          {activeEventTitle && (
            <span className="font-mono text-[var(--text-subtle)]">
              ({activeEventId})
            </span>
          )}
        </span>
        <Link
          to="/events"
          className="inline-flex min-h-[44px] items-center font-semibold text-[var(--accent)] hover:underline sm:min-h-0"
        >
          Switch event
        </Link>
      </div>

      <CsvUploadPanel
        uploadingShifts={uploadingShifts}
        uploadingVolunteers={uploadingVolunteers}
        onUploadShifts={(file) => void handleUploadShifts(file)}
        onUploadVolunteers={(file) => void handleUploadVolunteers(file)}
        onValidationError={(msg) => {
          setError(msg);
          toast.error(msg);
        }}
      />

      <ImportReportCard
        shiftsReport={shiftsReport}
        volunteersReport={volunteersReport}
      />

      <section
        aria-label="Volunteer summary metrics"
        className="grid grid-cols-2 gap-3 sm:grid-cols-4"
      >
        <MetricCard label="Volunteers" value={metrics.total} />
        <MetricCard
          label="Valid availability"
          value={metrics.valid}
          tone="success"
        />
        <MetricCard
          label="Action required"
          value={metrics.actionRequired}
          tone={metrics.actionRequired > 0 ? "warning" : "neutral"}
        />
        <MetricCard label="Merged duplicates" value={metrics.merged} />
      </section>

      {/* Organizer Console Tabs */}
      <div
        role="tablist"
        aria-label="Organizer console sections"
        className="flex flex-wrap gap-2"
      >
        {(
          [
            { id: "directory", label: "Directory" },
            {
              id: "action_required",
              label: `Action Required (${metrics.actionRequired})`,
            },
            { id: "shifts", label: `Shifts (${shiftsData.length})` },
            { id: "stats", label: "Stats Overview" },
          ] as Array<{ id: ConsoleTab; label: string }>
        ).map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`min-h-[44px] rounded-[var(--radius-md)] border px-3.5 text-sm font-semibold transition-colors ${
              activeTab === tab.id
                ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {activeTab === "directory" && (
        <VolunteersDirectory
          volunteers={volunteersData?.items ?? []}
          total={volunteersData?.total ?? 0}
          loading={loadingList}
          search={search}
          availabilityStatus={availabilityStatus}
          selectedDay={selectedDay}
          onSearchChange={setSearch}
          onStatusChange={setAvailabilityStatus}
          onDayChange={setSelectedDay}
          onResetFilters={() => {
            setSearch("");
            setAvailabilityStatus("");
            setSelectedDay("");
          }}
          onError={(err) => {
            setError(err);
            toast.error(extractErrorMessage(err));
          }}
          onAddVolunteer={() => {
            setEditingVolunteer(null);
            setVolModalOpen(true);
          }}
          onEditVolunteer={(detail) => {
            setEditingVolunteer(detail);
            setVolModalOpen(true);
          }}
          onMergeFromVolunteer={(id) => {
            setMergePrimaryId(id);
            setMergeModalOpen(true);
          }}
          onOpenMerge={() => {
            setMergePrimaryId(null);
            setMergeModalOpen(true);
          }}
        />
      )}

      {activeTab === "action_required" && (
        <ActionRequiredTab
          volunteers={allVolunteers?.items ?? volunteersData?.items ?? []}
          loading={loadingList && !allVolunteers}
          onUpdated={refreshAll}
        />
      )}

      {activeTab === "shifts" && (
        <Card padding="md" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-[var(--text)]">
                Manage Shifts ({shiftsData.length})
              </h2>
              <p className="text-sm text-[var(--text-muted)]">
                Create, edit, or archive shifts directly. Conflicts with assigned volunteers require confirmation.
              </p>
            </div>
            <Button
              variant="primary"
              size="sm"
              leftIcon={<Plus className="h-4 w-4" aria-hidden="true" />}
              onClick={() => {
                setEditingShift(null);
                setShiftModalOpen(true);
              }}
            >
              Add Shift
            </Button>
          </div>

          {loadingShifts && shiftsData.length === 0 ? (
            <LoadingState label="Loading shifts..." />
          ) : shiftsData.length === 0 ? (
            <EmptyState
              title="No shifts yet"
              description="Upload a shifts CSV or create a manual shift to begin scheduling."
              action={
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => {
                    setEditingShift(null);
                    setShiftModalOpen(true);
                  }}
                >
                  Add Shift
                </Button>
              }
            />
          ) : (
            <div className="divide-y divide-[var(--border)] overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)]">
              {shiftsData.map((shift) => {
                const activeCount = shift.active_count ?? shift.assigned_count;
                const liveAlert = Boolean(shift.is_understaffed_live);
                return (
                  <div
                    key={shift.id}
                    className="flex flex-col gap-2.5 bg-[var(--surface)] p-3.5 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-semibold text-[var(--text-subtle)]">
                          {shift.id}
                        </span>
                        <span className="text-sm font-semibold text-[var(--text)]">
                          {shift.post_name}
                        </span>
                        <StatusBadge status={shift.coverage_status} />
                        {liveAlert && (shift.absent_count ?? 0) > 0 && (
                          <span className="inline-flex items-center gap-1 rounded-full border border-[var(--danger-border)] bg-[var(--danger-bg)] px-2 py-0.5 text-xs font-semibold text-[var(--danger)]">
                            <AlertTriangle className="h-3 w-3" aria-hidden="true" />
                            <span>
                              Live: {activeCount}/{shift.min_volunteers}
                            </span>
                          </span>
                        )}
                      </div>
                      <p className="text-xs tabular-nums text-[var(--text-muted)]">
                        {shift.day_label} · {shift.start_time}–{shift.end_time} (
                        {formatHours(shift.duration_hours)}) · {shift.assigned_count}{" "}
                        assigned (min {shift.min_volunteers}/max {shift.max_volunteers})
                      </p>
                    </div>
                    <Button
                      variant="secondary"
                      size="sm"
                      leftIcon={<Pencil className="h-4 w-4" aria-hidden="true" />}
                      onClick={() => {
                        setEditingShift(shift);
                        setShiftModalOpen(true);
                      }}
                    >
                      Edit
                    </Button>
                  </div>
                );
              })}
            </div>
          )}
        </Card>
      )}

      {activeTab === "stats" && (
        <StatsOverviewPanel refreshToken={statsRefreshToken} />
      )}

      {/* Modals */}
      <VolunteerCrudModal
        open={volModalOpen}
        volunteer={editingVolunteer}
        onClose={() => setVolModalOpen(false)}
        onSaved={refreshAll}
      />

      <ShiftCrudModal
        open={shiftModalOpen}
        shift={editingShift}
        onClose={() => setShiftModalOpen(false)}
        onSaved={refreshAll}
      />

      <ManualMergeModal
        open={mergeModalOpen}
        volunteers={allVolunteers?.items ?? volunteersData?.items ?? []}
        initialPrimaryId={mergePrimaryId}
        onClose={() => setMergeModalOpen(false)}
        onMerged={refreshAll}
      />

      <CsvMergeModal
        open={csvMergeOpen}
        onClose={() => setCsvMergeOpen(false)}
        onApplied={refreshAll}
      />

      <EventResetModal
        open={resetModalOpen}
        onClose={() => setResetModalOpen(false)}
        onResetComplete={refreshAll}
      />
    </div>
  );
}
