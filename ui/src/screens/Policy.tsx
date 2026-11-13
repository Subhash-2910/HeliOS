import { ArrowCounterClockwise, CheckCircle, CircleNotch, FloppyDisk, Sliders } from "@phosphor-icons/react";
import { useCallback, useEffect, useRef, useState } from "react";
import type { PolicyResponse } from "@contracts/schemas";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { DraftPreview } from "@/components/policy/DraftPreview";
import type { ServerFieldError } from "@/components/policy/fields";
import { SensitivityEditor } from "@/components/policy/SensitivityEditor";
import { WeightsEditor } from "@/components/policy/WeightsEditor";
import { Facts, Pane, PaneSection, TwoPane } from "@/components/shell/TwoPane";
import { Button } from "@/components/ui/button";
import { api, isApiError } from "@/lib/api";
import { formatScore } from "@/lib/format";
import {
  checkDraft,
  draftWeights,
  fieldTarget,
  type PolicyDraft,
  toDraft,
  type WeightKey,
} from "@/lib/policy";
import { useProposalStore } from "@/lib/store";
import { wsClient } from "@/lib/ws";

/** Server 422s, placed on the control `details.field` names. */
interface ServerErrors {
  weights: Partial<Record<WeightKey, ServerFieldError>>;
  sum: ServerFieldError | null;
  rows: Record<string, { key?: ServerFieldError; value?: ServerFieldError }>;
  tables: ServerFieldError | null;
  form: ServerFieldError | null;
}

const NO_SERVER_ERRORS: ServerErrors = { weights: {}, sum: null, rows: {}, tables: null, form: null };

type Load =
  | { state: "loading" }
  | { state: "error"; code: string; message: string }
  | { state: "ready"; policy: PolicyResponse };

/** Readable names for the threshold keys the API sends; unknown keys show as sent. */
const THRESHOLD_LABEL: Record<string, string> = {
  review: "Review from",
  frozen: "Frozen from",
  no_where_floor: "No WHERE floor",
  ddl_floor: "DDL floor",
};

/**
 * Risk weights and table sensitivity, edited through GET/PUT /api/policy.
 * A judge and Q&A tool, not a demo beat. The Eye reads the policy on every
 * review, so a saved change shows in the next proposal's risk breakdown.
 */
