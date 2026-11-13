/** the Sun Chariot metrics compare. */
import { MetricsCompare } from "@/components/workflows/MetricsCompare";
import { registerLabAnimation } from "@/lab/registry";
import { ScaledStage } from "@/lab/ScaledStage";
import { useWorkflowsStore } from "@/lib/store";
import { DURATION, EASE_CSS } from "@/theme/motion";

/** The newest replay the app knows about, so the lab never invents a number. */
function LatestReplay() {
  const runs = useWorkflowsStore((s) => s.runs);
  const replays = useWorkflowsStore((s) => s.replays);
  const latest = Object.values(runs).at(-1) ?? Object.values(replays).at(-1) ?? null;
  if (!latest) {
    return (
      <p className="m-0 text-sm text-text-dim">
        Run a workflow on /workflows, or press Play demo: this replays on the latest run's metrics.
      </p>
    );
  }
  return (
    <ScaledStage width={560}>
      <MetricsCompare firstRun={latest.first_run} metrics={latest.metrics} />
    </ScaledStage>
  );
}

registerLabAnimation({
  id: "u6-metrics-compare",
  screen: "Workflows",
  label: "Sun Chariot metrics",
  trigger: "Workflow run returns, or workflow.replayed",
  duration: `${DURATION.numberReveal} ms per value, ${DURATION.metricStagger} ms stagger, then ${DURATION.metricGlow} ms glow`,
  easing: `ease-out, ${EASE_CSS.out}`,
  hero: true,
  render: () => <LatestReplay />,
});
