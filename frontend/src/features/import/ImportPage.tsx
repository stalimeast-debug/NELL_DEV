// M0 live-wired stub — replace/expand in feat/csv-import
import { useEffect, useState, type ChangeEvent } from "react";
import { importVolunteers, listVolunteers } from "../../shared/api/endpoints";
import type { ImportReport, VolunteersResponse } from "../../shared/types/api";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { PageHeader } from "../../shared/ui/PageHeader";

export function ImportPage() {
  const [data, setData] = useState<VolunteersResponse | null>(null);
  const [report, setReport] = useState<ImportReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    listVolunteers()
      .then(setData)
      .catch(setError)
      .finally(() => setLoading(false));
  }, []);

  const handleUpload = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setError(null);
    setUploading(true);
    try {
      const result = await importVolunteers(file);
      setReport(result);
    } catch (err) {
      setError(err);
    } finally {
      setUploading(false);
      event.target.value = "";
    }
  };

  if (loading) return <LoadingState label="Loading volunteers..." />;

  const piiCount = data?.items.filter((v) => v.pii !== undefined).length ?? 0;

  return (
    <div className="space-y-4">
      <PageHeader
        title="CSV Import"
        subtitle="Organizer view connected to GET /volunteers and POST /import/volunteers."
      />
      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      <div className="grid grid-cols-2 gap-3">
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-sm text-slate-500">Volunteers loaded</p>
          <p className="text-2xl font-bold">{data?.total ?? 0}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-sm text-slate-500">Records with PII (organizer)</p>
          <p className="text-2xl font-bold">{piiCount}</p>
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-4">
        <label
          htmlFor="csv-upload"
          className="mb-2 block text-base font-semibold text-slate-900"
        >
          Test volunteers CSV upload
        </label>
        <input
          id="csv-upload"
          type="file"
          accept=".csv,text/csv"
          disabled={uploading}
          onChange={(e) => void handleUpload(e)}
          className="min-h-[44px] w-full text-base"
        />
        {uploading && (
          <p className="mt-2 text-sm text-slate-600">Validating CSV...</p>
        )}
      </div>

      {report && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-base text-emerald-950">
          <p className="font-semibold">Import validation report</p>
          <p className="mt-1">
            Rows: {report.raw_volunteer_rows} | Unique:{" "}
            {report.unique_volunteers} | Duplicates merged:{" "}
            {report.merged_duplicate_groups}
          </p>
          {report.warnings.length > 0 && (
            <ul className="mt-2 list-disc pl-5 text-sm">
              {report.warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
