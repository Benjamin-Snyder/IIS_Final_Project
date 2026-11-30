// The side panel's editors: key-combo picker, macro editor, zone editor, and
// the editor for each kind of control. Each is driven like a user would
// (keys, clicks, pointer drags) and checked by the mapping it produces.

import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState, type ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { catalog, nodeType, profile } from "../../test/fixtures";
import { mappingsFor } from "../../lib/describe";
import type { MacroStepJson, MappingJson } from "../../lib/types";
import { KeyComboPicker } from "./KeyComboPicker";
import { MacroEditor } from "./MacroEditor";
import { MappingEditor } from "./MappingEditor";
import { ZoneEditor } from "./ZoneEditor";

/** Renders a controlled editor with real state, and records every value it reports. */
function harness<T>(initial: T, view: (value: T, set: (v: T) => void) => ReactNode) {
  const seen: T[] = [];
  function Harness() {
    const [value, setValue] = useState(initial);
    return <>{view(value, (v) => {
      seen.push(v);
      setValue(v);
    })}</>;
  }
  render(<Harness />);
  return seen;
}

describe("KeyComboPicker", () => {
  const picker = (initial = "") =>
    harness(initial, (v, set) => <KeyComboPicker label="Keys" value={v} onChange={set} catalog={catalog} />);
  const field = () => screen.getByRole("button", { name: /^Keys:/ });

  it("records a combo from the keys you press", () => {
    const seen = picker();
    fireEvent.click(field());
    fireEvent.keyDown(field(), { code: "MetaLeft", metaKey: true });
    fireEvent.keyDown(field(), { code: "ShiftLeft", metaKey: true, shiftKey: true });
    fireEvent.keyDown(field(), { code: "KeyK", metaKey: true, shiftKey: true });
    expect(seen.at(-1)).toBe("cmd+shift+k");
    expect(field()).toHaveAttribute("data-recording", "false");
    expect(field()).toHaveAccessibleName(/Command .* \+ Shift \+ k/);
  });

  it("records modifiers alone when you let go of them", () => {
    const seen = picker();
    fireEvent.click(field());
    fireEvent.keyDown(field(), { code: "ShiftLeft", shiftKey: true });
    fireEvent.keyUp(field(), { code: "ShiftLeft" });
    expect(seen).toEqual(["shift"]);
  });

  it("records Escape as a key, without closing the panel", () => {
    const closed = vi.fn();
    window.addEventListener("keydown", closed);
    const seen = picker();
    fireEvent.click(field());
    fireEvent.keyDown(field(), { code: "Escape", key: "Escape" });
    window.removeEventListener("keydown", closed);
    expect(seen).toEqual(["esc"]);
    expect(closed).not.toHaveBeenCalled();
  });

  it("says when a key can't be recorded, and changes nothing", () => {
    const seen = picker("a");
    fireEvent.click(field());
    fireEvent.keyDown(field(), { code: "IntlRo" });
    expect(seen).toEqual([]);
    expect(screen.getByText(/can't be recorded/)).toBeInTheDocument();
  });

  it("adds keys from the searchable list (media keys can't be pressed into a browser)", () => {
    const seen = picker("cmd");
    fireEvent.click(screen.getByRole("button", { name: "Add a key to Keys" }));
    const search = screen.getByRole("combobox", { name: "Search keys" });
    fireEvent.change(search, { target: { value: "vol" } });
    expect(screen.getAllByRole("option").map((o) => o.textContent)).toEqual(["Vol +volumeup", "Vol −volumedown"]);
    fireEvent.keyDown(search, { key: "ArrowDown" });
    fireEvent.keyDown(search, { key: "Enter" });
    expect(seen).toEqual(["cmd+volumedown"]);
    expect(screen.queryByRole("listbox")).toBeNull();
  });

  it("says when nothing matches, and clears the combo", () => {
    const seen = picker("cmd+c");
    fireEvent.click(screen.getByRole("button", { name: "Add a key to Keys" }));
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "zzz" } });
    expect(screen.getByText("No key matches")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Clear Keys" }));
    expect(seen).toEqual([""]);
  });
});

