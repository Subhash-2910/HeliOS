/**
 * Motion animations: the motion pass. Screen switch, list stagger and insert,
 * press and hover, chip pops, copy morph, status cross-fades and layout moves.
 * Every card replays on the real component with live data where there is any;
 * the rest use synthetic labels, never a demo number.
 */
import { GridFour } from "@phosphor-icons/react";
import { motion } from "framer-motion";
import { useEffect, useState } from "react";
import type { ProposalStatus } from "@contracts/schemas";
import { AuditTable, CopyMorphIcon } from "@/components/audit/AuditTable";
import { ExecutionRow } from "@/components/audit/ExecutionRow";
import { StepStream } from "@/components/agent/StepStream";
import { ChainVerifiedChip, type ChainState } from "@/components/ChainVerifiedChip";
import { RejectionBanner } from "@/components/execution/RejectionBanner";
import { FreezeOverlay } from "@/components/freeze/FreezeOverlay";
import { HoldToSignButton, type SignOutcome } from "@/components/freeze/HoldToSignButton";
import { RiskBreakdownBars } from "@/components/freeze/RiskBreakdownBars";
import { ModeChip } from "@/components/ModeChip";
import { layoutTransition } from "@/components/motion/list";
import { ScreenTransition } from "@/components/motion/ScreenTransition";
import { type PlainColumn, PlainTable } from "@/components/PlainTable";
import { RiskChip } from "@/components/RiskChip";
import { CommandPalette } from "@/components/shell/CommandPalette";
import { DockBadge } from "@/components/shell/Dock";
import { WsStatusIndicator } from "@/components/shell/WsStatus";
import { Tag } from "@/components/Tag";
import { Button } from "@/components/ui/button";
import { MiniStage } from "@/lab/freeze";
import { registerLabAnimation } from "@/lab/registry";
import { PROPOSAL_STATUS_TONE } from "@/lib/status";
import { useAuditStore, useDocsStore, useFrozenPair, useMotionSettings, useProposalStore, useSessionStore } from "@/lib/store";
import type { WsStatus } from "@/lib/ws";
import {
  CHIP_POP_FROM,
  DURATION,
  EASE_CSS,
  LIST_SLIDE_PX,
  LIST_STAGGER_CAP,
  ms,
  PRESS_SCALE,
  REJECT_AT,
  SCREEN_SLIDE_PX,
  SPRING,
} from "@/theme/motion";

/** One beat between the steps of a card's little story. */
const BEAT = DURATION.numberReveal;

const noop = () => undefined;

/** Counts 0, 1, ... `last`, one step every `every` ms (at the lab speed). Restarts on remount. */
function useSteps(last: number, every: number = BEAT): number {
  const [step, setStep] = useState(0);
  useEffect(() => {
    if (step >= last) return;
    const timer = window.setTimeout(() => setStep((n) => n + 1), ms(every));
    return () => window.clearTimeout(timer);
  }, [step, last, every]);
  return Math.min(step, last);
}

function Needs({ what }: { what: string }) {
  return <p className="m-0 text-sm text-text-dim">{what}</p>;
}

const SWAP_TIMING = `${DURATION.colourShift} ms cross-fade; pop spring ${SPRING.chipPop.stiffness} / ${SPRING.chipPop.damping} from ${CHIP_POP_FROM}`;
const LIST_TIMING = `${DURATION.listIn} ms per row, ${DURATION.listStagger} ms stagger (first ${LIST_STAGGER_CAP} rows), ${LIST_SLIDE_PX} px slide`;

// ---------------------------------------------------------------------------
// Shell
// ---------------------------------------------------------------------------

const SCREENS = ["Knowledge", "Agent"] as const;

function ScreenSwitchDemo() {
  const step = useSteps(1);
  const screen = SCREENS[step] ?? SCREENS[0];
  return (
    <div className="h-28 w-full overflow-hidden rounded-card border border-line bg-bg-0 p-2">
      <ScreenTransition screenKey={screen}>
        <div className="grid h-full grid-cols-[5fr_7fr] gap-2">
          <div className="rounded-chip border border-line bg-bg-1 px-3 py-2 font-label text-sm font-semibold uppercase tracking-[0.1em] text-text-dim">
            {screen}
          </div>
          <div className="rounded-chip border border-line bg-bg-1" />
        </div>
      </ScreenTransition>
    </div>
  );
}

