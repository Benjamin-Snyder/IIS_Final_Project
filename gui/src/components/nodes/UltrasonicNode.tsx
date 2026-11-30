// ultrasonic: the sensor's two transducers and a distance gauge under them.
// The gauge fills (accent) to the hand's distance, with the profile's zone
// boundaries marked on it. 400 cm means nothing is in front of the sensor:
// the gauge empties. (The number itself is in the callout heading.)

import { motion } from "framer-motion";
import { useId } from "react";
import { zoneBoundaries } from "../../lib/describe";
import { DEPTH, SPRING, STROKE } from "../../lib/layout";
import { hit, outlineClass } from "./parts";
import { controlIndex, type DrawingProps, type NodeDrawing } from "./types";

const CANS = [60, 140];
const CAN_Y = 68;
const CAN_R = 30;
const BAR = { x: 24, y: 136, w: 152, h: 10 };

/** The part of the range the gauge shows: where hands usually are, not all 400 cm. */
export function gaugeMax(boundaries: number[], hi: number) {
  return Math.min(hi - 2, Math.max(60, (boundaries.at(-1) ?? 0) * 1.6));
}

function Controls(p: DrawingProps) {
  const i = controlIndex(p.nodeType, "distance");
  const kind = p.catalog.kinds[p.nodeType.controls[i]?.kind ?? "distance"];
  const [lo, hi] = kind?.range ?? [2, 400];
  const none = kind?.no_detection ?? hi;
  const value = p.values[i] ?? none;
  const noHand = value >= none;
  const m = p.mappings.find((x) => x.control === i);
  const zones = m?.mode === "zones" ? zoneBoundaries(m, p.catalog, "distance") : [];
  const step = m?.mode === "steps" ? (typeof m.step === "number" ? m.step : p.catalog.defaults.distance_step) : null;
  const max = gaugeMax(zones, hi);
  const xOf = (v: number) => BAR.x + (Math.min(Math.max(v, lo), max) - lo) / (max - lo) * BAR.w;
  const fill = noHand ? 0 : xOf(value) - BAR.x;
  const clip = `gauge-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const outline = outlineClass(i, p);

  return (
    <g {...hit(i, p)}>
      {outline && (
        <rect x={CANS[0] - CAN_R - 6} y={CAN_Y - CAN_R - 6} width={CANS[1] - CANS[0] + 2 * CAN_R + 12}
          height={2 * CAN_R + 12 + DEPTH} rx={CAN_R + 6} strokeWidth={STROKE} className={`fill-none ${outline}`} />
      )}
      {CANS.map((cx) => (
        <g key={cx}>
          <circle cx={cx} cy={CAN_Y + DEPTH} r={CAN_R} className="fill-cap-shadow" />
          <circle cx={cx} cy={CAN_Y} r={CAN_R} strokeWidth={STROKE} className="fill-cap stroke-line" />
          <circle cx={cx} cy={CAN_Y} r={20} strokeWidth={STROKE} className="fill-bg stroke-line" />
          <circle cx={cx} cy={CAN_Y} r={11} strokeWidth={STROKE} className="fill-none stroke-line" />
          <circle cx={cx} cy={CAN_Y} r={3} className="fill-line" />
        </g>
      ))}
      <defs>
        <clipPath id={clip}>
          <rect x={BAR.x} y={BAR.y} width={BAR.w} height={BAR.h} rx={BAR.h / 2} />
        </clipPath>
      </defs>
      <rect x={BAR.x} y={BAR.y} width={BAR.w} height={BAR.h} rx={BAR.h / 2} className="fill-bg" />
      <g clipPath={`url(#${clip})`}>
        <motion.rect x={BAR.x} y={BAR.y} height={BAR.h} initial={false} animate={{ width: fill }} transition={SPRING}
          className="fill-accent" data-fill={noHand ? "none" : value} />
      </g>
      {zones.filter((b) => b < max).map((b) => (
        <g key={b}>
          <path d={`M${xOf(b)} ${BAR.y - 4}V${BAR.y + BAR.h + 4}`} strokeWidth={STROKE} className="stroke-fg-3" />
          <text x={xOf(b)} y={BAR.y + BAR.h + 20} textAnchor="middle" className="text-xs tabular-nums fill-fg-3">{b}</text>
        </g>
      ))}
      {step !== null && step > 0 &&
        Array.from({ length: Math.min(40, Math.floor((max - lo) / step)) }, (_, k) => xOf(lo + (k + 1) * step)).map((x) => (
          <path key={x} d={`M${x} ${BAR.y + BAR.h + 4}V${BAR.y + BAR.h + 8}`} strokeWidth={STROKE} className="stroke-line" />
        ))}
      <rect x={BAR.x} y={BAR.y} width={BAR.w} height={BAR.h} rx={BAR.h / 2} strokeWidth={STROKE}
        className="fill-none stroke-line" />
    </g>
  );
}

export const UltrasonicDrawing: NodeDrawing = {
  Controls,
  anchor: (_control, { side }) => ({ x: side === "left" ? CANS[0] - CAN_R : CANS[1] + CAN_R, y: CAN_Y }),
};
