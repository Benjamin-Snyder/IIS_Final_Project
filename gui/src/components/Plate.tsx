// The base plate: one recessed well per slot (with its connector showing when
// the slot is empty), the slot numbers printed beside the wells, and the body
// of each plugged-in module. Drawn in plate coordinates.

import { CELL, DEPTH, MODULE_RADIUS, PLATE_RADIUS, slotOrigin, STROKE } from "../lib/layout";

/** The connector in an empty well. Leader lines for empty slots point at it. */
export const SOCKET = { x: 64, y: 92, w: 72, h: 16 };

export function Plate({ slots, width, height }: { slots: number; width: number; height: number }) {
  return (
    <g>
      <rect x={0} y={0} width={width} height={height} rx={PLATE_RADIUS} strokeWidth={STROKE}
        className="fill-surface stroke-line" />
      {Array.from({ length: slots }, (_, slot) => {
        const o = slotOrigin(slot);
        return (
          <g key={slot} transform={`translate(${o.x} ${o.y})`}>
            <text x={2} y={-8} className="text-xs tabular-nums fill-fg-3">{slot}</text>
            <rect x={0} y={0} width={CELL} height={CELL} rx={MODULE_RADIUS} strokeWidth={STROKE}
              className="fill-bg stroke-line" />
            <rect x={SOCKET.x} y={SOCKET.y} width={SOCKET.w} height={SOCKET.h} rx={4} strokeWidth={STROKE}
              className="fill-cap-shadow stroke-line" />
            {Array.from({ length: 6 }, (_, k) => (
              <rect key={k} x={SOCKET.x + 10 + k * 10} y={SOCKET.y + 5} width={4} height={6} rx={1} className="fill-line" />
            ))}
          </g>
        );
      })}
    </g>
  );
}

/** A plugged-in module's body: it sits in its well, raised on its shadow. */
export function ModuleBody() {
  return (
    <g>
      <rect x={0} y={DEPTH} width={CELL} height={CELL} rx={MODULE_RADIUS} className="fill-cap-shadow" />
      <rect x={0} y={0} width={CELL} height={CELL} rx={MODULE_RADIUS} strokeWidth={STROKE}
        className="fill-surface stroke-line" />
    </g>
  );
}
