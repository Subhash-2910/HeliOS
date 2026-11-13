import { useId } from "react";

export interface SunMarkProps {
  size?: number;
  className?: string;
}

/**
 * Placeholder HeliOS mark: a setting sun cut by horizon slats. Swap for the
 * real mark when components/brand/ lands (Sagar).
 */
export function SunMark({ size = 24, className }: SunMarkProps) {
  const id = useId();
  const gradient = `${id}-fill`;
  const mask = `${id}-slats`;

  return (
    <svg width={size} height={size} viewBox="0 0 24 24" className={className} aria-hidden="true">
      <defs>
        <linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" style={{ stopColor: "var(--sun-gold)" }} />
          <stop offset="1" style={{ stopColor: "var(--sun-orange)" }} />
        </linearGradient>
        {/* Mask luminance, not colour: white keeps, black cuts. */}
        <mask id={mask}>
          <rect width="24" height="24" fill="white" />
          <rect y="13" width="24" height="1" fill="black" />
          <rect y="16" width="24" height="1.5" fill="black" />
          <rect y="19.5" width="24" height="2" fill="black" />
        </mask>
      </defs>
      <circle cx="12" cy="12" r="10" fill={`url(#${gradient})`} mask={`url(#${mask})`} />
    </svg>
  );
}
