import {
  ArrowRight,
  ArrowsClockwise,
  CaretDown,
  CircleNotch,
  Flask,
  Gear,
  Lock,
  Play,
  Scroll,
} from "@phosphor-icons/react";
import { type FormEvent, type ReactNode, useCallback, useEffect, useState } from "react";
import type { GateAction, GateActionStatus, GateDecision, GateRequest, GateVerdict, PolicyResponse } from "@contracts/schemas";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { FLAG_TEXT, GateDetail } from "@/components/interceptor/GateDetail";
import { STATUS_TONE } from "@/components/interceptor/gateLook";
import { Pane, PaneSection } from "@/components/shell/TwoPane";
import { Tag } from "@/components/Tag";
import { Button } from "@/components/ui/button";
import { api, isApiError } from "@/lib/api";
import { formatNumber, formatScore } from "@/lib/format";
import { gateApi } from "@/lib/gate";
import {
  GATE_SETTINGS,
  type GateSettingKey,
  LEAK_CHAIN_STEPS,
  liveGateSettings,
  newTestSessionRef,
  type Rule,
  RULE_AREAS,
  rulesIn,
  type SettingRef,
  THRESHOLD_LABEL,
  TRY_EXAMPLES,
  TRY_CWD,
  TRY_TOOLS,
  type TryExample,
  type TryTool,
  tryRequest,
} from "@/lib/rules";
import { cn } from "@/lib/utils";

/** Rule verdicts use the same words and tones as gate actions in the Interceptor. */
const DECISION_STATUS: Record<GateDecision, GateActionStatus> = { allow: "allowed", hold: "held", block: "blocked" };
const DECISION_WORD: Record<GateDecision, string> = { allow: "Allowed", hold: "Needs you", block: "Blocked" };

type PolicyLoad =
  | { state: "loading" }
  | { state: "error"; code: string; message: string }
  | { state: "ready"; policy: PolicyResponse };

function VerdictChip({ decision }: { decision: GateDecision }) {
  return <Tag tone={STATUS_TONE[DECISION_STATUS[decision]]}>{DECISION_WORD[decision]}</Tag>;
}

function settingLabel(ref: SettingRef): string {
  if (ref.kind === "threshold") return THRESHOLD_LABEL[ref.key];
  return GATE_SETTINGS.find((s) => s.key === ref.key)?.label ?? ref.key;
}

function settingValue(ref: SettingRef, policy: PolicyResponse | null): string {
  if (ref.kind === "threshold") {
    const value = policy?.thresholds[ref.key];
    return value === undefined ? "—" : formatScore(value);
  }
  const { values } = liveGateSettings(policy ?? {});
  const value = values[ref.key];
  return Array.isArray(value) ? value.join(", ") : formatNumber(value);
}

// ---------------------------------------------------------------- the catalog

function RuleRow({ rule, policy }: { rule: Rule; policy: PolicyResponse | null }) {
  const [open, setOpen] = useState(false);
  return (
    <li data-testid="rule" data-rule={rule.id} data-decision={rule.decision} className="border-t border-line px-4 py-3 first:border-t-0">
      <div className="flex flex-wrap items-center gap-2">
        <span className="min-w-0 flex-1 font-display text-base font-medium text-text">{rule.name}</span>
        <VerdictChip decision={rule.decision} />
      </div>
      <p className="m-0 mt-1 text-sm text-text-dim">{rule.catches}</p>
      <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
        <code className="min-w-0 max-w-full truncate rounded-chip border border-line bg-bg-0 px-2 py-0.5 font-mono text-xs text-text">
          {rule.example}
        </code>
        {rule.decision === "block" ? (
          <span className="inline-flex items-center gap-1 text-xs text-danger">
            <Lock size={12} weight="bold" aria-hidden="true" />
            {rule.hardRule ? "Cannot be approved, no signature overrides it" : "Cannot be approved"}
          </span>
        ) : null}
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
          className="ml-auto inline-flex cursor-pointer items-center gap-1 font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim hover:text-text"
        >
          <CaretDown size={12} weight="bold" className={cn("transition-transform", open ? "" : "-rotate-90")} aria-hidden="true" />
          Details
        </button>
      </div>
      {open ? (
        <dl className="m-0 mt-2 grid grid-cols-[minmax(72px,auto)_minmax(0,1fr)] gap-x-3 gap-y-1 rounded-chip border border-line bg-bg-0 px-3 py-2 text-xs">
          <dt className="text-text-dim">Flags</dt>
          <dd className="m-0 min-w-0">
            {rule.flags.length === 0 ? (
              <span className="text-text-dim">none</span>
            ) : (
              rule.flags.map((flag) => (
                <span key={flag} className="block">
                  <span className="font-mono text-text">{flag}</span> <span className="text-text-dim">{FLAG_TEXT[flag]}</span>
                </span>
              ))
            )}
          </dd>
          {(rule.uses ?? []).map((ref) => (
            <div key={`${ref.kind}:${ref.key}`} className="contents">
              <dt className="text-text-dim">{settingLabel(ref)}</dt>
              <dd className="m-0 min-w-0 break-words font-mono text-text">{settingValue(ref, policy)}</dd>
            </div>
          ))}
          <dt className="text-text-dim">Source</dt>
          <dd className="m-0 min-w-0 break-all font-mono text-text">{rule.source}</dd>
        </dl>
      ) : null}
    </li>
  );
}

