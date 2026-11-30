// What the connection status says, and whether the grid view is live.
// "Live" means: the GUI's stream to the engine is up and synced, AND the
// engine has a grid (simulated or on USB) whose layout isn't stale. Anything
// else keeps the last known layout on screen, dimmed, with a notice saying why.
//
// Tones are status colours only (DESIGN.md): ok = connected, warn =
// reconnecting, bad = disconnected, neutral = nothing known yet.

import type { GridState } from "./store";

export type Tone = "ok" | "warn" | "bad" | "neutral";

export interface ConnectionView {
  label: string;
  detail: string;
  tone: Tone;
  live: boolean;
  banner: string | null; // why the grid is dimmed (null when live)
}

export function connectionView(s: GridState): ConnectionView {
  const c = s.connection;
  if (s.socket !== "open" || !s.synced) {
    const first = s.profile === null; // never had a snapshot yet
    return first
      ? { label: "Connecting", detail: "", tone: "neutral", live: false, banner: "Connecting to the engine" }
      : {
          label: "Engine offline",
          detail: "Reconnecting",
          tone: "warn",
          live: false,
          banner: "Lost the engine. Reconnecting; showing the last known layout.",
        };
  }
  switch (c.status) {
    case "simulated":
      return { label: "Simulated", detail: c.fw ?? "", tone: "ok", live: !s.stale,
        banner: s.stale ? "Showing the last known layout" : null };
    case "connected":
      return {
        label: "Connected",
        detail: c.fw ?? "Waiting for the grid",
        tone: c.fw ? "ok" : "warn",
        live: !s.stale,
        banner: s.stale ? "Waiting for the grid; showing the last known layout." : null,
      };
    case "reconnecting":
      return {
        label: "Reconnecting",
        detail: c.port ?? "",
        tone: "warn",
        live: false,
        banner: `Grid unplugged. Reconnecting${c.port ? ` to ${c.port}` : ""}; every key was released.`,
      };
    default:
      return {
        label: "Disconnected",
        detail: c.reason ?? "",
        tone: "bad",
        live: false,
        banner:
          Object.keys(s.nodes).length > 0
            ? "No grid connected. Showing the last known layout."
            : c.reason
              ? `No grid connected: ${c.reason}.`
              : "No grid connected. Plug in the ESP32, or restart with --port.",
      };
  }
}
