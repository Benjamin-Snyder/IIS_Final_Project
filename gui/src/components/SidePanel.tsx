// The panel that slides in when you click a control. In this step it shows
// what the control is doing (live value + what the profile assigns); the
// editors for assigning actions arrive in the next step.

import { motion } from "framer-motion";
import { X } from "lucide-react";
import { useEffect, useRef } from "react";
import { calloutRows, controlName, mappingsFor, rowLive, signed, valueText } from "../lib/describe";
import { DURATION, EASE_OUT } from "../lib/layout";
import type { GridState } from "../lib/store";
import type { Catalog, ProfileJson } from "../lib/types";
import { Button, Kbd } from "../ui/Button";
import { Glyph } from "../ui/Glyph";
import { Icon } from "../ui/Icon";

interface Props {
  selected: { slot: number; control: number };
  grid: GridState;
  catalog: Catalog;
  profile: ProfileJson | null;
  onClose: () => void;
}

const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="border-b border-border px-6 py-5">
      <h3 className="mb-3 text-xs font-medium uppercase tracking-wide text-fg-3">{title}</h3>
      {children}
    </section>
  );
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
  const value = node.values[control.index];
  const shown = control.kind === "axis" && typeof value === "number" ? signed(value) : capital(valueText(control.kind, value, catalog));
  const range = kind && !kind.binary ? `${signed(kind.range[0], 0)} to ${kind.range[1]}${kind.unit ? ` ${kind.unit}` : ""}` : null;

  return (
    <motion.aside
      initial={{ x: 32, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      exit={{ x: 32, opacity: 0 }}
      transition={{ duration: DURATION.base, ease: EASE_OUT }}
      aria-label={`Slot ${selected.slot}, ${nodeType.display}, ${controlName(control)}`}
      className="absolute inset-y-0 right-0 z-20 flex w-96 flex-col border-l border-border bg-surface"
      data-testid="side-panel"
    >
      <header className="flex items-start gap-3 border-b border-border py-5 pl-6 pr-4">
        <div className="min-w-0 flex-1">
          <p className="text-xs font-medium uppercase tracking-wide text-fg-3">
            Slot {selected.slot} · {nodeType.display}
          </p>
          <h2 className="mt-1 flex items-center gap-2 text-lg font-semibold text-fg-1">
            {control.symbol && <Glyph symbol={control.symbol} size={16} />}
            <span className="truncate">{control.display || control.label}</span>
          </h2>
        </div>
        <div className="flex items-center gap-2">
          <Kbd>Esc</Kbd>
          <Button ref={closeRef} variant="ghost" icon onClick={onClose} aria-label="Close panel">
            <Icon icon={X} />
          </Button>
        </div>
      </header>

      <div className="flex-1 overflow-auto">
        <Section title="Live">
          <p className="text-xl font-medium tabular-nums text-fg-1" data-testid="panel-value">{shown}</p>
          <p className="mt-1 text-sm text-fg-3">
            {capital(control.kind)}
            {range && ` · ${range}`}
          </p>
        </Section>

        <Section title="Action">
          <ul className="-mx-2">
            {rows.map((r) => {
              const live = rowLive(r, control.kind, value, mapping, catalog);
              return (
                <li key={`${r.part}`} className="flex h-8 items-center gap-2 px-2 text-sm" data-live={live}>
                  <span className={`flex w-4 shrink-0 justify-center ${live ? "text-accent" : "text-fg-3"}`}>
                    {r.glyph ? <Glyph symbol={r.glyph} /> : live && <span className="size-2 rounded-full bg-accent" />}
                  </span>
                  <span className={live ? "text-fg-1" : "text-fg-2"}>{r.part ? r.label : "Press"}</span>
                  <span className={`ml-auto truncate ${r.assigned ? "text-fg-1" : "text-fg-3"}`}>{r.text}</span>
                </li>
              );
            })}
          </ul>
        </Section>

        <p className="px-6 py-5 text-sm text-fg-3">Read only for now. Editing actions comes in the next update.</p>
      </div>
    </motion.aside>
  );
}
