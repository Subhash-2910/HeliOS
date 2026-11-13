import { useEffect } from "react";
import { Outlet } from "react-router-dom";
import { FreezeOverlayHost } from "@/components/freeze/FreezeOverlayHost";
import { Dock } from "@/components/shell/Dock";
import { TopBar } from "@/components/shell/TopBar";
import { loadShellData, useProposalStore, useSystemStore } from "@/lib/store";
import { cn } from "@/lib/utils";
import type { WsStatus } from "@/lib/ws";

const WS_LOOK: Record<WsStatus, { label: string; dot: string }> = {
  idle: { label: "Live updates idle", dot: "bg-line" },
  connecting: { label: "Connecting", dot: "bg-sun-orange" },
  open: { label: "Live updates on", dot: "bg-ok" },
  reconnecting: { label: "Reconnecting", dot: "bg-sun-orange" },
  closed: { label: "Live updates off", dot: "bg-danger" },
};

/**
 * The desktop shell ("Console" variant): floating top bar and labelled dock
 * with the routed screen in the main area.
 */
export function DesktopShell() {
  const wsStatus = useSystemStore((s) => s.wsStatus);
  const ws = WS_LOOK[wsStatus];
  const frozen = useProposalStore((s) => s.overlayId !== null);

  useEffect(() => {
    loadShellData();
  }, []);

  return (
    <div className="relative flex h-full w-full flex-col gap-3 overflow-hidden bg-bg-0 p-3 pb-2">
      {/* While the freeze overlay is open the rest of the shell cannot be reached. */}
      <div className="contents" inert={frozen}>
      <TopBar />

      <div className="relative z-10 flex min-h-0 flex-1 gap-3">
        <Dock />
        <main className="min-h-0 min-w-0 flex-1">
          <Outlet />
        </main>
      </div>

      <footer className="relative z-10 flex h-7 shrink-0 items-center justify-between px-2 font-mono text-xs text-text-dim">
        <span className="flex items-center gap-2">
          <span className={cn("size-1.5 rounded-full", ws.dot)} aria-hidden="true" />
          {ws.label}
        </span>
      </footer>
      </div>

      <FreezeOverlayHost />
    </div>
  );
}
