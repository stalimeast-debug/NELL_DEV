import type { HTMLAttributes, ReactNode } from "react";

export type CardPadding = "none" | "sm" | "md" | "lg";
export type CardAccent = "none" | "success" | "warning" | "danger" | "info" | "neutral";

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  padding?: CardPadding;
  subtle?: boolean;
  accent?: CardAccent;
  children: ReactNode;
}

const PADDING_CLASSES: Record<CardPadding, string> = {
  none: "",
  sm: "p-3.5",
  md: "p-4 sm:p-5",
  lg: "p-5 sm:p-6",
};

const ACCENT_CLASSES: Record<CardAccent, string> = {
  none: "",
  success: "border-l-[3px] border-l-[var(--success)]",
  warning: "border-l-[3px] border-l-[var(--warning)]",
  danger: "border-l-[3px] border-l-[var(--danger)]",
  info: "border-l-[3px] border-l-[var(--info)]",
  neutral: "border-l-[3px] border-l-[var(--border-strong)]",
};

export function Card({
  padding = "md",
  subtle = false,
  accent = "none",
  className = "",
  children,
  ...rest
}: CardProps) {
  return (
    <div
      style={{ boxShadow: subtle ? undefined : "var(--shadow-card)" }}
      className={`rounded-[var(--radius-lg)] border border-[var(--border)] ${
        subtle ? "bg-[var(--surface-subtle)]" : "bg-[var(--surface)]"
      } ${PADDING_CLASSES[padding]} ${ACCENT_CLASSES[accent]} ${className}`}
      {...rest}
    >
      {children}
    </div>
  );
}
