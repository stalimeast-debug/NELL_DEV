import type { ReactNode } from "react";

export interface PageHeaderProps {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
  operateHeading?: boolean;
}

export function PageHeader({
  title,
  subtitle,
  actions,
  operateHeading = false,
}: PageHeaderProps) {
  return (
    <div className="mb-5 flex flex-col gap-3 border-b border-[var(--border)] pb-5 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        <h1
          className={`text-[length:var(--text-h1)] leading-[var(--leading-heading)] tracking-[var(--tracking-heading)] text-[var(--text)] ${
            operateHeading
              ? "font-sans font-bold"
              : "font-display font-semibold"
          }`}
        >
          {title}
        </h1>
        {subtitle && (
          <p className="mt-1 text-sm text-[var(--text-muted)] sm:text-base">
            {subtitle}
          </p>
        )}
      </div>
      {actions && (
        <div className="no-print flex flex-wrap items-center gap-2">
          {actions}
        </div>
      )}
    </div>
  );
}
