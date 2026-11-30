// The panel that slides in when you click a control: what it's doing right
// now, and the editor for what it does. Changes save themselves (useDraft);
// the footer says whether they have, and why not.

import { motion } from "framer-motion";
import { Check, RotateCcw, X } from "lucide-react";
import { useEffect, useRef } from "react";
import { controlName, signed, valueText } from "../lib/describe";
import { describeErrorPath, errorsFor, mappingIndex, setMapping } from "../lib/draft";
import { DURATION, EASE_OUT } from "../lib/layout";
import type { GridState } from "../lib/store";
import type { Catalog, MappingJson } from "../lib/types";
import type { Draft, SaveStatus } from "../lib/useDraft";
import { Button, Kbd } from "../ui/Button";
import { Glyph } from "../ui/Glyph";
import { Icon } from "../ui/Icon";
import { MappingEditor } from "./editor/MappingEditor";

interface Props {
  selected: { slot: number; control: number };
  grid: GridState;
  catalog: Catalog;
  draft: Draft;
  onClose: () => void;
}

const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

const UNFINISHED: [RegExp, string][] = [
  [/\.keys$|\.(tap|up)$/, "pick the keys"],
  [/\.down$/, "release every key a macro presses"],
  [/\.text$/, "add the text to type"],
  [/\.steps$/, "add a macro step"],
];

function StatusLine({ status, ownErrors, draft, catalog }: {
  status: SaveStatus;
  ownErrors: Record<string, string>;
  draft: Draft;
  catalog: Catalog;
}) {
  switch (status.state) {
    case "saving":
      return <span className="text-fg-3">Saving</span>;
    case "saved":
      return (
        <span className="flex items-center gap-1 text-fg-2" data-testid="saved">
          <Icon icon={Check} /> Saved
        </span>
      );
    case "unfinished": {
      const what = UNFINISHED.find(([re]) => re.test(status.paths[0]))?.[1] ?? "finish the action";
      return (
        <span className="flex min-w-0 items-center gap-2 text-fg-2" title={status.paths.join(", ")} data-testid="unfinished">
          <span className="size-2 shrink-0 rounded-full bg-warn" />
          <span className="truncate">Not saved yet: {what}</span>
        </span>
      );
    }
    case "error": {
      const mine = Object.entries(ownErrors)[0];
      const first = status.errors[0];
      const text = mine
        ? `${mine[0] || "mapping"}: ${mine[1]}`
        : first
          ? `${describeErrorPath(first.path, status.sent, catalog)}: ${first.message}`
          : "unknown error";
      return (
        <span className="flex min-w-0 items-center gap-2 text-bad" role="alert" title={text} data-testid="save-error">
          <span className="size-2 shrink-0 rounded-full bg-bad" />
          <span className="truncate">Couldn't save: {text}</span>
        </span>
      );
    }
    default:
      return draft.file ? <span className="truncate text-fg-3">{draft.file}</span> : null;
  }
}

export function SidePanel({ selected, grid, catalog, draft, onClose }: Props) {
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
  const profile = draft.profile;
  const i = mappingIndex(profile, selected.slot, node.node, control.index);
  const mapping = i >= 0 ? profile!.mappings[i] : undefined;
  const errors = draft.status.state === "error"
    ? errorsFor(draft.status.errors, draft.status.sent, selected.slot, node.node, control.index)
    : {};
  const kind = catalog.kinds[control.kind];
  const value = node.values[control.index];
  const shown = control.kind === "axis" && typeof value === "number" ? signed(value) : capital(valueText(control.kind, value, catalog));
  const range = kind && !kind.binary ? `${signed(kind.range[0], 0)} to ${kind.range[1]}${kind.unit ? ` ${kind.unit}` : ""}` : null;
  const change = (m: MappingJson | null) => draft.update((p) => setMapping(p, selected.slot, node.node, control.index, m));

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
        <section className="flex items-baseline justify-between border-b border-border px-6 py-4">
          <div>
            <h3 className="text-xs font-medium uppercase tracking-wide text-fg-3">Live</h3>
            <p className="mt-1 text-sm text-fg-3">
              {capital(control.kind)}
              {range && ` · ${range}`}
            </p>
          </div>
          <p className="text-xl font-medium tabular-nums text-fg-1" data-testid="panel-value">{shown}</p>
        </section>

        <section className="px-6 py-5">
          <h3 className="mb-4 text-xs font-medium uppercase tracking-wide text-fg-3">Action</h3>
          {profile ? (
            <MappingEditor
              key={`${draft.file}:${selected.slot}:${node.node}:${control.index}`}
              slot={selected.slot}
              nodeType={nodeType}
              control={control}
              mapping={mapping}
              catalog={catalog}
              errors={errors}
              live={value}
              onChange={change}
            />
          ) : (
            <p className="text-sm text-fg-3">{draft.loadError ?? "Loading the profile"}</p>
          )}
        </section>
      </div>

      <footer className="flex h-14 shrink-0 items-center gap-3 border-t border-border pl-4 pr-6 text-sm">
        <Button variant="ghost" disabled={!mapping} onClick={() => change(null)}
          title="Remove this control's mapping from the profile">
          <Icon icon={RotateCcw} />
          Reset
        </Button>
        <div className="flex min-w-0 flex-1 justify-end" aria-live="polite">
          <StatusLine status={draft.status} ownErrors={errors} draft={draft} catalog={catalog} />
        </div>
      </footer>
    </motion.aside>
  );
}
