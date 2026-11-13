import type { Icon } from "@phosphor-icons/react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface EmptyStateProps {
  icon?: Icon;
  title: string;
  /** One line that says what to do next. */
  hint?: ReactNode;
  action?: ReactNode;
  className?: string;
}

/** Calm placeholder for a pane with nothing in it yet. */
export function EmptyState({ icon: IconComponent, title, hint, action, className }: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-3 rounded-card border border-dashed border-line px-6 py-10 text-center",
        className,
      )}
    >
      {IconComponent ? (
        <span className="flex size-12 items-center justify-center rounded-full border border-line bg-bg-2 text-text-dim">
          <IconComponent size={24} aria-hidden="true" />
        </span>
      ) : null}
      <div>
        <p className="m-0 font-display text-base font-medium text-text">{title}</p>
        {hint ? <p className="m-0 mt-1 text-sm text-text-dim">{hint}</p> : null}
      </div>
      {action}
    </div>
  );
}
