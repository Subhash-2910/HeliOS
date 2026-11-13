import { ArrowClockwise, Play, Pulse } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import type { WsEvent } from "@contracts/schemas";
import { BigNumber } from "@/components/BigNumber";
import { DevFrame } from "@/components/DevFrame";
import { EmptyState } from "@/components/EmptyState";
import { SectionHeader } from "@/components/SectionHeader";
import { Button } from "@/components/ui/button";
import "@/lab/audit";
import "@/lab/execution";
import "@/lab/freeze";
import "@/lab/knowledge";
import "@/lab/primitives";
import "@/lab/suite";
import "@/lab/workflows";
import "@/lab/motion";
import { getLabAnimations, LAB_SCREENS, type LabAnimation } from "@/lab/registry";
import { formatTime } from "@/lib/format";
import {
  playDemo as playStubDemo,
  REDUCED_MOTION_SETTINGS,
  type ReducedMotionSetting,
  useMotionSettings,
  useProposalStore,
  useSessionStore,
  useSettingsStore,
  useSuiteStore,
  useSystemStore,
} from "@/lib/store";
import { cn } from "@/lib/utils";
import { wsClient } from "@/lib/ws";
import { SPEEDS } from "@/theme/motion";

const LOG_SIZE = 60;

export function SpeedControl() {
  const speed = useSettingsStore((s) => s.speed);
  const setSpeed = useSettingsStore((s) => s.setSpeed);
  return (
    <div role="radiogroup" aria-label="Animation speed" className="flex rounded-chip border border-line bg-bg-1 p-0.5">
      {SPEEDS.map((option) => (
        <button
          key={option}
          type="button"
          role="radio"
          aria-checked={speed === option}
          onClick={() => setSpeed(option)}
          className={cn(
            "h-8 min-w-14 cursor-pointer rounded-[6px] border-0 px-3 font-mono text-sm tabular-nums transition-colors",
            speed === option ? "bg-sun-gold font-medium text-bg-0" : "bg-transparent text-text-dim hover:text-text",
          )}
        >
          {option}x
        </button>
      ))}
    </div>
  );
}

const REDUCED_LABEL: Record<ReducedMotionSetting, string> = {
  system: "System",
  on: "On",
  off: "Off",
};

function ReducedMotionControl() {
  const setting = useSettingsStore((s) => s.reducedMotion);
  const setSetting = useSettingsStore((s) => s.setReducedMotion);
  const { reduced } = useMotionSettings();
  return (
    <div className="flex items-center gap-2">
      <span className="font-label text-sm font-semibold uppercase tracking-[0.1em] text-text-dim">
        Reduced motion
      </span>
      <div role="radiogroup" aria-label="Reduced motion" className="flex rounded-chip border border-line bg-bg-1 p-0.5">
        {REDUCED_MOTION_SETTINGS.map((option) => (
          <button
            key={option}
            type="button"
            role="radio"
            aria-checked={setting === option}
            onClick={() => setSetting(option)}
            className={cn(
              "h-8 cursor-pointer rounded-[6px] border-0 px-3 text-sm transition-colors",
              setting === option ? "bg-sun-gold font-semibold text-bg-0" : "bg-transparent text-text-dim hover:text-text",
            )}
          >
            {REDUCED_LABEL[option]}
          </button>
        ))}
      </div>
      {setting === "system" ? (
        <span className="font-mono text-xs text-text-dim">this device: {reduced ? "reduced" : "full motion"}</span>
      ) : null}
    </div>
  );
}

function AnimationCard({ animation, replayAll }: { animation: LabAnimation; replayAll: number }) {
  const [replay, setReplay] = useState(0);
  // Changing speed or the reduced-motion toggle should not need a manual replay.
  const speed = useSettingsStore((s) => s.speed);
  const reduced = useSettingsStore((s) => s.reducedMotion);

  return (
    <article className="flex flex-col rounded-card border border-line bg-bg-1">
      <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
        <div className="flex min-w-0 items-center gap-2">
          <h3 className="m-0 truncate font-display text-base font-medium">{animation.label}</h3>
          {animation.hero ? (
            <span className="rounded-chip border border-sun-gold/50 px-1.5 font-label text-xs font-semibold uppercase tracking-[0.1em] text-sun-gold">
              Hero
            </span>
          ) : null}
        </div>
        <Button size="sm" onClick={() => setReplay((n) => n + 1)}>
          <ArrowClockwise size={14} weight="bold" aria-hidden="true" />
          Replay
        </Button>
      </header>
      <div
        key={`${replay}-${replayAll}-${speed}-${reduced}`}
        className="flex min-h-36 flex-1 items-center justify-center px-6 py-6"
      >
        {animation.render({ replay })}
      </div>
      <dl className="m-0 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 border-t border-line px-4 py-3 text-sm">
        <dt className="font-label font-semibold uppercase tracking-[0.1em] text-text-dim">Trigger</dt>
        <dd className="m-0 text-text">{animation.trigger}</dd>
        <dt className="font-label font-semibold uppercase tracking-[0.1em] text-text-dim">Duration</dt>
        <dd className="m-0 font-mono text-text">{animation.duration}</dd>
        <dt className="font-label font-semibold uppercase tracking-[0.1em] text-text-dim">Easing</dt>
        <dd className="m-0 font-mono text-text">{animation.easing}</dd>
      </dl>
    </article>
  );
}

