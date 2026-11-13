import type { ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { SunMark } from "@/components/shell/SunMark";
import { useSystemStore } from "@/lib/store";
import { cn } from "@/lib/utils";
import type { WsStatus } from "@/lib/ws";

const WS_LOOK: Record<WsStatus, { label: string; dot: string }> = {
  idle: { label: "WS idle", dot: "bg-line" },
  connecting: { label: "WS connecting", dot: "bg-sun-orange" },
  open: { label: "WS connected", dot: "bg-ok" },
  reconnecting: { label: "WS reconnecting", dot: "bg-sun-orange" },
  closed: { label: "WS closed", dot: "bg-danger" },
};

const LINKS = [
  { to: "/", label: "Shell" },
  { to: "/styleguide", label: "Styleguide" },
  { to: "/lab", label: "Lab" },
  { to: "/lab/freeze", label: "Freeze overlay" },
] as const;

/** Page frame for the developer routes (/styleguide, /lab). Not the product shell. */
export function DevFrame({ children }: { children: ReactNode }) {
  const wsStatus = useSystemStore((s) => s.wsStatus);
  const ws = WS_LOOK[wsStatus];

  return (
    <div className="min-h-full bg-bg-0">
      <nav className="sticky top-0 z-20 flex h-12 items-center gap-6 border-b border-line bg-bg-0/90 px-6 backdrop-blur">
        <span className="flex items-center gap-2 font-display text-base font-bold tracking-tight">
          <SunMark size={22} />
          HeliOS
        </span>
        <div className="flex items-center gap-1">
          {LINKS.map((link) => (
            <NavLink
              key={link.to}
              to={link.to}
              end
              className={({ isActive }) =>
                cn(
                  "rounded-chip px-3 py-1 font-label text-sm font-semibold uppercase tracking-[0.1em] no-underline transition-colors",
                  isActive ? "bg-bg-2 text-sun-gold" : "text-text-dim hover:text-text",
                )
              }
            >
              {link.label}
            </NavLink>
          ))}
        </div>
        <span className="ml-auto flex items-center gap-2 font-mono text-xs text-text-dim">
          <span className={cn("size-1.5 rounded-full", ws.dot)} aria-hidden="true" />
          {ws.label}
        </span>
      </nav>
      <main className="mx-auto max-w-[1200px] px-6 pb-24 pt-8">{children}</main>
    </div>
  );
}
