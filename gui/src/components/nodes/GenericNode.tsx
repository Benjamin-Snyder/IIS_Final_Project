// Fallback for a node type that has no drawing yet: one plain pad per
// control with its live value, so a new node type still works (see
// gui/README.md, "Adding a node type").

import { STROKE } from "../../lib/layout";
import { hit, outlineClass } from "./parts";
import type { DrawingProps, NodeDrawing } from "./types";

const MAX = 5;
const PAD = { x: 40, w: 120, h: 20 };

/** Pads are one ROW apart, centred in the module, so their lines run straight. */
const padY = (index: number, count: number) => 100 - (Math.min(count, MAX) - 1) * 16 + Math.min(index, MAX - 1) * 32;

function Controls(p: DrawingProps) {
  const count = p.nodeType.controls.length;
  return (
    <g>
      {p.nodeType.controls.slice(0, MAX).map((c) => {
        const y = padY(c.index, count);
        const value = p.values[c.index];
        const on = Boolean(p.catalog.kinds[c.kind]?.binary) && value === 1;
        const outline = outlineClass(c.index, p);
        return (
          <g key={c.index} {...hit(c.index, p)} data-pressed={on}>
            {outline && (
              <rect x={PAD.x - 4} y={y - PAD.h / 2 - 4} width={PAD.w + 8} height={PAD.h + 8} rx={8}
                strokeWidth={STROKE} className={`fill-none ${outline}`} />
            )}
            <rect x={PAD.x} y={y - PAD.h / 2} width={PAD.w} height={PAD.h} rx={4} strokeWidth={STROKE}
              className={on ? "fill-accent stroke-accent" : "fill-cap stroke-line"} />
            <text x={PAD.x + 8} y={y + 4} className={`text-xs ${on ? "fill-accent-ink" : "fill-fg-2"}`}>
              {c.display || c.label}
            </text>
            <text x={PAD.x + PAD.w - 8} y={y + 4} textAnchor="end"
              className={`text-xs tabular-nums ${on ? "fill-accent-ink" : "fill-fg-1"}`}>
              {typeof value === "number" ? Number(value.toFixed(2)) : "–"}
            </text>
          </g>
        );
      })}
    </g>
  );
}

export const GenericDrawing: NodeDrawing = {
  Controls,
  anchor: (control, { nodeType, side }) => ({
    x: side === "left" ? PAD.x : PAD.x + PAD.w,
    y: padY(control, nodeType.controls.length),
  }),
};
