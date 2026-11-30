// What the stage shows in each slot, and where everything goes. Rebuilt only
// when the layout can change (a node plugged in or pulled, the profile or the
// catalog changed), not on every live value.

import { useMemo } from "react";
import { calloutRows, mappingsFor, otherNodeMappings, savedForNote, type CalloutRow } from "../lib/describe";
import { CELL, PLATE_X, plateSize, sideOf, slotOrigin, type Side } from "../lib/layout";
import { layoutStage, type GroupInput, type Point, type StageLayout } from "../lib/stage";
import type { Catalog, MappingJson, NodeState, NodeTypeDef, ProfileJson } from "../lib/types";
import { drawingFor } from "./nodes";
import type { NodeDrawing } from "./nodes/types";
import { SOCKET } from "./Plate";

export interface SlotModel {
  slot: number;
  side: Side;
  origin: Point; // the cell's top-left, in plate coordinates
  node: string | null;
  nodeType: NodeTypeDef | null;
  drawing: NodeDrawing | null;
  mappings: MappingJson[];
  blocks: Map<number, CalloutRow[]>; // control -> its callout rows
  note: string | null;
}

export interface StageModel {
  slots: SlotModel[];
  layout: StageLayout;
  plate: { width: number; height: number };
}

/** The control id empty slots use for their one line (to the connector). */
export const EMPTY = -1;

export function buildStageModel(
  slots: number,
  nodes: Record<number, string>,
  catalog: Catalog | null,
  profile: ProfileJson | null,
  callouts: boolean,
): StageModel {
  const plate = plateSize(slots);
  const types = new Map(catalog?.node_types.map((t) => [t.name, t]) ?? []);
  const models = Array.from({ length: slots }, (_, slot): SlotModel => {
    const node = nodes[slot] ?? null;
    const nodeType = (node && types.get(node)) || null;
    const base = { slot, side: sideOf(slot), origin: slotOrigin(slot), node, nodeType };
    if (!nodeType || !catalog) {
      return { ...base, drawing: null, mappings: [], blocks: new Map(),
        note: savedForNote(otherNodeMappings(profile, slot, null), catalog ?? undefined) };
    }
    const mappings = mappingsFor(profile, slot, nodeType.name);
    const blocks = new Map<number, CalloutRow[]>();
    for (const row of calloutRows(nodeType, mappings, catalog)) {
      blocks.set(row.control, [...(blocks.get(row.control) ?? []), row]);
    }
    return { ...base, drawing: drawingFor(nodeType.name), mappings, blocks,
      note: savedForNote(otherNodeMappings(profile, slot, nodeType.name), catalog, "Also saved") };
  });

  const inputs: GroupInput[] = callouts
    ? models.map((m) => {
        const at = (p: Point) => ({ x: PLATE_X + m.origin.x + p.x, y: m.origin.y + p.y });
        const blocks = m.drawing && m.nodeType && catalog
          ? [...m.blocks].map(([control, rows]) => ({
              control,
              rows: rows.length,
              anchor: at(m.drawing!.anchor(control, { nodeType: m.nodeType!, catalog,
                mapping: m.mappings.find((x) => x.control === control), side: m.side })),
            }))
          : [{ control: EMPTY, rows: 1,
              anchor: at({ x: m.side === "left" ? SOCKET.x : SOCKET.x + SOCKET.w, y: SOCKET.y + SOCKET.h / 2 }) }];
        return { slot: m.slot, side: m.side, centerY: m.origin.y + CELL / 2, blocks, rows: 1, note: m.note !== null };
      })
    : [];
  return { slots: models, layout: layoutStage(inputs, plate), plate };
}

/** buildStageModel, memoised on what can move things (not on live values). */
export function useStageModel(
  slots: number,
  nodes: Record<number, NodeState>,
  catalog: Catalog | null,
  profile: ProfileJson | null,
  callouts: boolean,
): StageModel {
  const nodesKey = Object.entries(nodes).map(([slot, n]) => `${slot}=${n.node}`).join(",");
  return useMemo(() => {
    const names: Record<number, string> = {};
    for (const pair of nodesKey ? nodesKey.split(",") : []) {
      const [slot, node] = pair.split("=");
      names[Number(slot)] = node;
    }
    return buildStageModel(slots, names, catalog, profile, callouts);
  }, [slots, nodesKey, catalog, profile, callouts]);
}
