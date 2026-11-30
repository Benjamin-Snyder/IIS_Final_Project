import { AnimatePresence, MotionConfig } from "framer-motion";
import { useCallback, useEffect, useState } from "react";
import { BottomBar } from "./components/BottomBar";
import { LiveRegion } from "./components/LiveRegion";
import { SidePanel } from "./components/SidePanel";
import { Stage } from "./components/Stage";
import { Toasts } from "./components/Toasts";
import { TopBar } from "./components/TopBar";
import { connectionView } from "./lib/connection";
import { useCatalog, useEngineConnection } from "./lib/engine";
import { useGrid } from "./lib/store";
import { useDraft } from "./lib/useDraft";

export default function App() {
  useEngineConnection();
  const grid = useGrid();
  const catalog = useCatalog(grid.profileVersion);
  // The profile being edited (saved automatically); the stage shows it too, so callouts follow your edits.
  const draft = useDraft(grid.profile?.file ?? null, grid.profileVersion);
  const view = connectionView(grid);
  const [selected, setSelected] = useState<{ slot: number; control: number } | null>(null);

  const select = useCallback((slot: number, control: number) => setSelected({ slot, control }), []);
  const close = useCallback(() => setSelected(null), []);

  // The selected node was unplugged (or swapped): close its panel.
  useEffect(() => {
    if (selected && !grid.nodes[selected.slot]) setSelected(null);
  }, [grid.nodes, selected]);

  const panelOpen = selected !== null && catalog !== null;

  return (
    // reducedMotion="user": with "reduce motion" switched on in the OS, moves
    // and fades happen instantly instead of animating.
    <MotionConfig reducedMotion="user">
      <div className="flex h-full flex-col">
        <TopBar grid={grid} view={view} />
        <main className="relative flex min-h-0 flex-1">
          <Stage
            grid={grid}
            view={view}
            catalog={catalog}
            profile={draft.profile}
            profileError={draft.loadError}
            selected={selected}
            panelOpen={panelOpen}
            onSelect={select}
          />
          <AnimatePresence>
            {selected && catalog && (
              <SidePanel key="panel" selected={selected} grid={grid} catalog={catalog} draft={draft} onClose={close} />
            )}
          </AnimatePresence>
        </main>
        <BottomBar grid={grid} catalog={catalog} />
        <Toasts toasts={grid.toasts} />
        <LiveRegion view={view} />
      </div>
    </MotionConfig>
  );
}
