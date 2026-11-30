import { describe, expect, it } from "vitest";
import { connectionView } from "./connection";
import { initialState, type GridState } from "./store";

const state = (over: Partial<GridState> = {}, conn: Partial<GridState["connection"]> = {}): GridState => {
  const s = initialState();
  return { ...s, socket: "open", synced: true, profile: { file: "d.json", name: "D" }, ...over,
    connection: { ...s.connection, ...conn } };
};

describe("connectionView", () => {
  it("connecting for the first time", () => {
    const v = connectionView({ ...initialState(), socket: "connecting" });
    expect([v.label, v.tone, v.live]).toEqual(["Connecting", "neutral", false]);
  });

  it("engine lost after having been connected keeps the layout, dimmed", () => {
    const v = connectionView(state({ socket: "closed", synced: false }));
    expect([v.label, v.tone]).toEqual(["Engine offline", "warn"]);
    expect(v.banner).toMatch(/last known layout/);
  });

  it("simulated and connected are live", () => {
    expect(connectionView(state({}, { status: "simulated", fw: "sim-0.1" }))).toMatchObject(
      { label: "Simulated", detail: "sim-0.1", tone: "ok", live: true, banner: null });
    expect(connectionView(state({}, { status: "connected", fw: "0.1" }))).toMatchObject(
      { label: "Connected", tone: "ok", live: true });
    expect(connectionView(state({}, { status: "connected", fw: null }))).toMatchObject(
      { detail: "Waiting for the grid", tone: "warn" });
  });

  it("unplugged and disconnected say why", () => {
    const r = connectionView(state({}, { status: "reconnecting", port: "/dev/cu.usbserial-1" }));
    expect([r.label, r.live, r.tone]).toEqual(["Reconnecting", false, "warn"]);
    expect(r.banner).toMatch(/every key was released/);
    const d = connectionView(state({}, { status: "disconnected", reason: "no ESP32 found yet" }));
    expect(d.banner).toMatch(/no ESP32 found yet/);
    expect(d.tone).toBe("bad");
  });

  it("a stale layout is not live", () => {
    expect(connectionView(state({ stale: true }, { status: "simulated" })).live).toBe(false);
  });
});