export function Policy() {
  const [load, setLoad] = useState<Load>({ state: "loading" });
  const [draft, setDraft] = useState<PolicyDraft | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [serverErrors, setServerErrors] = useState<ServerErrors>(NO_SERVER_ERRORS);
  const newest = useProposalStore((s) => {
    const records = Object.values(s.byId);
    return records.reduce<(typeof records)[number] | null>(
      (latest, record) =>
        latest === null || record.proposal.created_at > latest.proposal.created_at ? record : latest,
      null,
    );
  });

  const policy = load.state === "ready" ? load.policy : null;
  const check = policy && draft ? checkDraft(policy, draft) : null;
  const dirtyRef = useRef(false);
  dirtyRef.current = check?.dirty ?? false;

  const fetchPolicy = useCallback(async () => {
    try {
      const next = await api.getPolicy({ silent: true });
      setLoad({ state: "ready", policy: next });
      setDraft(toDraft(next));
      setServerErrors(NO_SERVER_ERRORS);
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

  // Someone else changed the policy (another tab, the API): reload unless this tab has edits.
  useEffect(
    () =>
      wsClient.on("audit.appended", (event) => {
        if (event.data.event === "policy.updated" && !dirtyRef.current && !saving) void fetchPolicy();
      }),
    [fetchPolicy, saving],
  );

  function edit(next: PolicyDraft) {
    setDraft(next);
    setSaved(false);
    setServerErrors(NO_SERVER_ERRORS);
  }

  async function save() {
    if (!check?.request || !draft) return;
    setSaving(true);
    setServerErrors(NO_SERVER_ERRORS);
    try {
      // api.ts shows the toast with the code; the field message below says where.
      const next = await api.putPolicy(check.request);
      setLoad({ state: "ready", policy: next });
      setDraft(toDraft(next));
      setSaved(true);
    } catch (error) {
      if (!isApiError(error)) return;
      const message: ServerFieldError = { code: error.code, message: error.message };
      const target = fieldTarget(error.details.field, error.details.reason, draft);
      const errors: ServerErrors = { ...NO_SERVER_ERRORS, weights: {}, rows: {} };
      if (target.kind === "weight") errors.weights[target.key] = message;
      else if (target.kind === "weights") errors.sum = message;
      else if (target.kind === "row") errors.rows[target.id] = { [target.part]: message };
      else if (target.kind === "tables") errors.tables = message;
      else errors.form = message;
      setServerErrors(errors);
    } finally {
      setSaving(false);
    }
  }

  if (load.state !== "ready" || draft === null || check === null || policy === null) {
    const body =
      load.state === "error" ? (
        <ErrorState code={load.code} message={load.message} onRetry={() => void fetchPolicy()} className="m-4" />
      ) : (
        <EmptyState icon={Sliders} title="Loading the policy" className="m-4" />
      );
    return <TwoPane title="Policy" left={<Pane title="Risk policy">{body}</Pane>} right={<Pane title="What it changes">{null}</Pane>} />;
  }

  const actions = (
    <span className="flex items-center gap-2">
      <Button
        size="sm"
        variant="ghost"
        disabled={!check.dirty || saving}
        onClick={() => edit(toDraft(policy))}
      >
        <ArrowCounterClockwise size={14} weight="bold" aria-hidden="true" />
        Reset draft
      </Button>
      <Button size="sm" variant="primary" disabled={check.request === null || saving} onClick={() => void save()}>
        {saving ? (
          <CircleNotch size={14} weight="bold" className="animate-spin" aria-hidden="true" />
        ) : (
          <FloppyDisk size={14} weight="bold" aria-hidden="true" />
        )}
        Save
      </Button>
    </span>
  );

  return (
    <TwoPane
      title="Policy"
      left={
        <Pane title="Risk policy" meta={check.dirty ? "edited" : undefined} actions={actions}>
          {saved ? (
            <p role="status" className="m-4 mb-0 flex items-start gap-2 rounded-card border border-ok/40 bg-ok/5 px-3 py-2 text-sm text-text">
              <CheckCircle size={18} weight="fill" className="mt-px shrink-0 text-ok" aria-hidden="true" />
              Saved. The Eye uses it from the next review or preview; proposals already scored keep their score.
            </p>
          ) : null}
          {serverErrors.form ? (
            <p role="alert" className="m-4 mb-0 text-sm text-danger">
              <span className="font-mono font-medium">{serverErrors.form.code}</span> {serverErrors.form.message}
            </p>
          ) : null}
          <PaneSection title="Risk weights">
            <WeightsEditor
              draft={draft}
              check={check}
              disabled={saving}
              serverErrors={serverErrors.weights}
              serverSumError={serverErrors.sum}
              onChange={(weights) => edit({ ...draft, weights })}
            />
          </PaneSection>
          <PaneSection title="Table sensitivity">
            <SensitivityEditor
              rows={draft.rows}
              check={check}
              disabled={saving}
              serverErrors={serverErrors.rows}
              serverTablesError={serverErrors.tables}
              onChange={(rows) => edit({ ...draft, rows })}
            />
          </PaneSection>
        </Pane>
      }
      right={
        <Pane title="What it changes">
          <PaneSection title="Newest proposal">
            <DraftPreview record={newest} weights={draftWeights(draft)} />
          </PaneSection>
          <PaneSection title="Thresholds (not editable)">
            <Facts
              items={Object.entries(policy.thresholds).map(([key, value]) => ({
                label: THRESHOLD_LABEL[key] ?? key,
                value: <span className="font-mono tabular-nums">{formatScore(value)}</span>,
              }))}
            />
          </PaneSection>
          <PaneSection title="Structure terms (not editable)">
            <Facts
              items={Object.entries(policy.structure_terms).map(([key, value]) => ({
                label: key.replaceAll("_", " "),
                value: <span className="font-mono tabular-nums">{formatScore(value)}</span>,
              }))}
            />
          </PaneSection>
          <p className="m-0 px-4 py-3 text-sm text-text-dim">
            Every change is written to the audit log. <span className="font-mono">python helios.py reset</span>{" "}
            restores the seeded policy.
          </p>
        </Pane>
      }
    />
  );
}