registerLabAnimation({
  id: "u8-screen-switch",
  screen: "Shell",
  label: "Screen switch",
  trigger: "Dock link, command palette or URL change (route path)",
  duration: `out ${DURATION.screenOut} ms fade, then in ${DURATION.base} ms fade + ${SCREEN_SLIDE_PX} px slide`,
  easing: `linear out, ease-out in ${EASE_CSS.out}`,
  render: () => <ScreenSwitchDemo />,
});

const WS_STORY: WsStatus[] = ["connecting", "open", "reconnecting", "open"];

function WsStatusDemo() {
  const step = useSteps(WS_STORY.length - 1);
  return (
    <span className="font-mono text-xs text-text-dim">
      <WsStatusIndicator status={WS_STORY[step] ?? "idle"} />
    </span>
  );
}

registerLabAnimation({
  id: "u8-ws-status",
  screen: "Shell",
  label: "Live updates status",
  trigger: "WebSocket status change (footer)",
  duration: `${DURATION.colourShift} ms cross-fade of dot and label`,
  easing: `ease-out ${EASE_CSS.out}`,
  render: () => <WsStatusDemo />,
});

const BADGE_STORY = [0, 1, 2, 0];

function DockBadgeDemo() {
  const step = useSteps(BADGE_STORY.length - 1);
  return (
    <span className="relative flex text-text-dim">
      <GridFour size={28} weight="duotone" aria-hidden="true" />
      <DockBadge count={BADGE_STORY[step] ?? 0} />
    </span>
  );
}

registerLabAnimation({
  id: "u8-dock-badge",
  screen: "Shell",
  label: "Dock badge in, change, out",
  trigger: "Frozen proposal count changes (Interceptor icon)",
  duration: SWAP_TIMING,
  easing: "spring scale, ease-out fade",
  render: () => <DockBadgeDemo />,
});

function PaletteDemo() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button onClick={() => setOpen(true)}>Open the command palette</Button>
      <CommandPalette open={open} onClose={() => setOpen(false)} />
    </>
  );
}

registerLabAnimation({
  id: "u8-dialog",
  screen: "Shell",
  label: "Command palette opens",
  trigger: "Ctrl/Cmd K, or the search button in the top bar",
  duration: `${DURATION.dialogIn} ms backdrop fade, panel from 0.98`,
  easing: `ease-out ${EASE_CSS.out}`,
  render: () => <PaletteDemo />,
});

// ---------------------------------------------------------------------------
// Everywhere
// ---------------------------------------------------------------------------

registerLabAnimation({
  id: "u8-press-hover",
  screen: "Everywhere",
  label: "Press and hover",
  trigger: "Hover and press each button (primary lifts with the brand glow)",
  duration: `press ${DURATION.press} ms to ${PRESS_SCALE}; hover ${DURATION.hover} ms glow + 1 px lift`,
  easing: `ease-out ${EASE_CSS.out}`,
  render: () => (
    <div className="flex flex-wrap items-center gap-3">
      <Button variant="primary">Primary</Button>
      <Button>Secondary</Button>
      <Button variant="ghost">Ghost</Button>
      <Button variant="danger">Danger</Button>
    </div>
  ),
});

const CHIP_STATUSES: ProposalStatus[] = ["frozen", "approved", "executed"];
const MODES = ["replay", "live"] as const;
const CHAIN: ChainState[] = ["checking", "verified"];

function ChipPopDemo() {
  const step = useSteps(CHIP_STATUSES.length - 1);
  const status = CHIP_STATUSES[step] ?? "frozen";
  return (
    <div className="flex flex-wrap items-center gap-3">
      <Tag tone={PROPOSAL_STATUS_TONE[status] ?? "neutral"} appear>
        {status}
      </Tag>
      <ModeChip mode={MODES[Math.min(step, MODES.length - 1)] ?? null} />
      <ChainVerifiedChip state={CHAIN[Math.min(step, CHAIN.length - 1)] ?? "unknown"} />
    </div>
  );
}

