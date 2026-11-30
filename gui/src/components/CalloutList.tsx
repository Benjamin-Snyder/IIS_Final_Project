// The callouts: one row per assignable part of each control, like the labels
// next to a mouse's buttons in Logitech's app. Each row is a real <button>
// (keyboard focus + a full screen-reader label); clicking or pressing it
// selects the control. A row flashes when its control fires an action.

import { key, usePulse } from "../lib/store";
import type { CalloutRow } from "../lib/describe";

function Row({
  row,
  name,
  state,
  pulse,
  selected,
  onSelect,
  onHover,
}: {
  row: CalloutRow;
  name: string;
  state: string;
  pulse: number | undefined;
  selected: boolean;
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
      aria-label={`${name}${row.part ? `, ${row.label}` : ""}: ${row.text}. ${state}`}
      data-fired={fired}
      className={[
        "group flex w-full items-center gap-2.5 rounded-xl border px-3 py-[7px] text-left text-[12.5px] transition-colors duration-200",
        selected ? "border-accent/50 bg-accent/10" : "border-transparent hover:bg-surface-2",
        fired ? "bg-accent/15" : row.live ? "bg-accent/[0.07]" : "",
      ].join(" ")}
      data-live={row.live ?? false}
    >
      <span
        className={`w-4 shrink-0 text-center text-[13px] ${row.live ? "text-accent" : "text-faint group-hover:text-muted"}`}
      >
        {row.glyph || (row.live ? "●" : "")}
      </span>
      <span className={`shrink-0 ${row.live ? "text-ink" : "text-muted"}`}>{row.label}</span>
      <span
        className={`ml-auto truncate text-right font-medium ${row.assigned ? (fired ? "text-accent" : "text-ink") : "text-faint"}`}
        title={row.text}
      >
        {row.text}
      </span>
    </button>
  );
}

export function CalloutList({
  rows,
  slot,
  names,
  states,
  actionPulses,
  selected,
  onSelect,
  onHover,
}: {
  rows: CalloutRow[];
  slot: number;
  names: Record<number, string>;
  states: Record<number, string>;
  actionPulses: Record<string, number>;
  selected: number | null;
  onSelect: (control: number) => void;
  onHover: (control: number | null) => void;
}) {
  return (
    <div className="flex flex-col gap-0.5">
      {rows.map((row) => (
        <Row
          key={`${row.control}:${row.part}`}
          row={row}
          name={names[row.control]}
          state={states[row.control]}
          pulse={actionPulses[key(slot, row.control)]}
          selected={selected === row.control}
          onSelect={() => onSelect(row.control)}
          onHover={(on) => onHover(on ? row.control : null)}
        />
      ))}
    </div>
  );
}