function LeakChain() {
  return (
    <div className="px-4 pb-3 pt-1">
      <ol className="m-0 grid list-none grid-cols-3 gap-1.5 p-0" aria-label="The leak chain">
        {LEAK_CHAIN_STEPS.map((step, index) => (
          <li
            key={step.label}
            className={cn(
              "flex min-w-0 flex-col rounded-chip border px-2.5 py-1.5",
              step.decision === "block" ? "border-danger/50 bg-danger/10" : "border-line bg-bg-2",
            )}
          >
            <span className="flex items-center gap-1 font-label text-xs font-semibold uppercase tracking-[0.08em] text-text-dim">
              {index > 0 ? <ArrowRight size={12} weight="bold" className="shrink-0" aria-hidden="true" /> : null}
              {index + 1}.{" "}
              <span className={step.decision === "block" ? "text-danger" : undefined}>{DECISION_WORD[step.decision]}</span>
            </span>
            <span className="text-sm font-semibold text-text">{step.label}</span>
            <span className="text-xs text-text-dim">{step.detail}</span>
          </li>
        ))}
      </ol>
      <p className="m-0 mt-2 text-sm text-text-dim">
        Each step is harmless alone. HeliOS remembers what the session read, so the third step is blocked, and no
        signature can let it through.
      </p>
    </div>
  );
}

function RulesCatalog({ policy, settings }: { policy: PolicyResponse | null; settings: ReactNode }) {
  return (
    <Pane title="Rules" meta={`${RULE_AREAS.length} areas`}>
      <div className="flex items-start gap-2 border-b border-line px-4 py-3">
        <Scroll size={18} className="mt-0.5 shrink-0 text-sun-gold" aria-hidden="true" />
        <p className="m-0 text-sm text-text">
          <strong className="font-semibold">Every rule is a fixed rule, not AI.</strong> The same action always gets
          the same answer: <VerdictInline decision="allow" /> runs at once, <VerdictInline decision="hold" /> waits for
          your signature, <VerdictInline decision="block" /> never runs. When several rules match, the strictest wins.
        </p>
      </div>
      <nav aria-label="Rule areas" className="flex flex-wrap gap-1.5 border-b border-line px-4 py-2">
        {RULE_AREAS.map((area) => (
          <a
            key={area.id}
            href={`#rules-${area.id}`}
            onClick={(event) => {
              event.preventDefault();
              document.getElementById(`rules-${area.id}`)?.scrollIntoView({ block: "start" });
            }}
            className="rounded-chip border border-line bg-bg-2 px-2 py-0.5 font-label text-xs font-semibold uppercase tracking-[0.08em] text-text-dim hover:text-text"
          >
            {area.label}
          </a>
        ))}
        <a
          href="#rules-settings"
          onClick={(event) => {
            event.preventDefault();
            document.getElementById("rules-settings")?.scrollIntoView({ block: "start" });
          }}
          className="rounded-chip border border-line bg-bg-2 px-2 py-0.5 font-label text-xs font-semibold uppercase tracking-[0.08em] text-text-dim hover:text-text"
        >
          Settings
        </a>
      </nav>
      <PaneSection title="The leak chain">
        <LeakChain />
      </PaneSection>
      {RULE_AREAS.map((area) => (
        <section key={area.id} id={`rules-${area.id}`} data-testid="rule-area" data-area={area.id} className="scroll-mt-2 border-b border-line last:border-b-0">
          <h3 className="m-0 px-4 pt-3 font-label text-sm font-semibold uppercase tracking-[0.1em] text-sun-gold">{area.label}</h3>
          <p className="m-0 px-4 pb-1 text-sm text-text-dim">{area.blurb}</p>
          <ul className="m-0 list-none p-0">
            {rulesIn(area.id).map((rule) => (
              <RuleRow key={rule.id} rule={rule} policy={policy} />
            ))}
          </ul>
        </section>
      ))}
      {settings}
    </Pane>
  );
}

