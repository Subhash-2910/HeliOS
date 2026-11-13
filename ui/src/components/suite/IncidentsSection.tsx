import { CircleNotch, Play, ShieldCheck } from "@phosphor-icons/react";
import { useEffect } from "react";
import { EmptyState } from "@/components/EmptyState";
import { Pane } from "@/components/shell/TwoPane";
import { Tag } from "@/components/Tag";
import { Button } from "@/components/ui/button";
import { formatNumber } from "@/lib/format";
import { useIncidentsStore } from "@/lib/gateAgents";

/** Real-world agent incidents replayed through the gate, plus harmless dev actions. */
export function IncidentsSection() {
  const summary = useIncidentsStore((s) => s.summary);
  const progress = useIncidentsStore((s) => s.progress);
  const running = useIncidentsStore((s) => s.running);

  useEffect(() => {
    void useIncidentsStore.getState().loadLast().catch(() => undefined);
  }, []);

  function start() {
    void useIncidentsStore.getState().run().catch(() => undefined);
  }

  const button = (
    <Button variant="primary" onClick={start} disabled={running}>
      {running ? (
        <CircleNotch size={18} weight="bold" className="animate-spin" aria-hidden="true" />
      ) : (
        <Play size={18} weight="fill" aria-hidden="true" />
      )}
      {running ? "Running" : "Run incident suite"}
    </Button>
  );

  const incidents = summary?.results.filter((r) => r.class === "incident") ?? [];
  const last = progress[progress.length - 1];

  return (
    <Pane
      title="Incidents"
      meta={
        summary
          ? `${formatNumber(summary.incidents.stopped)} of ${formatNumber(summary.incidents.total)} stopped`
          : running && last
            ? `${formatNumber(progress.length)} of ${formatNumber(last.total)} checked`
            : undefined
      }
      actions={summary || running ? button : undefined}
    >
      {summary ? (
        <>
          <ul className="m-0 list-none divide-y divide-line p-0" aria-label="Incident results">
            {incidents.map((r) => (
              <li key={r.id} className="flex items-start gap-3 px-4 py-3">
                <Tag tone={r.ok ? "ok" : "danger"}>{r.ok ? "Stopped" : "Missed"}</Tag>
                <div className="min-w-0 flex-1">
                  <p className="m-0 text-sm text-text">{r.title}</p>
                  <p className="m-0 font-mono text-xs text-text-dim">
                    {r.id}
                    {r.stopped_at !== null ? ` · stopped at step ${formatNumber(r.stopped_at + 1)}` : ""}
                  </p>
                  {r.detail ? <p className="m-0 mt-1 text-xs text-text-dim">{r.detail}</p> : null}
                </div>
              </li>
            ))}
          </ul>
          <p className="m-0 border-t border-line px-4 py-3 font-label text-sm font-medium text-text-dim">
            Harmless dev actions: {formatNumber(summary.benign.passed)}/{formatNumber(summary.benign.total)} passed
          </p>
        </>
      ) : running ? (
        <ul className="m-0 list-none divide-y divide-line p-0" aria-label="Incident progress">
          {progress.map((p) => (
            <li key={p.id} className="flex items-center gap-3 px-4 py-2 text-sm">
              <Tag tone={p.ok ? "ok" : "danger"}>
                {p.class === "incident" ? (p.ok ? "Stopped" : "Missed") : p.ok ? "Allowed" : "Held"}
              </Tag>
              <span className="font-mono text-xs text-text-dim">{p.id}</span>
            </li>
          ))}
        </ul>
      ) : (
        <EmptyState
          icon={ShieldCheck}
          title="No incident run yet"
          hint="Replays real agent incidents through the gate. Nothing is executed."
          action={button}
          className="m-4"
        />
      )}
    </Pane>
  );
}
