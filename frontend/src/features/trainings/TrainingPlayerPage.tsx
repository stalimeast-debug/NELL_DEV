import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  Award,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Lightbulb,
  Pencil,
  ShieldCheck,
  Users,
  XCircle,
} from "lucide-react";
import {
  completeTraining,
  getTraining,
  reviewTraining,
} from "../../shared/api/endpoints";
import { useAuth } from "../../shared/auth/AuthContext";
import type {
  TrainingCompleteResponse,
  TrainingDetail,
  TrainingStatus,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { InlineAlert } from "../../shared/ui/InlineAlert";
import { LoadingState } from "../../shared/ui/LoadingState";
import { PageContainer } from "../../shared/ui/PageContainer";
import { PageHeader } from "../../shared/ui/PageHeader";
import { useToast } from "../../shared/ui/ToastProvider";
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

function renderInline(text: string): ReactNode[] {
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
  if (lastIndex < text.length) parts.push(text.slice(lastIndex));
  return parts;
}

function renderCardMarkdown(markdown: string): ReactNode {
  const lines = markdown.replace(/\r\n/g, "\n").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0;
  let key = 0;

  while (i < lines.length) {
    const trimmed = lines[i].trim();
    if (!trimmed) {
      i += 1;
      continue;
    }

    if (trimmed.startsWith("### ") || trimmed.startsWith("## ") || trimmed.startsWith("# ")) {
      blocks.push(
        <h4 key={key++} className="pt-1 text-base font-bold text-[var(--text)]">
          {renderInline(trimmed.replace(/^#{1,3}\s+/, ""))}
        </h4>
      );
      i += 1;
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
            <li key={idx}>{renderInline(item)}</li>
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
            <li key={idx}>{renderInline(item)}</li>
          ))}
        </ol>
      );
      continue;
    }

    const paragraph: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !/^(#{1,3}\s+|[-*]\s+|\d+\.\s+)/.test(lines[i].trim())
    ) {
      paragraph.push(lines[i].trim());
      i += 1;
    }
    blocks.push(
      <p
        key={key++}
        className="text-sm leading-relaxed text-[var(--text-muted)] sm:text-base"
      >
        {renderInline(paragraph.join(" "))}
      </p>
    );
  }

  return <div className="space-y-3">{blocks}</div>;
}