registerLabAnimation({
  id: "u8-chip-pop",
  screen: "Everywhere",
  label: "Chips pop",
  trigger: "A chip appears (appear) or gets a new value: status, mode, chain state, risk score",
  duration: SWAP_TIMING,
  easing: "spring scale, ease-out fade",
  render: () => <ChipPopDemo />,
});

interface DemoRow {
  id: string;
  event: string;
}

const DEMO_ROWS: DemoRow[] = [
  { id: "r2", event: "proposal.created" },
  { id: "r3", event: "proposal.frozen" },
  { id: "r4", event: "approval.accepted" },
  { id: "r5", event: "execution.committed" },
];
const NEW_ROW: DemoRow = { id: "r1", event: "undo.committed" };
const DEMO_COLUMNS: PlainColumn<DemoRow>[] = [{ id: "event", header: "Event (synthetic)", mono: true, cell: (r) => r.event }];

function TableRowsDemo() {
  const step = useSteps(1, BEAT * 2);
  const rows = step === 0 ? DEMO_ROWS : [NEW_ROW, ...DEMO_ROWS];
  return (
    <div className="w-full rounded-card border border-line bg-bg-1">
      <PlainTable caption="Synthetic rows" columns={DEMO_COLUMNS} rows={rows} rowKey={(r) => r.id} motionRows="layout" />
    </div>
  );
}

registerLabAnimation({
  id: "u8-list-rows",
  screen: "Everywhere",
  label: "List stagger, insert and shift",
  trigger: "A list first shows; then a row arrives over the WebSocket",
  duration: `${LIST_TIMING}; rows below shift ${DURATION.layout} ms (layout)`,
  easing: `ease-out ${EASE_CSS.out}`,
  render: () => <TableRowsDemo />,
});

// ---------------------------------------------------------------------------
// Knowledge
// ---------------------------------------------------------------------------

function DocsDemo() {
  const docs = useDocsStore((s) => s.docs);
  if (docs.length === 0) return <Needs what="Drop a file on /knowledge first: this replays the live documents list." />;
  return (
    <div className="w-full rounded-card border border-line bg-bg-1">
      <PlainTable
        caption="Documents (live)"
        columns={[
          { id: "file", header: "File", mono: true, cell: (d) => d.filename },
          { id: "trust", header: "Trust", width: "120px", cell: (d) => <Tag tone={d.trust === "untrusted" ? "ember" : "neutral"}>{d.trust}</Tag> },
        ]}
        rows={docs.slice(0, 6)}
        rowKey={(d) => d.id}
        motionRows="layout"
      />
    </div>
  );
}

registerLabAnimation({
  id: "u8-docs-list",
  screen: "Knowledge",
  label: "Documents list",
  trigger: "Knowledge opens; an upload adds a row",
  duration: LIST_TIMING,
  easing: `ease-out ${EASE_CSS.out}`,
  render: () => <DocsDemo />,
});

// ---------------------------------------------------------------------------
// Agent
// ---------------------------------------------------------------------------

/** Steps there at first show (they stagger in); the rest arrive one by one. */
const FIRST_STEPS = 3;

function StepStreamDemo() {
  const steps = useSessionStore((s) => s.steps);
  const more = Math.max(0, steps.length - FIRST_STEPS);
  const step = useSteps(more, DURATION.base * 2);
  if (steps.length === 0) return <Needs what="Run the prompt on /agent, or press Play demo: this replays its steps." />;
  return (
    <div className="flex h-72 w-full flex-col overflow-hidden rounded-card border border-line bg-bg-1">
      <StepStream steps={steps.slice(0, Math.min(steps.length, FIRST_STEPS + step))} className="flex-1" />
    </div>
  );
}

registerLabAnimation({
  id: "u8-step-stream",
  screen: "Agent",
  label: "Step stream",
  trigger: "session.step, one row per event",
  duration: `${LIST_TIMING}; a growing row shifts the rest ${DURATION.layout} ms`,
  easing: `ease-out ${EASE_CSS.out}`,
  render: () => <StepStreamDemo />,
});

// ---------------------------------------------------------------------------
// Freeze overlay
// ---------------------------------------------------------------------------

