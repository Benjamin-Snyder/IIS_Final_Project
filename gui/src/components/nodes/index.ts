// Which drawing each node type gets. To add a node type's drawing, write a
// component taking DrawingProps and add it here (see gui/README.md). A type
// without an entry still works: it gets GenericNode.

import type { ComponentType } from "react";
import { ButtonsNode } from "./ButtonsNode";
import { GenericNode } from "./GenericNode";
import { JoystickNode } from "./JoystickNode";
import { KnobNode } from "./KnobNode";
import { SwitchNode } from "./SwitchNode";
import type { DrawingProps } from "./types";
import { UltrasonicNode } from "./UltrasonicNode";

export const DRAWINGS: Record<string, ComponentType<DrawingProps>> = {
  buttons4: ButtonsNode,
  joystick: JoystickNode,
  switch: SwitchNode,
  ultrasonic: UltrasonicNode,
  knob: KnobNode,
};

export function drawingFor(nodeType: string): ComponentType<DrawingProps> {
  return DRAWINGS[nodeType] ?? GenericNode;
}