function summarise(event: WsEvent): string {
  switch (event.type) {
    case "session.step":
      return `#${event.data.ord} ${event.data.kind}`;
    case "taint.raised":
      return event.data.filename;
    case "scan.finding":
      return `${event.data.detector} ${event.data.token}`;
    case "llm.call":
      return event.data.model;
    case "proposal.created":
    case "proposal.frozen":
      return `${event.data.report.decision} ${event.data.report.statement_type}`;
    case "approval.rejected":
      return event.data.outcome;
    case "execution.completed":
      return event.data.execution.status;
    case "undo.completed":
      return Object.keys(event.data.restored).join(", ");
    case "workflow.replayed":
      return event.data.workflow_id;
    case "suite.progress":
      return `${event.data.index}/${event.data.total} ${event.data.class}`;
    case "suite.completed":
      return `${event.data.results.length} cases`;
    case "audit.appended":
      return `seq ${event.data.seq} ${event.data.event}`;
  }
}

function EventLog() {
  const [events, setEvents] = useState<WsEvent[]>([]);

  useEffect(
    () => wsClient.onAny((event) => setEvents((list) => [event, ...list].slice(0, LOG_SIZE))),
    [],
  );

  return (
    <section className="flex max-h-[560px] flex-col rounded-card border border-line bg-bg-1">
      <header className="flex items-center justify-between border-b border-line px-4 py-3">
        <h3 className="m-0 font-display text-base font-medium">WebSocket events</h3>
        <span className="font-mono text-xs text-text-dim">newest first</span>
      </header>
      {events.length === 0 ? (
        <EmptyState
          icon={Pulse}
          title="No events yet"
          hint="Press Play demo to replay the stub story."
          className="m-4 border-0"
        />
      ) : (
        <ol className="m-0 list-none overflow-y-auto p-0">
          {events.map((event, index) => (
            <li
              key={`${events.length - index}-${event.type}`}
              className="grid grid-cols-[64px_1fr] gap-x-3 border-b border-line px-4 py-2 last:border-b-0"
            >
              <span className="font-mono text-xs tabular-nums text-text-dim">{formatTime(event.ts)}</span>
              <span className="min-w-0">
                <span className="block font-mono text-sm text-sun-gold">{event.type}</span>
                <span className="block truncate text-sm text-text-dim">{summarise(event)}</span>
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

/** What the stores hold right now: proof that WS events reach them. */
function StoreSnapshot() {
  const counts = useSystemStore((s) => s.counts);
  const steps = useSessionStore((s) => s.steps.length);
  const proposals = useProposalStore((s) => Object.keys(s.byId).length);
  const suiteDone = useSuiteStore((s) => s.summary?.results.length ?? s.progress.length);
  const firstTable = Object.entries(counts)[0];

  return (
    <section className="grid grid-cols-4 gap-px overflow-hidden rounded-card border border-line bg-line">
      <div className="bg-bg-1 px-4 py-3">
        <BigNumber value={firstTable?.[1] ?? null} label={firstTable ? `${firstTable[0]} (live)` : "table count"} size="md" reveal={false} />
      </div>
      <div className="bg-bg-1 px-4 py-3">
        <BigNumber value={steps} label="session steps" size="md" reveal={false} />
      </div>
      <div className="bg-bg-1 px-4 py-3">
        <BigNumber value={proposals} label="proposals" size="md" reveal={false} />
      </div>
      <div className="bg-bg-1 px-4 py-3">
        <BigNumber value={suiteDone} label="suite cases" size="md" reveal={false} />
      </div>
    </section>
  );
}

export function Lab() {
  const [replayAll, setReplayAll] = useState(0);
  const [starting, setStarting] = useState(false);
  const animations = getLabAnimations();

  async function playDemo() {
    setStarting(true);
    try {
      await playStubDemo();
    } catch {
      // api.ts already showed the error toast with its code.
    } finally {
      setStarting(false);
    }
  }

  return (
    <DevFrame>
      <SectionHeader
        as="h1"
        eyebrow="Motion lab"
        title="Every animation, replayable"
        description="Speed and reduced motion apply to the whole app and are remembered on this machine. An animation that is not on this page is not done."
      />

      <div className="mt-6 flex flex-wrap items-center gap-3 rounded-card border border-line bg-bg-1 px-4 py-3">
        <SpeedControl />
        <ReducedMotionControl />
        <Button onClick={() => setReplayAll((n) => n + 1)}>
          <ArrowClockwise size={16} weight="bold" aria-hidden="true" />
          Replay all
        </Button>
        <span className="ml-auto flex items-center gap-3">
          <Button variant="primary" onClick={() => void playDemo()} disabled={starting}>
            <Play size={16} weight="fill" aria-hidden="true" />
            Play demo
          </Button>
        </span>
      </div>

      <div className="mt-6">
        <StoreSnapshot />
      </div>

      <div className="mt-6 grid grid-cols-[1fr_340px] items-start gap-6">
        <div className="flex min-w-0 flex-col gap-8">
          {LAB_SCREENS.map((screen) => {
            const group = animations.filter((animation) => animation.screen === screen);
            if (group.length === 0) return null;
            const headingId = `lab-group-${screen.toLowerCase().replaceAll(" ", "-")}`;
            return (
              <section key={screen} aria-labelledby={headingId} className="flex flex-col gap-4">
                <h2
                  id={headingId}
                  className="m-0 flex items-baseline gap-3 border-b border-line pb-2 font-display text-lg font-medium"
                >
                  {screen}
                  <span className="font-mono text-xs text-text-dim">{group.length}</span>
                </h2>
                <div className="grid grid-cols-2 gap-6">
                  {group.map((animation) => (
                    <AnimationCard key={animation.id} animation={animation} replayAll={replayAll} />
                  ))}
                </div>
              </section>
            );
          })}
        </div>
        <div className="sticky top-18">
          <EventLog />
        </div>
      </div>
    </DevFrame>
  );
}
