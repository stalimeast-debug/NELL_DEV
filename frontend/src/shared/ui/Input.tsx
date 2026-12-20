import {
  useId,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";
import { AlertCircle, ChevronDown } from "lucide-react";

interface FieldWrapperProps {
  label: string;
  helper?: string;
  error?: string;
  htmlFor: string;
  children: ReactNode;
  className?: string;
}

function FieldWrapper({
  label,
  helper,
  error,
  htmlFor,
  children,
  className = "",
}: FieldWrapperProps) {
  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <label
        htmlFor={htmlFor}
        className="text-[13px] font-semibold leading-snug text-[var(--text)]"
      >
        {label}
      </label>
      {children}
      {error ? (
        <p
          role="alert"
          className="inline-flex items-start gap-1.5 text-[13px] font-medium text-[var(--danger-fg)]"
        >
          <AlertCircle
            className="mt-0.5 h-4 w-4 shrink-0"
            strokeWidth={1.75}
            aria-hidden="true"
          />
          <span>{error}</span>
        </p>
      ) : (
        helper && <p className="text-[13px] text-[var(--text-muted)]">{helper}</p>
      )}
    </div>
  );
}

const CONTROL_BASE =
  "w-full rounded-[var(--radius-sm)] border bg-[var(--surface)] text-base text-[var(--text)] placeholder:text-[var(--text-muted)] transition-colors duration-[160ms] hover:border-[var(--text-secondary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] focus-visible:ring-offset-1 disabled:cursor-not-allowed disabled:bg-[var(--surface-subtle)] disabled:text-[var(--text-muted)] disabled:border-[var(--border)]";

export interface TextInputProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string;
  helper?: string;
  error?: string;
  leadingIcon?: ReactNode;
  hideLabel?: boolean;
}

export function TextInput({
  label,
  helper,
  error,
  leadingIcon,
  hideLabel = false,
  id,
  className = "",
  ...rest
}: TextInputProps) {
  const autoId = useId();
  const inputId = id ?? autoId;
  const control = (
    <div className="relative">
      {leadingIcon && (
        <span
          className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-muted)]"
          aria-hidden="true"
        >
          {leadingIcon}
        </span>
      )}
      <input
        id={inputId}
        aria-label={hideLabel ? label : undefined}
        aria-invalid={Boolean(error) || undefined}
        className={`${CONTROL_BASE} min-h-[44px] py-2 ${
          leadingIcon ? "pl-10 pr-3" : "px-3"
        } ${
          error ? "border-[var(--danger-solid)]" : "border-[var(--border-strong)]"
        } ${className}`}
        {...rest}
      />
    </div>
  );

  if (hideLabel) return control;
  return (
    <FieldWrapper label={label} helper={helper} error={error} htmlFor={inputId}>
      {control}
    </FieldWrapper>
  );
}

export interface SelectFieldProps
  extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string;
  helper?: string;
  error?: string;
  hideLabel?: boolean;
  children: ReactNode;
}

export function SelectField({
  label,
  helper,
  error,
  hideLabel = false,
  id,
  className = "",
  children,
  ...rest
}: SelectFieldProps) {
  const autoId = useId();
  const selectId = id ?? autoId;
  const control = (
    <div className="relative">
      <select
        id={selectId}
        aria-label={hideLabel ? label : undefined}
        aria-invalid={Boolean(error) || undefined}
        className={`${CONTROL_BASE} min-h-[44px] appearance-none pl-3 pr-10 ${
          error ? "border-[var(--danger-solid)]" : "border-[var(--border-strong)]"
        } ${className}`}
        {...rest}
      >
        {children}
      </select>
      <ChevronDown
        className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]"
        strokeWidth={1.75}
        aria-hidden="true"
      />
    </div>
  );

  if (hideLabel) return control;
  return (
    <FieldWrapper label={label} helper={helper} error={error} htmlFor={selectId}>
      {control}
    </FieldWrapper>
  );
}

export interface TextAreaProps
  extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string;
  helper?: string;
  error?: string;
}

export function TextArea({
  label,
  helper,
  error,
  id,
  className = "",
  ...rest
}: TextAreaProps) {
  const autoId = useId();
  const areaId = id ?? autoId;
  return (
    <FieldWrapper label={label} helper={helper} error={error} htmlFor={areaId}>
      <textarea
        id={areaId}
        aria-invalid={Boolean(error) || undefined}
        className={`${CONTROL_BASE} min-h-[96px] px-3 py-2.5 ${
          error ? "border-[var(--danger-solid)]" : "border-[var(--border-strong)]"
        } ${className}`}
        {...rest}
      />
    </FieldWrapper>
  );
}

/* Backward-compatible wrappers for existing production callers */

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
  const autoId = useId();
  const inputId = id ?? autoId;
  return (
    <div className="w-full">
      {label && (
        <label
          htmlFor={inputId}
          className="mb-1.5 block text-[13px] font-semibold leading-snug text-[var(--text)]"
        >
          {label}
        </label>
      )}
      <div className="relative flex items-center">
        {leftIcon && (
          <span
            className="pointer-events-none absolute left-3 text-[var(--text-muted)]"
            aria-hidden="true"
          >
            {leftIcon}
          </span>
        )}
        <input
          id={inputId}
          className={`${CONTROL_BASE} min-h-[44px] border-[var(--border-strong)] py-2 ${
            leftIcon ? "pl-10" : "px-3.5"
          } ${rightSlot ? "pr-14" : "pr-3.5"} ${className}`}
          {...rest}
        />
        {rightSlot && (
          <div className="absolute right-1 flex items-center">{rightSlot}</div>
        )}
      </div>
      {hint && <p className="mt-1 text-xs text-[var(--text-muted)]">{hint}</p>}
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
  const autoId = useId();
  const selectId = id ?? autoId;
  return (
    <div className="w-full">
      {label && (
        <label
          htmlFor={selectId}
          className="mb-1.5 block text-[13px] font-semibold leading-snug text-[var(--text)]"
        >
          {label}
        </label>
      )}
      <div className="relative">
        <select
          id={selectId}
          className={`${CONTROL_BASE} min-h-[44px] appearance-none border-[var(--border-strong)] pl-3 pr-10 ${className}`}
          {...rest}
        >
          {children}
        </select>
        <ChevronDown
          className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]"
          strokeWidth={1.75}
          aria-hidden="true"
        />
      </div>
    </div>
  );
}
