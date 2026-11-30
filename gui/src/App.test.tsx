// The whole app against a fake engine: a fake WebSocket and fetch. Checks the
// live view end to end inside the GUI (the real-engine check is e2e/).

import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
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
let putReply: { status: number; body: unknown } = { status: 200, body: { saved: true } };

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
    if (init?.method === "PUT") return { ok: putReply.status < 300, status: putReply.status, json: async () => putReply.body };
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
    expect(within(panel).getByRole("radio", { name: "Hold" })).toHaveAttribute("aria-checked", "true");
    expect(within(panel).getByRole("button", { name: /When pressed keys: Shift/ })).toBeInTheDocument();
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

  it("saves an edit by itself, and puts the engine's error on the field that caused it", async () => {
    render(<App />);
    await waitFor(() => expect(FakeWS.last).not.toBeNull());
    act(() => FakeWS.last!.onopen!());
    send({
      type: "snapshot",
      connection: { status: "simulated", transport: "sim", port: null, fw: "sim-0.1", slots: 4, reason: null },
      grid: { slots: 4, stale: false, nodes: { "0": { node: "buttons4", values: [0, 0, 0, 0] } } },
      keys_held: [], profile: { file: "default.json", name: "Default" }, dry_run: true, recent_actions: [],
    });
    fireEvent.click(await screen.findByRole("button", { name: /Triangle: Tap/ }));
    const panel = await screen.findByTestId("side-panel");

    // Unfinished (no text yet): nothing is sent.
    fireEvent.click(within(panel).getByRole("radio", { name: "Type" }));
    expect(await within(panel).findByTestId("unfinished")).toHaveTextContent("add the text to type");
    expect(calls.some((c) => c.init?.method === "PUT")).toBe(false);

    // Finished: the whole profile is PUT once you stop typing, and the callout follows.
    fireEvent.change(within(panel).getByRole("textbox", { name: "When pressed text" }), { target: { value: "hi" } });
    expect(screen.getByRole("button", { name: /Triangle: Type “hi”/ })).toBeInTheDocument();
    expect(await within(panel).findByTestId("saved")).toHaveTextContent("Saved");
    const put = calls.filter((c) => c.init?.method === "PUT");
    expect(put).toHaveLength(1);
    expect(put[0].url).toBe("/api/profiles/default.json");
    const sent = JSON.parse(put[0].init!.body as string);
    expect(sent.mappings[0].action).toEqual({ type: "type", text: "hi" });

    // Rejected: the engine's message shows under the field and in the footer.
    putReply = { status: 422, body: { errors: [{ path: "mappings[0].action.text", message: "is too long" }] } };
    fireEvent.change(within(panel).getByRole("textbox", { name: "When pressed text" }), { target: { value: "hi there" } });
    expect(await within(panel).findByTestId("save-error")).toHaveTextContent("Couldn't save: action.text: is too long");
    expect(within(panel).getByTestId("field-error")).toHaveTextContent("is too long");
    putReply = { status: 200, body: { saved: true } };
  });
});
