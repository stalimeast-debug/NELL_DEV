import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  FileEdit,
  Flag,
  RefreshCw,
  Save,
  Scale,
  ShieldAlert,
} from "lucide-react";
import { getCharter, updateCharter } from "../../shared/api/endpoints";
import { useAuth } from "../../shared/auth/AuthContext";
import type { CharterDocument } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { InlineAlert } from "../../shared/ui/InlineAlert";
import { Input } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Modal } from "../../shared/ui/Modal";
import { PageContainer } from "../../shared/ui/PageContainer";
import { useToast } from "../../shared/ui/ToastProvider";

function renderInlineMarkdown(text: string): ReactNode[] {
  const parts: ReactNode[] = [];
  const regex = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;
  let key = 0;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      parts.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      parts.push(
        <strong key={key++} className="font-semibold text-[var(--text)]">
          {token.slice(2, -2)}
        </strong>
      );
    } else if (token.startsWith("`") && token.endsWith("`")) {
      parts.push(
        <code
          key={key++}
          className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] px-1.5 py-0.5 font-mono text-xs text-[var(--text)]"
        >
          {token.slice(1, -1)}
        </code>
      );
    }
    lastIndex = regex.lastIndex;
  }

  if (lastIndex < text.length) {
    parts.push(text.slice(lastIndex));
  }
  return parts;
}

function renderCharterMarkdown(markdown: string): ReactNode {
  const lines = markdown.replace(/\r\n/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  let key = 0;

  while (i < lines.length) {
    const raw = lines[i];
    const trimmed = raw.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    if (trimmed.startsWith("### ")) {
      blocks.push(
        <h4
          key={key++}
          className="pt-2 text-base font-bold text-[var(--text)]"
        >
          {renderInlineMarkdown(trimmed.slice(4))}
        </h4>
      );
      i += 1;
      continue;
    }

    if (trimmed.startsWith("## ")) {
      blocks.push(
        <h3
          key={key++}
          className="border-b border-[var(--border)] pb-1.5 pt-3 text-lg font-bold text-[var(--text)]"
        >
          {renderInlineMarkdown(trimmed.slice(3))}
        </h3>
      );
      i += 1;
      continue;
    }

    if (trimmed.startsWith("# ")) {
      blocks.push(
        <h2
          key={key++}
          className="pt-2 text-xl font-bold tracking-tight text-[var(--text)]"
        >
          {renderInlineMarkdown(trimmed.slice(2))}
        </h2>
      );
      i += 1;
      continue;
    }

    if (trimmed.startsWith("> ")) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith("> ")) {
        quoteLines.push(lines[i].trim().slice(2));
        i += 1;
      }
      blocks.push(
        <blockquote
          key={key++}
          className="rounded-[var(--radius-md)] border border-[var(--accent-border)] bg-[var(--accent-soft)] px-4 py-3 text-sm leading-relaxed text-[var(--text)]"
        >
          {quoteLines.map((line, idx) => (
            <p key={idx} className={idx > 0 ? "mt-1" : ""}>
              {renderInlineMarkdown(line)}
            </p>
          ))}
        </blockquote>
      );
      continue;
    }

    if (/^[-*]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^[-*]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*]\s+/, ""));
        i += 1;
      }
      blocks.push(
        <ul
          key={key++}
          className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed text-[var(--text-muted)] sm:text-base"
        >
          {items.map((item, idx) => (
            <li key={idx}>{renderInlineMarkdown(item)}</li>
          ))}
        </ul>
      );
      continue;
    }

    if (/^\d+\.\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, ""));
        i += 1;
      }
      blocks.push(
        <ol
          key={key++}
          className="list-decimal space-y-1.5 pl-5 text-sm leading-relaxed text-[var(--text-muted)] sm:text-base"
        >
          {items.map((item, idx) => (
            <li key={idx}>{renderInlineMarkdown(item)}</li>
          ))}
        </ol>
      );
      continue;
    }

    const paragraphLines: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !/^(#{1,3}\s+|>\s+|[-*]\s+|\d+\.\s+)/.test(lines[i].trim())
    ) {
      paragraphLines.push(lines[i].trim());
      i += 1;
    }
    blocks.push(
      <p
        key={key++}
        className="text-sm leading-relaxed text-[var(--text-muted)] sm:text-base"
      >
        {renderInlineMarkdown(paragraphLines.join(" "))}
      </p>
    );
  }

  return <div className="space-y-3">{blocks}</div>;
}

function formatUpdatedAt(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString();
}

