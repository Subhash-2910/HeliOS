import { useId } from "react";
import { FieldMessage, type ServerFieldError, UnitInput } from "@/components/policy/fields";
import { Button } from "@/components/ui/button";
import {
  balanceRemainder,
  type DraftCheck,
  normaliseWeights,
  type PolicyDraft,
  WEIGHT_KEYS,
  type WeightKey,
} from "@/lib/policy";
import { cn } from "@/lib/utils";

/** What each term measures (§4.7), in plain words. */
const TERM_HINT: Record<WeightKey, string> = {
  impact: "Share of rows touched",
  sensitivity: "Most sensitive table touched",
  taint: "Read untrusted content",
  structure: "No WHERE, cascade, DDL",
};

/** Up to six decimals, without trailing zeros. */
function plain(value: number): string {
  return String(Number(value.toFixed(6)));
}

export interface WeightsEditorProps {
  draft: PolicyDraft;
  check: DraftCheck;
  disabled: boolean;
  /** Server rejections, by weight and for the set as a whole. */
  serverErrors: Partial<Record<WeightKey, ServerFieldError>>;
  serverSumError: ServerFieldError | null;
  onChange: (weights: Record<WeightKey, string>) => void;
}

/**
 * The four risk weights. They must add up to 1, so each row can take the
 * remainder of the other three, and one button scales all four to fit.
 */
export function WeightsEditor({
  draft,
  check,
  disabled,
  serverErrors,
  serverSumError,
  onChange,
}: WeightsEditorProps) {
  const baseId = useId();
  const sumId = `${baseId}-sum`;
  const normalised = normaliseWeights(draft);
  const canNormalise =
    normalised !== null && WEIGHT_KEYS.some((key) => normalised[key] !== draft.weights[key].trim());
  const sumOff = check.sumError !== null || serverSumError !== null;

  return (
    <div className="flex flex-col gap-2 px-4 pb-3 pt-1">
      <ul className="m-0 flex list-none flex-col gap-2 p-0">
        {WEIGHT_KEYS.map((key) => {
          const inputId = `${baseId}-${key}`;
          const errorId = `${inputId}-error`;
          const local = check.weightErrors[key];
          const server = serverErrors[key];
          const invalid = local !== undefined || server !== undefined;
          const remainder = balanceRemainder(draft, key);
          const canBalance = remainder !== null && Number(remainder) !== Number(draft.weights[key].trim() || "x");
          return (
            <li key={key} className="flex flex-col gap-1">
              <div className="grid grid-cols-[minmax(0,1fr)_88px_auto] items-center gap-2">
                <label htmlFor={inputId} className="min-w-0">
                  <span className="block font-label text-sm font-semibold uppercase leading-5 tracking-[0.1em] text-text">
                    {key}
                  </span>
                  <span className="block truncate text-sm leading-5 text-text-dim" title={TERM_HINT[key]}>
                    {TERM_HINT[key]}
                  </span>
                </label>
                <UnitInput
                  id={inputId}
                  value={draft.weights[key]}
                  invalid={invalid || sumOff}
                  describedBy={invalid ? errorId : sumOff ? sumId : undefined}
                  disabled={disabled}
                  onChange={(value) => onChange({ ...draft.weights, [key]: value })}
                />
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={disabled || !canBalance}
                  aria-label={`Set ${key} to the remainder`}
                  title="Set this weight to what the other three leave"
                  onClick={() => {
                    if (remainder !== null) onChange({ ...draft.weights, [key]: remainder });
                  }}
                >
                  Remainder
                </Button>
              </div>
              {invalid ? (
                <FieldMessage id={errorId} server={server}>
                  {local}
                </FieldMessage>
              ) : null}
            </li>
          );
        })}
      </ul>

      <div className="flex items-center gap-3 border-t border-line pt-2">
        <p className="m-0 min-w-0 flex-1 text-sm text-text-dim">
          Sum{" "}
          <span className={cn("font-mono tabular-nums", sumOff ? "text-danger" : "text-text")}>
            {check.sum === null ? "not a number yet" : plain(check.sum)}
          </span>{" "}
          (must be 1)
        </p>
        <Button
          size="sm"
          disabled={disabled || !canNormalise}
          title="Scale the four weights so they add up to 1"
          onClick={() => {
            if (normalised !== null) onChange(normalised);
          }}
        >
          Normalise
        </Button>
      </div>
      {sumOff ? (
        <FieldMessage id={sumId} server={serverSumError}>
          {check.sumError}
        </FieldMessage>
      ) : null}

      <p
        className="m-0 rounded-chip border border-line bg-bg-0 px-3 py-2 font-mono text-sm leading-6 text-text [overflow-wrap:anywhere]"
        aria-label="Risk formula with the draft weights"
      >
        <span className="text-text-dim">score = </span>
        {WEIGHT_KEYS.map((key, index) => (
          <span key={key}>
            {index > 0 ? <span className="text-text-dim"> + </span> : null}
            <span className="text-sun-gold">{draft.weights[key].trim() || "?"}</span>
            <span className="text-text-dim">×</span>
            {key}
          </span>
        ))}
      </p>
    </div>
  );
}
