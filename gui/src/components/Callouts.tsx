// One slot's callouts: a heading (node name, slot number, live values) and
// one row per assignable part of each control, like the labels beside a
// mouse's buttons in Logitech's app. Rows are real buttons (keyboard focus,
// a full screen-reader label); clicking one selects its control. A row's
// action turns accent for a moment when it fires.

import { useIsPresent } from "framer-motion";
import { controlName, readouts, rowLive, valueText, type CalloutRow } from "../lib/describe";
import { COLUMN } from "../lib/layout";
import type { PlacedGroup } from "../lib/stage";
import { key, usePulse } from "../lib/store";
import type { Catalog, NodeTypeDef } from "../lib/types";
import { Glyph } from "../ui/Glyph";
import type { SlotModel } from "./stageModel";

interface Props {
  group: PlacedGroup;
  model: SlotModel;
  values: number[] | undefined;
  catalog: Catalog | null;
  actionPulses: Record<string, number>;
  selected: number | null; // selected control in this slot
  hovered: number | null; // hovered here or on the drawing
  live: boolean; // false: values are stale, so nothing is highlighted as live
  onSelect: (control: number) => void;
  onHover: (control: number | null) => void;
}

function Row({ row, label, pulse, live, selected, hovered, onSelect, onHover }: {
  row: CalloutRow;
  label: string;
  pulse: number | undefined;
  live: boolean;
  selected: boolean;
  hovered: boolean;
  onSelect: () => void;
  onHover: (on: boolean) => void;
}) {
  const fired = usePulse(pulse, 650);
  return (
    <button
      type="button"
      onClick={onSelect}
      onMouseEnter={() => onHover(true)}
      onMouseLeave={() => onHover(false)}
      onFocus={() => onHover(true)}
      onBlur={() => onHover(false)}
      aria-pressed={selected}
      aria-label={label}
      data-live={live}
      data-fired={fired}
      className={[
        "flex h-8 w-full items-center gap-2 rounded-control px-2 text-left text-sm",
        "transition-colors duration-150 ease-out hover:bg-hover active:bg-border",
        selected || hovered ? "bg-hover" : "",
      ].join(" ")}
    >
      <span className={`flex w-4 shrink-0 justify-center transition-colors duration-150 ease-out ${live ? "text-accent" : "text-fg-3"}`}>
        {row.glyph ? <Glyph symbol={row.glyph} /> : live && <span className="size-2 rounded-full bg-accent" />}
      </span>
      <span className={`shrink-0 transition-colors duration-150 ease-out ${live || selected ? "text-fg-1" : "text-fg-2"}`}>
        {row.label}
      </span>
      <span
        title={row.text}
        className={`ml-auto truncate text-right transition-colors duration-150 ease-out ${
          fired ? "text-accent" : row.assigned ? "text-fg-1" : "text-fg-3"
        }`}
      >
        {row.text}
      </span>
    </button>
  );
}

function Heading({ title, slot, nodeType, values, catalog, muted }: {
  title: string;
  slot: number;
  nodeType: NodeTypeDef | null;
  values: number[] | undefined;
  catalog: Catalog | null;
  muted?: boolean;
}) {
  const live = nodeType && values && catalog ? readouts(nodeType, values, catalog) : [];
  return (
    <header className="flex h-10 items-end gap-2 px-2 pb-2">
      <h2 className={`text-sm font-medium ${muted ? "text-fg-2" : "text-fg-1"}`}>{title}</h2>
      <span className="text-xs text-fg-3">Slot {slot}</span>
      {live.length > 0 && (
        <span className="ml-auto flex gap-3 text-sm text-fg-2" data-readout={live.map((r) => r.value).join(" ")}>
          {live.map((r) => (
            <span key={r.label} className="flex gap-1">
              {r.label && <span className="text-fg-3">{r.label}</span>}
              <span className={`tabular-nums ${live.length > 1 ? "w-10 text-right" : ""}`}>{r.value}</span>
            </span>
          ))}
        </span>
      )}
    </header>
  );
}

export function SlotCallouts({ group, model, values, catalog, actionPulses, selected, hovered, live, onSelect, onHover }: Props) {
  // While a swapped-out node's callouts fade away, the new ones are already
  // there: the leaving copy steps aside (no test id, hidden, inert).
  const present = useIsPresent();
  const { slot, nodeType } = model;
  const style = { left: group.x, top: group.top, width: COLUMN };
  const common = {
    "aria-hidden": !present || undefined,
    inert: !present,
    "data-testid": present ? `slot-${slot}` : undefined,
    className: "absolute",
    style,
  };

  if (!nodeType || !catalog) {
    return (
      <section aria-label={`Slot ${slot}: empty`} data-node="" {...common}>
        <Heading title="Empty" slot={slot} nodeType={null} values={undefined} catalog={null} muted />
        <p className="flex h-8 items-center px-2 text-sm text-fg-3">Plug in a node</p>
        {model.note && <p className="flex h-6 items-center px-2 text-xs text-fg-3">{model.note}</p>}
      </section>
    );
  }

  const v = values ?? [];
  return (
    <section aria-label={`Slot ${slot}: ${nodeType.display}`} data-node={model.node ?? ""} {...common}>
      <Heading title={nodeType.display} slot={slot} nodeType={nodeType} values={v} catalog={catalog} />
      {group.blocks.flatMap((b) => {
        const c = nodeType.controls[b.control];
        const mapping = model.mappings.find((m) => m.control === b.control);
        const name = `Slot ${slot}, ${nodeType.display}, ${controlName(c)}`;
        const state = `Now ${valueText(c.kind, v[b.control], catalog)}.`;
        return (model.blocks.get(b.control) ?? []).map((row) => (
          <Row
            key={`${row.control}:${row.part}`}
            row={row}
            label={`${name}${row.part ? `, ${row.label}` : ""}: ${row.text}. ${state}`}
            pulse={actionPulses[key(slot, row.control)]}
            live={live && rowLive(row, c.kind, v[b.control], mapping, catalog)}
            selected={selected === row.control}
            hovered={hovered === row.control}
            onSelect={() => onSelect(row.control)}
            onHover={(on) => onHover(on ? row.control : null)}
          />
        ));
      })}
      {model.note && <p className="flex h-6 items-center px-2 text-xs text-fg-3">{model.note}</p>}
    </section>
  );
}
