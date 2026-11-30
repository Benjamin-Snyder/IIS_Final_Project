// buttons4: four round buttons in a PS3 diamond (△ top, ○ right, ✕ bottom, □ left).
// Buttons are placed by their catalog LABEL, so the firmware's control order
// (PROTOCOL.md) decides which one lights up.

import { motion } from "framer-motion";
import { key, usePulse } from "../../lib/store";
import { ACCENT, Body, Glow, useSvgId } from "./Body";
import type { DrawingProps } from "./types";

const POSITIONS: Record<string, [number, number]> = {
  triangle: [100, 50],
  circle: [150, 100],
  cross: [100, 150],
  square: [50, 100],
};

function Symbol({ label, color }: { label: string; color: string }) {
  const common = { fill: "none", stroke: color, strokeWidth: 2.6, strokeLinecap: "round" as const };
  switch (label) {
    case "triangle":
      return <path d="M0 -9 L8.5 6 L-8.5 6 Z" strokeLinejoin="round" {...common} />;
    case "circle":
      return <circle r="8.5" {...common} />;
    case "cross":
      return <path d="M-7 -7 L7 7 M7 -7 L-7 7" {...common} />;
    case "square":
      return <rect x="-7.5" y="-7.5" width="15" height="15" rx="1.5" {...common} />;
    default:
      return <circle r="3" fill={color} />;
  }
}

function RoundButton({
  label,
  pressed,
  pulse,
  highlight,
  glowId,
  onSelect,
}: {
  label: string;
  pressed: boolean;
  pulse: number | undefined;
  highlight: boolean;
  glowId: string;
  onSelect: () => void;
}) {
  const flashing = usePulse(pulse); // lit briefly even for a tap shorter than one frame
  const lit = pressed || flashing;
  const [x, y] = POSITIONS[label] ?? [100, 100];
  return (
    <motion.g
      style={{ x, y, cursor: "pointer" }}
      animate={{ scale: lit ? 0.92 : 1 }}
      transition={{ duration: 0.12 }}
      onClick={onSelect}
      data-lit={lit}
    >
      <circle r="27" fill="rgba(0,0,0,0.35)" />
      <motion.circle
        r="24"
        animate={{ fill: lit ? "#5b8cff" : "#262b36" }}
        transition={{ duration: lit ? 0.06 : 0.25 }}
        stroke={highlight ? ACCENT : "rgba(255,255,255,0.09)"}
        strokeWidth={highlight ? 2 : 1}
        filter={lit ? `url(#${glowId})` : undefined}
      />
      <Symbol label={label} color={lit ? "#0b1020" : "#a9b0c0"} />
    </motion.g>
  );
}

export function ButtonsNode({ slot, nodeType, values, pulses, highlight, onSelect }: DrawingProps) {
  const glowId = useSvgId("glow");
  return (
    <svg viewBox="0 0 200 200" className="w-full" aria-hidden="true">
      <defs>
        <Glow id={glowId} />
      </defs>
      <Body />
      <circle cx="100" cy="100" r="66" fill="none" stroke="rgba(255,255,255,0.04)" />
      {nodeType.controls.map((c) => (
        <RoundButton
          key={c.index}
          label={c.label}
          pressed={values[c.index] === 1}
          pulse={pulses[key(slot, c.index)]}
          highlight={highlight === c.index}
          glowId={glowId}
          onSelect={() => onSelect(c.index)}
        />
      ))}
    </svg>
  );
}
