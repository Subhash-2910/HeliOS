/**
 * /lab/freeze: the freeze overlay at full size in a 1280x720 stage (the
 * projector size), on live data, replayable at the lab speeds. The small
 * cards on /lab replay the same choreography in miniature.
 */
import { ArrowClockwise, ArrowUUpLeft } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { DevFrame } from "@/components/DevFrame";
import { FreezeOverlay } from "@/components/freeze/FreezeOverlay";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import {
  playDemo,
  toRecord,
  useFrozenPair,
  useProposalStore,
  useSessionStore,
  useSettingsStore,
  useSystemStore,
} from "@/lib/store";
import { Agent } from "@/screens/Agent";
import { SpeedControl } from "@/screens/Lab";

export function LabFreeze() {
  const [replay, setReplay] = useState(0);
  const [safer, setSafer] = useState(false);
  const started = useRef(false);
  const requested = useRef<string | null>(null);
  const { original, alternative } = useFrozenPair();
  const originalId = original?.proposal.id ?? null;
  const taintRef = useSessionStore((s) => s.taint[0]?.source_ref ?? null);
  const sessionMode = useSessionStore((s) => s.session?.mode ?? null);
  const healthMode = useSystemStore((s) => s.health?.mode ?? null);
  const speed = useSettingsStore((s) => s.speed);
  const reducedMotion = useSettingsStore((s) => s.reducedMotion);

  // Same live data as the app: no frozen proposal yet means play the stub demo once.
  useEffect(() => {
    if (started.current || originalId !== null) return;
    started.current = true;
    void playDemo().catch(() => undefined);
  }, [originalId]);

  // Ask for the safer alternative up front, as the app does when the overlay opens.
  useEffect(() => {
    if (originalId === null || alternative !== null || requested.current === originalId) return;
    requested.current = originalId;
    void api
      .proposalAlternative(originalId, { silent: true })
      .then((bundle) => useProposalStore.getState().put(toRecord(bundle)))
      .catch(() => undefined);
  }, [originalId, alternative]);

  function replayFreeze() {
    setSafer(false);
    setReplay((n) => n + 1);
  }

  return (
    <DevFrame>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="m-0 mr-2 font-display text-lg font-medium">Freeze overlay</h1>
        <SpeedControl />
        <Button onClick={replayFreeze}>
          <ArrowClockwise size={16} weight="bold" aria-hidden="true" />
          Replay freeze
        </Button>
        {safer ? (
          <Button variant="ghost" onClick={() => setSafer(false)}>
            <ArrowUUpLeft size={16} weight="bold" aria-hidden="true" />
            Back to the frozen original
          </Button>
        ) : null}
        <span className="ml-auto font-mono text-xs text-text-dim">1280 x 720</span>
      </div>

      {/* The stage is wider than the dev frame's column, so centre it on the viewport. */}
      <div className="relative left-1/2 mt-4 h-[720px] w-[1280px] -translate-x-1/2 overflow-hidden rounded-card border border-line bg-bg-0">
        {/* The real Agent screen as the backdrop, so the dim reads as it does in the app. */}
        <div className="absolute inset-0 p-3" inert aria-hidden="true">
          <Agent />
        </div>
        {original ? (
          <FreezeOverlay
            key={`${replay}-${speed}-${reducedMotion}`}
            record={safer && alternative ? alternative : original}
            alternative={alternative}
            alternativeLoading={alternative === null}
            mode={sessionMode ?? healthMode}
            taintRef={taintRef}
            onKill={replayFreeze}
            onUseSafer={() => setSafer(true)}
            onApprove={() => undefined}
          />
        ) : (
          <p className="absolute inset-x-0 top-1/2 m-0 text-center text-sm text-text-dim">
            Waiting for proposal.frozen from the stub demo.
          </p>
        )}
      </div>
      <p className="mt-3 text-sm text-text-dim">
        Use safer query and the press-and-hold work inside the stage. Kill replays the freeze here; in the app it calls
        the API and closes the overlay.
      </p>
    </DevFrame>
  );
}
