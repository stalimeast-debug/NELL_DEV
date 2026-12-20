import { useRef, useState, type ChangeEvent } from "react";
import { AlertTriangle, CheckCircle2, FileSpreadsheet, Upload } from "lucide-react";
import { ApiError } from "../../shared/api/client";
import {
  applyShiftsImport,
  applyVolunteersImport,
  previewShiftsImport,
  previewVolunteersImport,
} from "../../shared/api/endpoints";
import type {
  CsvImportMode,
  ShiftResolutionAction,
  ShiftsPreviewResponse,
  VolunteerResolutionAction,
  VolunteersPreviewResponse,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Select } from "../../shared/ui/Input";
import { Modal } from "../../shared/ui/Modal";
import { useToast } from "../../shared/ui/ToastProvider";

export interface CsvMergeModalProps {
  open: boolean;
  onClose: () => void;
  onApplied: () => Promise<void>;
}

type ImportKind = "volunteers" | "shifts";

export function CsvMergeModal({
  open,
  onClose,
  onApplied,
}: CsvMergeModalProps) {
  const toast = useToast();
  const fileRef = useRef<HTMLInputElement | null>(null);

  const [kind, setKind] = useState<ImportKind>("volunteers");
  const [mode, setMode] = useState<CsvImportMode>("merge");
  const [file, setFile] = useState<File | null>(null);

  const [shiftsPreview, setShiftsPreview] =
    useState<ShiftsPreviewResponse | null>(null);
  const [volunteersPreview, setVolunteersPreview] =
    useState<VolunteersPreviewResponse | null>(null);

  const [shiftResolutions, setShiftResolutions] = useState<
    Record<string, ShiftResolutionAction>
  >({});
  const [volResolutions, setVolResolutions] = useState<
    Record<string, VolunteerResolutionAction>
  >({});
  const [splitGroupIds, setSplitGroupIds] = useState<string[]>([]);

  const [previewing, setPreviewing] = useState(false);
  const [applying, setApplying] = useState(false);
  const [staleNotice, setStaleNotice] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);

  const hasPreview = shiftsPreview !== null || volunteersPreview !== null;
  const busy = previewing || applying;

  const resetPreview = () => {
    setShiftsPreview(null);
    setVolunteersPreview(null);
    setShiftResolutions({});
    setVolResolutions({});
    setSplitGroupIds([]);
    setStaleNotice(null);
    setError(null);
  };

  const handleClose = () => {
    if (busy) return;
    resetPreview();
    setFile(null);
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
    setFile(picked);
    resetPreview();
  };

  const fetchPreview = async (targetFile: File, targetKind: ImportKind, targetMode: CsvImportMode) => {
    setError(null);
    setPreviewing(true);
    try {
      if (targetKind === "shifts") {
        const res = await previewShiftsImport(targetFile, targetMode);
        const defaults: Record<string, ShiftResolutionAction> = {};
        for (const c of res.conflicts) {
          defaults[c.conflict_id] = c.default_resolution;
        }
        setShiftsPreview(res);
        setVolunteersPreview(null);
        setShiftResolutions(defaults);
      } else {
        const res = await previewVolunteersImport(targetFile, targetMode);
        const defaults: Record<string, VolunteerResolutionAction> = {};
        for (const c of res.conflicts) {
          defaults[c.conflict_id] = c.default_resolution;
        }
        setVolunteersPreview(res);
        setShiftsPreview(null);
        setVolResolutions(defaults);
        setSplitGroupIds([]);
      }
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setPreviewing(false);
    }
  };

  const handleRunPreview = () => {
    if (!file) {
      setError("Choose a CSV file first.");
      return;
    }
    setStaleNotice(null);
    void fetchPreview(file, kind, mode);
  };

  const toggleSplitGroup = (groupId: string) => {
    setSplitGroupIds((prev) =>
      prev.includes(groupId)
        ? prev.filter((id) => id !== groupId)
        : [...prev, groupId]
    );
  };

  const handleApply = async () => {
    setError(null);
    setStaleNotice(null);
    setApplying(true);
    try {
      if (shiftsPreview) {
        const res = await applyShiftsImport({
          preview_id: shiftsPreview.preview_id,
          resolutions: shiftResolutions,
        });
        toast.success(
          `Shifts import applied: ${res.applied} updated/added, ${res.skipped} skipped (${res.shifts_count} total).`
        );
      } else if (volunteersPreview) {
        const res = await applyVolunteersImport({
          preview_id: volunteersPreview.preview_id,
          resolutions: volResolutions,
          split_group_ids: splitGroupIds,
        });
        toast.success(
          `Volunteers import applied: ${res.created} created, ${res.updated} updated, ${res.skipped} skipped (${res.volunteers_count} total).`
        );
      } else {
        return;
      }

      resetPreview();
      setFile(null);
      await onApplied();
      onClose();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && err.code === "STALE_PREVIEW") {
        const msg =
          "Data changed while reviewing this preview. A fresh preview has been loaded — please confirm your choices and apply again.";
        setStaleNotice(msg);
        toast.info("Preview refreshed because data changed.");
        if (file) {
          await fetchPreview(file, kind, mode);
        }
        return;
      }
      if (err instanceof ApiError && err.status === 410 && err.code === "PREVIEW_EXPIRED") {
        setError("This preview expired. Please click Preview Changes again.");
        resetPreview();
        return;
      }
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setApplying(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={handleClose}
      title="Guided CSV Import (Preview → Resolve → Apply)"
      subtitle="Safely preview additions, conflicts, and duplicate groups before modifying the database."
      maxWidthClass="md:max-w-3xl"
      footer={
        <>
          {hasPreview && (
            <Button
              variant="secondary"
              disabled={busy}
              onClick={resetPreview}
            >
              Back to File
            </Button>
          )}
          <Button variant="ghost" disabled={busy} onClick={handleClose}>
            Cancel
          </Button>
          {!hasPreview ? (
            <Button
              variant="primary"
              loading={previewing}
              disabled={!file}
              leftIcon={<FileSpreadsheet className="h-4 w-4" aria-hidden="true" />}
              onClick={handleRunPreview}
            >
              Preview Changes
            </Button>
          ) : (
            <Button
              variant="primary"
              loading={applying}
              disabled={previewing}
              leftIcon={<CheckCircle2 className="h-4 w-4" aria-hidden="true" />}
              onClick={() => void handleApply()}
            >
              Apply Import
            </Button>
          )}
        </>
      }
    >
      <div className="space-y-4">
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        {staleNotice && (
          <div
            role="status"
            className="flex items-start gap-2 rounded-[var(--radius-md)] border border-[var(--warning-border)] bg-[var(--warning-bg)] p-3 text-xs text-[var(--text)]"
          >
            <AlertTriangle
              className="mt-0.5 h-4 w-4 shrink-0 text-[var(--warning-fg)]"
              strokeWidth={1.75}
              aria-hidden="true"
            />
            <span>{staleNotice}</span>
          </div>
        )}

        {!hasPreview ? (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Select
                id="csv-merge-kind"
                label="CSV type"
                value={kind}
                onChange={(e) => {
                  setKind(e.target.value as ImportKind);
                  resetPreview();
                }}
              >
                <option value="volunteers">Volunteers CSV</option>
                <option value="shifts">Shifts CSV</option>
              </Select>

              <Select
                id="csv-merge-mode"
                label="Import mode"
                value={mode}
                onChange={(e) => {
                  setMode(e.target.value as CsvImportMode);
                  resetPreview();
                }}
              >
                <option value="merge">Merge (keep existing records &amp; check-ins)</option>
                <option value="replace">Replace (overwrite &amp; archive absent rows)</option>
              </Select>
            </div>

            <div className="flex flex-col gap-3 rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-subtle)] p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <p className="text-sm font-semibold text-[var(--text)]">
                  {file ? file.name : "No CSV file selected"}
                </p>
                <p className="text-xs text-[var(--text-muted)]">
                  {file
                    ? `${Math.max(1, Math.round(file.size / 1024))} KB · Ready to preview`
                    : "Choose a UTF-8 .csv file to compute a non-destructive preview."}
                </p>
              </div>
              <input
                ref={fileRef}
                type="file"
                accept=".csv,text/csv"
                onChange={handleFileChange}
                className="sr-only"
              />
              <Button
                variant="secondary"
                disabled={busy}
                leftIcon={<Upload className="h-4 w-4" aria-hidden="true" />}
                onClick={() => fileRef.current?.click()}
              >
                {file ? "Change CSV" : "Choose CSV"}
              </Button>
            </div>
          </div>
        ) : shiftsPreview ? (
          <div className="space-y-4">
            <Card padding="sm" subtle>
              <div className="grid grid-cols-2 gap-2 text-center sm:grid-cols-5">
                <div>
                  <p className="text-lg font-bold tabular-nums text-[var(--text)]">
                    {shiftsPreview.summary.incoming_total}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">Incoming</p>
                </div>
                <div>
                  <p className="text-lg font-bold tabular-nums text-[var(--success-fg)]">
                    {shiftsPreview.summary.additions_count}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">Additions</p>
                </div>
                <div>
                  <p className="text-lg font-bold tabular-nums text-[var(--warning-fg)]">
                    {shiftsPreview.summary.conflicts_count}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">Conflicts</p>
                </div>
                <div>
                  <p className="text-lg font-bold tabular-nums text-[var(--text)]">
                    {shiftsPreview.summary.unchanged_count}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">Unchanged</p>
                </div>
                <div>
                  <p className="text-lg font-bold tabular-nums text-[var(--danger-fg)]">
                    {shiftsPreview.summary.removals_count}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">Removals</p>
                </div>
              </div>
            </Card>

            {shiftsPreview.warnings.length > 0 && (
              <div className="rounded-[var(--radius-md)] border border-[var(--warning-border)] bg-[var(--warning-bg)] p-3 text-xs text-[var(--text)]">
                <p className="font-semibold text-[var(--warning-fg)]">
                  Warnings ({shiftsPreview.warnings.length})
                </p>
                <ul className="mt-1 list-disc space-y-0.5 pl-4">
                  {shiftsPreview.warnings.map((w, idx) => (
                    <li key={idx}>{w}</li>
                  ))}
                </ul>
              </div>
            )}

            {shiftsPreview.conflicts.length > 0 ? (
              <div className="space-y-2.5">
                <h3 className="text-sm font-semibold text-[var(--text)]">
                  Resolve shift conflicts ({shiftsPreview.conflicts.length}
                  {shiftsPreview.conflicts_truncated
                    ? ` of ${shiftsPreview.conflicts_total} shown`
                    : ""}
                  )
                </h3>
                {shiftsPreview.conflicts.map((conflict) => (
                  <Card key={conflict.conflict_id} padding="sm" className="space-y-2">
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                      <div className="min-w-0">
                        <p className="text-sm font-semibold text-[var(--text)]">
                          Shift {conflict.shift_id} · {conflict.incoming.post_name}
                        </p>
                        <p className="text-xs text-[var(--text-muted)]">
                          Changed: {conflict.changed_fields.join(", ")}
                          {conflict.has_checkins ? " · Has check-ins" : ""}
                        </p>
                      </div>
                      <div className="sm:w-44">
                        <Select
                          id={`shift-res-${conflict.conflict_id}`}
                          aria-label={`Resolution for shift ${conflict.shift_id}`}
                          value={
                            shiftResolutions[conflict.conflict_id] ??
                            conflict.default_resolution
                          }
                          onChange={(e) =>
                            setShiftResolutions((prev) => ({
                              ...prev,
                              [conflict.conflict_id]: e.target
                                .value as ShiftResolutionAction,
                            }))
                          }
                        >
                          <option value="skip">Skip (keep existing)</option>
                          <option value="overwrite">Overwrite with CSV</option>
                        </Select>
                      </div>
                    </div>
                    <div className="grid grid-cols-1 gap-2 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] p-2 text-xs sm:grid-cols-2">
                      <div>
                        <span className="font-semibold text-[var(--text)]">Existing: </span>
                        <span className="text-[var(--text-muted)]">
                          {conflict.existing.day_label} {conflict.existing.start_time}–
                          {conflict.existing.end_time}, min {conflict.existing.min_volunteers}/max{" "}
                          {conflict.existing.max_volunteers}
                        </span>
                      </div>
                      <div>
                        <span className="font-semibold text-[var(--text)]">Incoming: </span>
                        <span className="text-[var(--text-muted)]">
                          {conflict.incoming.day_label} {conflict.incoming.start_time}–
                          {conflict.incoming.end_time}, min {conflict.incoming.min_volunteers}/max{" "}
                          {conflict.incoming.max_volunteers}
                        </span>
                      </div>
                    </div>
                  </Card>
                ))}
              </div>
            ) : (
              <p className="text-sm text-[var(--text-muted)]">
                No conflicting shifts found. Ready to apply.
              </p>
            )}
          </div>
        ) : volunteersPreview ? (
          <div className="space-y-4">
            <Card padding="sm" subtle>
              <div className="grid grid-cols-2 gap-2 text-center sm:grid-cols-4">
                <div>
                  <p className="text-lg font-bold tabular-nums text-[var(--text)]">
                    {volunteersPreview.summary.incoming_groups}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">Groups</p>
                </div>
                <div>
                  <p className="text-lg font-bold tabular-nums text-[var(--success-fg)]">
                    {volunteersPreview.summary.additions_count}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">New</p>
                </div>
                <div>
                  <p className="text-lg font-bold tabular-nums text-[var(--warning-fg)]">
                    {volunteersPreview.summary.conflicts_count}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">Conflicts</p>
                </div>
                <div>
                  <p className="text-lg font-bold tabular-nums text-[var(--text)]">
                    {volunteersPreview.summary.unchanged_count}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">Unchanged</p>
                </div>
              </div>
            </Card>

            {volunteersPreview.warnings.length > 0 && (
              <div className="rounded-[var(--radius-md)] border border-[var(--warning-border)] bg-[var(--warning-bg)] p-3 text-xs text-[var(--text)]">
                <p className="font-semibold text-[var(--warning-fg)]">
                  Warnings ({volunteersPreview.warnings.length})
                </p>
                <ul className="mt-1 list-disc space-y-0.5 pl-4">
                  {volunteersPreview.warnings.map((w, idx) => (
                    <li key={idx}>{w}</li>
                  ))}
                </ul>
              </div>
            )}

            {volunteersPreview.merged_groups.length > 0 && (
              <div className="space-y-2.5">
                <h3 className="text-sm font-semibold text-[var(--text)]">
                  Auto-merged duplicate groups ({volunteersPreview.merged_groups.length})
                </h3>
                <p className="text-xs text-[var(--text-muted)]">
                  Check any group below to un-merge it into separate volunteer records (for example, family members sharing a phone number).
                </p>
                {volunteersPreview.merged_groups.map((group) => {
                  const splitChecked = splitGroupIds.includes(group.group_id);
                  return (
                    <Card key={group.group_id} padding="sm" className="space-y-2">
                      <label className="flex min-h-[44px] cursor-pointer items-start gap-2.5 text-sm">
                        <input
                          type="checkbox"
                          checked={splitChecked}
                          onChange={() => toggleSplitGroup(group.group_id)}
                          className="mt-1 h-4 w-4 accent-[var(--accent)]"
                        />
                        <span className="min-w-0 flex-1">
                          <span className="block font-semibold text-[var(--text)]">
                            Un-merge &ldquo;{group.merged_full_name}&rdquo; ({group.row_count} rows · matched by{" "}
                            {group.match_reasons.join(", ")})
                          </span>
                          <span className="mt-1 block space-y-0.5 text-xs text-[var(--text-muted)]">
                            {group.rows.map((r) => (
                              <span key={r.row_number} className="block">
                                Row {r.row_number}: {r.full_name}
                                {r.email ? ` · ${r.email}` : ""}
                                {r.phone ? ` · ${r.phone}` : ""}
                              </span>
                            ))}
                          </span>
                        </span>
                      </label>
                    </Card>
                  );
                })}
              </div>
            )}

            {volunteersPreview.conflicts.length > 0 ? (
              <div className="space-y-2.5">
                <h3 className="text-sm font-semibold text-[var(--text)]">
                  Resolve volunteer conflicts ({volunteersPreview.conflicts.length}
                  {volunteersPreview.conflicts_truncated
                    ? ` of ${volunteersPreview.conflicts_total} shown`
                    : ""}
                  )
                </h3>
                {volunteersPreview.conflicts.map((conflict) => (
                  <Card key={conflict.conflict_id} padding="sm" className="space-y-2">
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                      <div className="min-w-0">
                        <p className="text-sm font-semibold text-[var(--text)]">
                          {conflict.existing.full_name} ({conflict.existing_volunteer_id})
                        </p>
                        <p className="text-xs text-[var(--text-muted)]">
                          Matched by {conflict.match_reasons.join(", ")} · Changed:{" "}
                          {conflict.changed_fields.join(", ")}
                          {conflict.existing_availability_source === "manual"
                            ? " · Manual availability protected on merge"
                            : ""}
                          {conflict.has_checkins ? " · Has check-ins" : ""}
                        </p>
                      </div>
                      <div className="sm:w-52">
                        <Select
                          id={`vol-res-${conflict.conflict_id}`}
                          aria-label={`Resolution for ${conflict.existing.full_name}`}
                          value={
                            volResolutions[conflict.conflict_id] ??
                            conflict.default_resolution
                          }
                          onChange={(e) =>
                            setVolResolutions((prev) => ({
                              ...prev,
                              [conflict.conflict_id]: e.target
                                .value as VolunteerResolutionAction,
                            }))
                          }
                        >
                          <option value="skip">Skip (keep existing)</option>
                          <option value="merge_fields">Merge fields</option>
                          <option value="overwrite">Overwrite with CSV</option>
                          <option value="create_new">Create new record</option>
                        </Select>
                      </div>
                    </div>
                    <div className="grid grid-cols-1 gap-2 rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] p-2 text-xs sm:grid-cols-2">
                      <div>
                        <span className="font-semibold text-[var(--text)]">Existing: </span>
                        <span className="text-[var(--text-muted)]">
                          {conflict.existing.availability_raw ?? "Empty"} ({conflict.existing.availability_status})
                        </span>
                      </div>
                      <div>
                        <span className="font-semibold text-[var(--text)]">Incoming: </span>
                        <span className="text-[var(--text-muted)]">
                          {conflict.incoming.availability_raw ?? "Empty"} ({conflict.incoming.availability_status})
                        </span>
                      </div>
                    </div>
                  </Card>
                ))}
              </div>
            ) : (
              <p className="text-sm text-[var(--text-muted)]">
                No conflicting volunteer records found. Ready to apply.
              </p>
            )}
          </div>
        ) : null}
      </div>
    </Modal>
  );
}
