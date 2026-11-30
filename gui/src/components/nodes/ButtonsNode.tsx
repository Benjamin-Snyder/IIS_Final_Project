// buttons4: four round keys in a PS3 diamond (△ top, ○ right, ✕ bottom,
// □ left), placed by catalog LABEL so the firmware's control order decides
// which one lights. A pressed key turns accent and drops 2 px.

import { STROKE } from "../../lib/layout";
import { key, usePulse } from "../../lib/store";
import { hit, markClass, outlineClass, RoundKey, rim } from "./parts";
import type { DrawingProps, NodeDrawing } from "./types";

const R = 22;
const POS: Record<string, [number, number]> = {
  triangle: [100, 48],
  circle: [152, 100],
  cross: [100, 152],
  square: [48, 100],
};

function Symbol({ label, x, y, pressed }: { label: string; x: number; y: number; pressed: boolean }) {
  const props = {
    className: `fill-none transition-colors duration-150 ease-out ${markClass(pressed)}`,
    strokeWidth: STROKE,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
  };
  switch (label) {
    case "triangle":
      return <path d={`M${x} ${y - 8}L${x + 8} ${y + 6}H${x - 8}Z`} {...props} />;
    case "circle":
      return <circle cx={x} cy={y} r={8} {...props} />;
    case "cross":
      return <path d={`M${x - 7} ${y - 7}L${x + 7} ${y + 7}M${x + 7} ${y - 7}L${x - 7} ${y + 7}`} {...props} />;
    default:
      return <rect x={x - 7} y={y - 7} width={14} height={14} rx={1} {...props} />;
  }
}

function Key({ index, label, p }: { index: number; label: string; p: DrawingProps }) {
  const pressed = p.values[index] === 1 || usePulse(p.pulses[key(p.slot, index)]); // sub-frame taps still show
  const [x, y] = POS[label] ?? [100, 100];
  return (
    <RoundKey cx={x} cy={y} r={R} pressed={pressed} outline={outlineClass(index, p)} {...hit(index, p)}
      data-testid={`key-${p.slot}-${index}`}>
      <Symbol label={label} x={x} y={y} pressed={pressed} />
    </RoundKey>
  );
}

function Controls(p: DrawingProps) {
  return (
    <g>
      {p.nodeType.controls.map((c) => (
        <Key key={c.index} index={c.index} label={c.label} p={p} />
      ))}
    </g>
  );
}

// Lines meet the keys one ROW (32) apart, top to bottom, so all four run
// straight: △ at 52, then the near side key, the far side key, ✕ at 148.
// The far key's line passes behind the near one.
const LINE_Y = { left: { triangle: 52, square: 84, circle: 116, cross: 148 },
  right: { triangle: 52, circle: 84, square: 116, cross: 148 } } as const;

export const ButtonsDrawing: NodeDrawing = {
  Controls,
  anchor: (control, { nodeType, side }) => {
    const label = nodeType.controls[control]?.label ?? "";
    const [x, y] = POS[label] ?? [100, 100];
    const lineY = LINE_Y[side][label as keyof (typeof LINE_Y)["left"]] ?? y;
    return rim(x, y, R, lineY, side);
  },
};
