import { CheckCircle, CircleNotch, FloppyDisk, Gear, Plus, X } from "@phosphor-icons/react";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import type { GatePolicy } from "@contracts/schemas";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { inputClass } from "@/components/policy/fields";
import { Button } from "@/components/ui/button";
import { isApiError } from "@/lib/api";
import {
  customRulesApi,
  POLICY_LIST_KEYS,
  POLICY_NUMBER_KEYS,
  type PolicyDraft,
  policyDraft,
  type PolicyListKey,
  policyPatch,
} from "@/lib/customRules";
import { GATE_SETTINGS, type GateSettingKey } from "@/lib/rules";

type Load =
  | { state: "loading" }
  | { state: "error"; code: string; message: string }
  | { state: "ready"; policy: GatePolicy };

const KEYS: readonly GateSettingKey[] = [...POLICY_LIST_KEYS, ...POLICY_NUMBER_KEYS];

function isPolicyKey(value: unknown): value is GateSettingKey {
  return typeof value === "string" && (KEYS as readonly string[]).includes(value);
}

function info(key: GateSettingKey) {
  return GATE_SETTINGS.find((s) => s.key === key);
}

function ChipEditor({
  id,
  label,
  values,
  disabled,
  invalid,
  onChange,
}: {
  id: string;
  label: string;
  values: string[];
  disabled: boolean;
  invalid: boolean;
  onChange: (values: string[]) => void;
}) {
  const [text, setText] = useState("");
  const value = text.trim();
  const duplicate = values.includes(value);

  function add(event?: FormEvent) {
    event?.preventDefault();
    if (value === "" || duplicate) return;
    onChange([...values, value]);
    setText("");
  }

  return (
    <div className="flex flex-col gap-1.5">
      <ul className="m-0 flex list-none flex-wrap gap-1.5 p-0" aria-label={label}>
        {values.map((item) => (
          <li
            key={item}
            className="inline-flex items-center gap-1 rounded-chip border border-line bg-bg-2 py-0.5 pl-2 pr-1 font-mono text-xs text-text"
          >
            {item}
            <button
              type="button"
              disabled={disabled}
              aria-label={`Remove ${item}`}
              onClick={() => onChange(values.filter((v) => v !== item))}
              className="flex size-4 cursor-pointer items-center justify-center rounded-chip border-0 bg-transparent p-0 text-text-dim hover:text-danger disabled:cursor-not-allowed"
            >
              <X size={10} weight="bold" aria-hidden="true" />
            </button>
          </li>
        ))}
        {values.length === 0 ? <li className="text-xs text-text-dim">none</li> : null}
      </ul>
      <div className="flex gap-2">
        <input
          id={id}
          value={text}
          disabled={disabled}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") add(event);
          }}
          placeholder="Add a value"
          spellCheck={false}
          autoComplete="off"
          aria-label={`Add to ${label}`}
          aria-invalid={invalid}
          className={inputClass(invalid, "min-w-0 flex-1")}
        />
        <Button size="sm" disabled={disabled || value === "" || duplicate} onClick={() => add()} aria-label={`Add to ${label}`}>
          <Plus size={14} weight="bold" aria-hidden="true" />
          Add
        </Button>
      </div>
    </div>
  );
}

