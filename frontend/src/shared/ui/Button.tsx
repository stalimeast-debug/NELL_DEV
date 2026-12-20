import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Loader2 } from "lucide-react";

export type ButtonVariant =
  | "primary"
  | "secondary"
  | "ghost"
  | "danger"
  | "danger-outline"
  | "lantern"
  | "hero-outline";
export type ButtonSize = "sm" | "md" | "lg" | "checkin";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  fullWidth?: boolean;
  leftIcon?: ReactNode;
  rightIcon?: ReactNode;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-[var(--accent)] text-[var(--accent-fg)] hover:bg-[var(--accent-hover)] active:bg-[var(--accent-active)]",
  secondary:
    "border border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-hover)]",
  ghost:
    "bg-transparent text-[var(--text-secondary)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]",
  danger:
    "bg-[var(--danger-solid)] text-[var(--text-inverse)] hover:brightness-95",
  "danger-outline":
    "border border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-fg)] hover:brightness-95",
  lantern:
    "bg-[var(--lantern)] text-[var(--lantern-fg)] hover:bg-[var(--lantern-hover)] active:bg-[var(--lantern-active)] focus-visible:ring-[var(--focus-ring-hero)] focus-visible:ring-offset-[var(--hero-bg)]",
  "hero-outline":
    "border border-[var(--hero-border)] bg-[var(--hero-surface-soft)] text-[var(--hero-fg)] hover:bg-[var(--hero-surface)] focus-visible:ring-[var(--focus-ring-hero)] focus-visible:ring-offset-[var(--hero-bg)]",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "min-h-[44px] sm:min-h-[36px] px-3 text-[13px]",
  md: "min-h-[44px] px-4 text-sm",
  lg: "min-h-[48px] px-5 text-base",
  checkin: "min-h-[52px] px-4 text-base w-full",
};

export function Button({
  variant = "secondary",
  size = "md",
  loading = false,
  fullWidth = false,
  leftIcon,
  rightIcon,
  disabled,
  className = "",
  type = "button",
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={`inline-flex items-center justify-center gap-2 rounded-[var(--radius-sm)] font-semibold transition-[background-color,border-color,color,transform] duration-[160ms] ease-out active:scale-[0.985] focus-visible:outline-none focus-visible:ring-2 ${
        variant === "lantern" || variant === "hero-outline"
          ? ""
          : "focus-visible:ring-[var(--focus-ring)] focus-visible:ring-offset-2"
      } disabled:cursor-not-allowed disabled:opacity-50 disabled:active:scale-100 ${VARIANT_CLASSES[variant]} ${SIZE_CLASSES[size]} ${
        fullWidth ? "w-full" : ""
      } ${className}`}
      {...rest}
    >
      {loading ? (
        <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
      ) : (
        leftIcon && <span className="shrink-0">{leftIcon}</span>
      )}
      <span className="truncate">{children}</span>
      {!loading && rightIcon && <span className="shrink-0">{rightIcon}</span>}
    </button>
  );
}
