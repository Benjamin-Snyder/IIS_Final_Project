import type { ComponentType } from "react";
import type { Point } from "../../lib/stage";
import type { Catalog, MappingJson, NodeTypeDef } from "../../lib/types";

/** What every node drawing receives. A drawing works in its module's own
 *  coordinates, 0..CELL (200) square; the stage draws the module's body
 *  underneath it and the leader lines between the two. */
export interface DrawingProps {
  slot: number;
  nodeType: NodeTypeDef;
  values: number[];
  mappings: MappingJson[]; // this slot's mappings for this node type
  catalog: Catalog;
  pulses: Record<string, number>; // "slot:control" -> when a button/switch last turned on
  selected: number | null; // selected control (accent outline)
  hovered: number | null; // hovered control (quiet outline)
  onSelect: (control: number) => void;
  onHover: (control: number | null) => void;
}

export interface AnchorContext {
  nodeType: NodeTypeDef;
  mapping: MappingJson | undefined; // the mapping for this control, if any
  catalog: Catalog;
  side: "left" | "right"; // the callout column the line runs to
}

/** A node type's drawing: its controls, and where each control's leader line
 *  meets it (module coordinates). Give each control a different y, and space
 *  them so lines can run straight: the callout rows are ROW (32) apart. See
 *  gui/README.md, "Adding a node type". */
export interface NodeDrawing {
  Controls: ComponentType<DrawingProps>;
  anchor: (control: number, ctx: AnchorContext) => Point;
}

/** Index of the control with this catalog label (drawings place controls by label). */
export function controlIndex(nodeType: NodeTypeDef, label: string): number {
  return nodeType.controls.find((c) => c.label === label)?.index ?? -1;
}
