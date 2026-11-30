// joystick: a round well with the stick in it. The stick follows X/Y live;
// a direction mark turns accent once the stick is past the deadzone; the
// click presses the stick down. PROTOCOL.md: X -1 = left, Y -1 = up.

import { motion } from "framer-motion";
import { SPRING, STROKE } from "../../lib/layout";
import { key, usePulse } from "../../lib/store";
import { hit, markClass, outlineClass, RoundKey, rim } from "./parts";
import { controlIndex, type DrawingProps, type NodeDrawing } from "./types";

const C = 100; // centre
const WELL = 76;
const GATE = 60; // how far the stick's edge can go
const MARK = 66; // distance of the direction marks from the centre
const STICK = 28;
const TRAVEL = GATE - STICK - 2;

const CHEVRONS = {
  up: `M${C - 6} ${C - MARK + 3}L${C} ${C - MARK - 3}L${C + 6} ${C - MARK + 3}`,
  down: `M${C - 6} ${C + MARK - 3}L${C} ${C + MARK + 3}L${C + 6} ${C + MARK - 3}`,
  left: `M${C - MARK + 3} ${C - 6}L${C - MARK - 3} ${C}L${C - MARK + 3} ${C + 6}`,
  right: `M${C + MARK - 3} ${C - 6}L${C + MARK + 3} ${C}L${C + MARK - 3} ${C + 6}`,
};

function deadzone(p: DrawingProps, control: number) {
  const v = p.mappings.find((m) => m.control === control)?.deadzone;
  return typeof v === "number" ? v : (p.catalog.defaults.deadzone ?? 0.3);
}

function Controls(p: DrawingProps) {
  const ix = controlIndex(p.nodeType, "x");
  const iy = controlIndex(p.nodeType, "y");
  const ic = controlIndex(p.nodeType, "click");
  const x = p.values[ix] ?? 0;
  const y = p.values[iy] ?? 0;
  const pressed = p.values[ic] === 1 || usePulse(p.pulses[key(p.slot, ic)]);
  const dx = deadzone(p, ix);
  const dy = deadzone(p, iy);
  const marks = [
    { name: "up", control: iy, active: y < -dy },
    { name: "down", control: iy, active: y > dy },
    { name: "left", control: ix, active: x < -dx },
    { name: "right", control: ix, active: x > dx },
  ] as const;
  // A selected or hovered axis shows its line through the well.
  const axisGuide = (control: number, d: string) => {
    const cls = outlineClass(control, p);
    return cls && <path d={d} className={`fill-none ${cls}`} strokeWidth={STROKE} strokeDasharray="2 4" />;
  };

  return (
    <g>
      <g {...hit(ix, p)}>
        <circle cx={C} cy={C} r={WELL} strokeWidth={STROKE} className="fill-bg stroke-line" />
        <circle cx={C} cy={C} r={GATE} strokeWidth={STROKE} className="fill-none stroke-line" />
      </g>
      {axisGuide(ix, `M${C - GATE} ${C}H${C + GATE}`)}
      {axisGuide(iy, `M${C} ${C - GATE}V${C + GATE}`)}
      {marks.map((m) => (
        <g key={m.name} {...hit(m.control, p)} data-direction={m.name} data-active={m.active}>
          <circle cx={m.name === "left" ? C - MARK : m.name === "right" ? C + MARK : C}
            cy={m.name === "up" ? C - MARK : m.name === "down" ? C + MARK : C} r={9} className="fill-transparent" />
          <path d={CHEVRONS[m.name]} strokeWidth={STROKE} strokeLinecap="round" strokeLinejoin="round"
            className={`fill-none transition-colors duration-150 ease-out ${m.active ? "stroke-accent" : "stroke-fg-3"}`} />
        </g>
      ))}
      <motion.g initial={false} animate={{ x: x * TRAVEL, y: y * TRAVEL }} transition={SPRING} data-x={x} data-y={y}>
        <RoundKey cx={C} cy={C} r={STICK} pressed={pressed} outline={outlineClass(ic, p)} {...hit(ic, p)}>
          <circle cx={C} cy={C} r={17} strokeWidth={STROKE}
            className={`fill-none transition-colors duration-150 ease-out ${markClass(pressed)}`} />
        </RoundKey>
      </motion.g>
    </g>
  );
}

export const JoystickDrawing: NodeDrawing = {
  Controls,
  // Top to bottom: Y axis (beside the up mark), X axis (outside the near side
  // mark), the click (on the stick's rim). The first two run straight.
  anchor: (control, { nodeType, side }) => {
    const out = side === "left" ? -1 : 1;
    const label = nodeType.controls[control]?.label;
    if (label === "y") return { x: C + out * 12, y: C - 64 }; // 64 = the X block's line, 2 rows above
    if (label === "x") return { x: C + out * (MARK + 8), y: C };
    return rim(C, C, STICK, C + 24, side);
  },
};
