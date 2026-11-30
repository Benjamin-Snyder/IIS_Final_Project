// Where the callouts go and how their leader lines run (pure geometry, no
// React). Logitech-style: each slot's callouts sit in a tidy column beside the
// plate, one block of rows per control, and one thin line runs from each
// block to its control on the drawing.
//
// How a slot's callouts are placed:
//  1. Its controls' blocks are sorted by where their line meets the drawing
//     (the anchor's y), so no two lines ever cross.
//  2. The block stack is slid up or down until as many lines as possible are
//     perfectly horizontal (the drawings space their anchors one ROW apart,
//     so usually all of them are).
//  3. If two slots' callouts would overlap in a column, the lower one moves
//     down; its lines then bend once, inside the gutter (JOG).
//  4. A control with several rows (a joystick axis: left and right) gets a
//     "]" bracket joining its rows, and one line from the bracket's middle.

import {
  BRACKET,
  COLUMN,
  GROUP_GAP,
  HEADING,
  JOG,
  NOTE,
  ROW,
  rightColumnX,
  type Side,
} from "./layout";

export interface Point {
  x: number;
  y: number;
}

export interface BlockInput {
  control: number;
  rows: number; // how many callout rows this control has
  anchor: Point; // where its line meets the drawing, in stage coordinates
}

export interface GroupInput {
  slot: number;
  side: Side;
  centerY: number; // the module's centre, for slots with nothing to point at
  blocks: BlockInput[]; // empty for an empty slot
  rows: number; // rows to reserve when there are no blocks
  note: boolean; // a note line under the rows
}

export interface PlacedBlock extends BlockInput {
  top: number; // top of the block's first row
  lineY: number; // where its line leaves the column
  path: string; // SVG path: bracket (if any) + leader line
}

export interface PlacedGroup {
  slot: number;
  side: Side;
  x: number; // the column's left edge
  top: number; // top of the heading
  height: number;
  blocks: PlacedBlock[]; // in display order (top to bottom)
}

export interface StageLayout {
  plateY: number; // the plate's top edge (callouts can reach above it)
  height: number;
  groups: PlacedGroup[];
}

const groupHeight = (rows: number, note: boolean) => HEADING + rows * ROW + (note ? NOTE : 0);

/** Where each block's line leaves the column, relative to the first row's top. */
function lineOffsets(blocks: BlockInput[]) {
  let acc = 0;
  return blocks.map((b) => {
    const at = acc * ROW + (b.rows * ROW) / 2;
    acc += b.rows;
    return at;
  });
}

/** The rows' top that makes the most lines horizontal (ties: the least total bend). */
function bestRowsTop(blocks: BlockInput[], offsets: number[]) {
  const wanted = blocks.map((b, i) => b.anchor.y - offsets[i]);
  let best = wanted[0];
  let bestScore = -1;
  let bestCost = Infinity;
  for (const c of wanted) {
    const score = wanted.filter((w) => Math.abs(w - c) < 0.5).length;
    const cost = wanted.reduce((sum, w) => sum + Math.abs(w - c), 0);
    if (score > bestScore || (score === bestScore && cost < bestCost)) {
      best = c;
      bestScore = score;
      bestCost = cost;
    }
  }
  return best;
}

/** Bracket + leader line for one block. Coordinates get +0.5 so 1 px lines are crisp. */
export function leaderPath(side: Side, edge: number, block: { top: number; rows: number; lineY: number; anchor: Point }) {
  const dir = side === "left" ? 1 : -1;
  const px = (v: number) => Math.round(v) + 0.5;
  let d = "";
  let startX = edge;
  if (block.rows > 1) {
    const first = block.top + ROW / 2;
    const last = block.top + (block.rows - 1) * ROW + ROW / 2;
    const bx = edge + dir * BRACKET;
    d += `M${edge} ${px(first)}H${px(bx)}V${px(last)}H${edge}`;
    startX = px(bx);
  }
  d += `M${startX} ${px(block.lineY)}`;
  if (Math.abs(block.lineY - block.anchor.y) >= 0.5) {
    d += `H${edge + dir * JOG[0]}L${edge + dir * JOG[1]} ${px(block.anchor.y)}`;
  }
  return `${d}H${block.anchor.x}`;
}

function placeColumn(groups: GroupInput[]) {
  const placed = groups.map((g) => {
    const blocks = [...g.blocks].filter((b) => b.rows > 0).sort((a, b) => a.anchor.y - b.anchor.y);
    const offsets = lineOffsets(blocks);
    const rows = blocks.length ? blocks.reduce((n, b) => n + b.rows, 0) : g.rows;
    const height = groupHeight(rows, g.note);
    const rowsTop = blocks.length ? bestRowsTop(blocks, offsets) : g.centerY - height / 2 + HEADING;
    return { g, blocks, offsets, top: rowsTop - HEADING, height };
  });
  // Top to bottom; a group that would overlap the one above it moves down.
  placed.sort((a, b) => a.top - b.top);
  for (let i = 1; i < placed.length; i++) {
    const above = placed[i - 1];
    placed[i].top = Math.max(placed[i].top, above.top + above.height + GROUP_GAP);
  }
  return placed;
}

export function layoutStage(groups: GroupInput[], plate: { width: number; height: number }): StageLayout {
  const columns = (["left", "right"] as const).map((side) => placeColumn(groups.filter((g) => g.side === side)));
  const all = columns.flat();
  const minY = Math.min(0, ...all.map((p) => p.top));
  const maxY = Math.max(plate.height, ...all.map((p) => p.top + p.height));
  const dy = -minY; // everything moves down if callouts reach above the plate
  const right = rightColumnX(plate.width);

  const placedGroups = all.map(({ g, blocks, offsets, top, height }): PlacedGroup => {
    const edge = g.side === "left" ? COLUMN : right;
    const rowsTop = top + dy + HEADING;
    let acc = 0;
    const placedBlocks = blocks.map((b, i) => {
      const block = {
        ...b,
        anchor: { x: b.anchor.x, y: b.anchor.y + dy },
        top: rowsTop + acc * ROW,
        lineY: rowsTop + offsets[i],
      };
      acc += b.rows;
      return { ...block, path: leaderPath(g.side, edge, block) };
    });
    return { slot: g.slot, side: g.side, x: g.side === "left" ? 0 : right, top: top + dy, height, blocks: placedBlocks };
  });
  placedGroups.sort((a, b) => a.slot - b.slot);
  return { plateY: dy, height: maxY - minY, groups: placedGroups };
}
