// The whole app against a fake engine: a fake WebSocket and fetch. Checks the
// live view end to end inside the GUI (the real-engine check is e2e/).

import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest";
import App from "./App";
import { catalog, profile } from "./test/fixtures";
import type { ServerEvent } from "./lib/types";

class FakeWS {
  static last: FakeWS | null = null;
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  constructor(public url: string) {
    FakeWS.last = this;
  }
  close() {}
}

const calls: { url: string; init?: RequestInit }[] = [];

function respond(url: string): unknown {
  if (url === "/api/session") return { token: "secret" };
  if (url === "/api/catalog") return catalog;
  if (url === "/api/profiles/default.json") return { data: profile };
  if (url === "/api/profiles") return [{ file: "default.json", name: "Default", active: true, valid: true, error_count: 0 }];
  return {};
}

beforeAll(() => {
  vi.stubGlobal("WebSocket", FakeWS);
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    return { ok: true, status: 200, json: async () => respond(url) };
  }));
});
afterAll(() => vi.unstubAllGlobals());

let seq = 100;
const send = (ev: Record<string, unknown>) =>
  act(() => FakeWS.last!.onmessage!({ data: JSON.stringify({ seq: ++seq, ...ev } as ServerEvent) }));

describe("App", () => {
  it("draws the grid live from the engine's stream", async () => {
    render(<App />);
    await waitFor(() => expect(FakeWS.last).not.toBeNull());
    expect(FakeWS.last!.url).toMatch(/\/ws\?token=secret$/);
    act(() => FakeWS.last!.onopen!());
    send({
      type: "snapshot",
      connection: { status: "simulated", transport: "sim", port: null, fw: "sim-0.1", slots: 4, reason: null },
      grid: { slots: 4, stale: false, nodes: { "0": { node: "buttons4", values: [0, 0, 0, 0] } } },
      keys_held: [], profile: { file: "default.json", name: "Default" }, dry_run: true, recent_actions: [],
    });

    // The snapshot's node, drawn with its callouts from the profile.
    await waitFor(() => expect(screen.getByTestId("slot-0")).toHaveAttribute("data-node", "buttons4"));
    expect(await screen.findByText("Tap ⌘⇧4")).toBeInTheDocument();
    expect(screen.getByTestId("connection")).toHaveTextContent("Simulated");
    expect(screen.getByText("Dry run")).toBeInTheDocument();

    // Hot-swap: a node appears.
    send({ type: "node_added", slot: 1, node: "joystick", values: [0, 0, 0] });
    await waitFor(() => expect(screen.getByTestId("slot-1")).toHaveAttribute("data-node", "joystick"));

    // A press lights its callout row; the engine's held keys show at the bottom.
    send({ type: "values", changes: [{ slot: 0, control: 1, value: 1 }] });
    send({ type: "keys_held", keys: ["shift"] });
    const circle = await screen.findByRole("button", { name: /Circle: Hold ⇧ Shift/ });
    await waitFor(() => expect(circle).toHaveAttribute("data-live", "true"));
    await waitFor(() => expect(screen.getByTestId("held")).toHaveTextContent("⇧ Shift"));

    // Click a control: the side panel opens; Escape closes it.
    fireEvent.click(circle);
    const panel = await screen.findByTestId("side-panel");
    expect(panel).toHaveAccessibleName("Slot 0, Buttons, ○ Circle");
    expect(panel).toHaveTextContent("Hold ⇧ Shift");
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(screen.queryByTestId("side-panel")).toBeNull());

    // Panic sends this run's token.
    fireEvent.click(screen.getByRole("button", { name: /Panic/ }));
    await waitFor(() => expect(calls.some((c) => c.url === "/api/panic")).toBe(true));
    const panic = calls.find((c) => c.url === "/api/panic")!;
    expect((panic.init!.headers as Record<string, string>)["X-Grid-Token"]).toBe("secret");

    // The grid is unplugged: last layout stays, dimmed, with a notice.
    send({ type: "connection", status: "reconnecting", transport: "serial", port: "/dev/cu.x", fw: null, slots: 4,
      reason: "device disconnected" });
    expect(await screen.findByText(/Grid unplugged/)).toBeInTheDocument();
    expect(screen.getByTestId("device")).toHaveAttribute("data-live", "false");
    expect(screen.getByTestId("slot-0")).toHaveAttribute("data-node", "buttons4");
  });
});
