import { CircleNotch, UploadSimple } from "@phosphor-icons/react";
import { type DragEvent, useRef, useState } from "react";
import type { DocTrust } from "@contracts/schemas";
import { cn } from "@/lib/utils";

const TRUST_OPTIONS: readonly { value: DocTrust; label: string }[] = [
  { value: "untrusted", label: "Untrusted" },
  { value: "trusted", label: "Trusted" },
];

export interface DropZoneProps {
  trust: DocTrust;
  onTrustChange: (trust: DocTrust) => void;
  onFiles: (files: File[]) => void;
  busy?: boolean;
  className?: string;
}

/** Drop files (or browse) to upload them with the chosen trust level. */
export function DropZone({ trust, onTrustChange, onFiles, busy = false, className }: DropZoneProps) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setOver(false);
    const files = [...event.dataTransfer.files];
    if (files.length > 0 && !busy) onFiles(files);
  }

  return (
    <div className={cn("flex flex-col gap-2", className)}>
      <div
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        className={cn(
          "flex items-center gap-3 rounded-card border border-dashed px-4 py-3 transition-colors duration-150",
          over ? "border-sun-gold bg-sun-gold/10" : "border-line bg-bg-0/60",
        )}
      >
        <span
          className={cn(
            "flex size-10 shrink-0 items-center justify-center rounded-full border bg-bg-2",
            over ? "border-sun-gold text-sun-gold" : "border-line text-text-dim",
          )}
        >
          {busy ? (
            <CircleNotch size={20} className="animate-spin" aria-hidden="true" />
          ) : (
            <UploadSimple size={20} aria-hidden="true" />
          )}
        </span>
        <div className="min-w-0 flex-1">
          <p className="m-0 text-base font-medium text-text">{busy ? "Scanning" : "Drop files here"}</p>
          <p className="m-0 text-sm text-text-dim">Solar Shield scans each file before it is indexed.</p>
        </div>
        <button
          type="button"
          disabled={busy}
          onClick={() => input.current?.click()}
          className="h-8 shrink-0 cursor-pointer rounded-chip border border-line bg-bg-2 px-3 text-sm font-semibold text-text transition-colors hover:border-text-dim/60 disabled:cursor-not-allowed disabled:opacity-45"
        >
          Browse
        </button>
        <input
          ref={input}
          type="file"
          multiple
          className="sr-only"
          aria-label="Choose files to upload"
          tabIndex={-1}
          onChange={(event) => {
            const files = [...(event.target.files ?? [])];
            event.target.value = ""; // the same file can be chosen again
            if (files.length > 0) onFiles(files);
          }}
        />
      </div>

      <div className="flex items-center gap-3">
        <span className="font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim">
          Upload as
        </span>
        <div role="radiogroup" aria-label="Trust level for uploads" className="flex rounded-chip border border-line bg-bg-0 p-0.5">
          {TRUST_OPTIONS.map((option) => (
            <button
              key={option.value}
              type="button"
              role="radio"
              aria-checked={trust === option.value}
              onClick={() => onTrustChange(option.value)}
              className={cn(
                "h-7 cursor-pointer rounded-[6px] border-0 px-3 font-label text-sm font-semibold uppercase tracking-[0.08em] transition-colors",
                trust === option.value
                  ? option.value === "untrusted"
                    ? "bg-sun-orange/20 text-sun-orange"
                    : "bg-bg-2 text-text"
                  : "bg-transparent text-text-dim hover:text-text",
              )}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
