import { Robot, UsersThree } from "@phosphor-icons/react";
import type { AgentSummary, GateAction } from "@contracts/schemas";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { EmptyState } from "@/components/EmptyState";
import { Pane, TwoPane } from "@/components/shell/TwoPane";
import { Tag, type TagTone } from "@/components/Tag";
import { formatNumber, formatTime } from "@/lib/format";
import { gateAgentsApi, useAgentsStore } from "@/lib/gateAgents";
import { cn } from "@/lib/utils";

const KIND_LABEL: Record<AgentSummary["agent"]["kind"], string> = {
  claude_code: "Claude Code hook",
  mcp: "MCP proxy",
  helios: "Built in",
};

const STATUS_TONE: Record<GateAction["status"], TagTone> = {
  allowed: "ok",
  approved: "ok",
  held: "gold",
  denied: "danger",
  blocked: "danger",
  expired: "neutral",
};

function Counts({ counts }: { counts: AgentSummary["counts"] }) {
  return (
    <p className="m-0 flex gap-3 font-mono text-xs tabular-nums text-text-dim">
      <span>Allowed {formatNumber(counts.allow)}</span>
      <span>Held {formatNumber(counts.hold)}</span>
      <span>Blocked {formatNumber(counts.block)}</span>
    </p>
  );
}

/** Plain-English label chips: what this session has read. */
function LabelChips({ labels }: { labels: AgentSummary["labels"] }) {
  if (labels.untrusted_in.length === 0 && labels.sensitive_in.length === 0) return null;
  return (
    <div className="mt-2 flex flex-wrap gap-2">
      {labels.untrusted_in.map((ref) => (
        <Tag key={`u:${ref}`} tone="ember">{`Read untrusted: ${ref}`}</Tag>
      ))}
      {labels.sensitive_in.map((ref) => (
        <Tag key={`s:${ref}`} tone="danger">{`Read secrets: ${ref}`}</Tag>
      ))}
    </div>
  );
}

function rowClass(active: boolean): string {
  return cn(
    "block w-full cursor-pointer rounded-card border p-3 text-left transition-colors",
    active ? "border-sun-gold/40 bg-sun-gold/10" : "border-line bg-bg-2/40 hover:bg-bg-2",
  );
}

function Actions({ sessionRef }: { sessionRef: string }) {
  const [actions, setActions] = useState<GateAction[] | null>(null);
  const [failed, setFailed] = useState(false);
  const count = useAgentsStore((s) => {
    const c = s.agents.find((a) => a.session_ref === sessionRef)?.counts;
    return c ? c.allow + c.hold + c.block : 0;
  });

  useEffect(() => {
    let live = true;
    gateAgentsApi
      .agentActions(sessionRef)
      .then((r) => {
        if (live) {
          setActions(r.actions);
          setFailed(false);
        }
      })
      .catch(() => {
        if (live) setFailed(true);
      });
    return () => {
      live = false;
    };
    // The counts change when the agent does something new: refetch then.
  }, [sessionRef, count]);

  if (failed) return <EmptyState icon={Robot} title="Could not load actions" className="m-4" />;
  if (actions === null) return <p className="m-4 text-sm text-text-dim">Loading…</p>;
  if (actions.length === 0) return <EmptyState icon={Robot} title="No actions yet" className="m-4" />;
  return (
    <ul className="m-0 list-none divide-y divide-line p-0" aria-label="Recent actions">
      {actions.map((a) => (
        <li key={a.verdict.action_id} className="flex items-center gap-3 px-4 py-3">
          <Tag tone={STATUS_TONE[a.status]}>{a.status}</Tag>
          <span className="min-w-0 flex-1 text-sm text-text">{a.verdict.summary}</span>
          <span className="shrink-0 font-mono text-xs text-text-dim">{formatTime(a.created_at)}</span>
        </li>
      ))}
    </ul>
  );
}

/**
 * Agents: every agent HeliOS is watching, what it has read, and what was
 * allowed, held or blocked. The built-in HeliOS agent opens the Agent screen.
 */
export function Agents() {
  const agents = useAgentsStore((s) => s.agents);
  const loaded = useAgentsStore((s) => s.loaded);
  const navigate = useNavigate();
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    void useAgentsStore.getState().load().catch(() => undefined);
  }, []);

  const external = agents.filter((a) => a.agent.kind !== "helios");
  const current = external.find((a) => a.session_ref === selected) ?? null;

  const left = (
    <Pane title="Connected agents" meta={loaded ? formatNumber(external.length) : undefined}>
      <div className="flex flex-col gap-2 p-3">
        <button type="button" className={rowClass(false)} onClick={() => navigate("/agent")}>
          <span className="font-display text-base font-medium text-text">HeliOS agent</span>
          <span className="ml-2 text-xs text-text-dim">{KIND_LABEL.helios}. Opens the Agent screen.</span>
        </button>
        {external.map((a) => (
          <button
            key={a.session_ref}
            type="button"
            className={rowClass(a.session_ref === selected)}
            aria-pressed={a.session_ref === selected}
            onClick={() => setSelected(a.session_ref)}
          >
            <span className="flex items-baseline gap-2">
              <span className="font-display text-base font-medium text-text">{a.agent.name}</span>
              <span className="text-xs text-text-dim">{KIND_LABEL[a.agent.kind]}</span>
              <span className="ml-auto font-mono text-xs text-text-dim">Last seen {formatTime(a.last_seen)}</span>
            </span>
            <span className="mt-1 block">
              <Counts counts={a.counts} />
            </span>
            <LabelChips labels={a.labels} />
          </button>
        ))}
        {loaded && external.length === 0 ? (
          <EmptyState
            icon={UsersThree}
            title="No agents connected yet"
            hint="Install the Claude Code hook or point an MCP client at the proxy."
          />
        ) : null}
      </div>
    </Pane>
  );

  const right = (
    <Pane
      title={current ? `${current.agent.name}: recent actions` : "Recent actions"}
      actions={
        current ? (
          <Link
            to={`/interceptor?session_ref=${encodeURIComponent(current.session_ref)}`}
            className="font-label text-xs font-semibold uppercase tracking-[0.1em] text-sun-gold no-underline"
          >
            Open in Interceptor
          </Link>
        ) : undefined
      }
    >
      {current ? (
        <Actions sessionRef={current.session_ref} />
      ) : (
        <EmptyState icon={Robot} title="Pick an agent" hint="Its latest actions show here." className="m-4" />
      )}
    </Pane>
  );

  return <TwoPane title="Agents" left={left} right={right} />;
}
