// Every size the device stage is built from (gui/DESIGN.md). The stage is
// one fixed-coordinate composition, scaled as a whole to fit the window:
//
//   [left callouts COLUMN] [GUTTER] [plate] [GUTTER] [right callouts COLUMN]
//
// Even slots are labelled in the left column, odd slots in the right one.

// ---- the plate ----------------------------------------------------------
export const CELL = 200; // one module, in its own 0..CELL coordinates
export const PLATE_PAD = 24;
export const CELL_GAP = 24;
export const COLUMNS = 2;
export const PLATE_RADIUS = 20;
export const MODULE_RADIUS = 14;

// ---- callouts -----------------------------------------------------------
export const COLUMN = 264; // width of a callout column
export const GUTTER = 64; // between a column and the plate; leader lines jog in here
export const HEADING = 40; // a slot's heading row
export const ROW = 32; // one callout row
export const NOTE = 24; // a note under a slot's rows
export const GROUP_GAP = 24; // between two slots' callouts in one column
export const BRACKET = 8; // the "]" that joins a control's rows when it has several
export const JOG = [24, 48] as const; // where, inside the gutter, a leader line bends
export const DOT = 2.5; // radius of the dot where a leader line meets a control

// ---- page ---------------------------------------------------------------
export const HEADER = 72; // title + status line above the stage
export const PANEL = 384; // the side panel
export const STAGE_PAD = 32; // space kept around the stage when scaling it to fit

// ---- drawing style ------------------------------------------------------
export const STROKE = 1.5; // every outline in every drawing
export const DEPTH = 3; // raised parts sit on a shadow this far below them
export const PRESS = 2; // how far a pressed key drops

// ---- motion (DESIGN.md, "Motion") ---------------------------------------
export const DURATION = { press: 0.15, base: 0.2, slow: 0.25 };
export const EASE_OUT = [0.25, 1, 0.5, 1] as const;
/** Live values follow this: critically damped, so it never overshoots. */
export const SPRING = { type: "spring", stiffness: 520, damping: 46, mass: 1 } as const;

export type Side = "left" | "right";

export function plateSize(slots: number) {
  const rows = Math.max(1, Math.ceil(slots / COLUMNS));
  return {
    width: PLATE_PAD * 2 + COLUMNS * CELL + (COLUMNS - 1) * CELL_GAP,
    height: PLATE_PAD * 2 + rows * CELL + (rows - 1) * CELL_GAP,
  };
}

/** Top-left of a slot's cell, in plate coordinates. */
export function slotOrigin(slot: number) {
  return {
    x: PLATE_PAD + (slot % COLUMNS) * (CELL + CELL_GAP),
    y: PLATE_PAD + Math.floor(slot / COLUMNS) * (CELL + CELL_GAP),
  };
}

export const sideOf = (slot: number): Side => (slot % COLUMNS === 0 ? "left" : "right");

/** x of the plate's left edge, and of the right callout column, in stage coordinates. */
export const PLATE_X = COLUMN + GUTTER;
export const rightColumnX = (plateWidth: number) => PLATE_X + plateWidth + GUTTER;

/** Width of the whole stage: both columns, or only the left one while the panel is open. */
export const stageWidth = (plateWidth: number, both: boolean) =>
  both ? COLUMN * 2 + GUTTER * 2 + plateWidth : COLUMN + GUTTER + plateWidth;
