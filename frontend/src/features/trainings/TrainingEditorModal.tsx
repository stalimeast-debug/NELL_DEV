import {
  useEffect,
  useMemo,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";
import {
  FileJson,
  Plus,
  Save,
  Trash2,
  Upload,
} from "lucide-react";
import { ApiError } from "../../shared/api/client";
import { createTraining, updateTraining } from "../../shared/api/endpoints";
import { useAuth } from "../../shared/auth/AuthContext";
import {
  formatCategoryLabel,
  normalizeCategoryValue,
  TRAINING_CATEGORIES,
} from "../../shared/constants/categories";
import type {
  TrainingCard,
  TrainingContent,
  TrainingDetail,
  TrainingQuizQuestion,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { InlineAlert } from "../../shared/ui/InlineAlert";
import { Input, Select } from "../../shared/ui/Input";
import { Modal } from "../../shared/ui/Modal";
import { useToast } from "../../shared/ui/ToastProvider";

export interface TrainingEditorModalProps {
  open: boolean;
  training: TrainingDetail | null;
  onClose: () => void;
  onSaved: (saved: TrainingDetail) => Promise<void> | void;
}

type EditorTab = "form" | "json";

const SAMPLE_AI_JSON = JSON.stringify(
  {
    schema_version: 1,
    summary: "Short overview of what volunteers will learn in this module.",
    cards: [
      {
        id: "card_1",
        title: "Welcome & Role Basics",
        body_md:
          "Key responsibilities at your post.\n\n- Greet participants clearly\n- Escalate urgent questions to your coordinator",
        tip: "Keep your check-in pass ready before arriving.",
      },
    ],
    quiz: [
      {
        id: "q_1",
        question: "Who should you contact for an urgent post issue?",
        options: ["Your shift coordinator", "Wait until the next day"],
        correct_index: 0,
        explanation: "Coordinators handle live post escalations.",
      },
    ],
  },
  null,
  2
);

function makeEmptyCard(index: number): TrainingCard {
  return {
    id: `card_${index}`,
    title: "",
    body_md: "",
    tip: "",
  };
}

function makeEmptyQuestion(index: number): TrainingQuizQuestion {
  return {
    id: `q_${index}`,
    question: "",
    options: ["", ""],
    correct_index: 0,
    explanation: "",
  };
}

interface ParsedAiJsonResult {
  content: TrainingContent | null;
  meta: {
    title?: string;
    description?: string | null;
    category?: string;
    duration_minutes?: number;
  };
  errors: string[];
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function validateTrainingContentClient(raw: unknown): {
  content: TrainingContent | null;
  errors: string[];
} {
  const errors: string[] = [];
  if (!isPlainObject(raw)) {
    return { content: null, errors: ["Content root must be a JSON object."] };
  }

  if (raw.schema_version !== 1 || typeof raw.schema_version !== "number") {
    errors.push('schema_version must be the exact integer 1.');
  }

  const summary = typeof raw.summary === "string" ? raw.summary.trim() : "";
  if (!summary) {
    errors.push("summary must be a non-empty string.");
  }

  const cardsOut: TrainingCard[] = [];
  if (!Array.isArray(raw.cards)) {
    errors.push("cards must be an array.");
  } else if (raw.cards.length < 1 || raw.cards.length > 30) {
    errors.push("cards must contain between 1 and 30 items.");
  } else {
    raw.cards.forEach((item, idx) => {
      if (!isPlainObject(item)) {
        errors.push(`cards[${idx}] must be an object.`);
        return;
      }
      const id = typeof item.id === "string" ? item.id.trim() : "";
      const title = typeof item.title === "string" ? item.title.trim() : "";
      const bodyMd = typeof item.body_md === "string" ? item.body_md.trim() : "";
      const tip =
        item.tip === undefined || item.tip === null
          ? null
          : typeof item.tip === "string"
          ? item.tip.trim() || null
          : null;
      if (!id) errors.push(`cards[${idx}].id must be a non-empty string.`);
      if (!title) errors.push(`cards[${idx}].title must be a non-empty string.`);
      if (!bodyMd) {
        errors.push(`cards[${idx}].body_md must be a non-empty string.`);
      }
      if (item.tip !== undefined && item.tip !== null && typeof item.tip !== "string") {
        errors.push(`cards[${idx}].tip must be a string or null.`);
      }
      cardsOut.push({ id: id || `card_${idx + 1}`, title, body_md: bodyMd, tip });
    });
  }

  const quizOut: TrainingQuizQuestion[] = [];
  if (raw.quiz !== undefined && raw.quiz !== null) {
    if (!Array.isArray(raw.quiz)) {
      errors.push("quiz must be an array when provided.");
    } else if (raw.quiz.length > 20) {
      errors.push("quiz must contain at most 20 items.");
    } else {
      raw.quiz.forEach((q, idx) => {
        if (!isPlainObject(q)) {
          errors.push(`quiz[${idx}] must be an object.`);
          return;
        }
        const id = typeof q.id === "string" ? q.id.trim() : "";
        const question =
          typeof q.question === "string" ? q.question.trim() : "";
        const optionsRaw = q.options;
        const options: string[] = [];
        if (!Array.isArray(optionsRaw) || optionsRaw.length < 2) {
          errors.push(`quiz[${idx}].options must have at least 2 options.`);
        } else {
          optionsRaw.forEach((opt, optIdx) => {
            const text = typeof opt === "string" ? opt.trim() : "";
            if (!text) {
              errors.push(
                `quiz[${idx}].options[${optIdx}] must be a non-empty string.`
              );
            }
            options.push(text);
          });
        }
        const correctIndex = q.correct_index;
        const validIndex =
          typeof correctIndex === "number" &&
          Number.isInteger(correctIndex) &&
          correctIndex >= 0 &&
          correctIndex < Math.max(options.length, 0);
        if (!validIndex) {
          errors.push(
            `quiz[${idx}].correct_index must be an integer between 0 and options.length - 1.`
          );
        }
        if (!id) errors.push(`quiz[${idx}].id must be a non-empty string.`);
        if (!question) {
          errors.push(`quiz[${idx}].question must be a non-empty string.`);
        }
        const explanation =
          q.explanation === undefined || q.explanation === null
            ? null
            : typeof q.explanation === "string"
            ? q.explanation.trim() || null
            : null;
        if (
          q.explanation !== undefined &&
          q.explanation !== null &&
          typeof q.explanation !== "string"
        ) {
          errors.push(`quiz[${idx}].explanation must be a string or null.`);
        }
        quizOut.push({
          id: id || `q_${idx + 1}`,
          question,
          options,
          correct_index: typeof correctIndex === "number" ? correctIndex : 0,
          explanation,
        });
      });
    }
  }

  if (errors.length > 0) {
    return { content: null, errors };
  }
  return {
    content: {
      schema_version: 1,
      summary,
      cards: cardsOut,
      quiz: quizOut,
    },
    errors: [],
  };
}

function parseAiJsonText(rawText: string): ParsedAiJsonResult {
  const trimmed = rawText.trim();
  if (!trimmed) {
    return { content: null, meta: {}, errors: [] };
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(trimmed);
  } catch (err) {
    return {
      content: null,
      meta: {},
      errors: [
        `Invalid JSON syntax: ${err instanceof Error ? err.message : "parse failed"}`,
      ],
    };
  }

  if (!isPlainObject(parsed)) {
    return {
      content: null,
      meta: {},
      errors: ["Root JSON value must be an object."],
    };
  }

  const meta: ParsedAiJsonResult["meta"] = {};
  let contentSource: unknown = parsed;
  if (parsed.content !== undefined && isPlainObject(parsed.content)) {
    contentSource = parsed.content;
    if (typeof parsed.title === "string") meta.title = parsed.title;
    if (parsed.description === null || typeof parsed.description === "string") {
      meta.description = parsed.description;
    }
    if (typeof parsed.category === "string") meta.category = parsed.category;
    if (
      typeof parsed.duration_minutes === "number" &&
      Number.isInteger(parsed.duration_minutes)
    ) {
      meta.duration_minutes = parsed.duration_minutes;
    }
  }

  const checked = validateTrainingContentClient(contentSource);
  return { content: checked.content, meta, errors: checked.errors };
}

function formatSchemaErrorDetails(err: unknown): string | null {
  if (!(err instanceof ApiError)) return null;
  if (err.code !== "INVALID_TRAINING_SCHEMA") return null;
  const entries = Object.entries(err.details);
  if (entries.length === 0) return null;
  return entries
    .map(([k, v]) => `${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`)
    .join(" · ");
}

export function TrainingEditorModal({
  open,
  training,
  onClose,
  onSaved,
}: TrainingEditorModalProps) {
  const { user } = useAuth();
  const toast = useToast();
  const isEdit = training !== null;
  const isAdmin = user?.role === "admin";

  const [tab, setTab] = useState<EditorTab>("form");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("orientation");
  const [durationMinutes, setDurationMinutes] = useState("10");
  const [submitForReview, setSubmitForReview] = useState(true);

  const [summary, setSummary] = useState("");
  const [cards, setCards] = useState<TrainingCard[]>([makeEmptyCard(1)]);
  const [quiz, setQuiz] = useState<TrainingQuizQuestion[]>([]);

  const [jsonInput, setJsonInput] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setTab("form");
    if (training) {
      setTitle(training.title);
      setDescription(training.description ?? "");
      setCategory(training.category);
      setDurationMinutes(String(training.duration_minutes));
      setSubmitForReview(training.status !== "draft");
      setSummary(training.content.summary);
      setCards(
        training.content.cards.length > 0
          ? training.content.cards.map((c) => ({
              id: c.id,
              title: c.title,
              body_md: c.body_md,
              tip: c.tip ?? "",
            }))
          : [makeEmptyCard(1)]
      );
      setQuiz(
        (training.content.quiz ?? []).map((q) => ({
          id: q.id,
          question: q.question,
          options: [...q.options],
          correct_index: q.correct_index,
          explanation: q.explanation ?? "",
        }))
      );
      setJsonInput(JSON.stringify(training.content, null, 2));
    } else {
      setTitle("");
      setDescription("");
      setCategory("orientation");
      setDurationMinutes("10");
      setSubmitForReview(true);
      setSummary("");
      setCards([makeEmptyCard(1)]);
      setQuiz([]);
      setJsonInput("");
    }
  }, [open, training]);

  const jsonPreview = useMemo(() => parseAiJsonText(jsonInput), [jsonInput]);
  const schemaDetails = useMemo(() => formatSchemaErrorDetails(error), [error]);
  const hasCustomCategoryOption =
    Boolean(category.trim()) &&
    !TRAINING_CATEGORIES.some(
      (c) => c.value === normalizeCategoryValue(category)
    );
  const selectedCategoryValue = TRAINING_CATEGORIES.some(
    (c) => c.value === normalizeCategoryValue(category)
  )
    ? normalizeCategoryValue(category)
    : category;

  const handleClose = () => {
    if (saving) return;
    onClose();
  };

  const handleFileUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      setJsonInput(text);
      setError(null);
    } catch {
      setError("Could not read the selected JSON file.");
    } finally {
      e.target.value = "";
    }
  };

  const handleApplyJsonToForm = () => {
    if (!jsonPreview.content) return;
    setSummary(jsonPreview.content.summary);
    setCards(
      jsonPreview.content.cards.map((c) => ({
        id: c.id,
        title: c.title,
        body_md: c.body_md,
        tip: c.tip ?? "",
      }))
    );
    setQuiz(
      (jsonPreview.content.quiz ?? []).map((q) => ({
        id: q.id,
        question: q.question,
        options: [...q.options],
        correct_index: q.correct_index,
        explanation: q.explanation ?? "",
      }))
    );
    if (jsonPreview.meta.title) setTitle(jsonPreview.meta.title);
    if (jsonPreview.meta.description !== undefined) {
      setDescription(jsonPreview.meta.description ?? "");
    }
    if (jsonPreview.meta.category) setCategory(jsonPreview.meta.category);
    if (jsonPreview.meta.duration_minutes !== undefined) {
      setDurationMinutes(String(jsonPreview.meta.duration_minutes));
    }
    setTab("form");
    toast.success("AI JSON applied to form editor.");
  };

  const buildContentPayload = (): TrainingContent | null => {
    if (tab === "json" && jsonInput.trim()) {
      if (!jsonPreview.content) {
        setError(
          jsonPreview.errors[0] ?? "Please fix the JSON schema errors first."
        );
        return null;
      }
      return jsonPreview.content;
    }

    const candidate: TrainingContent = {
      schema_version: 1,
      summary: summary.trim(),
      cards: cards.map((c, idx) => ({
        id: c.id.trim() || `card_${idx + 1}`,
        title: c.title.trim(),
        body_md: c.body_md.trim(),
        tip: c.tip?.trim() || null,
      })),
      quiz: quiz.map((q, idx) => ({
        id: q.id.trim() || `q_${idx + 1}`,
        question: q.question.trim(),
        options: q.options.map((o) => o.trim()),
        correct_index: q.correct_index,
        explanation: q.explanation?.trim() || null,
      })),
    };
    const checked = validateTrainingContentClient(candidate);
    if (!checked.content) {
      setError(checked.errors.join(" "));
      return null;
    }
    return checked.content;
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    const trimmedTitle = title.trim();
    const trimmedCategory = category.trim();
    const parsedDuration = Number(durationMinutes);

    if (!trimmedTitle) {
      setError("Training title is required.");
      return;
    }
    if (!trimmedCategory) {
      setError("Category is required.");
      return;
    }
    if (
      !Number.isInteger(parsedDuration) ||
      parsedDuration < 1 ||
      parsedDuration > 600
    ) {
      setError("Duration must be a whole number between 1 and 600 minutes.");
      return;
    }

    const content = buildContentPayload();
    if (!content) return;

    setSaving(true);
    try {
      const saved =
        isEdit && training
          ? await updateTraining(training.id, {
              title: trimmedTitle,
              description: description.trim() || null,
              category: trimmedCategory,
              duration_minutes: parsedDuration,
              content,
              submit_for_review: !isAdmin ? submitForReview : undefined,
            })
          : await createTraining({
              title: trimmedTitle,
              description: description.trim() || null,
              category: trimmedCategory,
              duration_minutes: parsedDuration,
              content,
              submit_for_review: !isAdmin ? submitForReview : undefined,
            });
      toast.success(
        isEdit
          ? `Updated "${saved.title}".`
          : `Created "${saved.title}" (${saved.status}).`
      );
      await onSaved(saved);
      onClose();
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={handleClose}
      title={isEdit ? `Edit Training · ${training?.title}` : "Create Training"}
      subtitle={
        isAdmin
          ? "Admin trainings publish immediately."
          : "Organizer trainings can be saved as draft or submitted for admin review."
      }
      maxWidthClass="md:max-w-2xl"
      footer={
        <>
          <Button variant="ghost" disabled={saving} onClick={handleClose}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="training-editor-form"
            variant="primary"
            loading={saving}
            leftIcon={
              isEdit ? (
                <Save className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Plus className="h-4 w-4" aria-hidden="true" />
              )
            }
          >
            {isEdit ? "Save Changes" : "Save Training"}
          </Button>
        </>
      }
    >
      <form
        id="training-editor-form"
        onSubmit={(e) => void handleSubmit(e)}
        className="space-y-4"
      >
        <div
          role="tablist"
          aria-label="Training editor modes"
          className="grid grid-cols-2 gap-2"
        >
          <button
            type="button"
            role="tab"
            aria-selected={tab === "form"}
            onClick={() => setTab("form")}
            className={`min-h-[44px] rounded-[var(--radius-md)] border px-3 text-sm font-semibold transition-colors ${
              tab === "form"
                ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)]"
            }`}
          >
            Form Editor
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "json"}
            onClick={() => setTab("json")}
            className={`inline-flex min-h-[44px] items-center justify-center gap-1.5 rounded-[var(--radius-md)] border px-3 text-sm font-semibold transition-colors ${
              tab === "json"
                ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)]"
            }`}
          >
            <FileJson className="h-4 w-4" aria-hidden="true" />
            <span>Import AI JSON</span>
          </button>
        </div>

        <ErrorBanner error={error} onDismiss={() => setError(null)} />
        {schemaDetails && (
          <div
            role="alert"
            className="rounded-[var(--radius-md)] border border-[var(--danger-border)] bg-[var(--danger-bg)] px-3.5 py-2.5 font-mono text-xs text-[var(--danger-fg)]"
          >
            INVALID_TRAINING_SCHEMA: {schemaDetails}
          </div>
        )}

        {/* Shared metadata */}
        <div className="grid gap-3 sm:grid-cols-2">
          <Input
            id="training-title"
            label="Title *"
            required
            disabled={saving}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g. First-Timer Event Basics"
          />
          <div className="grid grid-cols-2 gap-2">
            <Select
              id="training-category"
              label="Category *"
              required
              disabled={saving}
              value={selectedCategoryValue}
              onChange={(e) => setCategory(e.target.value)}
            >
              {TRAINING_CATEGORIES.map((cat) => (
                <option key={cat.value} value={cat.value}>
                  {cat.label}
                </option>
              ))}
              {hasCustomCategoryOption && (
                <option value={category}>
                  {formatCategoryLabel(category)} (custom)
                </option>
              )}
            </Select>
            <Input
              id="training-duration"
              label="Minutes *"
              type="number"
              min={1}
              max={600}
              required
              disabled={saving}
              value={durationMinutes}
              onChange={(e) => setDurationMinutes(e.target.value)}
            />
          </div>
        </div>

        <div className="w-full">
          <label
            htmlFor="training-description"
            className="mb-1.5 block text-sm font-medium text-[var(--text)]"
          >
            Short description (optional)
          </label>
          <textarea
            id="training-description"
            rows={2}
            disabled={saving}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-2 text-sm text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
            placeholder="Leave blank to clear."
          />
        </div>

        {!isAdmin && (
          <label className="flex min-h-[44px] cursor-pointer items-center gap-2.5 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] px-3 py-2 text-sm text-[var(--text)]">
            <input
              type="checkbox"
              disabled={saving}
              checked={submitForReview}
              onChange={(e) => setSubmitForReview(e.target.checked)}
              className="h-4 w-4 accent-[var(--accent)]"
            />
            <span>Submit for admin pre-moderation immediately</span>
          </label>
        )}

        {tab === "form" ? (
          <div className="space-y-5">
            <div className="w-full">
              <label
                htmlFor="training-summary"
                className="mb-1.5 block text-sm font-medium text-[var(--text)]"
              >
                Lesson summary *
              </label>
              <textarea
                id="training-summary"
                rows={2}
                required
                disabled={saving}
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
                placeholder="What will volunteers learn?"
                className="w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-2 text-sm text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
              />
            </div>

            {/* Cards */}
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-[var(--text)]">
                  Lesson Cards ({cards.length}/30)
                </h3>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={saving || cards.length >= 30}
                  leftIcon={<Plus className="h-4 w-4" aria-hidden="true" />}
                  onClick={() =>
                    setCards((prev) => [...prev, makeEmptyCard(prev.length + 1)])
                  }
                >
                  Add Card
                </Button>
              </div>

              {cards.map((card, idx) => (
                <Card key={`card-edit-${idx}`} padding="sm" subtle className="space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-[var(--text-muted)]">
                      Card {idx + 1}
                    </span>
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={saving || cards.length <= 1}
                      aria-label={`Remove card ${idx + 1}`}
                      onClick={() =>
                        setCards((prev) => prev.filter((_, i) => i !== idx))
                      }
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    </Button>
                  </div>
                  <Input
                    id={`card-title-${idx}`}
                    label="Card title *"
                    disabled={saving}
                    value={card.title}
                    onChange={(e) =>
                      setCards((prev) =>
                        prev.map((c, i) =>
                          i === idx ? { ...c, title: e.target.value } : c
                        )
                      )
                    }
                  />
                  <div className="w-full">
                    <label
                      htmlFor={`card-body-${idx}`}
                      className="mb-1 block text-xs font-medium text-[var(--text)]"
                    >
                      Body (Markdown) *
                    </label>
                    <textarea
                      id={`card-body-${idx}`}
                      rows={3}
                      disabled={saving}
                      value={card.body_md}
                      onChange={(e) =>
                        setCards((prev) =>
                          prev.map((c, i) =>
                            i === idx ? { ...c, body_md: e.target.value } : c
                          )
                        )
                      }
                      className="w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text)] focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
                    />
                  </div>
                  <Input
                    id={`card-tip-${idx}`}
                    label="Practical tip (optional)"
                    disabled={saving}
                    value={card.tip ?? ""}
                    onChange={(e) =>
                      setCards((prev) =>
                        prev.map((c, i) =>
                          i === idx ? { ...c, tip: e.target.value } : c
                        )
                      )
                    }
                  />
                </Card>
              ))}
            </div>

            {/* Quiz */}
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-[var(--text)]">
                  Optional Quiz ({quiz.length}/20)
                </h3>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={saving || quiz.length >= 20}
                  leftIcon={<Plus className="h-4 w-4" aria-hidden="true" />}
                  onClick={() =>
                    setQuiz((prev) => [
                      ...prev,
                      makeEmptyQuestion(prev.length + 1),
                    ])
                  }
                >
                  Add Question
                </Button>
              </div>

              {quiz.map((q, qIdx) => (
                <Card key={`quiz-edit-${qIdx}`} padding="sm" subtle className="space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold text-[var(--text-muted)]">
                      Question {qIdx + 1}
                    </span>
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={saving}
                      aria-label={`Remove question ${qIdx + 1}`}
                      onClick={() =>
                        setQuiz((prev) => prev.filter((_, i) => i !== qIdx))
                      }
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    </Button>
                  </div>

                  <Input
                    id={`quiz-question-${qIdx}`}
                    label="Question *"
                    disabled={saving}
                    value={q.question}
                    onChange={(e) =>
                      setQuiz((prev) =>
                        prev.map((item, i) =>
                          i === qIdx
                            ? { ...item, question: e.target.value }
                            : item
                        )
                      )
                    }
                  />

                  <div className="space-y-2">
                    <p className="text-xs font-medium text-[var(--text)]">
                      Options (minimum 2)
                    </p>
                    {q.options.map((opt, optIdx) => (
                      <div key={`opt-${qIdx}-${optIdx}`} className="flex items-center gap-2">
                        <div className="flex-1">
                          <Input
                            id={`quiz-${qIdx}-opt-${optIdx}`}
                            aria-label={`Question ${qIdx + 1} option ${optIdx + 1}`}
                            disabled={saving}
                            value={opt}
                            placeholder={`Option ${optIdx + 1}`}
                            onChange={(e) =>
                              setQuiz((prev) =>
                                prev.map((item, i) => {
                                  if (i !== qIdx) return item;
                                  const nextOpts = [...item.options];
                                  nextOpts[optIdx] = e.target.value;
                                  return { ...item, options: nextOpts };
                                })
                              )
                            }
                          />
                        </div>
                        <Button
                          variant="ghost"
                          size="sm"
                          disabled={saving || q.options.length <= 2}
                          aria-label={`Remove option ${optIdx + 1}`}
                          onClick={() =>
                            setQuiz((prev) =>
                              prev.map((item, i) => {
                                if (i !== qIdx) return item;
                                const nextOpts = item.options.filter(
                                  (_, oi) => oi !== optIdx
                                );
                                const nextCorrect = Math.min(
                                  item.correct_index,
                                  Math.max(0, nextOpts.length - 1)
                                );
                                return {
                                  ...item,
                                  options: nextOpts,
                                  correct_index: nextCorrect,
                                };
                              })
                            )
                          }
                        >
                          <Trash2 className="h-4 w-4" aria-hidden="true" />
                        </Button>
                      </div>
                    ))}
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={saving}
                      leftIcon={<Plus className="h-3.5 w-3.5" aria-hidden="true" />}
                      onClick={() =>
                        setQuiz((prev) =>
                          prev.map((item, i) =>
                            i === qIdx
                              ? { ...item, options: [...item.options, ""] }
                              : item
                          )
                        )
                      }
                    >
                      Add Option
                    </Button>
                  </div>

                  <div className="grid gap-2 sm:grid-cols-2">
                    <Select
                      id={`quiz-correct-${qIdx}`}
                      label="Correct option"
                      disabled={saving}
                      value={String(q.correct_index)}
                      onChange={(e) =>
                        setQuiz((prev) =>
                          prev.map((item, i) =>
                            i === qIdx
                              ? {
                                  ...item,
                                  correct_index: Number(e.target.value),
                                }
                              : item
                          )
                        )
                      }
                    >
                      {q.options.map((_, optIdx) => (
                        <option key={optIdx} value={optIdx}>
                          Option {optIdx + 1}
                        </option>
                      ))}
                    </Select>
                    <Input
                      id={`quiz-explanation-${qIdx}`}
                      label="Explanation (optional)"
                      disabled={saving}
                      value={q.explanation ?? ""}
                      onChange={(e) =>
                        setQuiz((prev) =>
                          prev.map((item, i) =>
                            i === qIdx
                              ? { ...item, explanation: e.target.value }
                              : item
                          )
                        )
                      }
                    />
                  </div>
                </Card>
              ))}
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <label className="inline-flex min-h-[44px] cursor-pointer items-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]">
                <Upload className="h-4 w-4" aria-hidden="true" />
                <span>Upload .json File</span>
                <input
                  type="file"
                  accept=".json,application/json"
                  className="sr-only"
                  onChange={(e) => void handleFileUpload(e)}
                />
              </label>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setJsonInput(SAMPLE_AI_JSON)}
              >
                Insert Template JSON
              </Button>
            </div>

            <div className="w-full">
              <label
                htmlFor="training-ai-json"
                className="mb-1.5 block text-sm font-medium text-[var(--text)]"
              >
                Paste TrainingContent JSON (schema_version: 1)
              </label>
              <textarea
                id="training-ai-json"
                rows={10}
                value={jsonInput}
                onChange={(e) => setJsonInput(e.target.value)}
                placeholder='{ "schema_version": 1, "summary": "...", "cards": [...] }'
                className="w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 py-2.5 font-mono text-xs leading-relaxed text-[var(--text)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--focus-ring)]"
              />
            </div>

            {jsonInput.trim() && (
              <div className="space-y-2">
                {jsonPreview.errors.length === 0 && jsonPreview.content ? (
                  <InlineAlert tone="ok" title="Valid schema_version: 1 preview">
                    <div className="space-y-2">
                      <p>{jsonPreview.content.summary}</p>
                      <p className="font-medium text-[var(--text)]">
                        {jsonPreview.content.cards.length} card
                        {jsonPreview.content.cards.length === 1 ? "" : "s"} ·{" "}
                        {jsonPreview.content.quiz?.length ?? 0} quiz question
                        {(jsonPreview.content.quiz?.length ?? 0) === 1 ? "" : "s"}
                      </p>
                      <ul className="list-disc pl-5 text-xs">
                        {jsonPreview.content.cards.slice(0, 6).map((c, idx) => (
                          <li key={idx}>{c.title}</li>
                        ))}
                        {jsonPreview.content.cards.length > 6 && (
                          <li>
                            …and {jsonPreview.content.cards.length - 6} more card(s)
                          </li>
                        )}
                      </ul>
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={handleApplyJsonToForm}
                      >
                        Apply to Form
                      </Button>
                    </div>
                  </InlineAlert>
                ) : (
                  <InlineAlert tone="danger" title="Schema validation errors">
                    <ul className="list-disc space-y-0.5 pl-5 text-xs">
                      {jsonPreview.errors.map((msg, idx) => (
                        <li key={idx}>{msg}</li>
                      ))}
                    </ul>
                  </InlineAlert>
                )}
              </div>
            )}
          </div>
        )}
      </form>
    </Modal>
  );
}
