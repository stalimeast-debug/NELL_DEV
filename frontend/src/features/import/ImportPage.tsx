import { useCallback, useEffect, useMemo, useState } from "react";
import { RotateCcw } from "lucide-react";
import {
  devReset,
  importShifts,
  importVolunteers,
  listShifts,
  listVolunteers,
} from "../../shared/api/endpoints";
import type {
  AvailabilityStatus,
  DayCode,
  ImportReport,
  ImportShiftsReport,
  VolunteersResponse,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { MetricCard } from "../../shared/ui/MetricCard";
import { PageHeader } from "../../shared/ui/PageHeader";
import { useToast } from "../../shared/ui/ToastProvider";
import { CsvUploadPanel } from "./CsvUploadPanel";
import { ImportReportCard } from "./ImportReportCard";
import { VolunteersDirectory } from "./VolunteersDirectory";

export function ImportPage() {
  const toast = useToast();

  const [volunteersData, setVolunteersData] =
    useState<VolunteersResponse | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [error, setError] = useState<unknown>(null);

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

  // Demo reset
  const [resetting, setResetting] = useState(false);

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
  }, [debouncedSearch, availabilityStatus, selectedDay]);

  useEffect(() => {
    void loadVolunteers();
  }, [loadVolunteers]);

  const handleUploadShifts = async (file: File) => {
    setError(null);
    setUploadingShifts(true);
    try {
      const report = await importShifts(file);
      setShiftsReport(report);
      toast.success(`Validated ${report.shifts_count} shifts from "${file.name}".`);
      await Promise.all([loadVolunteers(), listShifts().catch(() => null)]);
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
      await loadVolunteers();
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setUploadingVolunteers(false);
    }
  };

  const handleResetDemo = async () => {
    setError(null);
    setResetting(true);
    try {
      await devReset();
      toast.success("Fixtures reset to initial demo data.");
      await loadVolunteers();
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setResetting(false);
    }
  };

  const metrics = useMemo(() => {
    const items = volunteersData?.items ?? [];
    return {
      total: volunteersData?.total ?? 0,
      valid: items.filter((v) => v.availability_status === "valid").length,
      merged: items.filter((v) => v.merged_count > 1).length,
      withPii: items.filter((v) => v.pii !== undefined).length,
    };
  }, [volunteersData]);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Import & Volunteers"
        subtitle="Upload shifts and volunteers CSV files, inspect deduplication and availability parsing, and browse volunteer profiles."
        actions={
          <Button
            variant="secondary"
            loading={resetting}
            leftIcon={<RotateCcw className="h-4 w-4" aria-hidden="true" />}
            onClick={() => void handleResetDemo()}
          >
            Reset fixtures
          </Button>
        }
      />

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void loadVolunteers()}
      />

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
        <MetricCard label="Merged duplicates" value={metrics.merged} />
        <MetricCard
          label="Records with PII"
          value={metrics.withPii}
          tone="info"
        />
      </section>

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
      />
    </div>
  );
}
