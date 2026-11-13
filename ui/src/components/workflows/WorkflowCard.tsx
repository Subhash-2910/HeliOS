import { CircleNotch, Play } from "@phosphor-icons/react";
import { useState } from "react";
import type { WorkflowDefinition } from "@contracts/schemas";
import { Tag } from "@/components/Tag";
import { Button } from "@/components/ui/button";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

type ParamType = WorkflowDefinition["param_schema"][string]["type"];

/** The month before today, as YYYY-MM: a monthly report is run for the month that just closed. */
function previousMonth(now = new Date()): string {
  const d = new Date(now.getFullYear(), now.getMonth() - 1, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function defaultValue(type: ParamType): string {
  return type === "month" ? previousMonth() : "";
}

const INPUT_TYPE: Record<ParamType, string> = { month: "month", int: "number", text: "text" };

export interface WorkflowCardProps {
  workflow: WorkflowDefinition;
  selected: boolean;
  running: boolean;
  onSelect: () => void;
  /** Called with the parameters as the API expects them (ints as numbers). */
  onRun: (params: Record<string, unknown>) => void;
}

/** One compiled Sun Chariot workflow: what it reads, its parameters, and Run. */
export function WorkflowCard({ workflow, selected, running, onSelect, onRun }: WorkflowCardProps) {
  const schema = Object.entries(workflow.param_schema);
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries(schema.map(([name, spec]) => [name, defaultValue(spec.type)])),
  );
  const missing = schema.some(([name, spec]) => spec.required && !values[name]);
  const readOnly = workflow.envelope.tables_written.length === 0;

  function run() {
    const params: Record<string, unknown> = {};
    for (const [name, spec] of schema) {
      const raw = values[name];
      if (!raw) continue;
      params[name] = spec.type === "int" ? Number(raw) : raw;
    }
    onRun(params);
  }

  return (
    <article
      className={cn(
        "rounded-card border bg-bg-2 p-4 transition-colors duration-150",
        selected ? "border-sun-gold/60" : "border-line hover:border-text-dim/50",
      )}
    >
      <button type="button" onClick={onSelect} className="block w-full cursor-pointer text-left">
        <div className="flex items-center gap-2">
          <h3 className="m-0 min-w-0 flex-1 truncate font-display text-lg font-medium text-text">{workflow.name}</h3>
          <Tag tone="neutral">v{formatNumber(workflow.version)}</Tag>
          <Tag tone={readOnly ? "ok" : "ember"}>{readOnly ? "Read only" : "Writes"}</Tag>
        </div>
        <p className="m-0 mt-1 truncate text-sm text-text-dim">
          Reads <span className="font-mono text-text">{workflow.envelope.tables_read.join(", ") || "nothing"}</span>
          {readOnly ? null : (
            <>
              , writes <span className="font-mono text-text">{workflow.envelope.tables_written.join(", ")}</span>
            </>
          )}
        </p>
      </button>

      <div className="mt-3 flex items-end gap-3">
        {schema.map(([name, spec]) => (
          <label key={name} className="flex min-w-0 flex-1 flex-col gap-1">
            <span className="font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim">
              {name}
              {spec.required ? "" : " (optional)"}
            </span>
            <input
              type={INPUT_TYPE[spec.type]}
              value={values[name] ?? ""}
              onChange={(e) => setValues((v) => ({ ...v, [name]: e.target.value }))}
              className="h-10 w-full min-w-0 rounded-chip border border-line bg-bg-1 px-3 font-mono text-sm text-text [color-scheme:dark] focus-visible:border-sun-gold focus-visible:outline-none"
            />
          </label>
        ))}
        <Button variant="primary" onClick={run} disabled={running || missing} className="ml-auto">
          {running ? (
            <CircleNotch size={18} weight="bold" className="animate-spin" aria-hidden="true" />
          ) : (
            <Play size={18} weight="fill" aria-hidden="true" />
          )}
          Run
        </Button>
      </div>
    </article>
  );
}
