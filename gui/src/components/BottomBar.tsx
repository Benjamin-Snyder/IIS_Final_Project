// The status strip: keys the engine is holding right now, the last action it
// fired (so you can see it working), and where the grid is. Nothing in it
// moves unless something happened.

import { AnimatePresence, motion } from "framer-motion";
import { controlName, formatCombo, prettyAction } from "../lib/describe";
import { DURATION, EASE_OUT } from "../lib/layout";
import type { GridState } from "../lib/store";
import type { ActionEvent, Catalog } from "../lib/types";

function source(a: ActionEvent, grid: GridState, catalog: Catalog | null) {
  if (a.slot === null || a.control === null) return null;
  const node = grid.nodes[a.slot];
  const c = catalog?.node_types.find((t) => t.name === node?.node)?.controls[a.control];
  return `Slot ${a.slot}${c ? ` · ${controlName(c)}` : ""}`;
}

export function BottomBar({ grid, catalog }: { grid: GridState; catalog: Catalog | null }) {
  const last = grid.actions.at(-1);
  const c = grid.connection;
  const where = c.transport === "sim" ? "Simulated grid" : c.port ?? (c.transport === "serial" ? "Serial" : "");
  const from = last ? source(last, grid, catalog) : null;

  return (
    <footer className="relative z-10 flex h-10 shrink-0 items-center gap-6 border-t border-border px-6 text-sm">
      <div className="flex min-w-0 items-center gap-2" data-testid="held">
        <span className="text-fg-3">Holding</span>
        {grid.keysHeld.length === 0 ? (
          <span className="text-fg-2">No keys</span>
        ) : (
          grid.keysHeld.map((k) => (
            <kbd key={k} className="flex h-5 items-center rounded-control border border-accent/60 px-1 font-sans text-xs text-accent">
              {formatCombo(k, catalog ?? undefined)}
            </kbd>
          ))
        )}
      </div>

      <span className="h-4 w-px shrink-0 bg-border" />

      <div className="flex min-w-0 flex-1 items-center gap-2">
        <span className="shrink-0 text-fg-3">Last action</span>
        {!last && <span className="text-fg-2">None yet</span>}
        <AnimatePresence mode="popLayout" initial={false}>
          {last && (
            <motion.div
              key={last.seq}
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: DURATION.press, ease: EASE_OUT }}
              className="flex min-w-0 items-center gap-2"
              data-testid="last-action"
            >
              <span className="truncate text-fg-1">{prettyAction(last.text, catalog ?? undefined)}</span>
              {from && <span className="truncate text-fg-2">{from}</span>}
              <span className="shrink-0 tabular-nums text-fg-3">{Math.round(last.latency_ms)} ms</span>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <span className="shrink-0 text-fg-3">{where}</span>
    </footer>
  );
}
