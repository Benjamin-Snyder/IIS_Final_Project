// switch: a slide switch in a recessed track. On, the lever slides right and
// turns accent. It STAYS on (unlike a button).

import { motion } from "framer-motion";
import { DEPTH, DURATION, EASE_OUT, STROKE } from "../../lib/layout";
import { hit, markClass, outlineClass } from "./parts";
import { controlIndex, type DrawingProps, type NodeDrawing } from "./types";

const TRACK = { x: 36, y: 78, w: 128, h: 44, r: 10 };
const LEVER = { w: 56, h: 36, r: 7 };
const OFF_X = TRACK.x + 4;
const ON_X = TRACK.x + TRACK.w - 4 - LEVER.w;
const LEVER_Y = TRACK.y + 4;
const LABEL_Y = TRACK.y + TRACK.h + 26;

function Controls(p: DrawingProps) {
  const i = controlIndex(p.nodeType, "switch");
  const on = p.values[i] === 1;
  const outline = outlineClass(i, p);
  const mid = OFF_X + LEVER.w / 2;
  return (
    <g {...hit(i, p)} data-on={on}>
      {outline && (
        <rect x={TRACK.x - 6} y={TRACK.y - 6} width={TRACK.w + 12} height={TRACK.h + 12} rx={TRACK.r + 6}
          strokeWidth={STROKE} className={`fill-none ${outline}`} />
      )}
      <rect x={TRACK.x} y={TRACK.y} width={TRACK.w} height={TRACK.h} rx={TRACK.r} strokeWidth={STROKE}
        className="fill-bg stroke-line" />
      <motion.g initial={false} animate={{ x: on ? ON_X - OFF_X : 0 }} transition={{ duration: DURATION.base, ease: EASE_OUT }}>
        <rect x={OFF_X} y={LEVER_Y + DEPTH} width={LEVER.w} height={LEVER.h} rx={LEVER.r} className="fill-cap-shadow" />
        <rect x={OFF_X} y={LEVER_Y} width={LEVER.w} height={LEVER.h} rx={LEVER.r} strokeWidth={STROKE}
          className={`transition-colors duration-150 ease-out ${on ? "fill-accent stroke-accent" : "fill-cap stroke-line"}`} />
        <path d={[-6, 0, 6].map((dx) => `M${mid + dx} ${LEVER_Y + 11}V${LEVER_Y + LEVER.h - 11}`).join("")}
          strokeWidth={STROKE} strokeLinecap="round"
          className={`fill-none transition-colors duration-150 ease-out ${markClass(on)}`} />
      </motion.g>
      <text x={OFF_X + LEVER.w / 2} y={LABEL_Y} textAnchor="middle"
        className={`text-xs transition-colors duration-150 ease-out ${on ? "fill-fg-3" : "fill-fg-1"}`}>Off</text>
      <text x={ON_X + LEVER.w / 2} y={LABEL_Y} textAnchor="middle"
        className={`text-xs transition-colors duration-150 ease-out ${on ? "fill-fg-1" : "fill-fg-3"}`}>On</text>
    </g>
  );
}

export const SwitchDrawing: NodeDrawing = {
  Controls,
  anchor: (_control, { side }) => ({ x: side === "left" ? TRACK.x : TRACK.x + TRACK.w, y: TRACK.y + TRACK.h / 2 }),
};
