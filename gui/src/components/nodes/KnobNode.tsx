// knob (no current hardware, kept for testing): a dial that turns live, with
// its value as an accent arc on the scale around it.

import { motion } from "framer-motion";
import { zoneBoundaries } from "../../lib/describe";
import { DEPTH, SPRING, STROKE } from "../../lib/layout";
import { hit, outlineClass } from "./parts";
import { controlIndex, type DrawingProps, type NodeDrawing } from "./types";

const C = 100;
const DIAL = 52;
const SCALE = 70;
const START = -135; // degrees at 0.0
const SWEEP = 270; // degrees from 0.0 to 1.0

function polar(r: number, deg: number) {
  const a = ((deg - 90) * Math.PI) / 180;
  return { x: C + r * Math.cos(a), y: C + r * Math.sin(a) };
}

function arc(r: number, from: number, to: number) {
  const a = polar(r, from);
  const b = polar(r, to);
  return `M${a.x} ${a.y}A${r} ${r} 0 ${to - from > 180 ? 1 : 0} 1 ${b.x} ${b.y}`;
}

function tick(deg: number) {
  const a = polar(SCALE + 4, deg);
  const b = polar(SCALE + 10, deg);
  return `M${a.x} ${a.y}L${b.x} ${b.y}`;
}

function Controls(p: DrawingProps) {
  const i = controlIndex(p.nodeType, "knob");
  const v = Math.min(1, Math.max(0, p.values[i] ?? 0));
  const angle = START + v * SWEEP;
  const m = p.mappings.find((x) => x.control === i);
  const zones = m?.mode === "zones" ? zoneBoundaries(m, p.catalog, p.nodeType.controls[i]?.kind ?? "knob") : [];
  const outline = outlineClass(i, p);
  return (
    <g {...hit(i, p)}>
      <path d={arc(SCALE, START, START + SWEEP)} strokeWidth={STROKE} strokeLinecap="round" className="fill-none stroke-line" />
      {v > 0.002 && (
        <path d={arc(SCALE, START, angle)} strokeWidth={STROKE} strokeLinecap="round" className="fill-none stroke-accent" />
      )}
      <path d={[0, 0.5, 1, ...zones].map((z) => tick(START + z * SWEEP)).join("")} strokeWidth={STROKE}
        strokeLinecap="round" className="stroke-fg-3" />
      {outline && <circle cx={C} cy={C + 1} r={DIAL + 6} strokeWidth={STROKE} className={`fill-none ${outline}`} />}
      <circle cx={C} cy={C + DEPTH} r={DIAL} className="fill-cap-shadow" />
      <circle cx={C} cy={C} r={DIAL} strokeWidth={STROKE} className="fill-cap stroke-line" />
      {/* Framer Motion turns an SVG group around its own bounding box, so the
          invisible full-dial circle puts that box's centre on the dial's. */}
      <motion.g initial={false} animate={{ rotate: angle }} transition={SPRING} data-angle={angle}>
        <circle cx={C} cy={C} r={DIAL} className="fill-none" />
        <path d={`M${C} ${C - DIAL + 10}V${C - DIAL + 26}`} strokeWidth={STROKE} strokeLinecap="round" className="stroke-fg-1" />
      </motion.g>
    </g>
  );
}

export const KnobDrawing: NodeDrawing = {
  Controls,
  anchor: (_control, { side }) => ({ x: side === "left" ? C - DIAL : C + DIAL, y: C }),
};
