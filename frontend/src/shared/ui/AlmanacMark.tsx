/**
 * Bespoke minimal geometric emblem for Nordic Spruce Almanac:
 * a stylized wooden lantern silhouette enclosing a warm amber light dot.
 */
export function AlmanacMark({ className = "h-7 w-7" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 28 28"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <rect
        x="1"
        y="1"
        width="26"
        height="26"
        rx="7"
        fill="var(--masthead-surface)"
        stroke="var(--masthead-border)"
        strokeWidth="1.25"
      />
      <path
        d="M11 8.5h6M10 11.2h8l-.8 9.2a1 1 0 0 1-1 .9h-4.4a1 1 0 0 1-1-.9L10 11.2Z"
        stroke="var(--masthead-fg)"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M14 6.5v2"
        stroke="var(--masthead-fg)"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <circle cx="14" cy="16" r="2.2" fill="var(--masthead-accent)" />
    </svg>
  );
}
