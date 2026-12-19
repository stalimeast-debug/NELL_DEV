import type { ReactNode } from "react";
import { Card } from "./Card";
import { Mascot, type MascotPose } from "./Mascot";

export interface EmptyStateProps {
  icon?: ReactNode;
  mascot?: MascotPose | false;
  title: string;
  description?: string;
  action?: ReactNode;
}

export function EmptyState({
  icon,
  mascot = "empty",
  title,
  description,
  action,
}: EmptyStateProps) {
  return (
    <Card padding="lg" className="text-center">
      {mascot ? (
        <div className="mx-auto mb-3 flex justify-center">
          <Mascot pose={mascot} size="md" />
        </div>
      ) : (
        icon && (
          <div
            className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-[var(--surface-subtle)] text-[var(--text-muted)]"
            aria-hidden="true"
          >
            {icon}
          </div>
        )
      )}
      <p className="text-base font-semibold text-[var(--text)]">{title}</p>
      {description && (
        <p className="mx-auto mt-1 max-w-md text-sm text-[var(--text-muted)]">
          {description}
        </p>
      )}
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </Card>
  );
}
