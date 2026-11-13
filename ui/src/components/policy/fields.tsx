import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

/** An error the server sent back for one control (422 VALIDATION). */
export interface ServerFieldError {
  code: string;
  message: string;
}

const INPUT_CLASS =
  "h-8 w-full rounded-chip border bg-bg-0 px-2.5 font-mono text-sm tabular-nums text-text transition-colors placeholder:text-text-dim focus:outline-none";

export function inputClass(invalid: boolean, className?: string): string {
  return cn(
    INPUT_CLASS,
    invalid ? "border-danger/70 focus:border-danger" : "border-line focus:border-sun-gold/60",
    className,
  );
}

export interface UnitInputProps {
  id: string;
  /** The text being edited; parsing lives in lib/policy.ts. */
  value: string;
  onChange: (value: string) => void;
  invalid: boolean;
  /** Id of the message that explains the error. */
  describedBy?: string | undefined;
  /** Only when no visible <label htmlFor> points here. */
  ariaLabel?: string | undefined;
  disabled?: boolean;
  className?: string;
}

/** A number between 0 and 1. Arrow keys step by 0.01. */
export function UnitInput({
  id,
  value,
  onChange,
  invalid,
  describedBy,
  ariaLabel,
  disabled,
  className,
}: UnitInputProps) {
  return (
    <input
      id={id}
      type="number"
      inputMode="decimal"
      min={0}
      max={1}
      step={0.01}
      value={value}
      disabled={disabled}
      aria-label={ariaLabel}
      aria-invalid={invalid}
      aria-describedby={describedBy}
      onChange={(event) => onChange(event.target.value)}
      className={inputClass(invalid, className)}
    />
  );
}

/** The line under a control that says exactly what is wrong. */
export function FieldMessage({
  id,
  children,
  server,
  className,
}: {
  id?: string | undefined;
  children?: ReactNode;
  /** A server rejection is shown with its code (§6.4). */
  server?: ServerFieldError | null | undefined;
  className?: string;
}) {
  return (
    <p id={id} role="alert" className={cn("m-0 text-sm leading-5 text-danger", className)}>
      {server ? (
        <>
          <span className="font-mono font-medium">{server.code}</span> {server.message}
        </>
      ) : (
        children
      )}
    </p>
  );
}
