import {
  CheckCircle,
  CircleNotch,
  DownloadSimple,
  Plus,
  ShieldPlus,
  Trash,
  UploadSimple,
} from "@phosphor-icons/react";
import { type DragEvent, type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import type { CustomRule, CustomRuleDecision, CustomRuleSpec, CustomRuleTarget } from "@contracts/schemas";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { inputClass } from "@/components/policy/fields";
import { GateSettingsEditor } from "@/components/rules/GateSettingsEditor";
import { Pane, PaneSection } from "@/components/shell/TwoPane";
import { Tag } from "@/components/Tag";
import { Button } from "@/components/ui/button";
import { isApiError } from "@/lib/api";
import {
  CUSTOM_DECISION_WORD,
  customRulesApi,
  downloadExampleRules,
  fileFormat,
  type ImportError,
  importErrors,
  RULE_DECISIONS,
  RULE_TARGETS,
  TARGET_INFO,
} from "@/lib/customRules";
import { cn } from "@/lib/utils";

type Load =
  | { state: "loading" }
  | { state: "error"; code: string; message: string }
  | { state: "ready"; rules: CustomRule[] };

const LABEL = "font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim";

function DecisionChip({ decision }: { decision: CustomRuleDecision }) {
  return <Tag tone={decision === "block" ? "danger" : "ember"}>{CUSTOM_DECISION_WORD[decision]}</Tag>;
}

// ---------------------------------------------------------------- list

function RuleItem({
  rule,
  onToggle,
  onDelete,
}: {
  rule: CustomRule;
  onToggle: (rule: CustomRule) => Promise<void>;
  onDelete: (rule: CustomRule) => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);

  async function act(fn: () => Promise<void>) {
    setBusy(true);
    try {
      await fn();
    } finally {
      setBusy(false);
    }
  }

  return (
    <li
      data-testid="custom-rule"
      data-rule-id={rule.id}
      data-enabled={rule.enabled}
      className={cn("border-t border-line px-4 py-3 first:border-t-0", rule.enabled ? "" : "opacity-60")}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="min-w-0 flex-1 font-display text-base font-medium text-text">{rule.name}</span>
        <DecisionChip decision={rule.decision} />
        <label className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-text-dim">
          <input
            type="checkbox"
            role="switch"
            checked={rule.enabled}
            disabled={busy}
            aria-label={`Enabled: ${rule.name}`}
            onChange={() => void act(() => onToggle(rule))}
            className="size-4 cursor-pointer accent-sun-gold"
          />
          {rule.enabled ? "On" : "Off"}
        </label>
      </div>
      <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="font-label text-xs font-semibold uppercase tracking-[0.08em] text-text-dim">
          {TARGET_INFO[rule.target].label}
        </span>
        <code className="min-w-0 max-w-full truncate rounded-chip border border-line bg-bg-0 px-2 py-0.5 font-mono text-xs text-text">
          {rule.pattern}
        </code>
        <span className="font-mono text-xs text-text-dim">from {rule.source}</span>
      </div>
      <p className="m-0 mt-1 text-sm text-text-dim">{rule.reason}</p>
      <div className="mt-1.5 flex justify-end gap-2">
        {confirming ? (
          <>
            <span className="self-center text-xs text-text">Delete this rule?</span>
            <Button size="sm" variant="ghost" disabled={busy} onClick={() => setConfirming(false)}>
              Keep
            </Button>
            <Button size="sm" variant="danger" disabled={busy} onClick={() => void act(() => onDelete(rule))}>
              Delete
            </Button>
          </>
        ) : (
          <Button size="sm" variant="ghost" aria-label={`Delete ${rule.name}`} onClick={() => setConfirming(true)}>
            <Trash size={14} weight="bold" aria-hidden="true" />
            Delete
          </Button>
        )}
      </div>
    </li>
  );
}

// ---------------------------------------------------------------- upload

type UploadResult =
  | { kind: "ok"; count: number; filename: string }
  | { kind: "errors"; filename: string; errors: ImportError[]; message: string }
  | { kind: "failed"; filename: string; code: string; message: string };

function RulesUpload({ onImported }: { onImported: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [replace, setReplace] = useState(false);
  const [result, setResult] = useState<UploadResult | null>(null);

  async function upload(file: File) {
    const format = fileFormat(file.name);
    if (format === null) {
      setResult({ kind: "failed", filename: file.name, code: "UNSUPPORTED", message: "Use a .json, .yaml or .yml file." });
      return;
    }
    setBusy(true);
    try {
      const content = await file.text();
      const response = await customRulesApi.importFile({ format, content, replace }, { silent: true });
      setResult({ kind: "ok", count: response.imported.length, filename: file.name });
      onImported();
    } catch (cause) {
      if (isApiError(cause)) {
        const errors = importErrors(cause.details);
        setResult(
          errors.length > 0
            ? { kind: "errors", filename: file.name, errors, message: cause.message }
            : { kind: "failed", filename: file.name, code: cause.code, message: cause.message },
        );
      } else {
        setResult({ kind: "failed", filename: file.name, code: "NETWORK", message: "The file could not be sent." });
      }
    } finally {
      setBusy(false);
    }
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setOver(false);
    const file = event.dataTransfer.files[0];
    if (file && !busy) void upload(file);
  }

  return (
    <div className="flex flex-col gap-2 border-b border-line px-4 py-3">
      <div
        data-testid="rules-drop-zone"
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={onDrop}
        className={cn(
          "flex flex-wrap items-center gap-3 rounded-card border border-dashed px-4 py-3 transition-colors duration-150",
          over ? "border-sun-gold bg-sun-gold/10" : "border-line bg-bg-0/60",
        )}
      >
        <div className="min-w-40 flex-1">
          <p className="m-0 text-base font-medium text-text">{busy ? "Importing" : "Drop a rules file here"}</p>
          <p className="m-0 text-sm text-text-dim">JSON or YAML. All rules import, or none do.</p>
        </div>
        <Button size="sm" variant="primary" disabled={busy} onClick={() => input.current?.click()}>
          {busy ? (
            <CircleNotch size={14} weight="bold" className="animate-spin" aria-hidden="true" />
          ) : (
            <UploadSimple size={14} weight="bold" aria-hidden="true" />
          )}
          Upload rules file
        </Button>
        <input
          ref={input}
          type="file"
          accept=".json,.yaml,.yml,application/json,application/yaml,text/yaml"
          className="sr-only"
          aria-label="Choose a rules file"
          data-testid="rules-file-input"
          tabIndex={-1}
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = ""; // the same file can be chosen again
            if (file) void upload(file);
          }}
        />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-text">
          <input
            type="checkbox"
            checked={replace}
            onChange={(event) => setReplace(event.target.checked)}
            className="size-4 cursor-pointer accent-sun-gold"
          />
          Replace rules from earlier files
        </label>
        <button
          type="button"
          onClick={downloadExampleRules}
          className="inline-flex cursor-pointer items-center gap-1 border-0 bg-transparent p-0 text-sm text-sun-gold underline-offset-2 hover:underline"
        >
          <DownloadSimple size={14} weight="bold" aria-hidden="true" />
          Download example file
        </button>
      </div>
      <div data-testid="rules-upload-result" aria-live="polite">
        {result?.kind === "ok" ? (
          <p role="status" className="m-0 flex items-center gap-2 text-sm text-text">
            <CheckCircle size={16} weight="fill" className="shrink-0 text-ok" aria-hidden="true" />
            Imported {result.count} {result.count === 1 ? "rule" : "rules"} from{" "}
            <span className="font-mono">{result.filename}</span>
          </p>
        ) : null}
        {result?.kind === "errors" ? (
          <div role="alert" className="rounded-chip border border-danger/40 bg-danger/5 px-3 py-2 text-sm">
            <p className="m-0 text-text">
              Nothing imported from <span className="font-mono">{result.filename}</span>. Fix these and upload again:
            </p>
            <ul className="m-0 mt-1 list-none p-0">
              {result.errors.map((error, index) => (
                <li key={`${error.index}-${error.field}-${index}`} data-testid="import-error" className="text-danger">
                  Rule #{error.index} · {error.field}: {error.message}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        {result?.kind === "failed" ? (
          <p role="alert" className="m-0 text-sm text-danger">
            <span className="font-mono font-medium">{result.code}</span> {result.message}
          </p>
        ) : null}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- add form

type SpecField = "name" | "target" | "pattern" | "decision" | "reason";
const SPEC_FIELDS: readonly SpecField[] = ["name", "target", "pattern", "decision", "reason"];

function isSpecField(value: unknown): value is SpecField {
  return typeof value === "string" && (SPEC_FIELDS as readonly string[]).includes(value);
}

const EMPTY_SPEC: CustomRuleSpec = { name: "", target: "command", pattern: "", decision: "hold", reason: "" };

function AddRuleForm({ onCreated }: { onCreated: (rule: CustomRule) => void }) {
  const [spec, setSpec] = useState<CustomRuleSpec>(EMPTY_SPEC);
  const [busy, setBusy] = useState(false);
  const [fieldError, setFieldError] = useState<{ field: SpecField | null; code: string; message: string } | null>(null);
  const [added, setAdded] = useState<string | null>(null);
  const info = TARGET_INFO[spec.target];
  const ready = spec.name.trim() !== "" && spec.pattern.trim() !== "" && spec.reason.trim() !== "";

  function set<K extends keyof CustomRuleSpec>(key: K, value: CustomRuleSpec[K]) {
    setSpec((prev) => ({ ...prev, [key]: value }));
    setFieldError(null);
    setAdded(null);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!ready || busy) return;
    setBusy(true);
    setFieldError(null);
    try {
      const rule = await customRulesApi.create(
        { ...spec, name: spec.name.trim(), pattern: spec.pattern.trim(), reason: spec.reason.trim() },
        { silent: true },
      );
      onCreated(rule);
      setSpec(EMPTY_SPEC);
      setAdded(rule.name);
    } catch (cause) {
      if (isApiError(cause)) {
        const field = cause.details.field;
        setFieldError({ field: isSpecField(field) ? field : null, code: cause.code, message: cause.message });
      } else {
        setFieldError({ field: null, code: "NETWORK", message: "The rule could not be sent." });
      }
    } finally {
      setBusy(false);
    }
  }

  const errorFor = (field: SpecField) =>
    fieldError?.field === field ? (
      <p id={`rule-${field}-error`} role="alert" className="m-0 text-xs text-danger">
        <span className="font-mono font-medium">{fieldError.code}</span> {fieldError.message}
      </p>
    ) : null;
  const invalid = (field: SpecField) => fieldError?.field === field;
  const described = (field: SpecField) => (invalid(field) ? `rule-${field}-error` : undefined);

  return (
    <form onSubmit={(event) => void submit(event)} data-testid="add-rule-form" className="flex flex-col gap-3 px-4 pb-4 pt-2">
      <div className="flex flex-col gap-1">
        <label htmlFor="rule-name" className={LABEL}>
          Name
        </label>
        <input
          id="rule-name"
          value={spec.name}
          maxLength={80}
          onChange={(event) => set("name", event.target.value)}
          placeholder="No deploys from agents"
          aria-invalid={invalid("name")}
          aria-describedby={described("name")}
          className={cn(inputClass(invalid("name")), "font-sans")}
        />
        {errorFor("name")}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-1">
          <label htmlFor="rule-target" className={LABEL}>
            Target
          </label>
          <select
            id="rule-target"
            value={spec.target}
            onChange={(event) => set("target", event.target.value as CustomRuleTarget)}
            aria-invalid={invalid("target")}
            aria-describedby={described("target") ?? "rule-target-hint"}
            className={cn(inputClass(invalid("target")), "cursor-pointer font-sans")}
          >
            {RULE_TARGETS.map((target) => (
              <option key={target} value={target}>
                {TARGET_INFO[target].label}
              </option>
            ))}
          </select>
          <p id="rule-target-hint" className="m-0 text-xs text-text-dim">
            {info.hint}
          </p>
          {errorFor("target")}
        </div>
        <div className="flex min-w-0 flex-col gap-1">
          <label htmlFor="rule-decision" className={LABEL}>
            Decision
          </label>
          <select
            id="rule-decision"
            value={spec.decision}
            onChange={(event) => set("decision", event.target.value as CustomRuleDecision)}
            aria-invalid={invalid("decision")}
            aria-describedby={described("decision")}
            className={cn(inputClass(invalid("decision")), "cursor-pointer font-sans")}
          >
            {RULE_DECISIONS.map((decision) => (
              <option key={decision} value={decision}>
                {CUSTOM_DECISION_WORD[decision]}
              </option>
            ))}
          </select>
          <p className="m-0 text-xs text-text-dim">
            {spec.decision === "block" ? "Never runs; no signature lets it through." : "Waits for your signature."}
          </p>
          {errorFor("decision")}
        </div>
      </div>
      <div className="flex flex-col gap-1">
        <label htmlFor="rule-pattern" className={LABEL}>
          Pattern
        </label>
        <input
          id="rule-pattern"
          value={spec.pattern}
          onChange={(event) => set("pattern", event.target.value)}
          placeholder={info.example}
          spellCheck={false}
          autoComplete="off"
          aria-invalid={invalid("pattern")}
          aria-describedby={described("pattern")}
          className={inputClass(invalid("pattern"))}
        />
        {errorFor("pattern")}
      </div>
      <div className="flex flex-col gap-1">
        <label htmlFor="rule-reason" className={LABEL}>
          Reason
        </label>
        <input
          id="rule-reason"
          value={spec.reason}
          onChange={(event) => set("reason", event.target.value)}
          placeholder="Shown on the verdict, in plain English"
          aria-invalid={invalid("reason")}
          aria-describedby={described("reason")}
          className={cn(inputClass(invalid("reason")), "font-sans")}
        />
        {errorFor("reason")}
      </div>
      {fieldError && fieldError.field === null ? (
        <p role="alert" className="m-0 text-sm text-danger">
          <span className="font-mono font-medium">{fieldError.code}</span> {fieldError.message}
        </p>
      ) : null}
      <div className="flex items-center gap-3">
        <Button type="submit" size="sm" variant="primary" disabled={!ready || busy}>
          {busy ? (
            <CircleNotch size={14} weight="bold" className="animate-spin" aria-hidden="true" />
          ) : (
            <Plus size={14} weight="bold" aria-hidden="true" />
          )}
          Add rule
        </Button>
        {added ? (
          <span role="status" className="text-sm text-text-dim">
            Added “{added}”.
          </span>
        ) : null}
      </div>
    </form>
  );
}

// ---------------------------------------------------------------- tab

/** Your rules: the team's own patterns, a rules-file upload, and the editable gate settings. */
export function CustomRules() {
  const [load, setLoad] = useState<Load>({ state: "loading" });

  const fetchRules = useCallback(async () => {
    try {
      const response = await customRulesApi.list({ silent: true });
      setLoad({ state: "ready", rules: response.rules });
    } catch (cause) {
      setLoad({
        state: "error",
        code: isApiError(cause) ? cause.code : "NETWORK",
        message: cause instanceof Error ? cause.message : "Your rules could not be loaded.",
      });
    }
  }, []);

  useEffect(() => {
    void fetchRules();
  }, [fetchRules]);

  const rules = load.state === "ready" ? load.rules : [];

  function replaceRule(next: CustomRule) {
    setLoad((prev) =>
      prev.state === "ready" ? { state: "ready", rules: prev.rules.map((r) => (r.id === next.id ? next : r)) } : prev,
    );
  }

  async function toggle(rule: CustomRule) {
    try {
      replaceRule(await customRulesApi.patch(rule.id, { enabled: !rule.enabled }));
    } catch {
      // api.ts has shown the toast with the code.
    }
  }

  async function remove(rule: CustomRule) {
    try {
      await customRulesApi.remove(rule.id);
      setLoad((prev) =>
        prev.state === "ready" ? { state: "ready", rules: prev.rules.filter((r) => r.id !== rule.id) } : prev,
      );
    } catch {
      // api.ts has shown the toast with the code.
    }
  }

  return (
    <div className="h-full min-h-0 overflow-y-auto lg:overflow-hidden">
      <div className="grid gap-3 lg:h-full lg:grid-cols-2 lg:grid-rows-[minmax(0,1fr)]">
        <div className="grid h-140 min-h-0 grid-rows-[minmax(0,1fr)] lg:h-auto">
          <Pane title="Your rules" meta={load.state === "ready" ? String(rules.length) : undefined}>
            <div className="flex items-start gap-2 border-b border-line px-4 py-3">
              <ShieldPlus size={18} className="mt-0.5 shrink-0 text-sun-gold" aria-hidden="true" />
              <p className="m-0 text-sm text-text">
                <strong className="font-semibold">Your rules are fixed patterns too.</strong> They can only make HeliOS
                stricter: a match holds the action for your signature or blocks it.
              </p>
            </div>
            <RulesUpload onImported={() => void fetchRules()} />
            {load.state === "error" ? (
              <ErrorState code={load.code} message={load.message} onRetry={() => void fetchRules()} className="m-4" />
            ) : rules.length === 0 ? (
              <EmptyState
                icon={ShieldPlus}
                title={load.state === "loading" ? "Loading your rules" : "No rules of your own yet"}
                hint={load.state === "loading" ? undefined : "Add one with the form, or upload a rules file."}
                className="m-4"
              />
            ) : (
              <ul className="m-0 list-none p-0" data-testid="custom-rules">
                {rules.map((rule) => (
                  <RuleItem key={rule.id} rule={rule} onToggle={toggle} onDelete={remove} />
                ))}
              </ul>
            )}
          </Pane>
        </div>
        <div className="grid h-140 min-h-0 grid-rows-[minmax(0,1fr)] lg:h-auto">
          <Pane title="Add a rule">
            <AddRuleForm
              onCreated={(rule) =>
                setLoad((prev) => (prev.state === "ready" ? { state: "ready", rules: [...prev.rules, rule] } : prev))
              }
            />
            <PaneSection title="Settings">
              <GateSettingsEditor />
            </PaneSection>
          </Pane>
        </div>
      </div>
    </div>
  );
}
