import { cn } from "@/lib/utils";

export interface RetroGridProps {
  /** Tilt of the floor in degrees. */
  angle?: number;
  className?: string;
}

/**
 * Retro Grid, local copy adapted from Magic UI. A perspective floor of lines
 * in low-opacity gold and pink that scrolls toward the viewer (§6.1
 * background). The line colours and the keyframes live in theme/tokens.css.
 * Place it inside a `relative` parent; it fills it and ignores the pointer.
 */
export function RetroGrid({ angle = 66, className }: RetroGridProps) {
  return (
    <div
      aria-hidden="true"
      className={cn("pointer-events-none absolute inset-0 overflow-hidden [perspective:220px]", className)}
    >
      <div className="absolute inset-0" style={{ transform: `rotateX(${angle}deg)` }}>
        <div className="retro-grid-lines absolute -inset-x-[100%] top-0 h-[300%] origin-top" />
      </div>
      {/* Fade the far end into the background so it reads as a horizon. */}
      <div className="absolute inset-0 bg-linear-to-b from-bg-0 via-bg-0/70 to-transparent" />
    </div>
  );
}