function VerdictInline({ decision }: { decision: GateDecision }) {
  return (
    <span className="inline-flex align-middle">
      <VerdictChip decision={decision} />
    </span>
  );
}

// ---------------------------------------------------------------- try it

/** The verdict as a gate action, so the Interceptor's detail card can show it. */
function asAction(request: GateRequest, verdict: GateVerdict): GateAction {
  return { verdict, request, status: DECISION_STATUS[verdict.decision], created_at: new Date().toISOString() };
}

function TryIt() {
  const [tool, setTool] = useState<TryTool>("shell");
  const [input, setInput] = useState("");
  const [sessionRef, setSessionRef] = useState(newTestSessionRef);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<GateAction | null>(null);
  const [failure, setFailure] = useState<{ code: string; message: string } | null>(null);
  const info = TRY_TOOLS.find((t) => t.id === tool) ?? TRY_TOOLS[0];

  async function run(nextTool: TryTool, text: string) {
    const trimmed = text.trim();
    if (trimmed.length === 0 || busy) return;
    setBusy(true);
    setFailure(null);
    const body = tryRequest(nextTool, trimmed, sessionRef);
    try {
      const verdict = await gateApi.submit(body, { silent: true });
      setResult(asAction(body, verdict));
    } catch (cause) {
      setResult(null);
      setFailure(
        isApiError(cause)
          ? { code: cause.code, message: cause.message }
          : { code: "NETWORK", message: "The check could not be sent." },
      );
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void run(tool, input);
  }

  function example(ex: TryExample) {
    setTool(ex.tool);
    setInput(ex.input);
    void run(ex.tool, ex.input);
  }

  function newSession() {
    setSessionRef(newTestSessionRef());
    setResult(null);
    setFailure(null);
  }

  return (
    <Pane
      title="Try it"
      meta={sessionRef}
      actions={
        <Button size="sm" variant="ghost" onClick={newSession} title="Start a clean test session: forget what this one read">
          <ArrowsClockwise size={14} weight="bold" aria-hidden="true" />
          New session
        </Button>
      }
    >
      <form onSubmit={submit} className="flex flex-col gap-2 border-b border-line px-4 py-3">
        <div role="radiogroup" aria-label="Tool" className="flex flex-wrap gap-1.5">
          {TRY_TOOLS.map((t) => (
            <button
              key={t.id}
              type="button"
              role="radio"
              aria-checked={tool === t.id}
              onClick={() => setTool(t.id)}
              className={cn(
                "h-7 cursor-pointer rounded-chip border px-2.5 text-sm",
                tool === t.id ? "border-sun-gold bg-sun-gold/10 text-sun-gold" : "border-line bg-bg-2 text-text-dim hover:text-text",
              )}
            >
              {t.label}
            </button>
          ))}
        </div>
        <div className="flex gap-2">
          <label className="sr-only" htmlFor="rules-try-input">
            {info?.label ?? "Input"}
          </label>
          <input
            id="rules-try-input"
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder={info?.placeholder}
            spellCheck={false}
            autoComplete="off"
            className="h-8 min-w-0 flex-1 rounded-chip border border-line bg-bg-0 px-2.5 font-mono text-sm text-text placeholder:text-text-dim/60"
          />
          <Button type="submit" size="sm" variant="primary" disabled={busy || input.trim().length === 0}>
            {busy ? (
              <CircleNotch size={14} weight="bold" className="animate-spin" aria-hidden="true" />
            ) : (
              <Play size={14} weight="fill" aria-hidden="true" />
            )}
            Check
          </Button>
        </div>
        <div className="flex flex-wrap items-center gap-1.5" aria-label="Examples">
          <span className="font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim">Examples</span>
          {TRY_EXAMPLES.map((ex) => (
            <button
              key={ex.label}
              type="button"
              data-testid="try-example"
              onClick={() => example(ex)}
              disabled={busy}
              className="inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-chip border border-line bg-bg-2 px-2 font-mono text-xs text-text hover:border-text-dim/60 disabled:cursor-not-allowed disabled:opacity-45"
            >
              {ex.label}
              <span
                className={cn(
                  "size-1.5 rounded-full",
                  ex.expect === "block" ? "bg-danger" : ex.expect === "hold" ? "bg-sun-orange" : "bg-text-dim",
                )}
                aria-label={`usually ${DECISION_WORD[ex.expect]}`}
              />
            </button>
          ))}
        </div>
        <p className="m-0 text-xs text-text-dim">
          Runs the real gate as a test agent in the folder <span className="font-mono">{TRY_CWD}</span>. Test calls stay
          out of the Interceptor and Agents lists.
        </p>
      </form>
      <div data-testid="try-result" aria-live="polite">
        {failure ? <ErrorState code={failure.code} message={failure.message} className="m-4" /> : null}
        {result ? (
          <GateDetail key={result.verdict.action_id} action={result} />
        ) : failure ? null : (
          <EmptyState icon={Flask} title="No check yet" hint="Pick an example or type an action, then Check." className="m-4" />
        )}
      </div>
    </Pane>
  );
}

// ---------------------------------------------------------------- settings

function SettingValue({ value }: { value: string[] | number }): ReactNode {
  if (Array.isArray(value)) {
    return (
      <ul className="m-0 flex list-none flex-wrap gap-1.5 p-0">
        {value.map((item) => (
          <li key={item} className="rounded-chip border border-line bg-bg-2 px-2 py-0.5 font-mono text-xs text-text">
            {item}
          </li>
        ))}
      </ul>
    );
  }
  return <span className="font-mono text-sm tabular-nums text-text">{formatNumber(value)}</span>;
}

function Settings({ load, onRetry }: { load: PolicyLoad; onRetry: () => void }) {
  const policy = load.state === "ready" ? load.policy : null;
  const { values, live } = liveGateSettings(policy ?? {});
  const anyLive = Object.values(live).some(Boolean);
  return (
    <section id="rules-settings" className="scroll-mt-2">
      <h3 className="m-0 flex items-center gap-2 px-4 pt-3 font-label text-sm font-semibold uppercase tracking-[0.1em] text-sun-gold">
        Settings
        <span className="font-mono text-xs normal-case tracking-normal text-text-dim">read-only</span>
      </h3>
      {load.state === "error" ? (
        <ErrorState code={load.code} message={load.message} onRetry={onRetry} className="m-4" />
      ) : null}
      <p className="m-0 flex items-start gap-2 border-b border-line px-4 py-3 text-sm text-text-dim">
        <Gear size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
        {anyLive
          ? "Values the API reports. The policy API does not accept changes to these keys yet."
          : "The policy API does not expose these keys yet, so they are shown as seeded (contracts/risk.md) and cannot be edited here."}
      </p>
      <dl className="m-0" data-testid="gate-settings">
        {GATE_SETTINGS.map((setting) => (
          <div key={setting.key} data-setting={setting.key} className="border-b border-line px-4 py-2.5 last:border-b-0">
            <dt className="flex items-center gap-2">
              <span className="text-sm font-semibold text-text">{setting.label}</span>
              {setting.unit ? <span className="text-xs text-text-dim">{setting.unit}</span> : null}
              <span className="ml-auto font-label text-xs uppercase tracking-[0.08em] text-text-dim">
                {live[setting.key as GateSettingKey] ? "live" : "seeded"}
              </span>
            </dt>
            <dd className="m-0 mt-1">
              <SettingValue value={values[setting.key]} />
              <p className="m-0 mt-1 text-xs text-text-dim">{setting.hint}</p>
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

// ---------------------------------------------------------------- screen

/**
 * Rules: the fixed rules behind every gate verdict, the settings that tune
 * them, and a box to try an action against the real gate (POST /api/gate).
 */
export function Rules() {
  const [load, setLoad] = useState<PolicyLoad>({ state: "loading" });

  const fetchPolicy = useCallback(async () => {
    setLoad({ state: "loading" });
    try {
      setLoad({ state: "ready", policy: await api.getPolicy({ silent: true }) });
    } catch (error) {
      setLoad({
        state: "error",
        code: isApiError(error) ? error.code : "NETWORK",
        message: error instanceof Error ? error.message : "The policy could not be loaded.",
      });
    }
  }, []);

  useEffect(() => {
    void fetchPolicy();
  }, [fetchPolicy]);

  const policy = load.state === "ready" ? load.policy : null;

  return (
    <div className="h-full min-h-0 overflow-y-auto lg:overflow-hidden">
      <h1 className="sr-only">Rules</h1>
      {/* Two columns from lg up; below that the panes stack and the screen scrolls. */}
      <div className="grid gap-3 lg:h-full lg:grid-cols-2 lg:grid-rows-[minmax(0,1fr)]">
        <div className="grid h-140 min-h-0 grid-rows-[minmax(0,1fr)] lg:h-auto">
          <RulesCatalog policy={policy} settings={<Settings load={load} onRetry={() => void fetchPolicy()} />} />
        </div>
        <div className="grid h-140 min-h-0 grid-rows-[minmax(0,1fr)] lg:h-auto">
          <TryIt />
        </div>
      </div>
    </div>
  );
}
