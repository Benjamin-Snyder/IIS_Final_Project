// knob (no current hardware, kept for testing): a dial that turns live.

import { motion } from "framer-motion";
import { ACCENT, Body, SPRING, useSvgId } from "./Body";
import { controlIndex, type DrawingProps } from "./types";

const START = -135; // degrees at value 0.0
const SWEEP = 270; // degrees from 0.0 to 1.0

function arc(r: number, from: number, to: number) {
  const p = (deg: number) => {
    const a = ((deg - 90) * Math.PI) / 180;
    return `${100 + r * Math.cos(a)} ${100 + r * Math.sin(a)}`;
  };
  return `M ${p(from)} A ${r} ${r} 0 ${to - from > 180 ? 1 : 0} 1 ${p(to)}`;
}

export function KnobNode({ nodeType, values, highlight, onSelect }: DrawingProps) {
  const i = controlIndex(nodeType, "knob");
  const v = Math.min(1, Math.max(0, values[i] ?? 0));
  const angle = START + v * SWEEP;
  const capId = useSvgId("knob");
  return (
    <svg viewBox="0 0 200 200" className="w-full" aria-hidden="true">
      <defs>
        <radialGradient id={capId} cx="40%" cy="35%" r="75%">
          <stop offset="0" stopColor="#373e4c" />
          <stop offset="1" stopColor="#1f242e" />
        </radialGradient>
      </defs>
      <Body />
      <g style={{ cursor: "pointer" }} onClick={() => onSelect(i)}>
        {Array.from({ length: 11 }, (_, k) => {
          const a = START + (k * SWEEP) / 10;
          return (
            <line key={k} x1="100" y1="26" x2="100" y2={k % 5 ? 31 : 34} stroke="rgba(255,255,255,0.18)"
              strokeWidth="1.5" transform={`rotate(${a} 100 100)`} />
          );
        })}
        <path d={arc(64, START, START + SWEEP)} fill="none" stroke="#232834" strokeWidth="5" strokeLinecap="round" />
        {v > 0.002 && (
          <path d={arc(64, START, angle)} fill="none" stroke={ACCENT} strokeWidth="5" strokeLinecap="round" />
        )}
        <circle cx="100" cy="100" r="50" fill={`url(#${capId})`}
          stroke={highlight === i ? ACCENT : "rgba(255,255,255,0.1)"} strokeWidth={highlight === i ? 2 : 1} />
        {/* Framer Motion rotates an SVG group around its own bounding box, so an
            invisible full-dial circle makes that box's centre the dial's centre. */}
        <motion.g initial={false} animate={{ rotate: angle }} transition={SPRING} data-angle={angle}>
          <circle cx="100" cy="100" r="50" fill="none" />
          <line x1="100" y1="58" x2="100" y2="74" stroke="#eef1f6" strokeWidth="4" strokeLinecap="round" />
        </motion.g>
        <text x="100" y="105" textAnchor="middle" fontSize="13" fontWeight="600" fill="#c9cfdb"
          style={{ fontVariantNumeric: "tabular-nums" }}>{Math.round(v * 100)}%</text>
      </g>
    </svg>
  );
}
