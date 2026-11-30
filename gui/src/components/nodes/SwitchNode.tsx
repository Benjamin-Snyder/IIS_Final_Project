// switch: a big toggle that flips. It STAYS on (unlike a button).

import { motion } from "framer-motion";
import { ACCENT, Body, Glow, SPRING, useSvgId } from "./Body";
import { controlIndex, type DrawingProps } from "./types";

export function SwitchNode({ nodeType, values, highlight, onSelect }: DrawingProps) {
  const i = controlIndex(nodeType, "switch");
  const on = values[i] === 1;
  const glowId = useSvgId("glow");
  return (
    <svg viewBox="0 0 200 200" className="w-full" aria-hidden="true">
      <defs>
        <Glow id={glowId} />
      </defs>
      <Body />
      <g style={{ cursor: "pointer" }} onClick={() => onSelect(i)} data-on={on}>
        <rect x="34" y="70" width="132" height="60" rx="30" fill="rgba(0,0,0,0.35)" />
        <motion.rect
          x="38"
          y="74"
          width="124"
          height="52"
          rx="26"
          animate={{ fill: on ? "#5b8cff" : "#262b36" }}
          transition={{ duration: 0.18 }}
          stroke={highlight === i ? ACCENT : "rgba(255,255,255,0.08)"}
          strokeWidth={highlight === i ? 2 : 1}
          filter={on ? `url(#${glowId})` : undefined}
        />
        <motion.g initial={false} animate={{ x: on ? 136 : 64, y: 100 }} transition={SPRING}>
          <circle r="22" fill="rgba(0,0,0,0.3)" transform="translate(1 2)" />
          <circle r="21" fill="#eef1f6" />
          <path d="M-5 -6 V6 M0 -6 V6 M5 -6 V6" stroke="#c3c9d4" strokeWidth="1.6" strokeLinecap="round" />
        </motion.g>
      </g>
      <text x="64" y="156" textAnchor="middle" fontSize="11" fontWeight="600" letterSpacing="1.5"
        fill={on ? "#596072" : "#c9cfdb"}>OFF</text>
      <text x="136" y="156" textAnchor="middle" fontSize="11" fontWeight="600" letterSpacing="1.5"
        fill={on ? "#5b8cff" : "#596072"}>ON</text>
    </svg>
  );
}
