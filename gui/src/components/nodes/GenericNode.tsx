// Fallback for a node type that has no drawing yet: its controls as plain
// rows, so a new node type still works (see gui/README.md).

import { Body } from "./Body";
import type { DrawingProps } from "./types";

export function GenericNode({ nodeType, values, onSelect }: DrawingProps) {
  return (
    <svg viewBox="0 0 200 200" className="w-full" aria-hidden="true">
      <Body />
      {nodeType.controls.slice(0, 6).map((c, k) => (
        <g key={c.index} onClick={() => onSelect(c.index)} style={{ cursor: "pointer" }}>
          <text x="30" y={52 + k * 22} fontSize="12" fill="#8b92a3">{c.display || c.label}</text>
          <text x="170" y={52 + k * 22} fontSize="12" textAnchor="end" fill="#e8ebf1">
            {typeof values[c.index] === "number" ? Number(values[c.index].toFixed(3)) : "–"}
          </text>
        </g>
      ))}
    </svg>
  );
}
