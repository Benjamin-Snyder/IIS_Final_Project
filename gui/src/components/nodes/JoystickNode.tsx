// joystick: a round base, a stick that follows X/Y live, a faint deadzone
// ring (and an even fainter release ring) from the mapping, and the click
// drawn as the stick pressing in. PROTOCOL.md: X -1 = left, Y -1 = up.

import { motion } from "framer-motion";
import { key, usePulse } from "../../lib/store";
import { ACCENT, Body, Glow, SPRING, useSvgId } from "./Body";
import { controlIndex, type DrawingProps } from "./types";

const R = 74; // base radius
const TRAVEL = 52; // how far the stick's centre can move from the middle

function setting(m: Record<string, unknown> | undefined, name: string, fallback: number) {
  const v = m?.[name];
  return typeof v === "number" ? v : fallback;
}

export function JoystickNode({ slot, nodeType, values, mappings, catalog, pulses, highlight, onSelect }: DrawingProps) {
  const ix = controlIndex(nodeType, "x");
  const iy = controlIndex(nodeType, "y");
  const ic = controlIndex(nodeType, "click");
  const x = values[ix] ?? 0;
  const y = values[iy] ?? 0;
  const mx = mappings.find((m) => m.control === ix);
  const my = mappings.find((m) => m.control === iy);
  const deadzone = setting(mx ?? my, "deadzone", catalog.defaults.deadzone ?? 0.3);
  const release = setting(mx ?? my, "deactivate_at", catalog.defaults.deactivate_at ?? 0.2);
  const clicked = values[ic] === 1;
  const flashing = usePulse(pulses[key(slot, ic)]);
  const pressed = clicked || flashing;
  const glowId = useSvgId("glow");
  const baseId = useSvgId("base");
  const capId = useSvgId("cap");

  const dirs = [
    { name: "up", active: y < -deadzone, d: "M100 34 l-7 8 h14 z", control: iy },
    { name: "down", active: y > deadzone, d: "M100 166 l-7 -8 h14 z", control: iy },
    { name: "left", active: x < -deadzone, d: "M34 100 l8 -7 v14 z", control: ix },
    { name: "right", active: x > deadzone, d: "M166 100 l-8 -7 v14 z", control: ix },
  ];

  return (
    <svg viewBox="0 0 200 200" className="w-full" aria-hidden="true">
      <defs>
        <Glow id={glowId} />
        <radialGradient id={baseId} cx="50%" cy="45%" r="60%">
          <stop offset="0" stopColor="#1c2029" />
          <stop offset="1" stopColor="#11141a" />
        </radialGradient>
        <radialGradient id={capId} cx="40%" cy="35%" r="70%">
          <stop offset="0" stopColor="#3a4150" />
          <stop offset="1" stopColor="#242934" />
        </radialGradient>
      </defs>
      <Body />
      <circle
        cx="100"
        cy="100"
        r={R}
        fill={`url(#${baseId})`}
        stroke={highlight === ix || highlight === iy ? ACCENT : "rgba(255,255,255,0.07)"}
        strokeWidth={highlight === ix || highlight === iy ? 1.6 : 1}
        style={{ cursor: "pointer" }}
        onClick={() => onSelect(ix)}
      />
      {/* release point (fainter) and deadzone ring */}
      <circle cx="100" cy="100" r={TRAVEL * release} fill="none" stroke="rgba(255,255,255,0.06)" strokeDasharray="2 4" />
      <circle cx="100" cy="100" r={TRAVEL * deadzone} fill="none" stroke="rgba(91,140,255,0.35)" strokeDasharray="3 4" />
      <path d="M100 52 V148 M52 100 H148" stroke="rgba(255,255,255,0.035)" />
      {dirs.map((d) => (
        <motion.path
          key={d.name}
          d={d.d}
          animate={{ fill: d.active ? "#5b8cff" : "#3a4050", opacity: d.active ? 1 : 0.6 }}
          transition={{ duration: 0.12 }}
          filter={d.active ? `url(#${glowId})` : undefined}
          style={{ cursor: "pointer" }}
          onClick={() => onSelect(d.control)}
        />
      ))}
      {/* the stick */}
      <motion.g
        initial={false}
        animate={{ x: 100 + x * TRAVEL, y: 100 + y * TRAVEL }}
        transition={SPRING}
        style={{ cursor: "pointer" }}
        onClick={() => onSelect(ic)}
        data-x={x}
        data-y={y}
      >
        <circle r="27" fill="rgba(0,0,0,0.4)" transform="translate(1.5 3)" />
        <motion.circle
          r="24"
          fill={`url(#${capId})`}
          animate={{ scale: pressed ? 0.84 : 1 }}
          transition={{ duration: 0.1 }}
          stroke={pressed || highlight === ic ? ACCENT : "rgba(255,255,255,0.12)"}
          strokeWidth={pressed ? 3 : highlight === ic ? 2 : 1}
          filter={pressed ? `url(#${glowId})` : undefined}
          data-pressed={pressed}
        />
        <circle r="12" fill="none" stroke="rgba(255,255,255,0.08)" />
      </motion.g>
    </svg>
  );
}
