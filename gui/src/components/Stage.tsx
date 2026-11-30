// The device view: one fixed-coordinate composition (gui/DESIGN.md, "The
// device"), scaled as a whole to fit the window:
//
//   [left callouts] [gutter] [plate, 2 x 2] [gutter] [right callouts]
//
// The plate, the modules and the leader lines are one SVG, layered so lines
// pass BEHIND raised parts: plate -> module bodies -> lines -> controls ->
// line dots. The callouts are HTML (real buttons), positioned from the same
// geometry (lib/stage.ts). When the side panel opens it takes the right
// column's place and the composition slides left to make room.

import { AnimatePresence, motion } from "framer-motion";
import { useLayoutEffect, useRef, useState, type RefObject } from "react";
import type { ConnectionView, Tone } from "../lib/connection";
import { DOT, DURATION, EASE_OUT, HEADER, PANEL, PLATE_X, STAGE_PAD, stageWidth } from "../lib/layout";
import type { GridState } from "../lib/store";
import type { Catalog, ProfileJson } from "../lib/types";
import { SlotCallouts } from "./Callouts";
import { ModuleBody, Plate } from "./Plate";
import { EMPTY, useStageModel, type SlotModel } from "./stageModel";

type Selection = { slot: number; control: number };

interface Props {
  grid: GridState;
  view: ConnectionView;
  catalog: Catalog | null;
  profile: ProfileJson | null;
  profileError: string | null;
  selected: Selection | null;
  panelOpen: boolean;
  onSelect: (slot: number, control: number) => void;
}

const ease = { duration: DURATION.base, ease: EASE_OUT };
const swap = { initial: { opacity: 0, y: -8 }, animate: { opacity: 1, y: 0 }, exit: { opacity: 0, y: -8 }, transition: ease };
const fade = { initial: { opacity: 0 }, animate: { opacity: 1 }, exit: { opacity: 0 }, transition: ease };

const TONE_DOT: Record<Tone, string> = { ok: "bg-ok", warn: "bg-warn", bad: "bg-bad", neutral: "bg-fg-3" };

