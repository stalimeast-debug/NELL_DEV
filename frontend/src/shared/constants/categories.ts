export interface EventCategoryDef {
  value: string;
  label: string;
  coverUrl: string;
}

export interface TrainingCategoryDef {
  value: string;
  label: string;
}

export const DEFAULT_EVENT_COVER_URL = "/events/covers/general.svg";

export const EVENT_CATEGORIES: readonly EventCategoryDef[] = [
  { value: "general", label: "General", coverUrl: "/events/covers/general.svg" },
  { value: "festival", label: "Festival", coverUrl: "/events/covers/festival.svg" },
  { value: "community", label: "Community", coverUrl: "/events/covers/community.svg" },
  { value: "outdoors", label: "Outdoors", coverUrl: "/events/covers/outdoors.svg" },
  { value: "conference", label: "Conference", coverUrl: "/events/covers/conference.svg" },
  { value: "education", label: "Education", coverUrl: "/events/covers/education.svg" },
  { value: "charity", label: "Charity", coverUrl: "/events/covers/charity.svg" },
  { value: "sport", label: "Sport", coverUrl: "/events/covers/sport.svg" },
] as const;

export const EVENT_COVER_PRESETS = EVENT_CATEGORIES.map((cat) => ({
  id: cat.value,
  label: cat.label,
  url: cat.coverUrl,
}));

export const TRAINING_CATEGORIES: readonly TrainingCategoryDef[] = [
  { value: "orientation", label: "Orientation" },
  { value: "safety", label: "Safety" },
  { value: "operations", label: "Operations" },
  { value: "inclusion", label: "Inclusion" },
  { value: "leadership", label: "Leadership" },
  { value: "general", label: "General" },
] as const;

const EVENT_CATEGORY_BY_VALUE = new Map<string, EventCategoryDef>(
  EVENT_CATEGORIES.map((cat) => [cat.value, cat])
);

const TRAINING_CATEGORY_BY_VALUE = new Map<string, TrainingCategoryDef>(
  TRAINING_CATEGORIES.map((cat) => [cat.value, cat])
);

export function normalizeCategoryValue(raw: string | null | undefined): string {
  return (raw ?? "").trim().toLowerCase();
}

export function formatCategoryLabel(raw: string | null | undefined): string {
  const normalized = normalizeCategoryValue(raw);
  if (!normalized) return "General";
  const eventMatch = EVENT_CATEGORY_BY_VALUE.get(normalized);
  if (eventMatch) return eventMatch.label;
  const trainingMatch = TRAINING_CATEGORY_BY_VALUE.get(normalized);
  if (trainingMatch) return trainingMatch.label;
  return normalized
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function resolveEventCoverUrl(
  coverImageUrl: string | null | undefined,
  category: string | null | undefined
): string {
  const trimmed = (coverImageUrl ?? "").trim();
  if (trimmed) return trimmed;
  const normalized = normalizeCategoryValue(category);
  const match = EVENT_CATEGORY_BY_VALUE.get(normalized);
  return match ? match.coverUrl : DEFAULT_EVENT_COVER_URL;
}
