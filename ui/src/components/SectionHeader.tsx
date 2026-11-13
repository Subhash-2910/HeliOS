import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface SectionHeaderProps {
  /** Small uppercase line above the title. */
  eyebrow?: string;
  title: string;
  description?: ReactNode;
  /** Buttons or chips on the right. */
  actions?: ReactNode;
  as?: "h1" | "h2" | "h3";
  className?: string;
}

export function SectionHeader({
  eyebrow,
  title,
  description,
  actions,
  as: Heading = "h2",
  className,
}: SectionHeaderProps) {
  return (
    <header className={cn("flex items-end justify-between gap-6", className)}>
      <div className="min-w-0">
        {eyebrow ? (
          <p className="m-0 mb-1 flex items-center gap-2 font-label text-sm font-semibold uppercase tracking-[0.14em] text-sun-gold">
            <span className="h-px w-4 bg-sun-gold" aria-hidden="true" />
            {eyebrow}
          </p>
        ) : null}
        <Heading
          className={cn(
            "m-0 font-display font-bold tracking-tight text-text",
            Heading === "h1" ? "text-xl" : "text-lg",
          )}
        >
          {title}
        </Heading>
        {description ? <p className="m-0 mt-1 max-w-[68ch] text-sm text-text-dim">{description}</p> : null}
      </div>
      {actions ? <div className="flex shrink-0 items-center gap-2">{actions}</div> : null}
    </header>
  );
}
