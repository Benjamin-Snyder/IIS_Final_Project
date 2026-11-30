import type { Catalog, MappingJson, NodeTypeDef } from "../../lib/types";

/** What every node drawing receives. See gui/README.md, "Adding a node type". */
export interface DrawingProps {
  slot: number;
  nodeType: NodeTypeDef;
  values: number[];
  mappings: MappingJson[]; // this slot's mappings for this node type
  catalog: Catalog;
  pulses: Record<string, number>; // "slot:control" -> when a button/switch last turned on
  highlight: number | null; // control index being hovered or selected
  onSelect: (control: number) => void;
}

/** Index of the control with this catalog label (drawings place controls by label). */
export function controlIndex(nodeType: NodeTypeDef, label: string): number {
  return nodeType.controls.find((c) => c.label === label)?.index ?? -1;
}
