import { ArrowClockwise, WarningOctagon } from "@phosphor-icons/react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export interface ErrorStateProps {
  /** API error code (§6.4: errors show the code and a plain message). */
  code: string;
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
  className?: string;
}

/** Inline error for a pane whose data failed to load. */
export function ErrorState({ code, message, onRetry, retryLabel = "Try again", className }: ErrorStateProps) {
  return (
    <div
      role="alert"
      className={cn(
        "flex items-start gap-3 rounded-card border border-danger/40 bg-danger/5 px-4 py-3",
        className,
      )}
    >
      <WarningOctagon size={20} weight="fill" className="mt-0.5 shrink-0 text-danger" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="m-0 font-mono text-sm font-medium text-danger">{code}</p>
        <p className="m-0 mt-0.5 text-sm text-text">{message}</p>
      </div>
      {onRetry ? (
        <Button size="sm" variant="secondary" onClick={onRetry}>
          <ArrowClockwise size={14} weight="bold" aria-hidden="true" />
          {retryLabel}
        </Button>
      ) : null}
    </div>
  );
}
