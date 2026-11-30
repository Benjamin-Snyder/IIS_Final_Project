// Human text for mappings: the callouts next to each control ("Tap ⌘⇧4",
// "Hold ⇧ Shift", "< 10 cm · Hold Space", "Unassigned").
//
// Data-driven like the engine: which rows a control gets comes from its
// KIND's mapping shape in the catalog (engine/kinds.py), never from the node
// name. Key labels (⌘, Space, Vol +) come from the catalog too.

import type { ActionJson, Catalog, ControlDef, MappingJson, NodeTypeDef, ProfileJson } from "./types";

const MODIFIERS: Record<string, string> = { cmd: "Cmd", ctrl: "Ctrl", alt: "Alt", shift: "Shift" };

function keyDef(name: string, catalog?: Catalog) {
  if (!catalog) return undefined;
  for (const g of catalog.keys.groups) {
    const k = g.keys.find((x) => x.name === name);
    if (k) return k;
  }
  return undefined;
}

/** "f5" -> "F5", "a" -> "A", "space" -> "Space", "cmd" -> "⌘". */
export function keyLabel(name: string, catalog?: Catalog): string {
  const label = keyDef(name, catalog)?.label ?? name;
  if (/^f\d+$/.test(label)) return label.toUpperCase();
  if (label.length === 1) return label.toUpperCase();
  if (label === name) return name.charAt(0).toUpperCase() + name.slice(1);
  return label;
}

/** "cmd+shift+4" -> "⌘⇧4", "shift" -> "⇧ Shift", "cmd+space" -> "⌘ Space". */
export function formatCombo(combo: string, catalog?: Catalog): string {
  const parts = combo.split("+").filter(Boolean);
  const mods = parts.filter((p) => p in MODIFIERS);
  const rest = parts.filter((p) => !(p in MODIFIERS));
  const glyph = (m: string) => keyDef(m, catalog)?.label ?? MODIFIERS[m];
  if (rest.length === 0) {
    if (mods.length === 1) return `${glyph(mods[0])} ${MODIFIERS[mods[0]]}`;
    return mods.map(glyph).join("");
  }
  const glyphs = mods.map(glyph).join("");
  const keys = rest.map((k) => keyLabel(k, catalog)).join("+");
  return glyphs + (glyphs && keys.length > 1 ? " " : "") + keys;
}

function truncate(text: string, n: number) {
  return text.length > n ? `${text.slice(0, n - 1)}…` : text;
}

export function describeAction(action: ActionJson | null | undefined, catalog?: Catalog): string {
  if (!action) return "—";
  const unfinished =
    ((action.type === "tap" || action.type === "hold") && !action.keys) ||
    (action.type === "type" && !action.text) ||
    (action.type === "macro" && !action.steps.length);
  if (unfinished) return "Not finished";
  switch (action.type) {
    case "tap":
      return `Tap ${formatCombo(action.keys, catalog)}`;
    case "hold":
      return `Hold ${formatCombo(action.keys, catalog)}`;
    case "type":
      return `Type “${truncate(action.text, 18)}”`;
    case "macro":
      return `Macro · ${action.steps.length} step${action.steps.length === 1 ? "" : "s"}`;
    default:
      return "—";
  }
}

export interface CalloutRow {
  live?: boolean; // filled in by the slot card from the control's current value
  control: number;
  part: string | null; // which piece of the control: a direction, "on"/"off", "zone1", "increase", ...
  glyph: string; // a short symbol: △, ↑, 1, + ...
  label: string; // "Triangle", "Up", "While on", "< 10 cm", ...
  text: string; // "Tap ⌘⇧4", "Unassigned", "—"
  assigned: boolean;
}

const ARROWS: Record<string, string> = { up: "↑", down: "↓", left: "←", right: "→" };

const title = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

function num(v: number) {
  return Number.isInteger(v) ? String(v) : v.toFixed(1).replace(/\.0$/, "");
}

/** Labels for each zone: "< 10 cm", "10–30 cm", "> 30 cm" or "0–33%" for equal zones. */
export function zoneLabels(boundaries: number[], unit: string, range: [number, number]): string[] {
  const n = boundaries.length + 1;
  if (unit) {
    return Array.from({ length: n }, (_, i) => {
      if (i === 0) return `< ${num(boundaries[0] ?? range[1])} ${unit}`;
      if (i === n - 1) return `> ${num(boundaries[i - 1])} ${unit}`;
      return `${num(boundaries[i - 1])}–${num(boundaries[i])} ${unit}`;
    });
  }
  const pct = (v: number) => Math.round(((v - range[0]) / (range[1] - range[0])) * 100);
  const edges = [range[0], ...boundaries, range[1]];
  return Array.from({ length: n }, (_, i) => `${pct(edges[i])}–${pct(edges[i + 1])}%`);
}

