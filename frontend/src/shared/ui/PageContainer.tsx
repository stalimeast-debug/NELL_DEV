import type { ReactNode } from "react";

export interface PageContainerProps {
  children: ReactNode;
  className?: string;
}

/**
 * Standard horizontal rhythm container (max-w-[76rem]).
 * Used by every page body AND inside full-bleed Showcase hero bands,
 * so the left/right edges align identically across the whole app.
 */
export function PageContainer({ children, className = "" }: PageContainerProps) {
  return (
    <div className={`mx-auto w-full max-w-[var(--container-max)] px-4 sm:px-6 ${className}`}>
      {children}
    </div>
  );
}
