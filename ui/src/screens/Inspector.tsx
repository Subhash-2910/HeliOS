import { ArrowClockwise, Eye, EyeSlash, ShieldCheck } from "@phosphor-icons/react";
import { useCallback, useEffect, useState } from "react";
import type { LlmCallSummary } from "@contracts/schemas";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { type RehydratedAnswer, rehydratedAnswers } from "@/components/inspector/model";
import { PayloadView } from "@/components/inspector/PayloadView";
import { TokenText } from "@/components/knowledge/RedactedText";
import { type PlainColumn, PlainTable } from "@/components/PlainTable";
import { Facts, Pane, PaneSection, TwoPane } from "@/components/shell/TwoPane";
import { Tag } from "@/components/Tag";
import { Button } from "@/components/ui/button";
import { api, isApiError } from "@/lib/api";
import { formatDuration, formatINR, formatNumber, formatTime, middleTruncate } from "@/lib/format";
import { useSessionStore } from "@/lib/store";
import { cn } from "@/lib/utils";

type Scope = "session" | "all";

const SCOPE_LABEL: Record<Scope, string> = { session: "This session", all: "All calls" };

const CALL_COLUMNS: PlainColumn<LlmCallSummary>[] = [
  {
    id: "time",
    header: "Time",
    width: "100px",
    cell: (call) => <span className="font-mono text-xs text-text-dim">{formatTime(call.created_at)}</span>,
  },
  { id: "model", header: "Model", mono: true, cell: (call) => <span title={call.model}>{call.model}</span> },
  {
    id: "tokens",
    header: "Redacted",
    width: "112px",
    cell: (call) => {
      const count = call.tokens_used?.length ?? 0;
      return count > 0 ? (
        <Tag tone="cyan">
          {formatNumber(count)} {count === 1 ? "token" : "tokens"}
        </Tag>
      ) : (
        <span className="text-text-dim">none</span>
      );
    },
  },
  { id: "cost", header: "Cost", width: "84px", align: "right", cell: (call) => formatINR(call.cost_inr) },
];

function ScopeControl({ scope, onChange }: { scope: Scope; onChange: (scope: Scope) => void }) {
  return (
    <div role="radiogroup" aria-label="Which calls to list" className="flex rounded-chip border border-line bg-bg-1 p-0.5">
      {(Object.keys(SCOPE_LABEL) as Scope[]).map((option) => (
        <button
          key={option}
          type="button"
          role="radio"
          aria-checked={scope === option}
          onClick={() => onChange(option)}
          className={cn(
            "h-7 cursor-pointer rounded-[6px] border-0 px-2.5 text-sm transition-colors",
            scope === option ? "bg-sun-gold font-semibold text-bg-0" : "bg-transparent text-text-dim hover:text-text",
          )}
        >
          {SCOPE_LABEL[option]}
        </button>
      ))}
    </div>
  );
}

/** One model answer: as the model wrote it (tokens), or with the real values filled in locally. */
function Answer({ answer, real }: { answer: RehydratedAnswer; real: boolean }) {
  return (
    <li className="rounded-card border border-line bg-bg-2 px-3 py-2">
      <p className="m-0 mb-1 font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim">
        Step {formatNumber(answer.ord)} · {real ? "shown to you" : "what the model wrote"}
      </p>
      <p className="m-0 whitespace-pre-wrap text-sm leading-6 text-text [overflow-wrap:anywhere]">
        {/* Secret tokens are never filled in, so they stay marked in both views. */}
        <TokenText text={real ? answer.shown : answer.redacted} />
      </p>
    </li>
  );
}

/**
 * Outbound inspector: every LLM call with the exact redacted payload
 * that left the machine, and the answers whose tokens the API swapped back
 * to real values locally. Real values stay hidden until asked for.
 */
