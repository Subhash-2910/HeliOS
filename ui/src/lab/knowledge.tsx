/** the Solar Shield scan reveal on the Knowledge screen. */
import { FindingsList } from "@/components/knowledge/FindingsList";
import { registerLabAnimation } from "@/lab/registry";
import { ScaledStage } from "@/lab/ScaledStage";
import { useDocsStore } from "@/lib/store";
import { DURATION, EASE_CSS, LIST_STAGGER_CAP } from "@/theme/motion";

/** The newest findings the app holds, so the lab never invents one. */
function LatestFindings() {
  const findings = useDocsStore((s) => Object.values(s.findings).findLast((list) => list.length > 0) ?? null);
  if (!findings) {
    return (
      <p className="m-0 text-sm text-text-dim">
        Drop a file with secrets on /knowledge, or press Play demo: this replays on its findings.
      </p>
    );
  }
  return (
    <ScaledStage width={600}>
      <FindingsList findings={findings} className="rounded-card border border-line bg-bg-1" />
    </ScaledStage>
  );
}

registerLabAnimation({
  id: "u5-scan-reveal",
  screen: "Knowledge",
  label: "Scan reveal",
  trigger: "POST /api/docs returns findings, or scan.finding",
  duration: `${DURATION.listIn} ms per finding, ${DURATION.listStagger} ms stagger (first ${LIST_STAGGER_CAP}); a later scan.finding slides in at once`,
  easing: `ease-out, ${EASE_CSS.out}`,
  render: () => <LatestFindings />,
});
