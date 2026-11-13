import { useCallback, useEffect } from "react";
import { GateFreezeOverlay } from "@/components/freeze/GateFreezeOverlay";
import { initGateFeed, useGateStore } from "@/lib/gate";
import { useProposalStore } from "@/lib/store";

/** How long the outcome stamp stays up before the overlay closes, ms. */
const OUTCOME_MS = 1600;

/**
 * Mounts the freeze screen for held actions that are not SQL. It keeps the
 * gate feed live from the shell (so a hold freezes whatever screen is open)
 * and opens on a live `gate.action` hold (lib/gate.ts, `opensFreeze`).
 *
 * One overlay at a time: while the SQL freeze is open this draws nothing and
 * its hold waits; holds that arrive while one is showing wait behind it (the
 * "N more waiting" note) and stay in the Interceptor's review queue. Once the
 * action is decided, here or elsewhere (Interceptor, another window, expiry),
 * the outcome shows briefly and the next waiting hold, if any, takes its place.
 */
export function GateFreezeHost() {
  const freezeId = useGateStore((s) => s.freezeId);
  const waiting = useGateStore((s) => s.freezeWaiting.length);
  const action = useGateStore((s) => (s.freezeId ? (s.byId[s.freezeId] ?? null) : null));
  const busy = useGateStore((s) => (s.freezeId ? (s.busy[s.freezeId] ?? null) : null));
  const refusal = useGateStore((s) => (s.freezeId ? (s.refusals[s.freezeId] ?? null) : null));
  const signature = useGateStore((s) => (s.freezeId ? (s.signatures[s.freezeId] ?? null) : null));
  const sqlOpen = useProposalStore((s) => s.overlayId !== null);
  const { approve, deny, refresh, nextFreeze, dismissFreeze } = useGateStore.getState();

  useEffect(() => {
    initGateFeed();
  }, []);

  const status = action?.status ?? null;
  const decided = status !== null && status !== "held";

  // Decided (or gone from the feed): show the outcome, then move on.
  useEffect(() => {
    if (freezeId === null) return;
    if (status === null) {
      nextFreeze();
      return;
    }
    if (!decided) return;
    const timer = window.setTimeout(nextFreeze, OUTCOME_MS);
    return () => window.clearTimeout(timer);
  }, [freezeId, status, decided, nextFreeze]);

  const visible = action !== null && !sqlOpen;
  useEffect(() => {
    if (!visible) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") dismissFreeze();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [visible, dismissFreeze]);

  const id = action?.verdict.action_id ?? null;
  const onExpired = useCallback(() => {
    if (id !== null) void refresh(id);
  }, [id, refresh]);

  if (!visible || id === null) return null;
  return (
    <GateFreezeOverlay
      // One entrance per held action.
      key={id}
      action={action}
      busy={busy}
      refusal={refusal}
      signature={signature}
      waiting={waiting}
      onApprove={() => void approve(id)}
      onDeny={() => void deny(id)}
      onDismiss={dismissFreeze}
      onExpired={onExpired}
    />
  );
}

/** True while the gate freeze is on screen (the shell makes the rest inert). */
export function useGateFreezeOpen(): boolean {
  const open = useGateStore((s) => s.freezeId !== null && s.byId[s.freezeId] !== undefined);
  const sqlOpen = useProposalStore((s) => s.overlayId !== null);
  return open && !sqlOpen;
}
