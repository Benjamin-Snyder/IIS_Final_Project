import { describe, expect, it } from "vitest";
import { catalog, nodeType, profile } from "../test/fixtures";
import {
  calloutRows,
  describeAction,
  formatCombo,
  mappingsFor,
  otherMappingsNote,
  otherNodeMappings,
  prettyAction,
  rowLive,
  savedForNote,
  valueText,
  zoneLabels,
} from "./describe";

const rows = (slot: number, node: string) => calloutRows(nodeType(node), mappingsFor(profile, slot, node), catalog);
const text = (r: { label: string; text: string }) => `${r.label}: ${r.text}`;

describe("key combos", () => {
  it.each([
    ["cmd+shift+4", "⌘⇧4"],
    ["shift", "⇧ Shift"],
    ["cmd", "⌘ Cmd"],
    ["cmd+space", "⌘ Space"],
    ["ctrl+c", "⌃C"],
    ["volumeup", "Vol +"],
    ["f5", "F5"],
    ["a", "A"],
    ["playpause", "Play/Pause"],
  ])("%s -> %s", (combo, shown) => expect(formatCombo(combo, catalog)).toBe(shown));
});

describe("actions", () => {
  it("describes each action type", () => {
    expect(describeAction({ type: "tap", keys: "cmd+shift+4" }, catalog)).toBe("Tap ⌘⇧4");
    expect(describeAction({ type: "hold", keys: "shift" }, catalog)).toBe("Hold ⇧ Shift");
    expect(describeAction({ type: "type", text: "Hello from the grid!" }, catalog)).toBe("Type “Hello from the gr…”");
    expect(describeAction({ type: "macro", steps: [{ tap: "a" }] }, catalog)).toBe("Macro · 1 step");
    expect(describeAction(null)).toBe("—");
  });

  it("turns the engine's action text into the GUI's words", () => {
    expect(prettyAction("tap cmd+shift+4", catalog)).toBe("Tap ⌘⇧4");
    expect(prettyAction("hold shift down (slot0/buttons4/c1)", catalog)).toBe("Hold ⇧ Shift");
    expect(prettyAction("release d (slot1/joystick/c0/right)", catalog)).toBe("Release D");
    expect(prettyAction("type 'Hello'", catalog)).toBe("Type “Hello”");
    expect(prettyAction("macro [tap cmd+space, wait 250ms]", catalog)).toBe("Macro");
  });
});

describe("callout rows come from each control's KIND", () => {
  it("buttons4: one row per button, with PS symbols", () => {
    const r = rows(0, "buttons4");
    expect(r.map((x) => x.glyph)).toEqual(["△", "○", "✕", "□"]);
    expect(r.map(text)).toEqual(["Triangle: Tap ⌘⇧4", "Circle: Hold ⇧ Shift", "Cross: Type “Hello from the gr…”",
      "Square: Macro · 4 steps"]);
  });

  it("joystick: a row per direction, plus the click", () => {
    expect(rows(1, "joystick").map(text)).toEqual([
      "Left: Hold A", "Right: Hold D", "Up: Hold W", "Down: Hold S", "Click: Tap Space"]);
  });

  it("switch: on/off actions, or hold while on", () => {
    expect(rows(2, "switch").map(text)).toEqual(["On: Tap Mute", "Off: Tap Mute"]);
    expect(rows(3, "switch").map(text)).toEqual(["While on: Hold ⇧ Shift"]);
  });

  it("ultrasonic: zones with cm labels, or closer/farther steps", () => {
    expect(rows(3, "ultrasonic").map(text)).toEqual(["< 10 cm: Hold Space", "10–30 cm: Tap Play/Pause", "> 30 cm: —"]);
    expect(rows(3, "ultrasonic")[2].assigned).toBe(false);
    expect(rows(2, "ultrasonic").map(text)).toEqual(["Closer: Tap Vol −", "Farther: Tap Vol +"]);
  });

  it("an unmapped control says Unassigned", () => {
    const r = calloutRows(nodeType("knob"), [], catalog);
    expect(r).toEqual([expect.objectContaining({ text: "Unassigned", assigned: false })]);
  });

  it("knob zones are equal-width percentages", () => {
    expect(zoneLabels([1 / 3, 2 / 3], "", [0, 1])).toEqual(["0–33%", "33–67%", "67–100%"]);
  });
});

describe("notes for other node types in a slot", () => {
  it("a node with alternates and an empty slot", () => {
    expect(otherMappingsNote(otherNodeMappings(profile, 2, "switch"), catalog))
      .toBe("1 saved mapping for ultrasonic in this slot");
    expect(savedForNote(otherNodeMappings(profile, 3, null), catalog)).toBe("Saved: Ultrasonic · Switch");
    expect(otherMappingsNote(otherNodeMappings(profile, 0, "buttons4"), catalog)).toBeNull();
  });
});

describe("live rows", () => {
  const live = (slot: number, node: string, control: number, value: number) => {
    const m = mappingsFor(profile, slot, node);
    return rows(slot, node)
      .filter((r) => r.control === control)
      .map((r) => rowLive(r, nodeType(node).controls[control].kind, value, m.find((x) => x.control === control), catalog));
  };

  it("lights the part of the control that is active", () => {
    expect(live(0, "buttons4", 1, 1)).toEqual([true]);
    expect(live(0, "buttons4", 1, 0)).toEqual([false]);
    expect(live(1, "joystick", 0, -0.5)).toEqual([true, false]); // left past the deadzone
    expect(live(1, "joystick", 0, -0.2)).toEqual([false, false]); // inside it
    expect(live(3, "ultrasonic", 0, 18)).toEqual([false, true, false]);
    expect(live(3, "ultrasonic", 0, 400)).toEqual([false, false, true]); // no hand = farthest zone
    expect(live(2, "switch", 0, 1)).toEqual([true, false]); // "off" never lights
  });

  it("values in words", () => {
    expect(valueText("button", 1, catalog)).toBe("pressed");
    expect(valueText("switch", 0, catalog)).toBe("off");
    expect(valueText("distance", 23.5, catalog)).toBe("23.5 cm");
    expect(valueText("distance", 400, catalog)).toBe("no hand");
    expect(valueText("knob", 0.42, catalog)).toBe("42%");
  });
});