function RiskBarsDemo() {
  const { original, alternative } = useFrozenPair();
  const step = useSteps(1, BEAT * 2);
  if (!original) return <Needs what="Press Play demo first: this replays on the live proposal." />;
  const record = step === 1 && alternative ? alternative : original;
  return <RiskBreakdownBars risk={record.report.risk} className="w-full gap-y-3" />;
}

registerLabAnimation({
  id: "u8-risk-bars",
  screen: "Freeze overlay",
  label: "Risk breakdown resize",
  trigger: "Freeze opens; Use safer query (new score)",
  duration: `scaleX ${DURATION.dial} ms, ${DURATION.chipStagger} ms stagger; band colour ${DURATION.colourShift} ms cross-fade`,
  easing: `ease-out ${EASE_CSS.out}`,
  render: () => <RiskBarsDemo />,
});

function SignRejectedDemo() {
  const [outcome, setOutcome] = useState<SignOutcome | null>(null);
  return (
    <div className="flex flex-col items-center gap-2">
      <HoldToSignButton hold={false} outcome={outcome} onConfirm={() => setOutcome("rejected")} />
      <span className="text-xs text-text-dim">Click: it confirms, then plays as if the API refused it.</span>
    </div>
  );
}

registerLabAnimation({
  id: "u8-sign-rejected",
  screen: "Freeze overlay",
  label: "Signed -> rejected",
  trigger: "approval.rejected after Approve + sign",
  duration: `label ${DURATION.signResolve} ms cross-fade; fill violet -> danger ${DURATION.colourShift} ms from ${REJECT_AT.colour} ms (after slide, shake, stamp)`,
  easing: `ease-out ${EASE_CSS.out}`,
  hero: true,
  render: () => <SignRejectedDemo />,
});

function BannerExitDemo() {
  const { original, alternative } = useFrozenPair();
  const rejection = useProposalStore((s) => s.lastRejection);
  const step = useSteps(1, REJECT_AT.focus + BEAT * 2);
  if (!original || !rejection) {
    return <Needs what="Press Play demo first: this replays the last rejection on the live proposal." />;
  }
  return (
    <MiniStage>
      <FreezeOverlay
        record={original}
        alternative={alternative}
        intro={false}
        mode={null}
        taintRef={null}
        onKill={noop}
        onUseSafer={noop}
        onApprove={noop}
        {...(step === 0
          ? {
              banner: (
                <RejectionBanner
                  rejection={rejection}
                  table={original.report.target_table}
                  autoFocus={false}
                  onRepreview={noop}
                />
              ),
            }
          : {})}
      />
    </MiniStage>
  );
}

registerLabAnimation({
  id: "u8-banner-exit",
  screen: "Freeze overlay",
  label: "Rejection banner leaves",
  trigger: "Re-run preview clears the rejection",
  duration: `${DURATION.exit} ms fade out`,
  easing: "ease-out",
  render: () => <BannerExitDemo />,
});

// ---------------------------------------------------------------------------
// Interceptor
// ---------------------------------------------------------------------------

function StatusTagDemo() {
  const { original, alternative } = useFrozenPair();
  const step = useSteps(CHIP_STATUSES.length - 1);
  const status = CHIP_STATUSES[step] ?? "frozen";
  const record = step > 0 && alternative ? alternative : original;
  return (
    <div className="flex items-center gap-3">
      <Tag tone={PROPOSAL_STATUS_TONE[status] ?? "neutral"}>{status}</Tag>
      {record ? <RiskChip score={record.report.risk.score} /> : null}
    </div>
  );
}

registerLabAnimation({
  id: "u8-status-tag",
  screen: "Interceptor",
  label: "Proposal status changes",
  trigger: "proposal status frozen -> approved -> executed (tables, judge console, step results)",
  duration: SWAP_TIMING,
  easing: "spring scale, ease-out fade",
  render: () => <StatusTagDemo />,
});

