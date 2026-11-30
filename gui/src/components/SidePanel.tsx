// The panel that slides in when you click a control. In this step it shows
// what the control is doing (live value + current action); the editors for
// assigning actions arrive in the next step.

import { motion } from "framer-motion";
import { X } from "lucide-react";
import { useEffect, useRef } from "react";
import { calloutRows, controlName, mappingsFor, rowLive, valueText } from "../lib/describe";
import type { GridState } from "../lib/store";
import type { Catalog, ProfileJson } from "../lib/types";

interface Props {
  selected: { slot: number; control: number };
  grid: GridState;
  catalog: Catalog;
  profile: ProfileJson | null;
  onClose: () => void;
}

export function SidePanel({ selected, grid, catalog, profile, onClose }: Props) {
  const closeRef = useRef<HTMLButtonElement>(null);
  const node = grid.nodes[selected.slot];
  const nodeType = catalog.node_types.find((t) => t.name === node?.node);
  const control = nodeType?.controls[selected.control];

  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  if (!node || !nodeType || !control) return null;
  const mappings = mappingsFor(profile, selected.slot, node.node);
  const mapping = mappings.find((m) => m.control === control.index);
  const rows = calloutRows(nodeType, mappings, catalog).filter((r) => r.control === control.index);
  const kind = catalog.kinds[control.kind];

  return (
    <motion.aside
      initial={{ x: 48, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      exit={{ x: 48, opacity: 0 }}
      transition={{ duration: 0.22, ease: [0.2, 0.8, 0.2, 1] }}
      aria-label={`Slot ${selected.slot}, ${nodeType.display}, ${controlName(control)}`}
      className="absolute inset-y-0 right-0 z-20 flex w-[380px] flex-col border-l border-line bg-surface/95 shadow-2xl shadow-black/60 backdrop-blur"
      data-testid="side-panel"
    >
      <header className="flex items-start justify-between gap-3 border-b border-line px-6 py-5">
        <div>
          <p className="text-[11px] font-medium uppercase tracking-[0.16em] text-faint">
            Slot {selected.slot} · {nodeType.display}
          </p>
          <h2 className="mt-1 text-[19px] font-semibold tracking-tight">{controlName(control)}</h2>
        </div>
        <button
          ref={closeRef}
          type="button"
          onClick={onClose}
          aria-label="Close panel"
          className="rounded-lg p-1.5 text-muted transition-colors hover:bg-surface-2 hover:text-ink"
        >
          <X size={18} />
        </button>
      </header>

      <div className="flex flex-col gap-6 overflow-auto px-6 py-6">
        <section>
          <h3 className="mb-2 text-[12px] font-medium uppercase tracking-[0.12em] text-faint">Live</h3>
          <p className="text-[15px] text-ink" style={{ fontVariantNumeric: "tabular-nums" }}>
            {valueText(control.kind, node.values[control.index], catalog)}
            <span className="ml-2 text-[12px] text-faint">
              {control.kind}
              {kind?.unit ? ` · ${kind.unit}` : ""}
            </span>
          </p>
        </section>

        <section>
          <h3 className="mb-2 text-[12px] font-medium uppercase tracking-[0.12em] text-faint">Action</h3>
          <div className="flex flex-col gap-1.5">
            {rows.map((r) => {
              const live = rowLive(r, control.kind, node.values[control.index], mapping, catalog);
              return (
              <div
                key={`${r.part}`}
                className={`flex items-center gap-3 rounded-xl border px-3.5 py-2.5 text-[13px] transition-colors duration-200 ${live ? "border-accent/40 bg-accent/10" : "border-line bg-surface-2"}`}
                data-live={live}
              >
                {r.glyph && <span className={`w-4 text-center ${live ? "text-accent" : "text-faint"}`}>{r.glyph}</span>}
                {r.part && <span className={live ? "text-ink" : "text-muted"}>{r.label}</span>}
                <span className={`ml-auto font-medium ${r.assigned ? "text-ink" : "text-faint"}`}>{r.text}</span>
              </div>
              );
            })}
          </div>
        </section>

        <p className="rounded-xl border border-dashed border-line px-4 py-3 text-[12.5px] leading-relaxed text-muted">
          Assigning actions (key picker, macros, zones) is the next build step. For now this shows what the active
          profile does with this control.
        </p>
      </div>
    </motion.aside>
  );
}
