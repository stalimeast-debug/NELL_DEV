import { useRef, useState, type ChangeEvent } from "react";
import { AlertTriangle, CheckCircle2, Upload } from "lucide-react";
import { importAccountsCsv } from "../../shared/api/endpoints";
import type { AccountsImportReport } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Modal } from "../../shared/ui/Modal";
import { useToast } from "../../shared/ui/ToastProvider";

export interface AccountsCsvImportModalProps {
  open: boolean;
  onClose: () => void;
  onImported: () => Promise<void>;
}

export function AccountsCsvImportModal({
  open,
  onClose,
  onImported,
}: AccountsCsvImportModalProps) {
  const toast = useToast();
  const fileRef = useRef<HTMLInputElement | null>(null);

  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [report, setReport] = useState<AccountsImportReport | null>(null);
  const [error, setError] = useState<unknown>(null);

  const handleClose = () => {
    if (uploading) return;
    setFile(null);
    setReport(null);
    setError(null);
    onClose();
  };

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const picked = event.target.files?.[0] ?? null;
    event.target.value = "";
    if (!picked) return;
    if (picked.size === 0) {
      setError(`File "${picked.name}" is empty. Please choose a valid CSV file.`);
      return;
    }
    setError(null);
    setReport(null);
    setFile(picked);
  };

  const handleUpload = async () => {
    if (!file) {
      setError("Choose a CSV file first.");
      return;
    }
    setError(null);
    setUploading(true);
    try {
      const res = await importAccountsCsv(file);
      setReport(res);
      toast.success(
        `Accounts CSV processed: ${res.created} created, ${res.skipped} skipped.`
      );
      await onImported();
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setUploading(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={handleClose}
      title="Bulk Import Accounts CSV"
      subtitle="Columns: username, role (required), optional password, display_name, email, phone, bio, experience_tier."
      maxWidthClass="md:max-w-lg"
      footer={
        <>
          <Button variant="ghost" disabled={uploading} onClick={handleClose}>
            Close
          </Button>
          <Button
            variant="primary"
            loading={uploading}
            disabled={!file}
            leftIcon={<Upload className="h-4 w-4" aria-hidden="true" />}
            onClick={() => void handleUpload()}
          >
            Import Accounts
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        <div className="flex flex-col gap-3 rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-subtle)] p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold text-[var(--text)]">
              {file ? file.name : "No CSV file selected"}
            </p>
            <p className="text-xs text-[var(--text-muted)]">
              {file
                ? `${Math.max(1, Math.round(file.size / 1024))} KB · UTF-8 CSV`
                : "Select a UTF-8 .csv file (max 5,000 rows)."}
            </p>
          </div>
          <input
            ref={fileRef}
            type="file"
            accept=".csv,text/csv"
            disabled={uploading}
            onChange={handleFileChange}
            className="sr-only"
          />
          <Button
            variant="secondary"
            size="sm"
            disabled={uploading}
            onClick={() => fileRef.current?.click()}
          >
            {file ? "Change CSV" : "Choose CSV"}
          </Button>
        </div>

        {report && (
          <Card padding="sm" variant="subtle" className="space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text)]">
              <CheckCircle2
                className="h-4 w-4 text-[var(--success-fg)]"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <span>Import report</span>
            </div>

            <div className="grid grid-cols-3 gap-2 text-center">
              <div className="rounded-[var(--radius-sm)] border border-[var(--success-border)] bg-[var(--success-bg)] p-2">
                <p className="text-lg font-bold tabular-nums text-[var(--success-fg)]">
                  {report.created}
                </p>
                <p className="text-xs text-[var(--text-muted)]">Created</p>
              </div>
              <div className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] p-2">
                <p className="text-lg font-bold tabular-nums text-[var(--text)]">
                  {report.skipped}
                </p>
                <p className="text-xs text-[var(--text-muted)]">Skipped</p>
              </div>
              <div className="rounded-[var(--radius-sm)] border border-[var(--warning-border)] bg-[var(--warning-bg)] p-2">
                <p className="text-lg font-bold tabular-nums text-[var(--warning-fg)]">
                  {report.conflicts.length}
                </p>
                <p className="text-xs text-[var(--text-muted)]">Conflicts</p>
              </div>
            </div>

            {report.conflicts.length > 0 && (
              <div className="space-y-1 text-xs">
                <p className="font-semibold text-[var(--warning-fg)]">Conflicts:</p>
                <ul className="list-disc space-y-0.5 pl-4 text-[var(--text)]">
                  {report.conflicts.map((c, idx) => (
                    <li key={idx}>
                      {typeof c === "string"
                        ? c
                        : c.message ||
                          [
                            c.row ?? c.row_number ? `Row ${c.row ?? c.row_number}` : null,
                            c.username || c.email || null,
                            c.reason || "conflict",
                          ]
                            .filter(Boolean)
                            .join(" · ")}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {report.warnings.length > 0 && (
              <div className="rounded-[var(--radius-sm)] border border-[var(--warning-border)] bg-[var(--warning-bg)] p-2.5 text-xs text-[var(--text)]">
                <p className="flex items-center gap-1 font-semibold text-[var(--warning-fg)]">
                  <AlertTriangle className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
                  <span>Warnings ({report.warnings.length})</span>
                </p>
                <ul className="mt-1 list-disc space-y-0.5 pl-4">
                  {report.warnings.map((w, idx) => (
                    <li key={idx}>{w}</li>
                  ))}
                </ul>
              </div>
            )}
          </Card>
        )}
      </div>
    </Modal>
  );
}