/** Same layout move as the Interceptor report when the banner or the result appears above it. */
function DetailShiftDemo() {
  const { reduced } = useMotionSettings();
  const step = useSteps(1);
  return (
    <div className="flex w-full flex-col gap-3 overflow-hidden rounded-card border border-line bg-bg-1 p-3">
      {step === 1 ? (
        <motion.div
          className="rounded-chip border border-ok/40 bg-ok/5 px-3 py-4 text-sm text-text-dim"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
        >
          Execution result (synthetic)
        </motion.div>
      ) : null}
      <motion.div
        className="flex flex-col gap-2"
        {...(reduced ? {} : { layout: "position" as const, transition: { layout: layoutTransition() } })}
      >
        <div className="h-3 w-2/3 rounded-full bg-line" />
        <div className="h-3 w-1/2 rounded-full bg-line" />
      </motion.div>
    </div>
  );
}

registerLabAnimation({
  id: "u8-detail-shift",
  screen: "Interceptor",
  label: "Report slides down",
  trigger: "execution.completed or approval.rejected on the selected proposal",
  duration: `${DURATION.layout} ms layout (position only); the new card fades in ${DURATION.colourShift} ms`,
  easing: `ease-out ${EASE_CSS.out}`,
  render: () => <DetailShiftDemo />,
});

// ---------------------------------------------------------------------------
// Audit
// ---------------------------------------------------------------------------

const AUDIT_ROWS = 6;

function AuditRowsDemo() {
  const entries = useAuditStore((s) => s.entries);
  const step = useSteps(1, BEAT * 2);
  useEffect(() => {
    const audit = useAuditStore.getState();
    if (audit.entries.length === 0) void audit.load().catch(() => undefined);
  }, []);
  if (entries.length < 2) return <Needs what="This replays on the live audit log. Is the API up?" />;
  // Starts without the newest entry, then it arrives at the top.
  const rows = step === 0 ? entries.slice(1, AUDIT_ROWS + 1) : entries.slice(0, AUDIT_ROWS + 1);
  return (
    <div className="w-full overflow-hidden rounded-card border border-line bg-bg-1">
      <AuditTable entries={rows} />
    </div>
  );
}

registerLabAnimation({
  id: "u8-audit-rows",
  screen: "Audit",
  label: "Audit rows",
  trigger: "Audit opens; audit.appended reloads the newest page",
  duration: `${LIST_TIMING}; no per-row layout (a page of rows)`,
  easing: `ease-out ${EASE_CSS.out}`,
  render: () => <AuditRowsDemo />,
});

function ExecutionRowDemo() {
  const execution = useProposalStore((s) => (s.lastExecutionId ? (s.executions[s.lastExecutionId] ?? null) : null));
  const step = useSteps(1, BEAT * 2);
  if (!execution) return <Needs what="Press Play demo first: this replays on the last execution." />;
  return (
    <ul className="m-0 w-full list-none rounded-card border border-line bg-bg-1 p-0">
      <ExecutionRow
        execution={{
          id: execution.id,
          proposalId: execution.proposal_id,
          sessionId: null,
          rows: execution.rows_affected ?? {},
          undone: step === 1,
          ts: execution.created_at,
        }}
        onUndo={noop}
      />
    </ul>
  );
}

registerLabAnimation({
  id: "u8-execution-row",
  screen: "Audit",
  label: "Executed -> undone",
  trigger: "Undo on an execution row, or undo.completed",
  duration: `${SWAP_TIMING}; row flash ${DURATION.undoFlash} ms`,
  easing: "spring scale, ease-out fade",
  render: () => <ExecutionRowDemo />,
});

function CopyMorphDemo() {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    const on = window.setTimeout(() => setCopied(true), ms(BEAT));
    const off = window.setTimeout(() => setCopied(false), ms(BEAT + DURATION.copiedHold));
    return () => {
      window.clearTimeout(on);
      window.clearTimeout(off);
    };
  }, []);
  return (
    <span className="inline-flex items-center gap-2 font-mono text-xs text-text-dim">
      <span className="relative inline-flex size-6 items-center justify-center rounded-chip">
        <CopyMorphIcon copied={copied} />
      </span>
      copy hash
    </span>
  );
}

registerLabAnimation({
  id: "u8-copy-morph",
  screen: "Audit",
  label: "Copy morphs to a check",
  trigger: "Copy full hash on an audit row",
  duration: `${DURATION.copyMorph} ms morph each way; check held ${DURATION.copiedHold} ms`,
  easing: "spring scale, ease-out fade",
  render: () => <CopyMorphDemo />,
});