export function CharterPage() {
  const { user } = useAuth();
  const toast = useToast();
  const isAdmin = user?.role === "admin";

  const [charter, setCharter] = useState<CharterDocument | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<unknown>(null);

  // Edit modal (admin only)
  const [editOpen, setEditOpen] = useState(false);
  const [draftTitle, setDraftTitle] = useState("");
  const [draftContent, setDraftContent] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<unknown>(null);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    else setRefreshing(true);
    setError(null);
    try {
      const doc = await getCharter();
      setCharter(doc);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const openEditor = () => {
    if (!charter) return;
    setDraftTitle(charter.title);
    setDraftContent(charter.content_md);
    setSaveError(null);
    setEditOpen(true);
  };

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    setSaveError(null);
    const trimmedTitle = draftTitle.trim();
    const trimmedContent = draftContent.trim();
    if (!trimmedTitle || !trimmedContent) {
      setSaveError("Both charter title and content are required.");
      return;
    }

    setSaving(true);
    try {
      const updated = await updateCharter({
        title: trimmedTitle,
        content_md: trimmedContent,
      });
      setCharter(updated);
      setEditOpen(false);
      toast.success(`Charter updated to version v${updated.version}.`);
    } catch (err) {
      setSaveError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <LoadingState label="Loading platform charter..." />;

  return (
    <PageContainer className="animate-ui-in space-y-5 py-6 sm:py-8">
      <div className="flex flex-col gap-3 border-b border-[var(--border)] pb-5 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0 space-y-1.5">
          <h1 className="font-display text-[length:var(--text-h1)] font-semibold leading-[var(--leading-heading)] tracking-[var(--tracking-heading)] text-[var(--text)]">
            Platform Charter
          </h1>
          <p className="text-sm text-[var(--text-muted)] sm:text-base">
            Community Code of Conduct, fairness commitments, and safe reporting channels.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            loading={refreshing}
            leftIcon={<RefreshCw className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
            onClick={() => void load(true)}
          >
            Refresh
          </Button>
          {isAdmin && charter && (
            <Button
              variant="primary"
              size="sm"
              leftIcon={<FileEdit className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
              onClick={openEditor}
            >
              Edit Charter
            </Button>
          )}
        </div>
      </div>

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load()}
      />

      {charter && (
        <Card padding="lg" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] pb-3">
            <div className="flex min-w-0 items-center gap-2.5">
              <span
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[var(--radius-md)] border border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                aria-hidden="true"
              >
                <Scale className="h-4 w-4" />
              </span>
              <h2 className="min-w-0 break-words text-lg font-bold text-[var(--text)] sm:text-xl">
                {charter.title}
              </h2>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] px-2.5 py-0.5 font-mono text-xs font-semibold text-[var(--accent)]">
                v{charter.version}
              </span>
              <span className="text-xs text-[var(--text-muted)]">
                Updated {formatUpdatedAt(charter.updated_at)}
              </span>
            </div>
          </div>

          {renderCharterMarkdown(charter.content_md)}
        </Card>
      )}

      {/* Prominent Anonymous Reporting Links */}
      <Card padding="md" variant="operate" className="space-y-4">
        <InlineAlert tone="warn" title="Need to report a concern?">
          All complaints are submitted anonymously — your identity is never
          shown in moderation queues. Complaints targeting an admin can only
          be filed by organizers and are stored append-only.
        </InlineAlert>

        <div className="flex flex-wrap items-center gap-2">
          {user ? (
            <Link
              to="/complaints"
              className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--radius-md)] bg-[var(--accent)] px-4 text-sm font-semibold text-[var(--accent-fg)] transition-colors hover:bg-[var(--accent-hover)]"
            >
              <Flag className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
              <span>File Anonymous Complaint</span>
            </Link>
          ) : (
            <Link
              to="/login"
              className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--radius-md)] bg-[var(--accent)] px-4 text-sm font-semibold text-[var(--accent-fg)] transition-colors hover:bg-[var(--accent-hover)]"
            >
              <Flag className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
              <span>Sign in to Submit Complaint</span>
            </Link>
          )}
          {isAdmin && (
            <Link
              to="/admin/complaints"
              className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-4 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-hover)]"
            >
              <ShieldAlert className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
              <span>Open Moderation Queue</span>
            </Link>
          )}
        </div>
      </Card>

      {/* Admin Edit Charter Modal */}
      <Modal
        open={editOpen}
        onClose={() => {
          if (!saving) setEditOpen(false);
        }}
        title="Edit Platform Charter"
        subtitle="Saving publishes a new incremented version immediately."
        maxWidthClass="md:max-w-2xl"
        footer={
          <>
            <Button
              variant="ghost"
              disabled={saving}
              onClick={() => setEditOpen(false)}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              form="charter-edit-form"
              variant="primary"
              loading={saving}
              leftIcon={<Save className="h-4 w-4" aria-hidden="true" />}
            >
              Save New Version
            </Button>
          </>
        }
      >
        <form
          id="charter-edit-form"
          onSubmit={(e) => void handleSave(e)}
          className="space-y-4"
        >
          <ErrorBanner error={saveError} onDismiss={() => setSaveError(null)} />

          <Input
            id="charter-title"
            label="Title *"
            required
            disabled={saving}
            value={draftTitle}
            onChange={(e) => setDraftTitle(e.target.value)}
            placeholder="Volunteer Platform Code of Conduct"
          />

          <div className="w-full">
            <label
              htmlFor="charter-content-md"
              className="mb-1.5 block text-sm font-medium text-[var(--text)]"
            >
              Content (Markdown) *
            </label>
            <textarea
              id="charter-content-md"
              rows={12}
              required
              disabled={saving}
              value={draftContent}
              onChange={(e) => setDraftContent(e.target.value)}
              className="w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-2.5 font-mono text-sm leading-relaxed text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
              placeholder="# Code of Conduct..."
            />
            <p className="mt-1 text-xs text-[var(--text-muted)]">
              Supports headings (#, ##, ###), bullet/numbered lists,
              blockquotes (&gt;), **bold**, and `inline code`.
            </p>
          </div>
        </form>
      </Modal>
    </PageContainer>
  );
}
