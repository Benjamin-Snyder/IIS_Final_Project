// The device: a base plate with one card per slot. Nodes animate in when
// plugged in and out when pulled (hot-swap). When the view isn't live (no
// grid, engine unreachable, stale layout), the last known layout stays on
// screen, dimmed, under a banner that says why.

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useEffect } from "react";
import { TriangleAlert } from "lucide-react";
import { otherNodeMappings, savedForNote } from "../lib/describe";
import type { ConnectionView } from "../lib/connection";
import type { GridState } from "../lib/store";
import type { Catalog, ProfileJson } from "../lib/types";
import { EmptySlot } from "./EmptySlot";
import { SlotCard } from "./SlotCard";

interface Props {
  grid: GridState;
  view: ConnectionView;
  catalog: Catalog | null;
  profile: ProfileJson | null;
  selected: { slot: number; control: number } | null;
  onSelect: (slot: number, control: number) => void;
}

const card = {
  initial: { opacity: 0, scale: 0.94, y: 10 },
  animate: { opacity: 1, scale: 1, y: 0 },
  exit: { opacity: 0, scale: 0.94, y: -6 },
  transition: { duration: 0.24, ease: [0.2, 0.8, 0.2, 1] as const },
};

export function DeviceView({ grid, view, catalog, profile, selected, onSelect }: Props) {
  const slots = Array.from({ length: grid.slots }, (_, i) => i);
  const types = new Map(catalog?.node_types.map((t) => [t.name, t]) ?? []);
  const loading = catalog === null || grid.profile === null;
  const reduced = useReducedMotion();

  // When the panel opens, the grid reflows: bring the selected card into view.
  useEffect(() => {
    if (selected === null) return;
    const t = setTimeout(() => {
      document.querySelector(`[data-testid="slot-${selected.slot}"]`)
        ?.scrollIntoView?.({ block: "nearest", behavior: reduced ? "auto" : "smooth" });
    }, 260);
    return () => clearTimeout(t);
  }, [selected?.slot, reduced]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div className="stage flex-1 overflow-auto">
      {/* Centred vertically, like a product on a stage. */}
      <div className="mx-auto flex min-h-full max-w-[1380px] flex-col justify-center gap-5 px-8 py-8">
        <div className="flex items-end justify-between px-1">
          <div>
            <h1 className="text-[22px] font-semibold tracking-tight">Your grid</h1>
            <p className="mt-0.5 text-[13px] text-muted">
              {grid.slots} slots · click a control to see what it does
            </p>
          </div>
        </div>

        <AnimatePresence>
          {view.banner && (
            <motion.div
              initial={{ opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.2 }}
              role="status"
              className="flex items-center gap-3 rounded-2xl border border-warn/30 bg-warn/10 px-4 py-3 text-[13px] text-warn"
            >
              <TriangleAlert size={16} className="shrink-0" />
              {view.banner}
            </motion.div>
          )}
        </AnimatePresence>

        <motion.div
          animate={{ opacity: view.live || loading ? 1 : 0.45, filter: view.live || loading ? "saturate(1)" : "saturate(0.4)" }}
          transition={{ duration: 0.3 }}
          className="@container rounded-[36px] border border-line bg-gradient-to-b from-[#12151b] to-[#0e1015] p-5 shadow-2xl shadow-black/50"
          data-testid="device"
          data-live={view.live}
        >
          {/* Columns follow the space the device actually has (it shrinks when
              the side panel is open), not the window width. */}
          <div className="grid grid-cols-1 gap-4 @xl:grid-cols-2 @4xl:grid-cols-4 @6xl:gap-5">
            {slots.map((slot) => {
              const node = grid.nodes[slot];
              const nodeType = node ? types.get(node.node) : undefined;
              return (
                <div key={slot} className="min-h-[400px]">
                  <AnimatePresence mode="popLayout" initial={false}>
                    {node && nodeType && catalog ? (
                      <motion.div key={`${slot}:${node.node}`} className="h-full" {...card}>
                        <SlotCard
                          slot={slot}
                          node={node}
                          nodeType={nodeType}
                          catalog={catalog}
                          profile={profile}
                          pulses={grid.pulses}
                          actionPulses={grid.actionPulses}
                          selected={selected?.slot === slot ? selected.control : null}
                          onSelect={onSelect}
                        />
                      </motion.div>
                    ) : (
                      <motion.div key={`${slot}:empty`} className="h-full" {...card}>
                        <EmptySlot
                          slot={slot}
                          loading={loading}
                          note={savedForNote(otherNodeMappings(profile, slot, null), catalog ?? undefined)}
                        />
                      </motion.div>
                    )}
                  </AnimatePresence>
                </div>
              );
            })}
          </div>
        </motion.div>
      </div>
    </div>
  );
}
