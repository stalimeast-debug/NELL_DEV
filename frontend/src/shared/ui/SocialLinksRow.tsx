import {
  Briefcase,
  ExternalLink,
  Globe,
  Send,
  Share2,
  type LucideIcon,
} from "lucide-react";
import type { SocialLinkKey, SocialLinks } from "../types/api";
import { TextInput } from "./Input";

export interface SocialLinkFieldMeta {
  key: SocialLinkKey;
  label: string;
  placeholder: string;
  Icon: LucideIcon;
}

export const SOCIAL_LINK_FIELDS: readonly SocialLinkFieldMeta[] = [
  {
    key: "website",
    label: "Website",
    placeholder: "https://example.org",
    Icon: Globe,
  },
  {
    key: "instagram",
    label: "Instagram",
    placeholder: "https://instagram.com/username",
    Icon: Share2,
  },
  {
    key: "facebook",
    label: "Facebook",
    placeholder: "https://facebook.com/page",
    Icon: ExternalLink,
  },
  {
    key: "linkedin",
    label: "LinkedIn",
    placeholder: "https://linkedin.com/in/profile",
    Icon: Briefcase,
  },
  {
    key: "telegram",
    label: "Telegram",
    placeholder: "https://t.me/channel",
    Icon: Send,
  },
] as const;

const ALLOWED_KEYS = new Set<string>(SOCIAL_LINK_FIELDS.map((f) => f.key));
export const MAX_SOCIAL_URL_LEN = 300;

export function isSafeSocialUrl(raw: string): boolean {
  const trimmed = raw.trim();
  if (!trimmed || trimmed.length > MAX_SOCIAL_URL_LEN) return false;
  if (/\s/.test(trimmed)) return false;
  if (!trimmed.toLowerCase().startsWith("https://")) return false;
  try {
    const parsed = new URL(trimmed);
    return parsed.protocol === "https:" && parsed.hostname.length > 0;
  } catch {
    return false;
  }
}

export function countSafeSocialLinks(
  links: SocialLinks | null | undefined
): number {
  if (!links) return 0;
  return SOCIAL_LINK_FIELDS.reduce((count, field) => {
    const val = links[field.key];
    return typeof val === "string" && isSafeSocialUrl(val) ? count + 1 : count;
  }, 0);
}

export function validateSocialLinksMap(
  links: SocialLinks | null | undefined
): string | null {
  if (!links) return null;
  for (const field of SOCIAL_LINK_FIELDS) {
    const raw = links[field.key];
    if (typeof raw !== "string") continue;
    const trimmed = raw.trim();
    if (!trimmed) continue;
    if (!isSafeSocialUrl(trimmed)) {
      return `${field.label} must be a valid https:// URL (max ${MAX_SOCIAL_URL_LEN} characters, no spaces).`;
    }
  }
  return null;
}

export function normalizeSocialLinksPayload(
  links: SocialLinks | null | undefined
): SocialLinks {
  const out: SocialLinks = {};
  if (!links) return out;
  for (const field of SOCIAL_LINK_FIELDS) {
    if (!ALLOWED_KEYS.has(field.key)) continue;
    const raw = links[field.key];
    if (typeof raw !== "string") continue;
    const trimmed = raw.trim();
    if (trimmed) {
      out[field.key] = trimmed;
    }
  }
  return out;
}

export interface SocialLinksRowProps {
  links?: SocialLinks | null;
  compact?: boolean;
  className?: string;
}

export function SocialLinksRow({
  links,
  compact = false,
  className = "",
}: SocialLinksRowProps) {
  if (!links) return null;

  const entries = SOCIAL_LINK_FIELDS.flatMap((field) => {
    const raw = links[field.key];
    if (typeof raw !== "string" || !isSafeSocialUrl(raw)) return [];
    return [{ ...field, href: raw.trim() }];
  });

  if (entries.length === 0) return null;

  return (
    <div
      className={`flex flex-wrap items-center gap-2 ${className}`.trim()}
      aria-label="Social links"
    >
      {entries.map(({ key, label, href, Icon }) => (
        <a
          key={key}
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={`Open ${label} (opens in a new tab)`}
          className={
            compact
              ? "inline-flex min-h-[32px] max-w-full items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface-muted)] px-2.5 py-1 text-xs font-medium text-[var(--text)] transition-colors hover:border-[var(--accent)] hover:text-[var(--accent)]"
              : "inline-flex min-h-[36px] max-w-full items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-semibold text-[var(--text)] transition-colors hover:border-[var(--accent)] hover:bg-[var(--accent-soft)] hover:text-[var(--accent)]"
          }
        >
          <Icon className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <span className="truncate">{label}</span>
        </a>
      ))}
    </div>
  );
}

export interface SocialLinksEditorProps {
  value: SocialLinks;
  onChange: (next: SocialLinks) => void;
  disabled?: boolean;
  helperText?: string;
  idPrefix?: string;
}

export function SocialLinksEditor({
  value,
  onChange,
  disabled = false,
  helperText = "Optional https:// links only. Leave blank to clear a link.",
  idPrefix = "social",
}: SocialLinksEditorProps) {
  const handleFieldChange = (key: SocialLinkKey, nextValue: string) => {
    const next: SocialLinks = { ...value };
    if (nextValue === "") {
      delete next[key];
    } else {
      next[key] = nextValue;
    }
    onChange(next);
  };

  return (
    <fieldset className="space-y-2.5" disabled={disabled}>
      <div className="space-y-0.5">
        <legend className="text-sm font-semibold text-[var(--text)]">
          Social links
        </legend>
        {helperText && (
          <p className="text-xs text-[var(--text-muted)]">{helperText}</p>
        )}
      </div>
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
        {SOCIAL_LINK_FIELDS.map(({ key, label, placeholder }) => {
          const current = value[key] ?? "";
          const trimmed = current.trim();
          const invalid = trimmed.length > 0 && !isSafeSocialUrl(trimmed);
          return (
            <TextInput
              key={key}
              id={`${idPrefix}-${key}`}
              label={label}
              type="url"
              inputMode="url"
              value={current}
              onChange={(e) => handleFieldChange(key, e.target.value)}
              placeholder={placeholder}
              error={
                invalid
                  ? "Use a valid https:// URL (max 300 chars, no spaces)."
                  : undefined
              }
              autoComplete="off"
              spellCheck={false}
            />
          );
        })}
      </div>
    </fieldset>
  );
}
