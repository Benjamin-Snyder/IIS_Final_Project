import { beforeEach, describe, expect, it } from "vitest";
import { catalog } from "../test/fixtures";
import { GridStore, key } from "./store";
import type { ServerEvent, Snapshot } from "./types";

let frames: (() => void)[];
let now: number;
let store: GridStore;
let renders: number;

const frame = () => frames.splice(0).forEach((cb) => cb());

const snapshot = (over: Partial<Snapshot> = {}): Snapshot => ({
  type: "snapshot",
  seq: 10,
  connection: { status: "simulated", transport: "sim", port: null, fw: "sim-0.1", slots: 4, reason: null },
  grid: { slots: 4, stale: false, nodes: { "0": { node: "buttons4", values: [0, 0, 0, 0] },
    "1": { node: "joystick", values: [0, 0, 0] } } },
  keys_held: [],
  profile: { file: "default.json", name: "Default" },
  dry_run: false,
  recent_actions: [],
  ...over,
});

beforeEach(() => {
  frames = [];
  now = 1000;
  store = new GridStore((cb) => frames.push(cb), () => now);
  store.setCatalog(catalog);
  renders = 0;
  store.subscribe(() => renders++);
});

describe("GridStore", () => {
  it("rebuilds everything from a snapshot", () => {
    store.setSocket("open");
    store.apply(snapshot());
    frame();
    const s = store.getSnapshot();
    expect(s.synced).toBe(true);
    expect(s.nodes[0]).toEqual({ node: "buttons4", values: [0, 0, 0, 0] });
    expect(s.connection.status).toBe("simulated");
    expect(s.profileVersion).toBe(1);
  });

  it("renders at most once per frame, and the latest value always wins", () => {
    store.apply(snapshot());
    frame();
    renders = 0;
    for (let i = 1; i <= 50; i++) {
      store.apply({ type: "values", seq: 10 + i, changes: [{ slot: 1, control: 0, value: i / 50 }] });
    }
    expect(store.getSnapshot().nodes[1].values[0]).toBe(0); // nothing published mid-frame
    frame();
    expect(renders).toBe(1);
    expect(store.getSnapshot().nodes[1].values[0]).toBe(1);
  });

  it("a tap shorter than one frame still leaves a pulse to flash", () => {
    store.apply(snapshot());
    frame();
    store.apply({ type: "values", seq: 11, changes: [{ slot: 0, control: 2, value: 1 }] });
    now = 1003;
    store.apply({ type: "values", seq: 12, changes: [{ slot: 0, control: 2, value: 0 }] });
    frame();
    const s = store.getSnapshot();
    expect(s.nodes[0].values[2]).toBe(0); // already released...
    expect(s.pulses[key(0, 2)]).toBe(1000); // ...but the press was recorded
  });

  it("analog values never pulse, even at 1", () => {
    store.apply(snapshot());
    store.apply({ type: "values", seq: 11, changes: [{ slot: 1, control: 0, value: 1 }] });
    frame();
    expect(store.getSnapshot().pulses).toEqual({});
  });

  it("hot-swap, resync and stale layouts", () => {
    store.apply(snapshot());
    store.apply({ type: "node_removed", slot: 1, seq: 11 });
    store.apply({ type: "node_added", slot: 2, node: "switch", values: [1], seq: 12 });
    frame();
    expect(Object.keys(store.getSnapshot().nodes)).toEqual(["0", "2"]);
    store.apply({ type: "grid", stale: true, nodes: { "3": { node: "ultrasonic", values: [400] } }, seq: 13 });
    frame();
    expect(store.getSnapshot().stale).toBe(true);
    expect(Object.keys(store.getSnapshot().nodes)).toEqual(["3"]);
  });

  it("ignores values for a slot it doesn't know (the next snapshot fixes it)", () => {
    store.apply(snapshot());
    store.apply({ type: "values", seq: 11, changes: [{ slot: 3, control: 0, value: 5 }] });
    frame();
    expect(store.getSnapshot().nodes[3]).toBeUndefined();
  });

  it("a dropped connection is not trusted until the next snapshot", () => {
    store.setSocket("open");
    store.apply(snapshot());
    store.setSocket("closed");
    frame();
    expect(store.getSnapshot().synced).toBe(false);
    expect(store.getSnapshot().nodes[0]).toBeDefined(); // last known layout kept
  });

  it("toasts: warnings, errors, duplicates counted, dismiss", () => {
    const events: ServerEvent[] = [
      { type: "warning", msg: "rejected a line", seq: 1 },
      { type: "warning", msg: "rejected a line", seq: 2 },
      { type: "grid_error", msg: "read timeout", slot: 3, seq: 3 },
    ];
    events.forEach((e) => store.apply(e));
    frame();
    const t = store.getSnapshot().toasts;
    expect(t.map((x) => [x.kind, x.text, x.count])).toEqual([
      ["warning", "rejected a line", 2],
      ["error", "Slot 3: read timeout", 1],
    ]);
    store.dismissToast(t[0].id);
    frame();
    expect(store.getSnapshot().toasts).toHaveLength(1);
  });

  it("a profile switch bumps the version (refetch) and says so", () => {
    store.apply(snapshot());
    store.apply({ type: "profile", file: "other.json", name: "Other", reason: "activated", seq: 11 });
    frame();
    const s = store.getSnapshot();
    expect(s.profile).toEqual({ file: "other.json", name: "Other" });
    expect(s.profileVersion).toBe(2);
    expect(s.toasts.at(-1)?.text).toBe("Switched to Other");
  });

  it("actions are kept (newest last) and pulse their control", () => {
    store.apply(snapshot());
    store.apply({ type: "action", text: "tap a", slot: 0, control: 0, latency_ms: 0.1, time: 1, seq: 11 });
    frame();
    expect(store.getSnapshot().actions.at(-1)?.text).toBe("tap a");
    expect(store.getSnapshot().actionPulses[key(0, 0)]).toBe(1000);
  });
});