describe("MacroEditor", () => {
  const macro = (initial: MacroStepJson[], errors: Record<string, string> = {}) =>
    harness(initial, (v, set) => <MacroEditor steps={v} onChange={set} catalog={catalog} errors={errors} path="action.steps" />);
  const steps = () => screen.getAllByTestId("macro-step");

  it("adds, retypes and removes steps", () => {
    const seen = macro([{ tap: "a" }]);
    fireEvent.click(screen.getByRole("button", { name: "Add step" }));
    expect(seen.at(-1)).toEqual([{ tap: "a" }, { tap: "" }]);
    fireEvent.change(screen.getByRole("combobox", { name: "Step 2 type" }), { target: { value: "delay_ms" } });
    expect(seen.at(-1)).toEqual([{ tap: "a" }, { delay_ms: 100 }]);
    fireEvent.change(screen.getByRole("textbox", { name: "Step 2 wait" }), { target: { value: "250" } });
    expect(seen.at(-1)).toEqual([{ tap: "a" }, { delay_ms: 250 }]);
    fireEvent.click(screen.getByRole("button", { name: "Remove Step 1" }));
    expect(seen.at(-1)).toEqual([{ delay_ms: 250 }]);
    expect(steps()).toHaveLength(1);
  });

  it("reorders with the arrow keys on a step's handle", () => {
    const seen = macro([{ tap: "a" }, { text: "hello" }, { tap: "enter" }]);
    fireEvent.keyDown(screen.getByRole("button", { name: /Move Step 3/ }), { key: "ArrowUp" });
    expect(seen.at(-1)).toEqual([{ tap: "a" }, { tap: "enter" }, { text: "hello" }]);
    fireEvent.keyDown(screen.getByRole("button", { name: /Move Step 1/ }), { key: "ArrowUp" }); // already first
    expect(seen).toHaveLength(1);
    expect(screen.getByRole("textbox", { name: "Step 3 text" })).toHaveValue("hello");
  });

  it("warns about a key pressed and never released, and adds the release", () => {
    const seen = macro([{ down: "shift" }, { tap: "a" }]);
    expect(within(steps()[0]).getByRole("status")).toHaveTextContent("⇧ Shift stays pressed");
    fireEvent.click(screen.getByRole("button", { name: "Add release" }));
    expect(seen.at(-1)).toEqual([{ down: "shift" }, { tap: "a" }, { up: "shift" }]);
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("shows the engine's error on the step that caused it", () => {
    macro([{ tap: "a" }, { delay_ms: 999999 }], { "action.steps[1].delay_ms": "999999 is out of range [0, 60000]" });
    expect(within(steps()[1]).getByTestId("field-error")).toHaveTextContent("out of range");
    expect(within(steps()[0]).queryByTestId("field-error")).toBeNull();
  });
});

describe("ZoneEditor (distance)", () => {
  const distance = catalog.kinds.distance;
  const zonesOf = (over: Partial<MappingJson> = {}) => ({
    slot: 3, node: "ultrasonic", control: 0, mode: "zones", boundaries: [10, 30],
    zones: [{ type: "hold", keys: "space" }, null, null], ...over,
  }) as MappingJson;
  const editor = (m: MappingJson, live?: number, errors: Record<string, string> = {}) =>
    harness(m, (v, set) => (
      <ZoneEditor mapping={v} kindName="distance" kind={distance} catalog={catalog} errors={errors} live={live} onChange={set} />
    ));

  it("moves a boundary with the arrow keys, never past its neighbours", () => {
    const seen = editor(zonesOf());
    const first = screen.getByRole("slider", { name: "Boundary 1" });
    fireEvent.keyDown(first, { key: "ArrowRight" });
    expect(seen.at(-1)!.boundaries).toEqual([10.5, 30]);
    fireEvent.keyDown(first, { key: "ArrowRight", shiftKey: true });
    expect(seen.at(-1)!.boundaries).toEqual([15.5, 30]);
    for (let i = 0; i < 5; i++) fireEvent.keyDown(first, { key: "ArrowRight", shiftKey: true });
    expect(seen.at(-1)!.boundaries).toEqual([29, 30]); // stops 1 cm short of the next boundary
  });

  it("drags a boundary along the bar", () => {
    const seen = editor(zonesOf());
    const bar = screen.getByTestId("zone-bar");
    // The bar shows 2..60 cm across 290 px: 5 px per cm.
    bar.getBoundingClientRect = () => ({ left: 0, width: 290, top: 0, height: 32, right: 290, bottom: 32, x: 0, y: 0, toJSON() {} });
    const second = screen.getByRole("slider", { name: "Boundary 2" });
    fireEvent.pointerDown(second, { pointerId: 1, clientX: 140 });
    fireEvent.pointerMove(second, { pointerId: 1, clientX: 200 });
    fireEvent.pointerUp(second, { pointerId: 1 });
    expect(seen.at(-1)!.boundaries).toEqual([10, 42]);
  });

  it("adds a zone by splitting the last one, and removes one with its boundary", () => {
    const seen = editor(zonesOf());
    fireEvent.click(screen.getByRole("button", { name: "Add zone" }));
    expect(seen.at(-1)).toMatchObject({ boundaries: [10, 30, 45], zones: [{ type: "hold", keys: "space" }, null, null, null] });
    fireEvent.click(screen.getByRole("button", { name: "Remove zone 1" }));
    expect(seen.at(-1)).toMatchObject({ boundaries: [30, 45], zones: [null, null, null] });
  });

  it("marks the zone the hand is in", () => {
    editor(zonesOf(), 18);
    expect(screen.getByTestId("zone-live")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Zone 2 · 10–30 cm" })).toContainElement(screen.getByLabelText("Active now"));
  });

  it("leaves hysteresis out when the field is cleared (the engine's default applies)", () => {
    const seen = editor(zonesOf({ hysteresis: 2 }), undefined, { hysteresis: "2 is out of range" });
    expect(screen.getByText("2 is out of range")).toBeInTheDocument();
    fireEvent.change(screen.getByRole("textbox", { name: "Hysteresis" }), { target: { value: "" } });
    expect(seen.at(-1)).not.toHaveProperty("hysteresis");
  });
});

describe("MappingEditor, per kind of control", () => {
  function edit(node: string, control: number, slot: number, mapping = mappingsFor(profile, slot, node).find((m) => m.control === control)) {
    const nt = nodeType(node);
    return harness<MappingJson | null>(mapping ?? null, (v, set) => (
      <MappingEditor slot={slot} nodeType={nt} control={nt.controls[control]} mapping={v ?? undefined}
        catalog={catalog} errors={{}} live={undefined} onChange={set} />
    ));
  }
  const choose = (group: string, option: string) =>
    fireEvent.click(within(screen.getByRole("radiogroup", { name: group })).getByRole("radio", { name: option }));

  it("button: offers every action type (no None), and switches between them", () => {
    const seen = edit("buttons4", 1, 0); // ○: Hold ⇧ Shift
    const group = screen.getByRole("radiogroup", { name: "When pressed: action" });
    expect(within(group).getAllByRole("radio").map((r) => r.textContent)).toEqual(["Tap", "Hold", "Type", "Macro"]);
    choose("When pressed: action", "Macro");
    expect(seen.at(-1)).toEqual({ slot: 0, node: "buttons4", control: 1, action: { type: "macro", steps: [{ tap: "shift" }] } });
  });

  it("button: an unassigned one gets a mapping as soon as you pick a type", () => {
    const seen = edit("buttons4", 0, 2, undefined);
    choose("When pressed: action", "Tap");
    expect(seen.at(-1)).toEqual({ slot: 2, node: "buttons4", control: 0, action: { type: "tap", keys: "" } });
  });

  it("switch: on and off, or keys held while it's on", () => {
    const seen = edit("switch", 0, 2); // On: Tap Mute, Off: Tap Mute
    expect(within(screen.getByRole("radiogroup", { name: "When turned on: action" })).queryByRole("radio", { name: "Hold" })).toBeNull();
    choose("When turned off: action", "None");
    expect(seen.at(-1)).toEqual({ slot: 2, node: "switch", control: 0, on: { type: "tap", keys: "mute" } });
    choose("When turned on: action", "None");
    expect(seen.at(-1)).toBeNull(); // nothing left: unassigned
    choose("Switch mode", "Hold while on");
    expect(seen.at(-1)).toEqual({ slot: 2, node: "switch", control: 0, on: { type: "hold", keys: "" } });
  });

  it("axis: an action per direction, and deadzone / release sliders kept apart", () => {
    const seen = edit("joystick", 0, 1); // Left: Hold A, Right: Hold D
    expect(screen.getByTestId("axis-preview")).toHaveTextContent("Left–Right");
    fireEvent.change(screen.getByRole("slider", { name: "Deadzone" }), { target: { value: "0.15" } });
    expect(seen.at(-1)).toMatchObject({ deadzone: 0.15, deactivate_at: 0.1 });
    choose("Left: action", "None");
    choose("Right: action", "None");
    expect(seen.at(-1)).toBeNull();
    expect(screen.getByRole("slider", { name: "Deadzone" })).toBeDisabled();
  });

  it("distance: zones, or steps with closer / farther", () => {
    const seen = edit("ultrasonic", 0, 3);
    expect(screen.getAllByRole("slider", { name: /Boundary/ })).toHaveLength(2);
    choose("Mode", "Steps");
    expect(seen.at(-1)).toBeNull(); // steps with nothing assigned yet: unassigned
    choose("Closer: action", "Tap");
    expect(seen.at(-1)).toEqual({ slot: 3, node: "ultrasonic", control: 0, mode: "steps", closer: { type: "tap", keys: "" } });
    fireEvent.change(screen.getByRole("textbox", { name: "Step size" }), { target: { value: "2.5" } });
    expect(seen.at(-1)).toMatchObject({ step: 2.5 });
    choose("Mode", "Zones");
    expect(seen.at(-1)).toMatchObject({ mode: "zones", boundaries: [10, 30], zones: [null, null, null] });
  });

  it("knob: equal zones, so only their number changes", () => {
    const seen = edit("knob", 0, 1, undefined);
    expect(screen.queryByRole("slider", { name: /Boundary/ })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Add zone" }));
    expect(seen.at(-1)).toEqual({ slot: 1, node: "knob", control: 0, mode: "zones", zones: [null, null, null] });
    expect(seen.at(-1)).not.toHaveProperty("boundaries");
    choose("Mode", "Steps");
    expect(screen.getByRole("radiogroup", { name: "Clockwise: action" })).toBeInTheDocument();
    expect(within(screen.getByRole("radiogroup", { name: "Clockwise: action" })).queryByRole("radio", { name: "Hold" })).toBeNull();
  });
});
