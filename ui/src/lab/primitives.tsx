/** the primitives and the three Magic UI pieces. */
import { Signature } from "@phosphor-icons/react";
import { BigNumber } from "@/components/BigNumber";
import { IndicatorChips } from "@/components/IndicatorChips";
import { BorderBeam } from "@/components/magic/BorderBeam";
import { ShimmerButton } from "@/components/magic/ShimmerButton";
import { Stamp, type StampKind } from "@/components/Stamp";
import { registerLabAnimation } from "@/lab/registry";
import { useSystemStore } from "@/lib/store";
import { DURATION, EASE_CSS } from "@/theme/motion";

const STAMPS: readonly StampKind[] = ["FROZEN", "REJECTED", "RESTORED", "VERIFIED"];
const ALL_INDICATORS = ["NO_WHERE", "FULL_TABLE", "CASCADE", "TAINTED", "DDL", "MULTI_STATEMENT"];

/** Live counts from the API, so the lab never invents a number. */
function LiveCounts() {
  const counts = useSystemStore((s) => s.counts);
  const entries = Object.entries(counts).slice(0, 2);
  if (entries.length === 0) {
    return <p className="m-0 text-sm text-text-dim">Waiting for /api/health. Is the API up?</p>;
  }
  return (
    <div className="flex gap-10">
      {entries.map(([table, value]) => (
        <BigNumber key={table} value={value} label={`${table} rows`} size="lg" />
      ))}
    </div>
  );
}

registerLabAnimation({
  id: "u1-stamp",
  screen: "Everywhere",
  label: "Stamp lands",
  trigger: "proposal.frozen, approval.rejected, undo.completed, suite.completed",
  duration: `${DURATION.stamp} ms`,
  easing: "fast in, hard stop (EASE.stamp)",
  render: () => (
    <div className="flex flex-wrap items-center gap-6">
      {STAMPS.map((kind, index) => (
        <Stamp key={kind} kind={kind} delay={index * DURATION.stamp} />
      ))}
    </div>
  ),
});

registerLabAnimation({
  id: "u1-number-reveal",
  screen: "Everywhere",
  label: "Number reveal",
  trigger: "Any BigNumber mounting or its value changing",
  duration: `${DURATION.numberReveal} ms`,
  easing: `ease-out, ${EASE_CSS.out}`,
  render: () => <LiveCounts />,
});

registerLabAnimation({
  id: "u1-indicator-chips",
  screen: "Freeze overlay",
  label: "Indicator chips",
  trigger: "Freeze overlay, after the numbers",
  duration: `${DURATION.chipIn} ms each, ${DURATION.chipStagger} ms stagger`,
  easing: `ease-out, ${EASE_CSS.out}`,
  render: () => <IndicatorChips indicators={ALL_INDICATORS} />,
});

registerLabAnimation({
  id: "u1-shimmer",
  screen: "Freeze overlay",
  label: "Shimmer sweep",
  trigger: "Signature accepted (Approve + sign)",
  duration: `${DURATION.shimmer} ms, once`,
  easing: `ease-in-out, ${EASE_CSS.inOut}`,
  render: ({ replay }) => (
    <ShimmerButton sweep={replay + 1}>
      <Signature size={18} weight="bold" aria-hidden="true" />
      Approve + sign
    </ShimmerButton>
  ),
});

registerLabAnimation({
  id: "u1-border-beam",
  screen: "Freeze overlay",
  label: "Border Beam",
  trigger: "Pending frozen card, loops until a decision",
  duration: `${DURATION.beamLap / 1000} s per lap, loops`,
  easing: "linear",
  render: () => (
    <div className="relative w-full rounded-card border border-line bg-bg-2 px-4 py-5">
      <p className="m-0 font-label text-sm font-semibold uppercase tracking-[0.1em] text-text-dim">
        Pending approval
      </p>
      <p className="m-0 mt-1 text-sm text-text">The beam runs while a frozen action waits for a decision.</p>
      <BorderBeam />
    </div>
  ),
});
