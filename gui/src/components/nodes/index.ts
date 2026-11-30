// Which drawing each node type gets. To add one, write a NodeDrawing (its
// controls + where each control's leader line meets it) and register it here
// (see gui/README.md, "Adding a node type"). A type without an entry still
// works: it gets the generic drawing.

import { ButtonsDrawing } from "./ButtonsNode";
import { GenericDrawing } from "./GenericNode";
import { JoystickDrawing } from "./JoystickNode";
import { KnobDrawing } from "./KnobNode";
import { SwitchDrawing } from "./SwitchNode";
import type { NodeDrawing } from "./types";
import { UltrasonicDrawing } from "./UltrasonicNode";

export const DRAWINGS: Record<string, NodeDrawing> = {
  buttons4: ButtonsDrawing,
  joystick: JoystickDrawing,
  switch: SwitchDrawing,
  ultrasonic: UltrasonicDrawing,
  knob: KnobDrawing,
};

export function drawingFor(nodeType: string): NodeDrawing {
  return DRAWINGS[nodeType] ?? GenericDrawing;
}
