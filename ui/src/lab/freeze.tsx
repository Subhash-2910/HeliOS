/** the freeze choreography, the safer-query transition, press-and-hold, the taint chain. */
import { type ReactNode, useEffect, useState } from "react";
import { TaintChain } from "@/components/agent/TaintChain";
import { FreezeOverlay } from "@/components/freeze/FreezeOverlay";
import { HoldToSignButton, type SignOutcome } from "@/components/freeze/HoldToSignButton";
import { SigningSummary } from "@/components/freeze/SigningSummary";
import { signPending } from "@/lib/keys";
import { FREEZE_AT } from "@/components/freeze/model";
import { registerLabAnimation } from "@/lab/registry";
import { type ProposalRecord, useFrozenPair, useSessionStore, useSystemStore } from "@/lib/store";
import { DURATION, ms, REJECT_AT, SPRING } from "@/theme/motion";

/** The overlay is laid out for 1280x720; the cards show it at this scale. */
const STAGE = { width: 1280, height: 720, scale: 0.27 } as const;

function NeedsDemo() {
  return <p className="m-0 text-sm text-text-dim">Press Play demo first: this replays on the live proposal.</p>;
}

export function MiniStage({ children }: { children: ReactNode }) {
  return (
    <div
      className="relative overflow-hidden rounded-chip border border-line bg-bg-0"
      style={{ width: STAGE.width * STAGE.scale, height: STAGE.height * STAGE.scale }}
    >
      <div
        className="absolute left-0 top-0 origin-top-left"
        style={{ width: STAGE.width, height: STAGE.height, transform: `scale(${STAGE.scale})` }}
      >
        {children}
      </div>
    </div>
  );
}

function useOverlayContext() {
  const taintRef = useSessionStore((s) => s.taint[0]?.source_ref ?? null);
  const sessionMode = useSessionStore((s) => s.session?.mode ?? null);
  const healthMode = useSystemStore((s) => s.health?.mode ?? null);
  return { taintRef, mode: sessionMode ?? healthMode };
}

const noop = () => undefined;

function FreezeMini() {
  const { original, alternative } = useFrozenPair();
  const context = useOverlayContext();
  if (!original) return <NeedsDemo />;
  return (
    <MiniStage>
      <FreezeOverlay record={original} alternative={alternative} {...context} onKill={noop} onUseSafer={noop} onApprove={noop} />
    </MiniStage>
  );
}

/** Starts on the frozen original with no entrance, then swaps to the safer query. */
function SaferMini() {
  const { original, alternative } = useFrozenPair();
  const context = useOverlayContext();
  const [record, setRecord] = useState<ProposalRecord | null>(original);

  useEffect(() => {
    setRecord(original);
    if (!alternative) return;
    const timer = window.setTimeout(() => setRecord(alternative), ms(DURATION.numberReveal));
    return () => window.clearTimeout(timer);
  }, [original, alternative]);

  if (!original || !record) return <NeedsDemo />;
  if (!alternative) return <p className="m-0 text-sm text-text-dim">No safer alternative loaded yet. Open the Freeze overlay page once.</p>;
  return (
    <MiniStage>
      <FreezeOverlay record={record} alternative={alternative} intro={false} {...context} onKill={noop} onUseSafer={noop} onApprove={noop} />
    </MiniStage>
  );
}

function TaintChainDemo() {
  const taint = useSessionStore((s) => s.taint);
  const sessionId = useSessionStore((s) => s.session?.id ?? null);
  const { original } = useFrozenPair();
  if (taint.length === 0) return <NeedsDemo />;
  return <TaintChain taint={taint} sessionId={sessionId} proposal={original} />;
}

registerLabAnimation({
  id: "u3-freeze",
  screen: "Freeze overlay",
  label: "Freeze",
  trigger: "proposal.frozen (full size on the Freeze overlay page)",
  duration: `dim ${DURATION.dim} ms; ring 2 x ${DURATION.ringPulse} ms from ${FREEZE_AT.ring}; stamp ${DURATION.stamp} ms at ${FREEZE_AT.stamp}; numbers ${DURATION.numberReveal} ms and dial ${DURATION.dial} ms at ${FREEZE_AT.numbers}; chips at ${FREEZE_AT.chips}; beam at ${FREEZE_AT.beam}`,
  easing: `spring ${SPRING.freeze.stiffness} / ${SPRING.freeze.damping}, then ease-out`,
  hero: true,
  render: () => <FreezeMini />,
});

registerLabAnimation({
  id: "u3-safer",
  screen: "Freeze overlay",
  label: "Safer-query transition",
  trigger: "Use safer query (POST /alternative)",
  duration: `numbers ${DURATION.numberReveal} ms, dial and bars ${DURATION.dial} ms, colour ${DURATION.colourShift} ms (border, glow, wash and bars cross-fade); FROZEN -> decision chip and the strip swap ${DURATION.colourShift} ms, strip slides ${DURATION.layout} ms`,
  easing: "ease-out",
  hero: true,
  render: () => <SaferMini />,
});

registerLabAnimation({
  id: "u3-hold-to-sign",
  screen: "Freeze overlay",
  label: "Press and hold to sign",
  trigger: "Approve + sign on a frozen original (single click on the safer query)",
  duration: `hold ${DURATION.signHold} ms, drain ${DURATION.signDrain} ms, shimmer ${DURATION.shimmer} ms`,
  easing: "linear fill, ease-in-out shimmer",
  hero: true,
  render: () => (
    <div className="flex flex-col items-center gap-3">
      <HoldToSignButton hold onConfirm={noop} />
      <HoldToSignButton hold={false} onConfirm={noop} />
    </div>
  ),
});

/**
 * Signs the live proposal's action hash with this browser's key, locally:
 * nothing is sent, so nothing is approved. The signature shown is real.
 */
function SignReveal() {
  const { original, alternative } = useFrozenPair();
  const pending = (alternative ?? original)?.pending ?? null;
  const report = (alternative ?? original)?.report ?? null;
  const [outcome, setOutcome] = useState<SignOutcome | null>(null);
  const [signature, setSignature] = useState<string | null>(null);

  if (!pending || !report) {
    return <p className="m-0 text-sm text-text-dim">Run the agent prompt on /agent first: this signs the live proposal's hash. Nothing is sent.</p>;
  }
  return (
    <div className="flex flex-col items-center gap-4">
      <SigningSummary pending={pending} rows={report.direct_rows} table={report.target_table} />
      <HoldToSignButton
        hold={false}
        outcome={outcome}
        signature={signature}
        onConfirm={() => {
          setOutcome("signing");
          void signPending(pending)
            .then((made) => {
              setSignature(made);
              setOutcome("signed");
            })
            .catch(() => setOutcome("failed"));
        }}
      />
    </div>
  );
}

registerLabAnimation({
  id: "u4-sign-reveal",
  screen: "Freeze overlay",
  label: "Signing reveal",
  trigger: "Approve + sign: sign, POST /approve, 200",
  duration: `shimmer ${DURATION.shimmer} ms, resolve ${DURATION.signResolve} ms label cross-fade; a rejection drains it to danger in ${DURATION.colourShift} ms from ${REJECT_AT.colour} ms`,
  easing: "ease-in-out shimmer, linear fill",
  hero: true,
  render: () => <SignReveal />,
});

registerLabAnimation({
  id: "u3-taint-chain",
  screen: "Agent",
  label: "Taint chain",
  trigger: "taint.raised",
  duration: `${DURATION.chipIn} ms each, ${DURATION.chipStagger} ms stagger`,
  easing: "ease-out",
  render: () => <TaintChainDemo />,
});
