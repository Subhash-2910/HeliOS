import { Swap } from "@/components/motion/Swap";
import { cn } from "@/lib/utils";
import type { WsStatus } from "@/lib/ws";

const WS_LOOK: Record<WsStatus, { label: string; dot: string }> = {
  idle: { label: "Live updates idle", dot: "bg-line" },
  connecting: { label: "Connecting", dot: "bg-sun-orange" },
  open: { label: "Live updates on", dot: "bg-ok" },
  reconnecting: { label: "Reconnecting", dot: "bg-sun-orange" },
  closed: { label: "Live updates off", dot: "bg-danger" },
};

/** The footer's WebSocket status: dot and label cross-fade when it changes. */
export function WsStatusIndicator({ status }: { status: WsStatus }) {
  const ws = WS_LOOK[status];
  return (
    <Swap swapKey={status} variant="fade" className="flex items-center gap-2">
      <span className={cn("size-1.5 rounded-full", ws.dot)} aria-hidden="true" />
      {ws.label}
    </Swap>
  );
}
