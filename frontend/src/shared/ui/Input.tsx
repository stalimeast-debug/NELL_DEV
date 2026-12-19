import type {
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
} from "react";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  hint?: string;
  leftIcon?: ReactNode;
  rightSlot?: ReactNode;
}

export function Input({
  id,
  label,
  hint,
  leftIcon,
  rightSlot,
  className = "",
  ...rest
}: InputProps) {
  return (
    <div className="w-full">
      {label && (
        <label
          htmlFor={id}
          className="mb-1.5 block text-sm font-medium text-[var(--text)]"
        >
          {label}
        </label>
      )}
      <div className="relative flex items-center">
        {leftIcon && (
          <span
            className="pointer-events-none absolute left-3 text-[var(--text-subtle)]"
            aria-hidden="true"
          >
            {leftIcon}
          </span>
        )}
        <input
          id={id}
          className={`min-h-[44px] w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] text-base text-[var(--text)] placeholder:text-[var(--text-subtle)] focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--accent)]/15 disabled:cursor-not-allowed disabled:bg-[var(--surface-subtle)] ${
            leftIcon ? "pl-10" : "px-3.5"
          } ${rightSlot ? "pr-16" : "pr-3.5"} ${className}`}
          {...rest}
        />
        {rightSlot && (
          <div className="absolute right-1.5 flex items-center">{rightSlot}</div>
        )}
      </div>
      {hint && <p className="mt-1 text-xs text-[var(--text-subtle)]">{hint}</p>}
    </div>
  );
}

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
}

export function Select({
  id,
  label,
  className = "",
  children,
  ...rest
}: SelectProps) {
  return (
    <div className="w-full">
      {label && (
        <label
          htmlFor={id}
          className="mb-1.5 block text-sm font-medium text-[var(--text)]"
        >
          {label}
        </label>
      )}
      <select
        id={id}
        className={`min-h-[44px] w-full rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3 text-base text-[var(--text)] focus:border-[var(--accent)] focus:outline-none focus:ring-2 focus:ring-[var(--accent)]/15 disabled:cursor-not-allowed disabled:bg-[var(--surface-subtle)] ${className}`}
        {...rest}
      >
        {children}
      </select>
    </div>
  );
}
