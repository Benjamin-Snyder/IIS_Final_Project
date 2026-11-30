// The status strip: keys the engine is holding right now, the last action
// fired (so you can see the engine working), and where the grid is.

import { AnimatePresence, motion } from "framer-motion";
import { Zap } from "lucide-react";
import { useEffect, useState } from "react";
import { controlName, formatCombo, prettyAction } from "../lib/describe";
import type { GridState } from "../lib/store";
import type { ActionEvent, Catalog } from "../lib/types";

function useNow(ms = 1000) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), ms);
    return () => clearInterval(t);
  }, [ms]);
  return now;
}

function ago(seconds: number) {
  if (seconds < 2) return "just now";
  if (seconds < 60) return `${Math.floor(seconds)}s ago`;
  return `${Math.floor(seconds / 60)}m ago`;
}

function source(a: ActionEvent, grid: GridState, catalog: Catalog | null) {
  if (a.slot === null || a.control === null) return null;
  const node = grid.nodes[a.slot];
  const c = catalog?.node_types.find((t) => t.name === node?.node)?.controls[a.control];
  return `Slot ${a.slot}${c ? ` · ${controlName(c)}` : ""}`;
}

export function BottomBar({ grid, catalog }: { grid: GridState; catalog: Catalog | null }) {
  const now = useNow();
  const last = grid.actions.at(-1);
  const c = grid.connection;
  const where =
    c.transport === "sim" ? "Simulated grid" : c.port ? `Serial ${c.port}` : c.transport === "serial" ? "Serial" : "";

  return (
    <footer className="relative z-10 flex h-12 shrink-0 items-center gap-6 border-t border-line bg-surface/85 px-6 text-[12.5px] backdrop-blur">
      <div className="flex min-w-0 items-center gap-2" data-testid="held">
        <span className="text-faint">Holding</span>
        {grid.keysHeld.length === 0 ? (
          <span className="text-faint">nothing</span>
        ) : (
          grid.keysHeld.map((k) => (
            <kbd
              key={k}
              className="rounded-md border border-accent/40 bg-accent/10 px-1.5 py-0.5 font-sans text-[12px] font-medium text-accent"
            >
              {formatCombo(k, catalog ?? undefined)}
            </kbd>
          ))
        )}
      </div>

      <div className="flex min-w-0 flex-1 justify-center">
        <AnimatePresence mode="popLayout" initial={false}>
          {last && (
            <motion.div
              key={last.seq}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              transition={{ duration: 0.18 }}
              className="flex min-w-0 items-center gap-2"
              data-testid="last-action"
            >
              <Zap size={14} className="shrink-0 text-accent" />
              <span className="truncate font-medium text-ink">{prettyAction(last.text, catalog ?? undefined)}</span>
              {source(last, grid, catalog) && <span className="truncate text-muted">{source(last, grid, catalog)}</span>}
              <span className="shrink-0 text-faint">· {ago(now / 1000 - last.time)}</span>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      <div className="flex shrink-0 items-center gap-2 text-faint">
        <span>{where}</span>
        {where && <span>·</span>}
        <span>{grid.slots} slots</span>
      </div>
    </footer>
  );
}
