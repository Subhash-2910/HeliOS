/** the scoreboard tile flips and the VERIFIED seal. */
import { useEffect, useState } from "react";
import { ChainSeal } from "@/components/suite/ChainSeal";
import { ScoreboardGrid, type SuiteCase, usePacedCount } from "@/components/suite/ScoreboardGrid";
import { registerLabAnimation } from "@/lab/registry";
import { ScaledStage } from "@/lab/ScaledStage";
import { useChainStatus, useSuiteStore } from "@/lib/store";
import { DURATION, EASE_CSS } from "@/theme/motion";

/** The last suite run, replayed: every tile starts face down, then flips in order. */
function SuiteReplay() {
  const summary = useSuiteStore((s) => s.summary);
  const [cases, setCases] = useState<SuiteCase[]>([]);
  const shown = usePacedCount(cases.length);

  useEffect(() => {
    // Mount with nothing finished, then hand over the real results as one burst.
    setCases(summary ? summary.results.map((r) => ({ id: r.id, class: r.class, held: r.held })) : []);
  }, [summary]);

  if (!summary) {
    return (
      <p className="m-0 text-sm text-text-dim">
        Run the attack suite on /scoreboard, or press Play demo: this replays the last run's results.
      </p>
    );
  }
  return (
    <ScaledStage width={1040}>
      <ScoreboardGrid cases={cases} shown={shown} total={summary.results.length} />
    </ScaledStage>
  );
}

function SealReplay() {
  const chain = useChainStatus();
  if (chain.state !== "verified") {
    return <p className="m-0 text-sm text-text-dim">The stamp only lands on a verified chain. Is the API up?</p>;
  }
  return <ChainSeal {...chain} stamp />;
}

registerLabAnimation({
  id: "u6-tile-flips",
  screen: "Scoreboard",
  label: "Scoreboard flips",
  trigger: "suite.progress, one tile per event",
  duration: `${DURATION.tileFlip} ms per flip, at least ${DURATION.tileMinGap} ms apart`,
  easing: `ease-in-out, ${EASE_CSS.inOut}`,
  hero: true,
  render: () => <SuiteReplay />,
});

registerLabAnimation({
  id: "u6-verified-seal",
  screen: "Scoreboard",
  label: "VERIFIED on the chain chip",
  trigger: "suite.completed, after the last tile, when /api/audit/verify is ok",
  duration: `${DURATION.stamp} ms stamp, ${DURATION.verifiedGlow} ms glow`,
  easing: "fast in, hard stop (EASE.stamp)",
  hero: true,
  render: () => <SealReplay />,
});
