import { splitTokens } from "@/lib/redact";
import { cn } from "@/lib/utils";

/** One run of redacted text with its Solar Shield tokens in cyan. */
export function TokenText({ text }: { text: string }) {
  return (
    <>
      {splitTokens(text).map((part, index) =>
        part.token ? (
          <mark key={index} className="rounded-[4px] bg-cyan/15 px-1 font-medium text-cyan">
            {part.text}
          </mark>
        ) : (
          <span key={index}>{part.text}</span>
        ),
      )}
    </>
  );
}

export interface RedactedTextProps {
  /** Already redacted: values replaced by tokens. Never pass raw file text. */
  text: string;
  maxHeight?: number;
  className?: string;
}

/** Redacted file text, mono, with line numbers. Lines that hold a token are marked. */
export function RedactedText({ text, maxHeight = 220, className }: RedactedTextProps) {
  const lines = text.replace(/\r\n?/g, "\n").replace(/\n$/, "").split("\n");
  return (
    <div
      className={cn("overflow-auto rounded-card border border-line bg-bg-0 py-2 font-mono text-sm", className)}
      style={{ maxHeight }}
    >
      <ol className="m-0 list-none p-0">
        {lines.map((line, index) => {
          const parts = splitTokens(line);
          const hasToken = parts.some((part) => part.token);
          return (
            <li
              key={index}
              className={cn(
                "grid grid-cols-[44px_minmax(0,1fr)] border-l-2 border-transparent pr-4 leading-6",
                hasToken && "border-cyan/70 bg-cyan/5",
              )}
            >
              <span className="select-none pr-3 text-right text-xs leading-6 tabular-nums text-text-dim">
                {index + 1}
              </span>
              <span className="whitespace-pre-wrap break-all text-text">
                <TokenText text={line} />
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