/** Boundaries of a zones mapping, whether written out (distance) or equal (knob). */
export function zoneBoundaries(m: MappingJson, catalog: Catalog, kind: string): number[] {
  const zones = (m.zones as unknown[]) ?? [];
  if (Array.isArray(m.boundaries)) return m.boundaries as number[];
  const [lo, hi] = catalog.kinds[kind].range;
  return Array.from({ length: Math.max(0, zones.length - 1) }, (_, i) => lo + ((hi - lo) * (i + 1)) / zones.length);
}

function rowsForControl(c: ControlDef, m: MappingJson | undefined, catalog: Catalog): CalloutRow[] {
  const kind = catalog.kinds[c.kind];
  const shape = kind?.mapping.shape ?? "none";
  const base = { control: c.index, glyph: c.symbol, label: c.display || c.label };
  const act = (a: unknown) => describeAction(a as ActionJson, catalog);
  const row = (part: string | null, glyph: string, label: string, a: unknown): CalloutRow => ({
    control: c.index,
    part,
    glyph,
    label,
    text: a ? act(a) : "—",
    assigned: Boolean(a),
  });

  if (!m) return [{ ...base, part: null, text: "Unassigned", assigned: false }];
  switch (shape) {
    case "action":
      return [{ ...base, part: null, text: act(m.action), assigned: true }];
    case "on_off": {
      const on = m.on as ActionJson | undefined;
      if (on?.type === "hold") return [row("on", "", "While on", on)];
      return [row("on", "", "On", m.on), row("off", "", "Off", m.off)];
    }
    case "directions": {
      const [neg, pos] = kind.mapping.directions?.[c.label] ?? ["negative", "positive"];
      return [neg, pos].map((d) => row(d, ARROWS[d] ?? "", title(d), m[d]));
    }
    case "modes": {
      const modes = kind.mapping.modes!;
      if (m.mode === "steps") {
        return [
          row("decrease", "−", title(modes.steps.decrease), m[modes.steps.decrease]),
          row("increase", "+", title(modes.steps.increase), m[modes.steps.increase]),
        ];
      }
      const zones = (m.zones as unknown[]) ?? [];
      const labels = zoneLabels(zoneBoundaries(m, catalog, c.kind), kind.unit, kind.range);
      return zones.map((z, i) => row(`zone${i}`, String(i + 1), labels[i], z));
    }
    default:
      return [{ ...base, part: null, text: "—", assigned: false }];
  }
}

/** Every callout row for a node, in control order. */
export function calloutRows(nodeType: NodeTypeDef, mappings: MappingJson[], catalog: Catalog): CalloutRow[] {
  return nodeType.controls.flatMap((c) =>
    rowsForControl(
      c,
      mappings.find((m) => m.control === c.index),
      catalog,
    ),
  );
}

/** The mappings that apply to `node` in `slot`. */
export function mappingsFor(profile: ProfileJson | null, slot: number, node: string): MappingJson[] {
  return profile?.mappings.filter((m) => m.slot === slot && m.node === node) ?? [];
}

/** Saved mappings in `slot` for node types OTHER than `node` (or all, for an empty slot). */
export function otherNodeMappings(profile: ProfileJson | null, slot: number, node: string | null): Record<string, number> {
  const out: Record<string, number> = {};
  for (const m of profile?.mappings ?? []) {
    if (m.slot === slot && m.node !== node) out[m.node] = (out[m.node] ?? 0) + 1;
  }
  return out;
}

/** "1 saved mapping for switch in this slot" */
export function otherMappingsNote(others: Record<string, number>, catalog?: Catalog): string | null {
  const entries = Object.entries(others);
  if (!entries.length) return null;
  const name = (n: string) => catalog?.node_types.find((t) => t.name === n)?.display.toLowerCase() ?? n;
  const parts = entries.map(([n, count]) => `${count} saved mapping${count === 1 ? "" : "s"} for ${name(n)}`);
  return `${parts.join(", ")} in this slot`;
}