/** The gate settings, edited through GET/PATCH /api/gate/policy. Save sends only the keys that changed. */
export function GateSettingsEditor() {
  const [load, setLoad] = useState<Load>({ state: "loading" });
  const [draft, setDraft] = useState<PolicyDraft | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [serverError, setServerError] = useState<{ field: GateSettingKey | null; code: string; message: string } | null>(
    null,
  );

  const fetchPolicy = useCallback(async () => {
    try {
      const policy = await customRulesApi.getPolicy({ silent: true });
      setLoad({ state: "ready", policy });
      setDraft(policyDraft(policy));
    } catch (cause) {
      setLoad({
        state: "error",
        code: isApiError(cause) ? cause.code : "NETWORK",
        message: cause instanceof Error ? cause.message : "The gate settings could not be loaded.",
      });
    }
  }, []);

  useEffect(() => {
    void fetchPolicy();
  }, [fetchPolicy]);

  if (load.state === "error") {
    return <ErrorState code={load.code} message={load.message} onRetry={() => void fetchPolicy()} className="m-4" />;
  }
  if (load.state === "loading" || draft === null) {
    return <EmptyState icon={Gear} title="Loading the settings" className="m-4" />;
  }

  const policy = load.policy;
  const { patch, invalid } = policyPatch(policy, draft);
  const dirty = Object.keys(patch).length > 0;

  function edit(next: PolicyDraft) {
    setDraft(next);
    setSaved(false);
    setServerError(null);
  }

  async function save() {
    if (!dirty || invalid.length > 0) return;
    setSaving(true);
    setServerError(null);
    try {
      const next = await customRulesApi.patchPolicy(patch, { silent: true });
      setLoad({ state: "ready", policy: next });
      setDraft(policyDraft(next));
      setSaved(true);
    } catch (cause) {
      if (isApiError(cause)) {
        const field = cause.details.field;
        setServerError({ field: isPolicyKey(field) ? field : null, code: cause.code, message: cause.message });
      } else {
        setServerError({ field: null, code: "NETWORK", message: "The settings could not be sent." });
      }
    } finally {
      setSaving(false);
    }
  }

  const errorFor = (key: GateSettingKey) =>
    serverError?.field === key ? (
      <p id={`setting-${key}-error`} role="alert" className="m-0 mt-1 text-xs text-danger">
        <span className="font-mono font-medium">{serverError.code}</span> {serverError.message}
      </p>
    ) : null;

  return (
    <div data-testid="gate-settings">
      {KEYS.map((key) => {
        const setting = info(key);
        const label = setting?.label ?? key;
        const isList = (POLICY_LIST_KEYS as readonly string[]).includes(key);
        const fieldInvalid = serverError?.field === key || (!isList && (invalid as readonly string[]).includes(key));
        return (
          <div key={key} data-setting={key} className="border-b border-line px-4 py-2.5">
            <div className="mb-1 flex items-center gap-2">
              <label htmlFor={`setting-${key}`} className="text-sm font-semibold text-text">
                {label}
              </label>
              {setting?.unit ? <span className="text-xs text-text-dim">{setting.unit}</span> : null}
              {key in patch ? (
                <span className="ml-auto font-label text-xs uppercase tracking-[0.08em] text-sun-gold">edited</span>
              ) : null}
            </div>
            {isList ? (
              <ChipEditor
                id={`setting-${key}`}
                label={label}
                values={draft[key as PolicyListKey]}
                disabled={saving}
                invalid={fieldInvalid}
                onChange={(values) => edit({ ...draft, [key]: values })}
              />
            ) : (
              <input
                id={`setting-${key}`}
                type="number"
                inputMode="numeric"
                value={draft[key as "mass_delete_files" | "hold_ttl_seconds"]}
                disabled={saving}
                onChange={(event) => edit({ ...draft, [key]: event.target.value })}
                aria-invalid={fieldInvalid}
                aria-describedby={serverError?.field === key ? `setting-${key}-error` : undefined}
                className={inputClass(fieldInvalid, "max-w-40")}
              />
            )}
            {errorFor(key)}
            {setting ? <p className="m-0 mt-1 text-xs text-text-dim">{setting.hint}</p> : null}
          </div>
        );
      })}
      <div className="flex flex-wrap items-center gap-3 px-4 py-3">
        <Button size="sm" variant="ghost" disabled={!dirty || saving} onClick={() => edit(policyDraft(policy))}>
          Reset
        </Button>
        <Button size="sm" variant="primary" disabled={!dirty || invalid.length > 0 || saving} onClick={() => void save()}>
          {saving ? (
            <CircleNotch size={14} weight="bold" className="animate-spin" aria-hidden="true" />
          ) : (
            <FloppyDisk size={14} weight="bold" aria-hidden="true" />
          )}
          Save settings
        </Button>
        {saved ? (
          <span role="status" className="inline-flex items-center gap-1.5 text-sm text-text">
            <CheckCircle size={16} weight="fill" className="text-ok" aria-hidden="true" />
            Saved. The gate uses it from the next action.
          </span>
        ) : null}
        {serverError && serverError.field === null ? (
          <p role="alert" className="m-0 text-sm text-danger">
            <span className="font-mono font-medium">{serverError.code}</span> {serverError.message}
          </p>
        ) : null}
      </div>
    </div>
  );
}
