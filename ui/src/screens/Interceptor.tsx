import { ArrowLeft, Eye } from "@phosphor-icons/react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { GateDetail } from "@/components/interceptor/GateDetail";
import {
  FeedList,
  FilterBar,
  type GateFilters,
  matchesFilters,
  NO_FILTERS,
  ReviewQueue,
} from "@/components/interceptor/GateFeed";
import { SqlConsole } from "@/components/interceptor/SqlConsole";
import { Pane } from "@/components/shell/TwoPane";
import { Button } from "@/components/ui/button";
import { formatNumber, formatTime } from "@/lib/format";
import { initGateFeed, isWaiting, sortedActions, useGateStore } from "@/lib/gate";
import { useProposalStore } from "@/lib/store";
import { cn } from "@/lib/utils";

type View = "actions" | "sql";

/** Jumps to the newest held action. */
const HOLD_HOTKEY = "h";

function ViewSwitch({ view, onChange }: { view: View; onChange: (view: View) => void }) {
  const options: { id: View; label: string }[] = [
    { id: "actions", label: "Agent actions" },
    { id: "sql", label: "SQL console" },
  ];
  return (
    <div role="tablist" aria-label="Interceptor view" className="flex overflow-hidden rounded-chip border border-line">
      {options.map((option) => (
        <button
          key={option.id}
          type="button"
          role="tab"
          aria-selected={view === option.id}
          onClick={() => onChange(option.id)}
          className={cn(
            "h-7 cursor-pointer whitespace-nowrap px-2.5 font-label text-xs font-semibold uppercase tracking-[0.08em]",
            view === option.id ? "bg-sun-gold/15 text-sun-gold" : "bg-transparent text-text-dim hover:text-text",
          )}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

function isTyping(target: EventTarget | null): boolean {
  return (
    target instanceof HTMLElement &&
    (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName))
  );
}

/** The live feed of everything the connected agents try to do, with the review queue on top. */
function GateView({ switcher, sessionRef, onClearSession }: {
  switcher: React.ReactNode;
  /** From the Agents tab: only this agent session's actions. */
  sessionRef: string | null;
  onClearSession: () => void;
}) {
  const byId = useGateStore((s) => s.byId);
  const status = useGateStore((s) => s.status);
  const error = useGateStore((s) => s.error);
  const load = useGateStore((s) => s.load);
  const overlayOpen = useProposalStore((s) => s.overlayId !== null);
  const [filters, setFilters] = useState<GateFilters>(NO_FILTERS);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  // Narrow layout only: the detail pane takes the place of the feed until "Back".
  const [detailOpen, setDetailOpen] = useState(false);

  useEffect(() => {
    initGateFeed();
  }, []);

  const all = useMemo(
    () => sortedActions(byId).filter((a) => sessionRef === null || a.request.session_ref === sessionRef),
    [byId, sessionRef],
  );
  const agents = useMemo(() => [...new Set(all.map((a) => a.request.agent.name))].sort(), [all]);
  const shown = useMemo(() => all.filter((a) => matchesFilters(a, filters)), [all, filters]);
  // The queue ignores the decision and category filters: a hold must never be filtered out of sight.
  const held = useMemo(
    () => all.filter((a) => isWaiting(a) && (filters.agent === null || a.request.agent.name === filters.agent)),
    [all, filters.agent],
  );
  const newestHeldId = held[0]?.verdict.action_id ?? null;
  const selected = (selectedId ? byId[selectedId] : undefined) ?? held[0] ?? shown[0] ?? null;

  const select = useCallback((id: string) => {
    setSelectedId(id);
    setDetailOpen(true);
  }, []);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key.toLowerCase() !== HOLD_HOTKEY || event.ctrlKey || event.metaKey || event.altKey) return;
      if (event.repeat || overlayOpen || isTyping(event.target) || newestHeldId === null) return;
      event.preventDefault();
      setSelectedId(newestHeldId);
      setDetailOpen(false);
      // After the render that brings the queue back in the narrow layout.
      requestAnimationFrame(() => {
        const card = document.querySelector<HTMLElement>(`[data-testid="gate-hold"][data-action-id="${CSS.escape(newestHeldId)}"]`);
        card?.scrollIntoView({ block: "nearest" });
        card?.querySelector<HTMLElement>("[data-gate-buttons] button")?.focus();
      });
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [newestHeldId, overlayOpen]);

  const filtered = filters.agent !== null || filters.decision !== null || filters.category !== null;

  return (
    <div className="grid h-full min-h-0 grid-cols-1 grid-rows-[minmax(0,1fr)] gap-3 @3xl:grid-cols-[5fr_7fr]">
      <h1 className="sr-only">Interceptor</h1>
      <div className={cn("min-h-0 min-w-0 grid-rows-[minmax(0,1fr)] @3xl:grid", detailOpen ? "hidden" : "grid")}>
        <Pane
          title="Live feed"
          meta={formatNumber(shown.length)}
          actions={switcher}
          bodyClassName="flex flex-col overflow-hidden"
        >
          <ReviewQueue
            held={held}
            selectedId={selected?.verdict.action_id ?? null}
            onSelect={select}
            hotkey={HOLD_HOTKEY.toUpperCase()}
          />
          {sessionRef !== null ? (
            <div className="flex shrink-0 items-center gap-2 border-b border-line px-3 py-1.5 text-xs text-text-dim">
              <span className="min-w-0 truncate">
                One session: <span className="font-mono">{sessionRef}</span>
              </span>
              <button type="button" className="ml-auto shrink-0 underline underline-offset-2" onClick={onClearSession}>
                Show all
              </button>
            </div>
          ) : null}
          <FilterBar agents={agents} filters={filters} onChange={setFilters} />
          <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden">
            {status === "error" && error ? (
              <ErrorState code={error.code} message={error.message} onRetry={() => void load()} className="m-3" />
            ) : null}
            {shown.length > 0 ? (
              <FeedList actions={shown} selectedId={selected?.verdict.action_id ?? null} onSelect={select} />
            ) : status === "error" ? null : (
              <EmptyState
                icon={Eye}
                title={filtered ? "Nothing matches these filters" : status === "ready" ? "Nothing intercepted yet" : "Loading the feed"}
                hint={
                  filtered ? (
                    <Button size="sm" variant="ghost" onClick={() => setFilters(NO_FILTERS)}>
                      Clear filters
                    </Button>
                  ) : (
                    "Every file, shell, network, MCP and SQL action of a connected agent shows up here as it happens."
                  )
                }
                className="m-3"
              />
            )}
          </div>
        </Pane>
      </div>
      <div className={cn("min-h-0 min-w-0 grid-rows-[minmax(0,1fr)] @3xl:grid", detailOpen ? "grid" : "hidden")}>
        <Pane
          title="What it would do"
          meta={selected ? formatTime(selected.created_at) : undefined}
          actions={
            <Button size="sm" variant="ghost" className="@3xl:hidden" onClick={() => setDetailOpen(false)}>
              <ArrowLeft size={14} weight="bold" aria-hidden="true" />
              Back to feed
            </Button>
          }
        >
          {selected ? (
            <GateDetail key={selected.verdict.action_id} action={selected} />
          ) : (
            <EmptyState icon={Eye} title="No action selected" className="m-4" />
          )}
        </Pane>
      </div>
    </div>
  );
}

/**
 * Interceptor: what every connected agent is trying to do, live, with the
 * actions that need a person pinned on top. The SQL console (type any SQL,
 * see the Eye of Helios report) is the second view.
 */
export function Interceptor() {
  const [params, setParams] = useSearchParams();
  const view: View = params.get("view") === "sql" ? "sql" : "actions";
  const sessionRef = params.get("session_ref");
  const switcher = (
    <ViewSwitch
      view={view}
      onChange={(next) => setParams(next === "sql" ? { view: "sql" } : {}, { replace: true })}
    />
  );

  return (
    <div className="@container h-full min-h-0">
      {view === "sql" ? <SqlConsole actions={switcher} /> : <GateView switcher={switcher} sessionRef={sessionRef} onClearSession={() => setParams({}, { replace: true })} />}
    </div>
  );
}
