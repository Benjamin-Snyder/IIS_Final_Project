import { describe, expect, it } from "vitest";
import { BRACKET, COLUMN, GROUP_GAP, HEADING, JOG, ROW, plateSize, rightColumnX } from "./layout";
import { layoutStage, leaderPath, type GroupInput } from "./stage";

const plate = plateSize(4);
const group = (over: Partial<GroupInput>): GroupInput => ({
  slot: 0, side: "left", centerY: 124, blocks: [], rows: 1, note: false, ...over,
});
const anchor = (y: number, x = 400) => ({ x, y });

describe("layoutStage", () => {
  it("sorts a slot's controls by where their lines meet the drawing, so lines never cross", () => {
    const { groups } = layoutStage([group({ blocks: [
      { control: 0, rows: 1, anchor: anchor(150) },
      { control: 1, rows: 1, anchor: anchor(50) },
      { control: 2, rows: 1, anchor: anchor(100) },
    ] })], plate);
    expect(groups[0].blocks.map((b) => b.control)).toEqual([1, 2, 0]);
  });

  it("slides the rows so lines run straight when the anchors are a row apart", () => {
    const { groups, plateY } = layoutStage([group({ blocks: [
      { control: 0, rows: 1, anchor: anchor(76) },
      { control: 1, rows: 1, anchor: anchor(108) },
      { control: 2, rows: 2, anchor: anchor(156) }, // two rows: its line leaves from their middle
    ] })], plate);
    const g = groups[0];
    expect(g.blocks.map((b) => b.lineY - plateY)).toEqual([76, 108, 156]);
    expect(g.blocks.every((b) => !b.path.includes("L"))).toBe(true); // no bends
    expect(g.top + HEADING).toBe(g.blocks[0].top);
  });

  it("makes the most lines straight when not all can be", () => {
    const { groups, plateY } = layoutStage([group({ blocks: [
      { control: 0, rows: 2, anchor: anchor(36) },
      { control: 1, rows: 2, anchor: anchor(100) },
      { control: 2, rows: 1, anchor: anchor(124) },
    ] })], plate);
    const straight = groups[0].blocks.filter((b) => b.lineY - plateY === b.anchor.y - plateY);
    expect(straight.map((b) => b.control)).toEqual([0, 1]);
    expect(groups[0].blocks[2].path).toContain(`H${COLUMN + JOG[0]}L${COLUMN + JOG[1]}`); // one bend, in the gutter
  });

  it("moves a slot's callouts down when they would overlap the slot above, and bends its lines", () => {
    const { groups } = layoutStage([
      group({ slot: 0, blocks: [{ control: 0, rows: 4, anchor: anchor(100) }] }),
      group({ slot: 2, blocks: [{ control: 0, rows: 1, anchor: anchor(120) }] }),
    ], plate);
    const [a, b] = groups;
    expect(b.top).toBe(a.top + a.height + GROUP_GAP);
    expect(b.blocks[0].path).toContain("L");
  });

  it("moves everything down when callouts reach above the plate", () => {
    const { plateY, groups, height } = layoutStage([group({ blocks: [{ control: 0, rows: 4, anchor: anchor(10) }] })], plate);
    expect(plateY).toBeGreaterThan(0);
    expect(groups[0].top).toBe(0);
    expect(height).toBeGreaterThanOrEqual(plate.height + plateY);
  });

  it("centres an empty slot's callouts on its module", () => {
    const { groups, plateY } = layoutStage([group({ centerY: 348, note: true })], plate);
    const g = groups[0];
    expect(g.top - plateY + g.height / 2).toBe(348);
  });

  it("puts odd slots in the right column, with lines running left", () => {
    const { groups } = layoutStage([group({ slot: 1, side: "right", blocks: [{ control: 0, rows: 1, anchor: anchor(100, 700) }] })], plate);
    const right = rightColumnX(plate.width);
    expect(groups[0].x).toBe(right);
    expect(groups[0].blocks[0].path).toMatch(new RegExp(`^M${right} [\\d.]+H700$`));
  });
});

describe("leaderPath", () => {
  it("joins a control's rows with a bracket and leaves from its middle", () => {
    const d = leaderPath("left", COLUMN, { top: 100, rows: 2, lineY: 132, anchor: anchor(132) });
    expect(d).toBe(`M${COLUMN} ${100 + ROW / 2 + 0.5}H${COLUMN + BRACKET + 0.5}V${100 + ROW * 1.5 + 0.5}H${COLUMN}`
      + `M${COLUMN + BRACKET + 0.5} 132.5H400`);
  });
});
