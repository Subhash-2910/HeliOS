import { type ReactNode, useLayoutEffect, useRef, useState } from "react";

export interface ScaledStageProps {
  /** The width the component is designed for in the app, px. */
  width: number;
  children: ReactNode;
}

/**
 * Shows a full-width component inside a narrow lab card: it is laid out at its
 * real width and scaled down to fit, so the card replays what the app shows
 * instead of a squeezed version of it.
 */
export function ScaledStage({ width, children }: ScaledStageProps) {
  const outer = useRef<HTMLDivElement>(null);
  const inner = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState({ scale: 1, height: 0 });

  useLayoutEffect(() => {
    const outerEl = outer.current;
    const innerEl = inner.current;
    if (!outerEl || !innerEl) return;
    const measure = () => {
      const scale = Math.min(1, outerEl.clientWidth / width);
      const height = innerEl.offsetHeight;
      setBox((current) => (current.scale === scale && current.height === height ? current : { scale, height }));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(outerEl);
    observer.observe(innerEl);
    return () => observer.disconnect();
  }, [width]);

  return (
    <div ref={outer} className="w-full overflow-hidden" style={{ height: box.height * box.scale }}>
      <div ref={inner} className="origin-top-left" style={{ width, transform: `scale(${box.scale})` }}>
        {children}
      </div>
    </div>
  );
}
