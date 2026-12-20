import { useRef, useState, type ChangeEvent, type DragEvent } from "react";
import { FileSpreadsheet, Upload } from "lucide-react";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";

export interface CsvUploadPanelProps {
  uploadingShifts: boolean;
  uploadingVolunteers: boolean;
  onUploadShifts: (file: File) => void;
  onUploadVolunteers: (file: File) => void;
  onValidationError: (message: string) => void;
}

interface DropzoneSlotProps {
  id: string;
  stepLabel: string;
  title: string;
  description: string;
  uploading: boolean;
  onSelect: (file: File) => void;
  onValidationError: (message: string) => void;
}

function DropzoneSlot({
  id,
  stepLabel,
  title,
  description,
  uploading,
  onSelect,
  onValidationError,
}: DropzoneSlotProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);

  const handleFile = (file: File | undefined) => {
    if (!file) return;
    if (file.size === 0) {
      onValidationError(`File "${file.name}" is empty. Please choose a valid CSV file.`);
      return;
    }
    onSelect(file);
  };

  const handleChange = (event: ChangeEvent<HTMLInputElement>) => {
    handleFile(event.target.files?.[0]);
    event.target.value = "";
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
    if (uploading) return;
    handleFile(event.dataTransfer.files?.[0]);
  };

  return (
    <Card padding="md" className="flex flex-col justify-between gap-4">
      <div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--neutral-border)] bg-[var(--neutral-bg)] px-2.5 py-0.5 text-xs font-medium text-[var(--neutral-fg)]">
          <FileSpreadsheet className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
          <span>{stepLabel}</span>
        </span>
        <h2 className="mt-2 text-base font-semibold text-[var(--text)]">
          {title}
        </h2>
        <p className="mt-1 text-sm text-[var(--text-muted)]">{description}</p>
      </div>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (!uploading) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        className={`flex flex-col gap-3 rounded-[var(--radius-md)] border border-dashed p-3.5 transition-colors sm:flex-row sm:items-center sm:justify-between ${
          dragging
            ? "border-[var(--accent)] bg-[var(--surface-subtle)]"
            : "border-[var(--border-strong)] bg-[var(--surface-subtle)]"
        }`}
      >
        <p className="text-sm text-[var(--text-muted)]">
          Drag and drop a UTF-8 `.csv` file here, or pick from device.
        </p>

        <div className="shrink-0">
          <input
            ref={inputRef}
            id={id}
            type="file"
            accept=".csv,text/csv"
            disabled={uploading}
            onChange={handleChange}
            className="sr-only"
          />
          <Button
            variant="primary"
            size="md"
            loading={uploading}
            leftIcon={<Upload className="h-4 w-4" aria-hidden="true" />}
            onClick={() => inputRef.current?.click()}
            className="w-full sm:w-auto"
          >
            {uploading ? "Validating..." : "Choose CSV"}
          </Button>
        </div>
      </div>
    </Card>
  );
}

export function CsvUploadPanel({
  uploadingShifts,
  uploadingVolunteers,
  onUploadShifts,
  onUploadVolunteers,
  onValidationError,
}: CsvUploadPanelProps) {
  return (
    <section
      aria-label="CSV file uploads"
      className="grid gap-4 md:grid-cols-2"
    >
      <DropzoneSlot
        id="shifts-csv-input"
        stepLabel="Shifts CSV"
        title="Upload shifts file"
        description="Validates shift slots, posts, and event days without crashing on malformed rows."
        uploading={uploadingShifts}
        onSelect={onUploadShifts}
        onValidationError={onValidationError}
      />

      <DropzoneSlot
        id="volunteers-csv-input"
        stepLabel="Volunteers CSV"
        title="Upload volunteers file"
        description="Merges duplicates by email/name and classifies raw availability text."
        uploading={uploadingVolunteers}
        onSelect={onUploadVolunteers}
        onValidationError={onValidationError}
      />
    </section>
  );
}
