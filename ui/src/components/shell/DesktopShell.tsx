import { useEffect, useState } from "react";
import { useLocation, useOutlet } from "react-router-dom";
import { toast } from "sonner";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { FreezeOverlayHost } from "@/components/freeze/FreezeOverlayHost";
import { GateFreezeHost, useGateFreezeOpen } from "@/components/freeze/GateFreezeHost";
import { RetroGrid } from "@/components/magic/RetroGrid";
import { Button } from "@/components/ui/button";
import { ScreenTransition } from "@/components/motion/ScreenTransition";
import { CommandPalette } from "@/components/shell/CommandPalette";
import { Dock } from "@/components/shell/Dock";
import { MOD_KEY } from "@/components/shell/nav";
import { TopBar } from "@/components/shell/TopBar";
import { WsStatusIndicator } from "@/components/shell/WsStatus";
import { api } from "@/lib/api";
import { loadShellData, useProposalStore, useSystemStore } from "@/lib/store";

/** The setting sun behind the grid: ember at the horizon, fading to gold. */
const SUN_GLOW =
  "radial-gradient(58% 92% at 50% 100%, color-mix(in srgb, var(--sun-orange) 24%, transparent), color-mix(in srgb, var(--sun-gold) 9%, transparent) 45%, transparent 72%)";

/**
 * The desktop shell ("Console" variant): floating top bar and labelled dock
 * over the Retro Grid horizon, with the routed screen in the main area.
 */
export function DesktopShell() {
  const [paletteOpen, setPaletteOpen] = useState(false);
  const wsStatus = useSystemStore((s) => s.wsStatus);
  const sqlFrozen = useProposalStore((s) => s.overlayId !== null);
  const gateFrozen = useGateFreezeOpen();
  const frozen = sqlFrozen || gateFrozen;
  // The routed screen, keyed by path so a screen switch fades. The top bar,
  // dock, footer, freeze overlay and palette stay outside the animated region.
  const outlet = useOutlet();
  const { pathname } = useLocation();

  useEffect(() => {
    loadShellData();
  }, []);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      const modifier = event.ctrlKey || event.metaKey;
      if (!modifier || event.altKey || event.key.toLowerCase() !== "k") return;
      event.preventDefault();
      if (event.shiftKey) {
        // Chaos hotkey (§5.9): someone edits a row outside HeliOS. The endpoint
        // exists only when the API runs with HELIOS_DEV=1; api.ts toasts otherwise.
        if (event.repeat) return;
        void api
          .devChaos()
          .then(({ customer_id }) =>
            toast("Out-of-band edit", {
              id: "dev-chaos",
              // Bottom centre and brief: the rejection banner lands top right a moment later.
              position: "bottom-center",
              duration: 2500,
              description: `customers row ${customer_id} was changed outside HeliOS.`,
            }),
          )
          .catch(() => undefined);
        return;
      }
      setPaletteOpen((open) => !open);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  return (
    <div className="relative flex h-full w-full flex-col gap-3 overflow-hidden bg-bg-0 p-3 pb-2">
      <RetroGrid className="top-auto h-[30%]" />
      <div
        className="pointer-events-none absolute inset-x-0 bottom-0 h-[55%]"
        style={{ background: SUN_GLOW }}
        aria-hidden="true"
      />

      {/* While the freeze overlay is open the rest of the shell cannot be reached. */}
      <div className="contents" inert={frozen}>
      <TopBar onOpenPalette={() => setPaletteOpen(true)} />

      <div className="relative z-10 flex min-h-0 flex-1 gap-3">
        <Dock />
        <main className="min-h-0 min-w-0 flex-1">
          <ErrorBoundary fallback={<ScreenFailed />} resetKey={pathname}>
            <ScreenTransition screenKey={pathname}>{outlet}</ScreenTransition>
          </ErrorBoundary>
        </main>
      </div>

      <footer className="relative z-10 flex h-7 shrink-0 items-center justify-between px-2 font-mono text-xs text-text-dim">
        <WsStatusIndicator status={wsStatus} />
        <span>{MOD_KEY} K to search</span>
      </footer>
      </div>

      <FreezeOverlayHost />
      <GateFreezeHost />
      <ErrorBoundary fallback={null} resetKey={paletteOpen} onError={() => {
        setPaletteOpen(false);
        toast.error("The command palette failed to open", {
          description: "Use the dock instead. Reloading the page usually fixes it.",
        });
      }}>
        <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} />
      </ErrorBoundary>
    </div>
  );
}


/** In place of a screen that failed to render: the shell, dock and palette keep working. */
function ScreenFailed() {
  return (
    <div role="alert" className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">
      <p className="m-0 font-display text-lg text-text">This screen failed to load.</p>
      <p className="m-0 max-w-md text-sm text-text-dim">
        Pick another screen from the dock, or reload the page.
      </p>
      <Button onClick={() => window.location.reload()}>Reload</Button>
    </div>
  );
}
