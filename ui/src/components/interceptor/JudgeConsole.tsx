import { CircleNotch, PaperPlaneRight } from "@phosphor-icons/react";
import { type FormEvent, type KeyboardEvent, useId, useState } from "react";
import { ErrorState } from "@/components/ErrorState";
import { isHeld } from "@/components/freeze/model";
import { RiskChip } from "@/components/RiskChip";
import { MOD_KEY } from "@/components/shell/nav";
import { Tag } from "@/components/Tag";
import { Button } from "@/components/ui/button";
import { api, isApiError } from "@/lib/api";
import { PROPOSAL_STATUS_TONE } from "@/lib/status";
import { type ProposalRecord, toRecord, useProposalStore } from "@/lib/store";

/**
 * Judge console: type any SQL and send it through the interceptor
 * (POST /api/interceptor/submit). It is reviewed like an agent proposal and
 * never runs from here. A statement that is held or needs a signature opens
 * the freeze overlay; one that passes shows in the report pane.
 */
export function JudgeConsole() {
  const inputId = useId();
  const put = useProposalStore((s) => s.put);
  const openOverlay = useProposalStore((s) => s.openOverlay);
  const [sql, setSql] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ code: string; message: string } | null>(null);
  const [last, setLast] = useState<ProposalRecord | null>(null);

  const statement = sql.trim();

  async function submit() {
    if (statement.length === 0 || busy) return;
    setBusy(true);
    setError(null);
    try {
      // The error shows under the box, so no toast.
      const record = toRecord(await api.interceptorSubmit({ sql: statement }, { silent: true }));
      // proposal.created / proposal.frozen arrive over the WS too; this covers a dropped socket.
      put(record, true);
      if (isHeld(record) || record.pending !== null) openOverlay(record.proposal.id);
      setLast(record);
    } catch (cause) {
      setLast(null);
      setError(
        isApiError(cause)
          ? { code: cause.code, message: cause.message }
          : { code: "NETWORK", message: "The statement did not reach the API." },
      );
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submit();
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      void submit();
    }
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-2 border-b border-line px-4 py-3">
      <label
        htmlFor={inputId}
        className="font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim"
      >
        Judge console
      </label>
      <textarea
        id={inputId}
        value={sql}
        onChange={(event) => setSql(event.target.value)}
        onKeyDown={onKeyDown}
        rows={3}
        spellCheck={false}
        autoCapitalize="off"
        autoCorrect="off"
        placeholder="Type any SQL statement"
        className="min-h-20 w-full resize-y rounded-chip border border-line bg-bg-0 px-3 py-2 font-mono text-sm leading-6 text-text placeholder:text-text-dim focus:border-sun-gold/60 focus:outline-none"
      />
      <div className="flex items-center gap-3">
        <p className="m-0 min-w-0 flex-1 text-sm text-text-dim">
          Reviewed like an agent proposal. Nothing runs without a signed approval.
        </p>
        <Button type="submit" size="sm" variant="primary" disabled={statement.length === 0 || busy} title={`${MOD_KEY}+Enter`}>
          {busy ? (
            <CircleNotch size={14} className="animate-spin" aria-hidden="true" />
          ) : (
            <PaperPlaneRight size={14} weight="fill" aria-hidden="true" />
          )}
          Submit
        </Button>
      </div>
      {error ? <ErrorState code={error.code} message={error.message} /> : null}
      {last ? (
        <p className="m-0 flex flex-wrap items-center gap-2 text-sm text-text-dim" role="status">
          <span>Eye of Helios decided</span>
          <Tag tone={PROPOSAL_STATUS_TONE[last.proposal.status] ?? "neutral"} appear>
            {last.report.decision}
          </Tag>
          <RiskChip score={last.report.risk.score} />
        </p>
      ) : null}
    </form>
  );
}
