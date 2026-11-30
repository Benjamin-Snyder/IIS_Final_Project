// ultrasonic: the sensor, a live cm readout, and a vertical bar with the
// profile's zones and the hand's current distance. 400.0 cm means nothing is
// in front of the sensor: the readout says "No hand" and the marker hides.

import { motion } from "framer-motion";
import { zoneBoundaries } from "../../lib/describe";
import { ACCENT, Body, SPRING, useSvgId } from "./Body";
import { controlIndex, type DrawingProps } from "./types";

const TOP = 24; // y of the far end of the bar
const BOTTOM = 138; // y of the near end (the sensor)
const BAR_X = 128;
const BAR_W = 18;

function fmt(v: number) {
  return v >= 100 ? v.toFixed(0) : v.toFixed(1);
}

export function UltrasonicNode({ nodeType, values, mappings, catalog, highlight, onSelect }: DrawingProps) {
  const i = controlIndex(nodeType, "distance");
  const kind = catalog.kinds["distance"];
  const [lo, hi] = kind?.range ?? [2, 400];
  const none = kind?.no_detection ?? hi;
  const value = values[i] ?? none;
  const noHand = value >= none;
  const m = mappings.find((x) => x.control === i);
  const zones = m?.mode === "zones" ? zoneBoundaries(m, catalog, "distance") : [];
  const step = m?.mode === "steps" && typeof m.step === "number" ? m.step : null;
  // The bar shows where hands usually are, not all 400 cm.
  const barMax = Math.min(hi - 2, Math.max(60, (zones.at(-1) ?? 60) * 1.6));
  const yOf = (v: number) => BOTTOM - ((Math.min(Math.max(v, lo), barMax) - lo) / (barMax - lo)) * (BOTTOM - TOP);
  const edges = [lo, ...zones.filter((b) => b < barMax), barMax];
  const activeZone = noHand ? -1 : zones.filter((b) => value >= b).length;
  const clipId = useSvgId("bar");

  return (
    <svg viewBox="0 0 200 200" className="w-full" aria-hidden="true">
      <defs>
        <clipPath id={clipId}>
          <rect x={BAR_X} y={TOP} width={BAR_W} height={BOTTOM - TOP} rx={BAR_W / 2} />
        </clipPath>
      </defs>
      <Body />
      <g style={{ cursor: "pointer" }} onClick={() => onSelect(i)}>
        {/* readout */}
        {noHand ? (
          <text x="62" y="96" textAnchor="middle" fontSize="15" fontWeight="600" fill="#6b7285" data-readout="none">
            No hand
          </text>
        ) : (
          <>
            <text x="62" y="96" textAnchor="middle" fontSize="30" fontWeight="650" fill="#e8ebf1"
              style={{ fontVariantNumeric: "tabular-nums" }} data-readout={value}>
              {fmt(value)}
            </text>
            <text x="62" y="116" textAnchor="middle" fontSize="11" fill="#8b92a3" letterSpacing="1">cm</text>
          </>
        )}
        {/* the bar with its zones */}
        <rect x={BAR_X - 3} y={TOP - 3} width={BAR_W + 6} height={BOTTOM - TOP + 6} rx={(BAR_W + 6) / 2}
          fill="rgba(0,0,0,0.35)" stroke={highlight === i ? ACCENT : "rgba(255,255,255,0.06)"}
          strokeWidth={highlight === i ? 1.6 : 1} />
        <g clipPath={`url(#${clipId})`}>
          <rect x={BAR_X} y={TOP} width={BAR_W} height={BOTTOM - TOP} fill="#1f242e" />
          {edges.slice(0, -1).map((e, z) => (
            <motion.rect
              key={z}
              x={BAR_X}
              width={BAR_W}
              y={yOf(edges[z + 1])}
              height={yOf(e) - yOf(edges[z + 1])}
              animate={{ fill: z === activeZone ? "rgba(91,140,255,0.38)" : z % 2 ? "#232935" : "#1c2029" }}
              transition={{ duration: 0.15 }}
            />
          ))}
          {step !== null &&
            Array.from({ length: Math.min(40, Math.floor((barMax - lo) / step)) }, (_, k) => (
              <line key={k} x1={BAR_X} x2={BAR_X + BAR_W} y1={yOf(lo + (k + 1) * step)} y2={yOf(lo + (k + 1) * step)}
                stroke="rgba(255,255,255,0.08)" />
            ))}
        </g>
        {zones.filter((b) => b < barMax).map((b) => (
          <g key={b}>
            <line x1={BAR_X - 4} x2={BAR_X + BAR_W + 4} y1={yOf(b)} y2={yOf(b)} stroke="rgba(255,255,255,0.35)" />
            <text x={BAR_X - 8} y={yOf(b) + 3} textAnchor="end" fontSize="9" fill="#8b92a3">{b}</text>
          </g>
        ))}
        {/* the hand */}
        {!noHand && (
          <motion.g initial={false} animate={{ y: yOf(value) }} transition={SPRING} data-marker={value}>
            <rect x={BAR_X - 6} y={-2.5} width={BAR_W + 12} height={5} rx={2.5} fill={ACCENT} />
            {value > barMax && <path d={`M${BAR_X + BAR_W / 2} -12 l-5 6 h10 z`} fill={ACCENT} />}
          </motion.g>
        )}
        {/* the sensor face */}
        <rect x={BAR_X - 34} y="148" width="86" height="34" rx="11" fill="#11141a" stroke="rgba(255,255,255,0.07)" />
        {[BAR_X - 12, BAR_X + 30].map((cx) => (
          <g key={cx}>
            <circle cx={cx} cy="165" r="12" fill="#2a303c" />
            <circle cx={cx} cy="165" r="8" fill="#161a21" />
            <circle cx={cx} cy="165" r="3.5" fill="#2a303c" />
          </g>
        ))}
      </g>
    </svg>
  );
}
