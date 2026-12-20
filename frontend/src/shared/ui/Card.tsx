import type { HTMLAttributes, ReactNode } from "react";

export type CardVariant = "operate" | "subtle" | "ticket";
export type CardPadding = "none" | "sm" | "md" | "lg";
/** @deprecated Kept temporarily during Workstream 1-4 migration; removed in Workstream 5. */
export type CardAccent =
  | "none"
  | "success"
  | "warning"
  | "danger"
  | "info"
  | "neutral";

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  variant?: CardVariant;
  padding?: CardPadding;
  /** Compatibility alias mapped to variant="subtle". */
  subtle?: boolean;
  /** @deprecated One-sided accent stripes are removed in Nordic Spruce Almanac. */
  accent?: CardAccent;
  children: ReactNode;
}

const PADDING_CLASSES: Record<CardPadding, string> = {
  none: "",
  sm: "p-3.5",
  md: "p-4 sm:p-5",
  lg: "p-5 sm:p-6",
};

/**
 * Single-elevation rule:
 * - operate: 1px solid border, ZERO shadow.
 * - subtle: tinted --surface-subtle, ZERO border, ZERO shadow (used inside cards).
 * - ticket: soft --shadow-ticket, ZERO outer border (Persuade showcase / Certificate only).
 */
const VARIANT_CLASSES: Record<CardVariant, string> = {
  operate:
    "rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)]",
  subtle: "rounded-[var(--radius-sm)] bg-[var(--surface-subtle)]",
  ticket:
    "rounded-[var(--radius-lg)] bg-[var(--surface)] transition-transform duration-[220ms] ease-out",
};

export function Card({
  variant,
  padding = "md",
  subtle = false,
  accent: _accent,
  className = "",
  style,
  children,
  ...rest
}: CardProps) {
  const resolvedVariant: CardVariant = variant ?? (subtle ? "subtle" : "operate");
  return (
    <div
      style={
        resolvedVariant === "ticket"
          ? { boxShadow: "var(--shadow-ticket)", ...style }
          : style
      }
      className={`${VARIANT_CLASSES[resolvedVariant]} ${PADDING_CLASSES[padding]} ${className}`}
      {...rest}
    >
      {children}
    </div>
  );
}
