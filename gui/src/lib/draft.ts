// Editing a profile (pure helpers, no React). The side panel edits ONE
// control's mapping; these helpers build mappings, put them into the profile,
// find what's still unfinished, and route the server's validation errors
// back to the field that caused them.
//
// The engine is the only judge of what's valid (PUT /api/profiles/{file}
// answers 422 with {path, message} errors, and writes nothing). The GUI only
// holds back saves that are obviously unfinished (no keys picked yet), so
// you don't see an error for something you're still typing.

import type { ActionJson, Catalog, MacroStepJson, MappingJson, ProfileJson } from "./types";

export const MODIFIERS = ["cmd", "ctrl", "alt", "shift"];
export type ActionType = ActionJson["type"];

export function comboKeys(combo: string | undefined): string[] {
  return combo ? combo.split("+").filter(Boolean) : [];
}

/** Keys -> "cmd+shift+4": modifiers first (in a fixed order), no duplicates. */
export function joinCombo(keys: string[]): string {
  const unique = [...new Set(keys)];
  return [...MODIFIERS.filter((m) => unique.includes(m)), ...unique.filter((k) => !MODIFIERS.includes(k))].join("+");
}

const same = (m: MappingJson, slot: number, node: string, control: number) =>
  m.slot === slot && m.node === node && m.control === control;

export function mappingIndex(p: ProfileJson | null, slot: number, node: string, control: number): number {
  return p?.mappings.findIndex((m) => same(m, slot, node, control)) ?? -1;
}

/** The profile with this control's mapping replaced, added, or (null) removed. */
export function setMapping(p: ProfileJson, slot: number, node: string, control: number, m: MappingJson | null): ProfileJson {
  const i = mappingIndex(p, slot, node, control);
  const mappings = [...p.mappings];
  if (m === null) {
    if (i >= 0) mappings.splice(i, 1);
  } else if (i >= 0) {
    mappings[i] = m;
  } else {
    mappings.push(m);
  }
  return { ...p, mappings };
}

/** Switch an action to another type, keeping what carries over (keys, text, steps). */
export function convertAction(a: ActionJson | null | undefined, type: ActionType | null): ActionJson | null {
  if (type === null) return null;
  if (a?.type === type) return a;
  const keys =
    a?.type === "tap" || a?.type === "hold"
      ? a.keys
      : a?.type === "macro"
        ? ((a.steps.find((s) => "tap" in s) as { tap: string } | undefined)?.tap ?? "")
        : "";
  switch (type) {
    case "tap":
    case "hold":
      return { type, keys };
    case "type":
      return { type, text: "" };
    case "macro":
      return { type, steps: keys ? [{ tap: keys }] : [] };
  }
}

/** Indices of "down" steps whose keys are never released by a later "up". */
export function unmatchedDowns(steps: MacroStepJson[]): number[] {
  const out: number[] = [];
  steps.forEach((s, i) => {
    if (!("down" in s) || !s.down) return;
    const released = steps.slice(i + 1).flatMap((t) => ("up" in t ? comboKeys(t.up) : []));
    if (comboKeys(s.down).some((k) => !released.includes(k))) out.push(i);
  });
  return out;
}

const isAction = (v: unknown): v is ActionJson =>
  typeof v === "object" && v !== null && typeof (v as { type?: unknown }).type === "string";

/** Every action in a mapping, with its path inside the mapping ("action", "left", "zones[2]"). */
export function actionsIn(m: MappingJson): [string, ActionJson][] {
  const out: [string, ActionJson][] = [];
  for (const [k, v] of Object.entries(m)) {
    if (k === "zones" && Array.isArray(v)) v.forEach((z, i) => isAction(z) && out.push([`zones[${i}]`, z]));
    else if (isAction(v)) out.push([k, v]);
  }
  return out;
}

/** Fields that still need input, by path inside the mapping. Nothing saves while any are left. */
export function unfinished(m: MappingJson | null): string[] {
  if (!m) return [];
  const out: string[] = [];
  for (const [path, a] of actionsIn(m)) {
    if (a.type === "tap" || a.type === "hold") {
      if (!a.keys) out.push(`${path}.keys`);
    } else if (a.type === "type") {
      if (!a.text) out.push(`${path}.text`);
    } else if (a.type === "macro") {
      if (!a.steps.length) out.push(`${path}.steps`);
      a.steps.forEach((s, i) => {
        const [k, v] = Object.entries(s)[0] ?? [];
        if (k !== "delay_ms" && !v) out.push(`${path}.steps[${i}].${k}`);
      });
      for (const i of unmatchedDowns(a.steps)) out.push(`${path}.steps[${i}].down`);
    }
  }
  return out;
}

export interface SaveError {
  path: string;
  message: string;
}

/** One mapping's errors from a save, by path inside it ("action.keys"); "" is the mapping itself. */
export function errorsFor(errors: SaveError[], sent: ProfileJson | null, slot: number, node: string, control: number) {
  const out: Record<string, string> = {};
  const i = mappingIndex(sent, slot, node, control);
  if (i < 0) return out;
  const prefix = `mappings[${i}]`;
  for (const e of errors) {
    if (e.path === prefix) out[""] = e.message;
    else if (e.path.startsWith(`${prefix}.`)) out[e.path.slice(prefix.length + 1)] = e.message;
  }
  return out;
}

/** The error at `path` or anywhere under it (a field shows the errors for its own parts). */
export function errorAt(errors: Record<string, string>, path: string): string | null {
  if (errors[path]) return errors[path];
  const hit = Object.keys(errors).find((p) => p.startsWith(`${path}.`) || p.startsWith(`${path}[`));
  return hit ? errors[hit] : null;
}

/** Where a server error points, in words: "mappings[2].action.keys" -> "Slot 0 Cross: action.keys". */
export function describeErrorPath(path: string, sent: ProfileJson | null, catalog: Catalog | null): string {
  const m = /^mappings\[(\d+)\]\.?(.*)$/.exec(path);
  const mapping = m ? sent?.mappings[Number(m[1])] : undefined;
  if (!m || !mapping) return path;
  const c = catalog?.node_types.find((t) => t.name === mapping.node)?.controls[mapping.control];
  return `Slot ${mapping.slot} ${c?.display ?? `control ${mapping.control}`}${m[2] ? `: ${m[2]}` : ""}`;
}