/** "△ Triangle", "X axis", "Click". */
export function controlName(c: ControlDef): string {
  return [c.symbol, c.display || c.label].filter(Boolean).join(" ");
}

/** A control's live value in words: "pressed", "on", "23.5 cm", "no hand", "0.42", "75%". */
export function valueText(kindName: string, value: number | undefined, catalog: Catalog): string {
  const kind = catalog.kinds[kindName];
  if (value === undefined || !kind) return "–";
  if (kind.binary) return kind.words[value] ?? String(value);
  if (kind.no_detection !== null && value >= kind.no_detection) return "no hand";
  if (kind.unit) return `${num(value)} ${kind.unit}`;
  if (kindName === "knob") return `${Math.round(value * 100)}%`;
  return value.toFixed(2);
}

/** "Saved: Switch · Ultrasonic": mappings in this slot waiting for those node
 *  types. For a slot with a node in it, pass prefix "Also saved". */
export function savedForNote(others: Record<string, number>, catalog?: Catalog, prefix = "Saved"): string | null {
  const names = Object.keys(others).map((n) => catalog?.node_types.find((t) => t.name === n)?.display ?? n);
  return names.length ? `${prefix}: ${names.join(" · ")}` : null;
}

/** A signed number with a real minus sign, and no "-0.00". */
export function signed(v: number, digits = 2): string {
  if (Math.abs(v) < 0.5 * 10 ** -digits) return (0).toFixed(digits);
  return v < 0 ? `\u2212${(-v).toFixed(digits)}` : v.toFixed(digits);
}

/** Live values for a node's callout heading: its analog controls only (a
 *  button's state shows on its row). Labelled when there's more than one. */
export function readouts(nodeType: NodeTypeDef, values: number[], catalog: Catalog): { label: string; value: string }[] {
  const analog = nodeType.controls.filter((c) => catalog.kinds[c.kind] && !catalog.kinds[c.kind].binary);
  return analog.map((c) => {
    const v = values[c.index];
    const text = c.kind === "axis" && typeof v === "number" ? signed(v) : valueText(c.kind, v, catalog);
    return { label: analog.length > 1 ? c.label.toUpperCase() : "", value: text.charAt(0).toUpperCase() + text.slice(1) };
  });
}

/** The engine's action text ("tap cmd+shift+4", "hold shift down (slot0/...)")
 *  in the GUI's words ("Tap ⌘⇧4", "Hold ⇧ Shift"). */
export function prettyAction(text: string, catalog?: Catalog): string {
  let m: RegExpExecArray | null;
  if ((m = /^tap (\S+)$/.exec(text))) return `Tap ${formatCombo(m[1], catalog)}`;
  if ((m = /^hold (\S+) down\b/.exec(text))) return `Hold ${formatCombo(m[1], catalog)}`;
  if ((m = /^release (\S+)/.exec(text))) return `Release ${formatCombo(m[1], catalog)}`;
  if ((m = /^type (['"])([\s\S]*)\1$/.exec(text))) return `Type “${truncate(m[2], 24)}”`;
  if (text.startsWith("macro")) return "Macro";
  return text;
}

/** Is this callout row's part of the control active right now? (a held button,
 *  a switch that's on, a pushed direction, the zone the hand is in) */
export function rowLive(row: CalloutRow, kindName: string, value: number | undefined, mapping: MappingJson | undefined,
  catalog: Catalog): boolean {
  const kind = catalog.kinds[kindName];
  if (value === undefined || !kind) return false;
  if (kind.binary) return value === 1 && row.part !== "off";
  if (kind.mapping.shape === "directions") {
    const dz = typeof mapping?.deadzone === "number" ? mapping.deadzone : (catalog.defaults.deadzone ?? 0.3);
    const [neg, pos] = kind.mapping.directions?.[catalogLabel(catalog, mapping) ?? ""] ?? [];
    if (row.part === neg) return value < -dz;
    if (row.part === pos) return value > dz;
    return false;
  }
  if (row.part?.startsWith("zone") && mapping) {
    const bounds = zoneBoundaries(mapping, catalog, kindName);
    return bounds.filter((b) => value >= b).length === Number(row.part.slice(4));
  }
  return false;
}

function catalogLabel(catalog: Catalog, mapping: MappingJson | undefined) {
  if (!mapping) return undefined;
  return catalog.node_types.find((t) => t.name === mapping.node)?.controls[mapping.control]?.label;
}