function useSize(ref: RefObject<HTMLElement | null>) {
  const [size, setSize] = useState({ width: 0, height: 0 });
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([entry]) =>
      setSize({ width: entry.contentRect.width, height: entry.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, [ref]);
  return size;
}

/** Scale and position that fit the stage into the space left of the panel:
 *  centred in the window, but always below the title. */
function fit(box: { width: number; height: number }, width: number, height: number, panelOpen: boolean) {
  const top = STAGE_PAD + HEADER;
  if (!box.width) return { x: STAGE_PAD, y: top, scale: 1 }; // not measured (tests)
  const availW = box.width - (panelOpen ? PANEL : 0) - 2 * STAGE_PAD;
  const availH = box.height - top - STAGE_PAD;
  const scale = Math.max(0.5, Math.min(1, availW / width, availH / height));
  return {
    x: Math.round(STAGE_PAD + Math.max(0, (availW - width * scale) / 2)),
    y: Math.round(Math.max(top, (box.height - height * scale) / 2)),
    scale,
  };
}

function headerMeta(grid: GridState, loading: boolean) {
  if (loading) return ""; // the status line below says what's happening
  const count = Object.keys(grid.nodes).length;
  return `${grid.slots} slots · ${count === 0 ? "No nodes" : `${count} node${count === 1 ? "" : "s"}`}`;
}

export function Stage({ grid, view, catalog, profile, profileError, selected, panelOpen, onSelect }: Props) {
  const area = useRef<HTMLDivElement>(null);
  const box = useSize(area);
  const [hover, setHover] = useState<Selection | null>(null);
  const loading = catalog === null || grid.profile === null;
  const model = useStageModel(grid.slots, grid.nodes, catalog, profile, !loading);
  const { layout, plate } = model;
  const fullWidth = stageWidth(plate.width, true);
  const width = stageWidth(plate.width, !panelOpen);
  const height = layout.height;
  const place = fit(box, width, height, panelOpen);
  const dim = !view.live && !loading;
  const notice = view.banner
    ? { text: view.banner, tone: view.tone }
    : profileError
      ? { text: profileError, tone: "bad" as const }
      : null;

  const lineState = (slot: number, control: number) =>
    selected?.slot === slot && selected.control === control
      ? "selected"
      : hover?.slot === slot && hover.control === control
        ? "hover"
        : "idle";
  const hidden = (m: SlotModel) => panelOpen && m.side === "right";
  const slotKey = (m: SlotModel) => `${m.slot}:${m.node ?? "empty"}`;
  const groupOf = (slot: number) => layout.groups.find((g) => g.slot === slot);

  return (
    <div ref={area} className="relative min-h-0 flex-1 overflow-auto">
      {/* The title stays at the top, its text in line with the callouts' text. */}
      <motion.div
        className="absolute left-0 top-8"
        initial={false}
        animate={{ x: place.x + Math.round(8 * place.scale) }}
        transition={ease}
      >
        <div className="flex h-7 items-baseline gap-3">
          <h1 className="text-lg font-semibold text-fg-1">Grid</h1>
          <span className="text-sm text-fg-2">{headerMeta(grid, loading)}</span>
        </div>
        <div role="status" className="mt-2 flex min-h-5 max-w-3xl items-start gap-2 text-sm">
          {notice && (
            <>
              <span className="flex h-5 shrink-0 items-center">
                <span className={`size-2 rounded-full ${TONE_DOT[notice.tone]}`} />
              </span>
              <span className="text-fg-1">{notice.text}</span>
            </>
          )}
        </div>
      </motion.div>

      <div style={{ width: place.x + width * place.scale + STAGE_PAD, height: place.y + height * place.scale + STAGE_PAD }}>
        <motion.div
          className="absolute left-0 top-0"
          style={{ width: fullWidth, height, originX: 0, originY: 0 }}
          initial={false}
          animate={{ x: place.x, y: place.y, scale: place.scale }}
          transition={ease}
        >
          <motion.div
            className="relative"
            style={{ width: fullWidth, height: layout.height }}
            initial={false}
            animate={{ opacity: dim ? 0.4 : 1 }}
            transition={ease}
            data-testid="device"
            data-live={view.live}
          >
            <svg width={fullWidth} height={layout.height} viewBox={`0 0 ${fullWidth} ${layout.height}`}
              className="absolute left-0 top-0 overflow-visible" aria-hidden="true">
              <g transform={`translate(${PLATE_X} ${layout.plateY})`}>
                <Plate slots={grid.slots} width={plate.width} height={plate.height} />
                {model.slots.map((m) => (
                  <AnimatePresence key={m.slot} initial={false}>
                    {m.drawing && (
                      <motion.g key={slotKey(m)} {...swap}>
                        <g transform={`translate(${m.origin.x} ${m.origin.y})`}>
                          <ModuleBody />
                        </g>
                      </motion.g>
                    )}
                  </AnimatePresence>
                ))}
              </g>

              {model.slots.map((m) => {
                const group = groupOf(m.slot);
                return (
                  <motion.g key={m.slot} initial={false} animate={{ opacity: hidden(m) ? 0 : 1 }} transition={ease}>
                    <AnimatePresence initial={false}>
                      {group && (
                        <motion.g key={slotKey(m)} {...fade}>
                          {group.blocks.map((b) => {
                            const state = b.control === EMPTY ? "idle" : lineState(m.slot, b.control);
                            return (
                              <path key={b.control} d={b.path} strokeWidth={1}
                                className={`fill-none transition-colors duration-150 ease-out ${
                                  state === "selected" ? "stroke-accent" : state === "hover" ? "stroke-fg-3" : "stroke-line"
                                }`} />
                            );
                          })}
                        </motion.g>
                      )}
                    </AnimatePresence>
                  </motion.g>
                );
              })}

              <g transform={`translate(${PLATE_X} ${layout.plateY})`}>
                {model.slots.map((m) => (
                  <AnimatePresence key={m.slot} initial={false}>
                    {m.drawing && m.nodeType && catalog && (
                      <motion.g key={slotKey(m)} {...swap} data-node={m.node}>
                        <g transform={`translate(${m.origin.x} ${m.origin.y})`}>
                          <m.drawing.Controls
                            slot={m.slot}
                            nodeType={m.nodeType}
                            values={grid.nodes[m.slot]?.values ?? []}
                            mappings={m.mappings}
                            catalog={catalog}
                            pulses={grid.pulses}
                            selected={selected?.slot === m.slot ? selected.control : null}
                            hovered={hover?.slot === m.slot ? hover.control : null}
                            onSelect={(control) => onSelect(m.slot, control)}
                            onHover={(control) => setHover(control === null ? null : { slot: m.slot, control })}
                          />
                        </g>
                      </motion.g>
                    )}
                  </AnimatePresence>
                ))}
              </g>

              {model.slots.map((m) => {
                const group = groupOf(m.slot);
                return (
                  <motion.g key={m.slot} initial={false} animate={{ opacity: hidden(m) ? 0 : 1 }} transition={ease}>
                    <AnimatePresence initial={false}>
                      {group && (
                        <motion.g key={slotKey(m)} {...fade}>
                          {group.blocks.map((b) => {
                            const state = b.control === EMPTY ? "idle" : lineState(m.slot, b.control);
                            return (
                              <circle key={b.control} cx={b.anchor.x} cy={Math.round(b.anchor.y) + 0.5} r={DOT}
                                className={`transition-colors duration-150 ease-out ${
                                  state === "selected" ? "fill-accent" : state === "hover" ? "fill-fg-2" : "fill-fg-3"
                                }`} />
                            );
                          })}
                        </motion.g>
                      )}
                    </AnimatePresence>
                  </motion.g>
                );
              })}
            </svg>

            {(["left", "right"] as const).map((side) => (
              <motion.div
                key={side}
                initial={false}
                animate={{ opacity: side === "right" && panelOpen ? 0 : 1 }}
                transition={ease}
                inert={side === "right" && panelOpen}
                aria-hidden={(side === "right" && panelOpen) || undefined}
              >
                {model.slots.filter((m) => m.side === side).map((m) => {
                  const group = groupOf(m.slot);
                  return (
                    <AnimatePresence key={m.slot} initial={false}>
                      {group && (
                        <motion.div key={slotKey(m)} {...fade}>
                          <SlotCallouts
                            group={group}
                            model={m}
                            values={grid.nodes[m.slot]?.values}
                            catalog={catalog}
                            actionPulses={grid.actionPulses}
                            selected={selected?.slot === m.slot ? selected.control : null}
                            hovered={hover?.slot === m.slot ? hover.control : null}
                            live={view.live}
                            onSelect={(control) => onSelect(m.slot, control)}
                            onHover={(control) => setHover(control === null ? null : { slot: m.slot, control })}
                          />
                        </motion.div>
                      )}
                    </AnimatePresence>
                  );
                })}
              </motion.div>
            ))}
          </motion.div>
        </motion.div>
      </div>
    </div>
  );
}
