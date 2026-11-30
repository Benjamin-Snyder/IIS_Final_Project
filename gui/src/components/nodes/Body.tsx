import { useId } from "react";

/** A safe SVG id (React's ids contain characters url(#...) dislikes). */
export function useSvgId(prefix: string) {
  return `${prefix}-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
}

/** The node's physical body: a rounded module with a soft top light. */
export function Body() {
  const id = useSvgId("body");
  return (
    <>
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#20252f" />
          <stop offset="1" stopColor="#171b22" />
        </linearGradient>
      </defs>
      <rect x="8" y="8" width="184" height="184" rx="34" fill={`url(#${id})`} />
      <rect x="8.5" y="8.5" width="183" height="183" rx="33.5" fill="none" stroke="rgba(255,255,255,0.06)" />
    </>
  );
}

/** A glow filter for lit controls. */
export function Glow({ id }: { id: string }) {
  return (
    <filter id={id} x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="6" result="blur" />
      <feMerge>
        <feMergeNode in="blur" />
        <feMergeNode in="SourceGraphic" />
      </feMerge>
    </filter>
  );
}

export const ACCENT = "var(--color-accent)";
export const SPRING = { type: "spring", stiffness: 700, damping: 42, mass: 0.5 } as const;
