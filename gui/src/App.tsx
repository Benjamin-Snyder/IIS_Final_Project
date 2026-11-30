import { AnimatePresence, MotionConfig, motion } from "framer-motion";
import { useCallback, useEffect, useState } from "react";
import { BottomBar } from "./components/BottomBar";
import { DeviceView } from "./components/DeviceView";
import { LiveRegion } from "./components/LiveRegion";
import { SidePanel } from "./components/SidePanel";
import { Toasts } from "./components/Toasts";
import { TopBar } from "./components/TopBar";
import { connectionView } from "./lib/connection";
import { useCatalog, useEngineConnection, useProfile } from "./lib/engine";
import { useGrid } from "./lib/store";

const PANEL_WIDTH = 380;

export default function App() {
  useEngineConnection();
  const grid = useGrid();
  const catalog = useCatalog(grid.profileVersion);
  const profile = useProfile(grid.profile?.file ?? null, grid.profileVersion);
  const view = connectionView(grid);
  const [selected, setSelected] = useState<{ slot: number; control: number } | null>(null);

  const select = useCallback((slot: number, control: number) => setSelected({ slot, control }), []);
  const close = useCallback(() => setSelected(null), []);

  // The selected node was unplugged (or swapped): close its panel.
  useEffect(() => {
    if (selected && !grid.nodes[selected.slot]) setSelected(null);
  }, [grid.nodes, selected]);

  return (
    // reducedMotion="user": with "reduce motion" switched on in the OS, moves
    // and scales happen instantly instead of animating.
    <MotionConfig reducedMotion="user">
      <div className="flex h-full flex-col">
        <TopBar grid={grid} view={view} />
        <main className="relative flex min-h-0 flex-1">
          {/* The panel pushes the device aside (like Logitech's app) instead of covering it. */}
          <motion.div
            className="flex min-w-0 flex-1"
            initial={false}
            animate={{ paddingRight: selected && catalog ? PANEL_WIDTH : 0 }}
            transition={{ duration: 0.22, ease: [0.2, 0.8, 0.2, 1] }}
          >
            <DeviceView
              grid={grid}
              view={view}
              catalog={catalog}
              profile={profile}
              selected={selected}
              onSelect={select}
            />
          </motion.div>
          <AnimatePresence>
            {selected && catalog && (
              <SidePanel
                key="panel"
                selected={selected}
                grid={grid}
                catalog={catalog}
                profile={profile}
                onClose={close}
              />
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
