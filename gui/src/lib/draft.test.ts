import { describe, expect, it } from "vitest";
import { profile } from "../test/fixtures";
import {
  convertAction,
  describeErrorPath,
  errorAt,
  errorsFor,
  joinCombo,
  setMapping,
  unfinished,
  unmatchedDowns,
} from "./draft";
import type { MappingJson } from "./types";

describe("draft helpers", () => {
  it("joins combos with modifiers first, in a fixed order, without duplicates", () => {
    expect(joinCombo(["4", "shift", "cmd", "shift"])).toBe("cmd+shift+4");
    expect(joinCombo(["alt"])).toBe("alt");
  });

  it("replaces, adds and removes one control's mapping", () => {
    const tri = { slot: 0, node: "buttons4", control: 0, action: { type: "tap", keys: "a" } } as MappingJson;
    const replaced = setMapping(profile, 0, "buttons4", 0, tri);
    expect(replaced.mappings).toHaveLength(profile.mappings.length);
    expect(replaced.mappings[0]).toBe(tri);
    const added = setMapping(profile, 2, "buttons4", 1, { ...tri, slot: 2, control: 1 });
    expect(added.mappings).toHaveLength(profile.mappings.length + 1);
    const removed = setMapping(profile, 0, "buttons4", 0, null);
    expect(removed.mappings.some((m) => m.slot === 0 && m.control === 0)).toBe(false);
    expect(profile.mappings[0].control).toBe(0); // the original is untouched
  });

  it("keeps what carries over when an action changes type", () => {
    expect(convertAction({ type: "tap", keys: "cmd+c" }, "hold")).toEqual({ type: "hold", keys: "cmd+c" });
    expect(convertAction({ type: "tap", keys: "cmd+c" }, "macro")).toEqual({ type: "macro", steps: [{ tap: "cmd+c" }] });
    expect(convertAction({ type: "macro", steps: [{ text: "x" }, { tap: "enter" }] }, "tap")).toEqual({ type: "tap", keys: "enter" });
    expect(convertAction({ type: "tap", keys: "a" }, "type")).toEqual({ type: "type", text: "" });
    expect(convertAction({ type: "tap", keys: "a" }, null)).toBeNull();
  });

  it("finds keys a macro presses and never releases", () => {
    expect(unmatchedDowns([{ down: "shift" }, { tap: "a" }, { up: "shift" }])).toEqual([]);
    expect(unmatchedDowns([{ down: "cmd+shift" }, { up: "shift" }])).toEqual([0]);
    expect(unmatchedDowns([{ up: "shift" }, { down: "shift" }])).toEqual([1]); // released BEFORE it's pressed
  });

  it("lists what's still unfinished, so nothing half-done is sent", () => {
    const m = {
      slot: 3, node: "ultrasonic", control: 0, mode: "zones", boundaries: [10],
      zones: [{ type: "tap", keys: "" }, { type: "macro", steps: [{ down: "shift" }, { text: "" }] }],
    } as MappingJson;
    expect(unfinished(m)).toEqual(["zones[0].keys", "zones[1].steps[1].text", "zones[1].steps[0].down"]);
    expect(unfinished(profile.mappings[3])).toEqual([]);
  });

  it("routes the engine's errors to the mapping and field that caused them", () => {
    const errors = [
      { path: "mappings[3].action.steps[1].delay_ms", message: "out of range" },
      { path: "mappings[8].hysteresis", message: "too big" },
      { path: "mappings[10]", message: "needs closer and/or farther" },
    ];
    expect(errorsFor(errors, profile, 0, "buttons4", 3)).toEqual({ "action.steps[1].delay_ms": "out of range" });
    expect(errorsFor(errors, profile, 2, "ultrasonic", 0)).toEqual({ "": "needs closer and/or farther" });
    expect(errorsFor(errors, profile, 0, "buttons4", 0)).toEqual({});
    expect(errorAt({ "action.steps[1].delay_ms": "x" }, "action.steps[1]")).toBe("x");
    expect(errorAt({ "action.steps[1].delay_ms": "x" }, "action.steps[11]")).toBeNull();
    expect(describeErrorPath("mappings[8].hysteresis", profile, null)).toBe("Slot 3 control 0: hysteresis");
  });
});
