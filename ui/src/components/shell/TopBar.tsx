import { Biohazard, MagnifyingGlass } from "@phosphor-icons/react";
import { Link } from "react-router-dom";
import { BigNumber } from "@/components/BigNumber";
import { ChainVerifiedChip } from "@/components/ChainVerifiedChip";
import { ModeChip } from "@/components/ModeChip";
import { MOD_KEY } from "@/components/shell/nav";
import { SunMark } from "@/components/shell/SunMark";
import { Tag } from "@/components/Tag";
import { useChainStatus, useSessionStore, useSystemStore } from "@/lib/store";

export interface TopBarProps {
  onOpenPalette: () => void;
}

/**
 * Floating top bar: mark, live customer and order counts (centre stage, they
 * roll on execute and undo), then mode, taint and audit chain status.
 */
export function TopBar({ onOpenPalette }: TopBarProps) {
  const customers = useSystemStore((s) => s.counts["customers"] ?? null);
  const orders = useSystemStore((s) => s.counts["orders"] ?? null);
  const healthMode = useSystemStore((s) => s.health?.mode ?? null);
  const sessionMode = useSessionStore((s) => s.session?.mode ?? null);
  const tainted = useSessionStore((s) => s.taint.length > 0 || s.session?.tainted === true);
  const chain = useChainStatus();

  return (
    <header className="relative z-10 grid h-16 shrink-0 grid-cols-[1fr_auto_1fr] items-center gap-4 rounded-card border border-line bg-bg-1/90 px-4 backdrop-blur">
      <Link
        to="/"
        aria-label="HeliOS desktop"
        className="flex w-fit items-center gap-3 rounded-chip text-text no-underline"
      >
        <SunMark size={30} />
        <span className="font-display text-lg font-bold tracking-tight">HeliOS</span>
      </Link>

      <div className="flex items-center gap-6" aria-label="Live table counts">
        <BigNumber value={customers} label="Customers" size="sm" reveal={false} align="right" />
        <span className="h-9 w-px bg-line" aria-hidden="true" />
        <BigNumber value={orders} label="Orders" size="sm" reveal={false} />
      </div>

      <div className="flex min-w-0 items-center justify-end gap-2">
        {tainted ? (
          <Tag tone="pink" appear>
            <Biohazard size={14} weight="bold" aria-hidden="true" />
            Tainted
          </Tag>
        ) : null}
        <ModeChip mode={sessionMode ?? healthMode} className="bg-bg-2" />
        <ChainVerifiedChip {...chain} />
        <button
          type="button"
          onClick={onOpenPalette}
          aria-label="Open the command palette"
          className="ml-1 flex h-8 cursor-pointer items-center gap-2 rounded-chip border border-line bg-bg-2 motion-press px-2 text-text-dim hover:border-text-dim/60 hover:text-text"
        >
          <MagnifyingGlass size={14} weight="bold" aria-hidden="true" />
          <kbd className="font-mono text-xs">{MOD_KEY} K</kbd>
        </button>
      </div>
    </header>
  );
}