export function Inspector() {
  const openSessionId = useSessionStore((s) => s.session?.id ?? null);
  /** llm.call events for the open session: a cue to reload the list. */
  const liveCalls = useSessionStore((s) => s.llmCalls.length);

  const [scope, setScope] = useState<Scope>(openSessionId ? "session" : "all");
  const [calls, setCalls] = useState<LlmCallSummary[] | null>(null);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);
  const [loading, setLoading] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [answers, setAnswers] = useState<RehydratedAnswer[]>([]);
  const [real, setReal] = useState(false);

  const sessionFilter = scope === "session" ? openSessionId : null;
  const load = useCallback(async () => {
    setLoading(true);
    try {
      const result = await api.listLlmCalls(sessionFilter, { silent: true });
      setCalls(result.calls);
      setError(null);
    } catch (cause) {
      setError(
        isApiError(cause)
          ? { code: cause.code, message: cause.message }
          : { code: "NETWORK", message: "The call list did not load." },
      );
    } finally {
      setLoading(false);
    }
  }, [sessionFilter]);

  useEffect(() => {
    void load();
  }, [load, liveCalls]);

  const selected = calls?.find((call) => call.id === selectedId) ?? calls?.[0] ?? null;
  const selectedSession = selected?.session_id ?? null;

  // The answers come from the call's session: the runtime stores each answer
  // with its tokens (`text_redacted`) and with the values put back (`text`).
  useEffect(() => {
    setAnswers([]);
    setReal(false);
    if (selectedSession === null) return;
    let stale = false;
    void api
      .getSession(selectedSession, { silent: true })
      .then((detail) => {
        if (!stale) setAnswers(rehydratedAnswers(detail.steps));
      })
      .catch(() => undefined);
    return () => {
      stale = true;
    };
  }, [selectedSession, liveCalls]);

  const tokens = selected?.tokens_used ?? [];

  return (
    <TwoPane
      title="Inspector"
      left={
        <Pane
          title="Outbound calls"
          meta={calls ? formatNumber(calls.length) : undefined}
          actions={
            <>
              {openSessionId ? <ScopeControl scope={scope} onChange={setScope} /> : null}
              <Button size="sm" variant="ghost" aria-label="Reload calls" disabled={loading} onClick={() => void load()}>
                <ArrowClockwise size={14} weight="bold" aria-hidden="true" />
              </Button>
            </>
          }
        >
          {error ? (
            <ErrorState code={error.code} message={error.message} className="m-4" />
          ) : calls && calls.length > 0 ? (
            <PlainTable
              caption="LLM calls, newest first"
              columns={CALL_COLUMNS}
              rows={calls}
              rowKey={(call) => call.id}
              selectedKey={selected?.id ?? null}
              onSelect={(call) => setSelectedId(call.id)}
            />
          ) : calls ? (
            <EmptyState
              icon={ShieldCheck}
              title="Nothing has left this machine"
              hint={
                scope === "session"
                  ? "This session made no model calls. A replayed run never calls a model."
                  : "No model calls recorded. A replayed run never calls a model."
              }
              className="m-4"
            />
          ) : null}
        </Pane>
      }
      right={
        <Pane title="What the model saw" meta={selected ? middleTruncate(selected.id, 8, 4) : undefined}>
          {selected ? (
            <>
              <PaneSection title="Call">
                <Facts
                  items={[
                    { label: "Model", value: <span className="font-mono">{selected.provider} · {selected.model}</span> },
                    {
                      label: "Session",
                      value: selected.session_id ? (
                        <span className="font-mono" title={selected.session_id}>
                          {middleTruncate(selected.session_id, 9, 4)}
                        </span>
                      ) : (
                        "none"
                      ),
                    },
                    {
                      label: "Tokens",
                      value: (
                        <span className="tabular-nums">
                          {formatNumber(selected.input_tokens)} in, {formatNumber(selected.output_tokens)} out
                        </span>
                      ),
                    },
                    {
                      label: "Cost and time",
                      value: (
                        <span className="tabular-nums">
                          {formatINR(selected.cost_inr)}, {formatDuration(selected.duration_ms)}
                        </span>
                      ),
                    },
                  ]}
                />
              </PaneSection>
              <PaneSection title={`Solar Shield tokens (${formatNumber(tokens.length)})`}>
                {tokens.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5 px-4 pb-3 pt-1">
                    {tokens.map((token) => (
                      <Tag key={token} tone="cyan" className="font-mono normal-case tracking-normal">
                        {token}
                      </Tag>
                    ))}
                  </div>
                ) : (
                  <p className="m-0 px-4 pb-3 pt-1 text-sm text-text-dim">
                    Solar Shield found nothing to redact in this payload.
                  </p>
                )}
              </PaneSection>
              <PaneSection title="Payload sent">
                {selected.payload_redacted === undefined || selected.payload_redacted === null ? (
                  <p className="m-0 px-4 pb-3 pt-1 text-sm text-text-dim">The payload of this call was not recorded.</p>
                ) : (
                  <PayloadView payload={selected.payload_redacted} className="mx-4 mb-3 mt-1" />
                )}
              </PaneSection>
              <PaneSection title={`Answers rehydrated locally (${formatNumber(answers.length)})`}>
                {answers.length > 0 ? (
                  <div className="flex flex-col gap-2 px-4 pb-3 pt-1">
                    <div className="flex items-center gap-3">
                      <p className="m-0 min-w-0 flex-1 text-sm text-text-dim">
                        The model only wrote tokens. Real values are filled in on this machine; secrets never are.
                      </p>
                      <Button size="sm" aria-pressed={real} onClick={() => setReal((value) => !value)}>
                        {real ? (
                          <EyeSlash size={14} weight="bold" aria-hidden="true" />
                        ) : (
                          <Eye size={14} weight="bold" aria-hidden="true" />
                        )}
                        {real ? "Show tokens" : "Show real values"}
                      </Button>
                    </div>
                    <ol className="m-0 flex list-none flex-col gap-2 p-0">
                      {answers.map((answer) => (
                        <Answer key={answer.ord} answer={answer} real={real} />
                      ))}
                    </ol>
                  </div>
                ) : (
                  <p className="m-0 px-4 pb-3 pt-1 text-sm text-text-dim">
                    {selected.session_id
                      ? "No answer in this session used a token, so there was nothing to fill back in."
                      : "This call has no session, so it has no answers to show."}
                  </p>
                )}
              </PaneSection>
            </>
          ) : (
            <EmptyState
              icon={ShieldCheck}
              title="No call selected"
              hint="Pick a call to see the exact payload that was sent."
              className="m-4"
            />
          )}
        </Pane>
      }
    />
  );
}