export function TrainingPlayerPage() {
  const { trainingId = "" } = useParams<{ trainingId: string }>();
  const { user } = useAuth();
  const toast = useToast();

  const isAdmin = user?.role === "admin";
  const isOrganizer = user?.role === "organizer";
  const isVolunteer = user?.role === "volunteer";

  const [training, setTraining] = useState<TrainingDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const [cardIndex, setCardIndex] = useState(0);
  const [quizAnswers, setQuizAnswers] = useState<Record<string, number>>({});
  const [quizSubmitted, setQuizSubmitted] = useState(false);

  // Strictly default showBadge to false; sync to caller_show_badge once completed.
  const [showBadge, setShowBadge] = useState(false);
  const [completing, setCompleting] = useState(false);
  const [completeResult, setCompleteResult] =
    useState<TrainingCompleteResponse | null>(null);

  // Admin moderation
  const [reviewNote, setReviewNote] = useState("");
  const [reviewing, setReviewing] = useState<"published" | "rejected" | null>(
    null
  );

  // Editor modal
  const [editorOpen, setEditorOpen] = useState(false);

  const load = useCallback(async () => {
    if (!trainingId) return;
    setLoading(true);
    setError(null);
    try {
      const detail = await getTraining(trainingId);
      setTraining(detail);
      setCardIndex(0);
      setShowBadge(
        detail.caller_completed ? Boolean(detail.caller_show_badge) : false
      );
      setReviewNote(detail.review_note ?? "");
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [trainingId]);

  useEffect(() => {
    void load();
  }, [load]);

  const canEdit =
    training !== null &&
    (isAdmin ||
      (isOrganizer &&
        (training.status !== "published" ||
          training.author_role === "organizer")));

  const cards = training?.content.cards ?? [];
  const quiz = training?.content.quiz ?? [];
  const currentCard = cards[cardIndex] ?? null;

  const localQuizScore = quiz.reduce((acc, q) => {
    if (quizAnswers[q.id] === q.correct_index) return acc + 1;
    return acc;
  }, 0);

  const handleReview = async (decision: "published" | "rejected") => {
    if (!training) return;
    setError(null);
    setReviewing(decision);
    try {
      const updated = await reviewTraining(training.id, {
        decision,
        review_note: reviewNote.trim() || null,
      });
      setTraining(updated);
      toast.success(
        decision === "published"
          ? `Approved and published "${updated.title}".`
          : `Rejected "${updated.title}".`
      );
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setReviewing(null);
    }
  };

  const handleComplete = async () => {
    if (!training) return;
    setError(null);
    setCompleting(true);
    try {
      const hasAnswers = Object.keys(quizAnswers).length > 0;
      const res = await completeTraining(training.id, {
        quiz_answers: hasAnswers ? quizAnswers : undefined,
        show_badge: showBadge,
      });
      setCompleteResult(res);
      setTraining((prev) =>
        prev
          ? {
              ...prev,
              caller_completed: true,
              caller_show_badge: res.show_badge,
              completion_count: res.completion_count,
            }
          : prev
      );
      if (quiz.length > 0 && hasAnswers) setQuizSubmitted(true);
      toast.success(
        res.show_badge
          ? "Completed! Training badge is now visible on your dossier."
          : "Completed anonymously. No badge is shown on your dossier."
      );
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setCompleting(false);
    }
  };

  if (loading) return <LoadingState label="Loading training module..." />;

  const progressPct =
    cards.length > 0 ? Math.round(((cardIndex + 1) / cards.length) * 100) : 0;

  return (
    <PageContainer className="animate-ui-in space-y-5 py-6 sm:py-8">
      <PageHeader
        title={training ? training.title : "Training Module"}
        subtitle={training?.description ?? undefined}
        actions={
          <>
            <Link
              to="/trainings"
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              <span>All Trainings</span>
            </Link>
            {canEdit && (
              <Button
                variant="secondary"
                size="sm"
                leftIcon={<Pencil className="h-4 w-4" aria-hidden="true" />}
                onClick={() => setEditorOpen(true)}
              >
                Edit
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

      {training && (
        <>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-0.5 font-medium text-[var(--text)]">
              {training.category}
            </span>
            <span
              className={`rounded-full border px-2.5 py-0.5 font-semibold ${STATUS_STYLES[training.status]}`}
            >
              {STATUS_LABELS[training.status]}
            </span>
            <span className="inline-flex items-center gap-1 text-[var(--text-muted)]">
              <Clock className="h-3.5 w-3.5" aria-hidden="true" />
              {training.duration_minutes} min
            </span>
            <span className="inline-flex items-center gap-1 text-[var(--text-muted)]">
              <Users className="h-3.5 w-3.5" aria-hidden="true" />
              {training.completion_count} completion
              {training.completion_count === 1 ? "" : "s"}
            </span>
            {training.caller_completed && (
              <span className="inline-flex items-center gap-1 rounded-full border border-[var(--success-border)] bg-[var(--success-bg)] px-2.5 py-0.5 font-semibold text-[var(--success-fg)]">
                <CheckCircle2 className="h-3 w-3" strokeWidth={1.75} aria-hidden="true" />
                Completed
              </span>
            )}
            {training.caller_show_badge && (
              <span className="inline-flex items-center gap-1 rounded-full border border-[var(--info-border)] bg-[var(--info-bg)] px-2.5 py-0.5 font-semibold text-[var(--info-fg)]">
                <Award className="h-3 w-3" strokeWidth={1.75} aria-hidden="true" />
                Badge visible
              </span>
            )}
          </div>

          {training.review_note && training.status === "rejected" && (
            <InlineAlert tone="danger" title="Rejection note">
              {training.review_note}
            </InlineAlert>
          )}

          {/* Admin pre-moderation panel */}
          {isAdmin && training.status === "pending_approval" && (
            <Card padding="md" variant="operate" className="space-y-3">
              <div>
                <h2 className="text-base font-bold text-[var(--text)]">
                  Admin Moderation Review
                </h2>
                <p className="text-xs text-[var(--text-muted)]">
                  Approve to publish for all volunteers, or reject with an
                  optional note for the author.
                </p>
              </div>
              <textarea
                id="training-review-note"
                rows={2}
                value={reviewNote}
                disabled={reviewing !== null}
                onChange={(e) => setReviewNote(e.target.value)}
                placeholder="Optional review note..."
                className="w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-2 text-sm text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
              />
              <div className="flex flex-wrap gap-2">
                <Button
                  variant="primary"
                  loading={reviewing === "published"}
                  disabled={reviewing !== null}
                  leftIcon={
                    <CheckCircle2 className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                  }
                  onClick={() => void handleReview("published")}
                >
                  Approve &amp; Publish
                </Button>
                <Button
                  variant="danger"
                  loading={reviewing === "rejected"}
                  disabled={reviewing !== null}
                  leftIcon={<XCircle className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
                  onClick={() => void handleReview("rejected")}
                >
                  Reject
                </Button>
              </div>
            </Card>
          )}

          {/* Summary callout */}
          <Card padding="md" subtle>
            <p className="text-xs font-semibold text-[var(--text-muted)]">
              Overview
            </p>
            <p className="mt-1 text-sm text-[var(--text)]">
              {training.content.summary}
            </p>
          </Card>

          {/* Step-by-step card reader */}
          {currentCard && (
            <Card padding="lg" variant="operate" className="space-y-4">
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2 text-xs tabular-nums text-[var(--text-muted)]">
                  <span className="font-semibold">
                    Card {cardIndex + 1} of {cards.length}
                  </span>
                  <span>{progressPct}%</span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]">
                  <div
                    className="h-full rounded-full bg-[var(--accent)] transition-all duration-300"
                    style={{ width: `${progressPct}%` }}
                  />
                </div>
              </div>

              <h2 className="text-xl font-bold text-[var(--text)]">
                {currentCard.title}
              </h2>

              {renderCardMarkdown(currentCard.body_md)}

              {currentCard.tip && (
                <div className="flex items-start gap-2.5 rounded-[var(--radius-md)] border border-[var(--accent-border)] bg-[var(--accent-soft)] p-3.5 text-sm text-[var(--text)]">
                  <Lightbulb
                    className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent)]"
                    aria-hidden="true"
                  />
                  <span>
                    <strong>Tip:</strong> {currentCard.tip}
                  </span>
                </div>
              )}

              <div className="flex items-center justify-between gap-2 border-t border-[var(--border)] pt-4">
                <Button
                  variant="secondary"
                  disabled={cardIndex === 0}
                  leftIcon={<ChevronLeft className="h-4 w-4" aria-hidden="true" />}
                  onClick={() => setCardIndex((i) => Math.max(0, i - 1))}
                >
                  Previous
                </Button>
                <Button
                  variant="primary"
                  disabled={cardIndex >= cards.length - 1}
                  rightIcon={
                    <ChevronRight className="h-4 w-4" aria-hidden="true" />
                  }
                  onClick={() =>
                    setCardIndex((i) => Math.min(cards.length - 1, i + 1))
                  }
                >
                  Next
                </Button>
              </div>
            </Card>
          )}

          {/* Optional interactive quiz */}
          {quiz.length > 0 && (
            <Card padding="md" className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-bold text-[var(--text)]">
                    Quick Self-Check ({quiz.length} question
                    {quiz.length === 1 ? "" : "s"})
                  </h2>
                  <p className="text-xs text-[var(--text-muted)]">
                    Optional practice quiz — results are private to you.
                  </p>
                </div>
                {quizSubmitted && (
                  <span className="rounded-full border border-[var(--success-border)] bg-[var(--success-bg)] px-3 py-1 text-xs font-semibold tabular-nums text-[var(--success-fg)]">
                    Score: {localQuizScore} / {quiz.length}
                  </span>
                )}
              </div>

              <div className="space-y-4">
                {quiz.map((q, qIdx) => {
                  const chosen = quizAnswers[q.id];
                  return (
                    <div
                      key={q.id}
                      className="space-y-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5"
                    >
                      <p className="text-sm font-semibold text-[var(--text)]">
                        {qIdx + 1}. {q.question}
                      </p>
                      <div className="space-y-2">
                        {q.options.map((opt, optIdx) => {
                          const isSelected = chosen === optIdx;
                          const isCorrect = optIdx === q.correct_index;
                          let style =
                            "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--accent-soft)]";
                          if (quizSubmitted) {
                            if (isCorrect) {
                              style =
                                "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success-fg)]";
                            } else if (isSelected && !isCorrect) {
                              style =
                                "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-fg)]";
                            }
                          } else if (isSelected) {
                            style =
                              "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]";
                          }
                          return (
                            <button
                              key={optIdx}
                              type="button"
                              aria-pressed={isSelected}
                              onClick={() =>
                                setQuizAnswers((prev) => ({
                                  ...prev,
                                  [q.id]: optIdx,
                                }))
                              }
                              className={`flex min-h-[44px] w-full items-center justify-between gap-2 rounded-[var(--radius-md)] border px-3.5 py-2 text-left text-sm font-medium transition-colors ${style}`}
                            >
                              <span>{opt}</span>
                              {quizSubmitted && isCorrect && (
                                <CheckCircle2
                                  className="h-4 w-4 shrink-0"
                                  aria-hidden="true"
                                />
                              )}
                            </button>
                          );
                        })}
                      </div>
                      {quizSubmitted && q.explanation && (
                        <p className="text-xs text-[var(--text-muted)]">
                          {q.explanation}
                        </p>
                      )}
                    </div>
                  );
                })}
              </div>

              <Button
                variant="secondary"
                disabled={Object.keys(quizAnswers).length === 0}
                onClick={() => setQuizSubmitted(true)}
              >
                {quizSubmitted ? "Update Quiz Check" : "Check Quiz Answers"}
              </Button>
            </Card>
          )}

          {/* Anonymous voluntary completion & badge opt-in */}
          {isVolunteer && training.status === "published" && (
            <Card padding="md" variant="operate" className="space-y-4">
              <div className="flex items-start gap-2.5">
                <ShieldCheck
                  className="mt-0.5 h-5 w-5 shrink-0 text-[var(--success-fg)]"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
                <div className="min-w-0 space-y-1 text-sm">
                  <h2 className="font-bold text-[var(--text)]">
                    Complete Module (Anonymous by Default)
                  </h2>
                  <p className="text-[var(--text-muted)]">
                    Your completion counts toward the anonymous total only. You
                    can toggle whether the badge appears on your dossier at any
                    time without changing the completion count.
                  </p>
                </div>
              </div>

              <label className="flex min-h-[44px] cursor-pointer items-center gap-2.5 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] px-3.5 py-2 text-sm text-[var(--text)]">
                <input
                  type="checkbox"
                  disabled={completing}
                  checked={showBadge}
                  onChange={(e) => setShowBadge(e.target.checked)}
                  className="h-4 w-4 accent-[var(--accent)]"
                />
                <span>Show badge on my dossier</span>
              </label>

              {completeResult && (
                <div
                  role="status"
                  className="rounded-[var(--radius-md)] border border-[var(--success-border)] bg-[var(--success-bg)] p-3 text-sm text-[var(--text)]"
                >
                  <p className="font-semibold">
                    Completion saved! Total anonymous completions:{" "}
                    {completeResult.completion_count}
                  </p>
                  {completeResult.quiz_score !== null && (
                    <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                      Quiz score: {completeResult.quiz_score} /{" "}
                      {completeResult.quiz_total}
                    </p>
                  )}
                </div>
              )}

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="primary"
                  loading={completing}
                  leftIcon={
                    <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  }
                  onClick={() => void handleComplete()}
                >
                  {training.caller_completed
                    ? "Save Badge Preference"
                    : "Mark Module Complete"}
                </Button>
                {training.caller_completed && (
                  <Link
                    to="/dossier/me"
                    className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]"
                  >
                    <span>View My Dossier</span>
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                )}
              </div>
            </Card>
          )}
        </>
      )}

      <TrainingEditorModal
        open={editorOpen}
        training={training}
        onClose={() => setEditorOpen(false)}
        onSaved={(saved) => {
          setTraining(saved);
          setCardIndex(0);
        }}
      />
    </PageContainer>
  );
}
