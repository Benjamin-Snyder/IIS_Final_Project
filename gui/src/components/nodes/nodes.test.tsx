import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { catalog, nodeType, profile } from "../../test/fixtures";
import { mappingsFor } from "../../lib/describe";
import { ButtonsNode } from "./ButtonsNode";
import { JoystickNode } from "./JoystickNode";
import { KnobNode } from "./KnobNode";
import { SwitchNode } from "./SwitchNode";
import type { DrawingProps } from "./types";
import { UltrasonicNode } from "./UltrasonicNode";

function props(name: string, values: number[], over: Partial<DrawingProps> = {}): DrawingProps {
  const slot = { buttons4: 0, joystick: 1, switch: 2, ultrasonic: 3, knob: 1 }[name] ?? 0;
  return { slot, nodeType: nodeType(name), values, mappings: mappingsFor(profile, slot, name), catalog,
    pulses: {}, highlight: null, onSelect: vi.fn(), ...over };
}

const lit = (c: HTMLElement) => [...c.querySelectorAll("[data-lit]")].map((e) => e.getAttribute("data-lit"));

describe("node drawings", () => {
  it("buttons4 lights the pressed button", () => {
    const { container } = render(<ButtonsNode {...props("buttons4", [0, 1, 0, 0])} />);
    expect(lit(container)).toEqual(["false", "true", "false", "false"]);
  });

  it("buttons4 still flashes a tap that was released before the frame was drawn", () => {
    const { container } = render(
      <ButtonsNode {...props("buttons4", [0, 0, 0, 0], { pulses: { "0:2": performance.now() } })} />,
    );
    expect(lit(container)).toEqual(["false", "false", "true", "false"]);
  });

  it("clicking a control selects it", () => {
    const p = props("buttons4", [0, 0, 0, 0]);
    const { container } = render(<ButtonsNode {...p} />);
    fireEvent.click(container.querySelectorAll("[data-lit]")[3]);
    expect(p.onSelect).toHaveBeenCalledWith(3);
  });

  it("joystick follows the stick and shows the click", () => {
    const { container } = render(<JoystickNode {...props("joystick", [-0.6, 0.4, 1])} />);
    const stick = container.querySelector("[data-x]")!;
    expect([stick.getAttribute("data-x"), stick.getAttribute("data-y")]).toEqual(["-0.6", "0.4"]);
    expect(container.querySelector("[data-pressed]")!.getAttribute("data-pressed")).toBe("true");
  });

  it("switch flips", () => {
    const off = render(<SwitchNode {...props("switch", [0])} />);
    expect(off.container.querySelector("[data-on]")!.getAttribute("data-on")).toBe("false");
    const on = render(<SwitchNode {...props("switch", [1])} />);
    expect(on.container.querySelector("[data-on]")!.getAttribute("data-on")).toBe("true");
  });

  it("ultrasonic shows the distance, or No hand at 400", () => {
    const hand = render(<UltrasonicNode {...props("ultrasonic", [18])} />);
    expect(hand.container.querySelector("[data-readout]")!.textContent).toBe("18.0");
    expect(hand.container.querySelector("[data-marker]")).not.toBeNull();
    const none = render(<UltrasonicNode {...props("ultrasonic", [400])} />);
    expect(none.getByText("No hand")).toBeInTheDocument();
    expect(none.container.querySelector("[data-marker]")).toBeNull();
  });

  it("knob turns with its value", () => {
    const { container } = render(<KnobNode {...props("knob", [1])} />);
    expect(container.querySelector("[data-angle]")!.getAttribute("data-angle")).toBe("135");
  });
});
