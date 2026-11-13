/** the verify sweep down the audit log. */
import { useEffect } from "react";
import { AuditTable, type VerifySweep } from "@/components/audit/AuditTable";
import { Stamp } from "@/components/Stamp";
import { registerLabAnimation } from "@/lab/registry";
import { ScaledStage } from "@/lab/ScaledStage";
import { useAuditStore } from "@/lib/store";
import { DURATION } from "@/theme/motion";

/** Rows the lab card shows: enough to see the sweep travel. */
const LAB_ROWS = 6;

/** The newest entries of the real log, swept with the last verify result. */
function VerifySweepReplay() {
  const entries = useAuditStore((s) => s.entries);
  const verify = useAuditStore((s) => s.verify);

  useEffect(() => {
    const audit = useAuditStore.getState();
    if (audit.entries.length === 0) void audit.load().catch(() => undefined);
    if (audit.verify === null) void audit.refreshVerify().catch(() => undefined);
  }, []);

  const rows = entries.slice(0, LAB_ROWS);
  const newest = rows[0];
  if (newest === undefined || verify === null) {
    return <p className="m-0 text-sm text-text-dim">This replays on the live audit log. Is the API up?</p>;
  }

  const sweep: VerifySweep = {
    run: 1,
    ok: verify.ok,
    badSeq: typeof verify.first_bad_seq === "number" ? verify.first_bad_seq : null,
    through: newest.seq,
  };
  return (
    <ScaledStage width={760}>
      <div className="rounded-card border border-line bg-bg-1">
        <AuditTable entries={rows} sweep={sweep} />
      </div>
      <div className="flex h-12 items-center justify-end px-2">
        {verify.ok ? <Stamp kind="VERIFIED" size="sm" delay={DURATION.verifySweep} /> : null}
      </div>
    </ScaledStage>
  );
}

registerLabAnimation({
  id: "u7-verify-sweep",
  screen: "Audit",
  label: "Verify sweep",
  trigger: "Verify on /audit (GET /api/audit/verify)",
  duration: `sweep ${DURATION.verifySweep} ms, marks ${DURATION.verifyMark} ms each as it passes, stamp ${DURATION.stamp} ms after the sweep`,
  easing: "linear sweep, ease-out marks, hard-stop stamp",
  render: () => <VerifySweepReplay />,
});
