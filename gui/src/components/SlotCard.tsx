import { useIsPresent } from "framer-motion";
import { memo, useMemo, useState } from "react";
import {
  calloutRows,
  controlName,
  mappingsFor,
  otherMappingsNote,
  otherNodeMappings,
  rowLive,
  valueText,
} from "../lib/describe";
import type { Catalog, NodeState, NodeTypeDef, ProfileJson } from "../lib/types";
import { CalloutList } from "./CalloutList";
import { drawingFor } from "./nodes";

interface Props {
  slot: number;
  node: NodeState;
  nodeType: NodeTypeDef;
  catalog: Catalog;
  profile: ProfileJson | null;
  pulses: Record<string, number>;
  actionPulses: Record<string, number>;
  selected: number | null; // selected control in THIS slot
  onSelect: (slot: number, control: number) => void;
}

export const SlotCard = memo(function SlotCard({
  slot,
  node,
  nodeType,
  catalog,
  profile,
  pulses,
  actionPulses,
  selected,
  onSelect,
}: Props) {
  const [hover, setHover] = useState<number | null>(null);
  // While a swapped-out card fades away, the new one is already there: the
  // leaving copy steps aside (no test id, hidden from screen readers, inert).
  const present = useIsPresent();
  const mappings = useMemo(() => mappingsFor(profile, slot, node.node), [profile, slot, node.node]);
  const baseRows = useMemo(() => calloutRows(nodeType, mappings, catalog), [nodeType, mappings, catalog]);
  // Light up the rows whose part of the control is active right now.
  const rows = baseRows.map((r) => ({
    ...r,
    live: rowLive(r, nodeType.controls[r.control].kind, node.values[r.control],
      mappings.find((m) => m.control === r.control), catalog),
  }));
  const note = otherMappingsNote(otherNodeMappings(profile, slot, node.node), catalog);
  const Drawing = drawingFor(node.node);
  const names: Record<number, string> = {};
  const states: Record<number, string> = {};
  for (const c of nodeType.controls) {
    names[c.index] = `Slot ${slot}, ${nodeType.display}, ${controlName(c)}`;
    states[c.index] = `Now ${valueText(c.kind, node.values[c.index], catalog)}.`;
  }
  const select = (control: number) => onSelect(slot, control);

  return (
    <section
      aria-label={`Slot ${slot}: ${nodeType.display}`}
      aria-hidden={!present || undefined}
      inert={!present}
      data-testid={present ? `slot-${slot}` : undefined}
      data-node={node.node}
      className="flex h-full flex-col gap-3 rounded-[26px] border border-line bg-surface p-4 shadow-xl shadow-black/30"
    >
      <header className="flex items-baseline justify-between px-1">
        <span className="text-[11px] font-medium uppercase tracking-[0.16em] text-faint">Slot {slot}</span>
        <span className="text-[14px] font-semibold tracking-tight">{nodeType.display}</span>
      </header>
      <div className="mx-auto w-full max-w-[196px]">
        <Drawing
          slot={slot}
          nodeType={nodeType}
          values={node.values}
          mappings={mappings}
          catalog={catalog}
          pulses={pulses}
          highlight={hover ?? selected}
          onSelect={select}
        />
      </div>
      <CalloutList
        rows={rows}
        slot={slot}
        names={names}
        states={states}
        actionPulses={actionPulses}
        selected={selected}
        onSelect={select}
        onHover={setHover}
      />
      {note && <p className="mt-auto px-1 pt-1 text-[11.5px] leading-snug text-faint">{note}</p>}
    </section>
  );
});
