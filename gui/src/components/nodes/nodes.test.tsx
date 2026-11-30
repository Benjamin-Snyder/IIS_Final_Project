import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { mappingsFor } from "../../lib/describe";
import { CELL } from "../../lib/layout";
import { catalog, nodeType, profile } from "../../test/fixtures";
import { buildStageModel } from "../stageModel";
import { DRAWINGS, drawingFor } from "./index";
import type { DrawingProps } from "./types";

const SLOT = { buttons4: 0, joystick: 1, switch: 2, ultrasonic: 3, knob: 1 } as Record<string, number>;

function props(name: string, values: number[], over: Partial<DrawingProps> = {}): DrawingProps {
  const slot = SLOT[name] ?? 0;
  return { slot, nodeType: nodeType(name), values, mappings: mappingsFor(profile, slot, name), catalog,
    pulses: {}, selected: null, hovered: null, onSelect: vi.fn(), onHover: vi.fn(), ...over };
}

function draw(name: string, p: DrawingProps) {
  const { Controls } = drawingFor(name);
  return render(<svg><Controls {...p} /></svg>);
}

const attr = (c: HTMLElement, sel: string, a: string) => [...c.querySelectorAll(sel)].map((e) => e.getAttribute(a));

describe("node drawings", () => {
  it("buttons4: a pressed key turns accent and drops", () => {
    const { container } = draw("buttons4", props("buttons4", [0, 1, 0, 0]));
    expect(attr(container, "[data-pressed]", "data-pressed")).toEqual(["false", "true", "false", "false"]);
    expect(container.querySelector('[data-testid="key-0-1"] .fill-accent')).not.toBeNull();
  });

  it("buttons4: still flashes a tap released before the frame was drawn", () => {
    const { container } = draw("buttons4", props("buttons4", [0, 0, 0, 0], { pulses: { "0:2": performance.now() } }));
    expect(attr(container, "[data-pressed]", "data-pressed")).toEqual(["false", "false", "true", "false"]);
  });

  it("clicking a control selects it; hovering reports it", () => {
    const p = props("buttons4", [0, 0, 0, 0]);
    const { getByTestId } = draw("buttons4", p);
    fireEvent.click(getByTestId("key-0-3"));
    expect(p.onSelect).toHaveBeenCalledWith(3);
    fireEvent.mouseEnter(getByTestId("key-0-3"));
    expect(p.onHover).toHaveBeenCalledWith(3);
  });

  it("the selected control gets the accent outline", () => {
    const { getByTestId } = draw("buttons4", props("buttons4", [0, 0, 0, 0], { selected: 2 }));
    expect(getByTestId("key-0-2").querySelector(".stroke-accent")).not.toBeNull();
    expect(getByTestId("key-0-1").querySelector(".stroke-accent")).toBeNull();
  });

  it("joystick: the stick follows X/Y, a direction lights past the deadzone, the click presses it", () => {
    const { container } = draw("joystick", props("joystick", [0.8, -0.1, 1]));
    const stick = container.querySelector("[data-x]")!;
    expect([stick.getAttribute("data-x"), stick.getAttribute("data-y")]).toEqual(["0.8", "-0.1"]);
    expect(container.querySelector('[data-direction="right"]')!.getAttribute("data-active")).toBe("true");
    expect(container.querySelector('[data-direction="up"]')!.getAttribute("data-active")).toBe("false"); // inside the deadzone
    expect(container.querySelector("[data-pressed]")!.getAttribute("data-pressed")).toBe("true");
  });

  it("switch: the lever flips", () => {
    expect(draw("switch", props("switch", [0])).container.querySelector("[data-on]")!.getAttribute("data-on")).toBe("false");
    expect(draw("switch", props("switch", [1])).container.querySelector("[data-on]")!.getAttribute("data-on")).toBe("true");
  });

  it("ultrasonic: the gauge fills to the hand, and empties with no hand (400)", () => {
    expect(draw("ultrasonic", props("ultrasonic", [18])).container.querySelector("[data-fill]")!.getAttribute("data-fill")).toBe("18");
    expect(draw("ultrasonic", props("ultrasonic", [400])).container.querySelector("[data-fill]")!.getAttribute("data-fill")).toBe("none");
  });

  it("knob: the dial turns with its value", () => {
    expect(draw("knob", props("knob", [1])).container.querySelector("[data-angle]")!.getAttribute("data-angle")).toBe("135");
  });

  it("a node type without a drawing gets the generic one, showing its values", () => {
    const fake = { name: "slider", display: "Slider", controls: [{ index: 0, label: "pos", display: "Position", symbol: "", kind: "knob" }] };
    const { getByText } = render(<svg>{(() => { const { Controls } = drawingFor("slider");
      return <Controls {...props("knob", [0.25], { nodeType: fake })} />; })()}</svg>);
    expect(getByText("Position")).toBeInTheDocument();
    expect(getByText("0.25")).toBeInTheDocument();
  });
});

describe("leader line anchors", () => {
  for (const [name, drawing] of Object.entries(DRAWINGS)) {
    for (const side of ["left", "right"] as const) {
      it(`${name} (${side}): every control has its own height, inside the module`, () => {
        const t = nodeType(name);
        const points = t.controls.map((c) => drawing.anchor(c.index, { nodeType: t, catalog, side,
          mapping: undefined }));
        expect(new Set(points.map((p) => p.y)).size).toBe(points.length);
        for (const p of points) {
          expect(p.x).toBeGreaterThanOrEqual(0);
          expect(p.x).toBeLessThanOrEqual(CELL);
          expect(p.y).toBeGreaterThan(0);
          expect(p.y).toBeLessThan(CELL);
        }
      });
    }
  }

  it("with the example profile, lines run straight (the joystick's click bends once)", () => {
    const nodes = { 0: "buttons4", 1: "joystick", 2: "switch", 3: "ultrasonic" };
    const { layout } = buildStageModel(4, nodes, catalog, profile, true);
    const bent = layout.groups.flatMap((g) => g.blocks.filter((b) => b.path.includes("L")).map((b) => `${g.slot}:${b.control}`));
    expect(bent).toEqual(["1:2"]);
  });
});
