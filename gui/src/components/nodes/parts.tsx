// Shared parts for the device drawings, so every node is drawn in ONE style
// (gui/DESIGN.md, "The device"): 1.5 px strokes in `line`, flat fills, raised
// parts on a 3 px `cap-shadow` (light from above), live state = `accent` plus
// a small physical move. No gradients, no glows, no blur.

import { motion } from "framer-motion";
import type { ReactNode } from "react";
import { DEPTH, DURATION, EASE_OUT, PRESS, STROKE } from "../../lib/layout";
import type { DrawingProps } from "./types";

/** Mouse handlers for one control: click selects it, hover outlines it (and its callout). */
export function hit(control: number, { onSelect, onHover }: Pick<DrawingProps, "onSelect" | "onHover">) {
  return {
    style: { cursor: "pointer" },
    onClick: () => onSelect(control),
    onMouseEnter: () => onHover(control),
    onMouseLeave: () => onHover(null),
  };
}

/** Outline around the selected (accent) or hovered (fg-3) control, or none. */
export function outlineClass(control: number, { selected, hovered }: Pick<DrawingProps, "selected" | "hovered">) {
  if (selected === control) return "stroke-accent";
  if (hovered === control) return "stroke-fg-3";
  return null;
}

/** A raised round key: sits on its shadow, drops PRESS px and turns accent when pressed. */
export function RoundKey({
  cx,
  cy,
  r,
  pressed,
  outline,
  children,
  ...rest
}: {
  cx: number;
  cy: number;
  r: number;
  pressed: boolean;
  outline: string | null;
  children?: ReactNode;
} & ReturnType<typeof hit> & Record<`data-${string}`, unknown>) {
  return (
    <g {...rest} data-pressed={pressed}>
      {outline && <circle cx={cx} cy={cy + 1} r={r + 6} className={`fill-none ${outline}`} strokeWidth={STROKE} />}
      <circle
        cx={cx}
        cy={cy + DEPTH}
        r={r}
        className={`fill-cap-shadow transition-opacity duration-150 ease-out ${pressed ? "opacity-0" : ""}`}
      />
      <motion.g initial={false} animate={{ y: pressed ? PRESS : 0 }} transition={{ duration: DURATION.press, ease: EASE_OUT }}>
        <circle
          cx={cx}
          cy={cy}
          r={r}
          strokeWidth={STROKE}
          className={`transition-colors duration-150 ease-out ${pressed ? "fill-accent stroke-accent" : "fill-cap stroke-line"}`}
        />
        {children}
      </motion.g>
    </g>
  );
}

/** Stroke for marks printed ON a key (symbols, grips): dark on accent when pressed. */
export const markClass = (pressed: boolean) => (pressed ? "stroke-accent-ink" : "stroke-fg-2");

/** Where a horizontal line at height `y` meets a circle's rim, on the given side. */
export function rim(cx: number, cy: number, r: number, y: number, side: "left" | "right") {
  const dx = Math.sqrt(Math.max(0, r * r - (y - cy) * (y - cy)));
  return { x: side === "left" ? cx - dx : cx + dx, y };
}
