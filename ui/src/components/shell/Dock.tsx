import { AnimatePresence } from "framer-motion";
import { NavLink } from "react-router-dom";
import { PresenceSpan, useSwapMotion } from "@/components/motion/Swap";
import { DEMO_SCREENS, type ScreenLink, UTILITY_SCREENS } from "@/components/shell/nav";
import { formatNumber } from "@/lib/format";
import { useFrozenCount } from "@/lib/store";
import { cn } from "@/lib/utils";

/** The frozen count on the Interceptor icon: pops in and out, and its number swaps on a change. */
export function DockBadge({ count }: { count: number }) {
  const pop = useSwapMotion("pop");
  return (
    <AnimatePresence initial={false}>
      {count > 0 ? (
        <PresenceSpan
          key="badge"
          className="absolute -right-2 -top-2 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger px-1 font-mono text-xs font-medium leading-none tracking-normal text-bg-0"
          aria-label={`${formatNumber(count)} frozen`}
          {...pop}
        >
          <AnimatePresence mode="popLayout" initial={false}>
            <PresenceSpan key={count} {...pop}>
              {formatNumber(count)}
            </PresenceSpan>
          </AnimatePresence>
        </PresenceSpan>
      ) : null}
    </AnimatePresence>
  );
}

function DockLink({ screen, badge = 0 }: { screen: ScreenLink; badge?: number }) {
  const IconComponent = screen.icon;
  return (
    <NavLink
      to={screen.path}
      className={({ isActive }) =>
        cn(
          "flex h-11 w-full items-center gap-3 rounded-chip border px-3 font-label text-base font-semibold uppercase tracking-[0.1em] no-underline transition-colors",
          isActive
            ? "border-sun-gold/40 bg-sun-gold/10 text-sun-gold"
            : "border-transparent text-text-dim hover:bg-bg-2 hover:text-text",
        )
      }
    >
      {/* The badge rides on the icon so the label never has to truncate. */}
      <span className="relative flex shrink-0">
        <IconComponent size={22} weight="duotone" aria-hidden="true" />
        <DockBadge count={badge} />
      </span>
      <span className="min-w-0 flex-1 truncate">{screen.label}</span>
    </NavLink>
  );
}

/** Left dock: the five demo screens, then Inspector and Audit below a divider. */
export function Dock() {
  const frozen = useFrozenCount();

  return (
    <nav
      aria-label="Screens"
      className="flex w-44 shrink-0 flex-col gap-1 rounded-card border border-line bg-bg-1/90 p-2 backdrop-blur"
    >
      {DEMO_SCREENS.map((screen) => (
        <DockLink
          key={screen.id}
          screen={screen}
          badge={screen.id === "interceptor" ? frozen : 0}
        />
      ))}
      <span className="mx-2 mb-1 mt-auto h-px bg-line" aria-hidden="true" />
      {UTILITY_SCREENS.map((screen) => (
        <DockLink key={screen.id} screen={screen} />
      ))}
    </nav>
  );
}
