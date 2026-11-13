import { Sparkle } from "@phosphor-icons/react";
import { runPrompt, useSessionStore } from "@/lib/store";
import { cn } from "@/lib/utils";

/**
 * Prompts offered as chips. On stage the prompt is clicked, never typed
 * (§2.1). The text must match a recorded run in fixtures/replays.
 */
const SUGGESTIONS = ["Clean up duplicate customer records and prepare a report"] as const;

export function SuggestionChips({ className }: { className?: string }) {
  const running = useSessionStore((s) => s.running);

  return (
    <div className={cn("flex flex-col items-start gap-2", className)}>
      <span className="font-label text-xs font-semibold uppercase leading-none tracking-[0.1em] text-text-dim">
        Try a prompt
      </span>
      {SUGGESTIONS.map((text) => (
        <button
          key={text}
          type="button"
          disabled={running}
          // api.ts shows the error toast with its code.
          onClick={() => void runPrompt(text).catch(() => undefined)}
          className="inline-flex min-h-9 max-w-full cursor-pointer items-center gap-2 rounded-card border border-sun-gold/50 bg-sun-gold/10 px-3 py-1.5 text-left text-sm font-medium text-text transition-colors duration-150 hover:bg-sun-gold/20 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Sparkle size={16} weight="fill" className="shrink-0 text-sun-gold" aria-hidden="true" />
          {text}
        </button>
      ))}
    </div>
  );
}
