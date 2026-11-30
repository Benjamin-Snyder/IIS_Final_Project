// What the connection pill says, and whether the grid view is live.
// "Live" means: the GUI's stream to the engine is up and synced, AND the
// engine has a grid (simulated or on USB) whose layout isn't stale. Anything
// else keeps the last known layout on screen, dimmed, with a banner saying why.

import type { GridState } from "./store";

export type Tone = "ok" | "accent" | "warn" | "bad";

export interface ConnectionView {
  label: string;
  detail: string;
  tone: Tone;
  pulsing: boolean;
  live: boolean;
  banner: string | null; // why the grid is dimmed (null when live)
}

export function connectionView(s: GridState): ConnectionView {
  const c = s.connection;
  if (s.socket !== "open" || !s.synced) {
    const first = s.profile === null; // never had a snapshot yet
    return {
      label: first ? "Connecting" : "Engine offline",
      detail: first ? "to the engine…" : "reconnecting…",
      tone: "warn",
      pulsing: true,
      live: false,
      banner: first ? "Connecting to the engine…" : "Lost the engine. Reconnecting… (showing the last known layout)",
    };
  }
  switch (c.status) {
    case "simulated":
      return { label: "Simulated", detail: c.fw ? `fw ${c.fw}` : "", tone: "accent", pulsing: false,
        live: !s.stale, banner: s.stale ? "Showing the last known layout" : null };
    case "connected":
      return {
        label: "Connected",
        detail: c.fw ? `fw ${c.fw}` : "waiting for the grid…",
        tone: "ok",
        pulsing: !c.fw,
        live: !s.stale,
        banner: s.stale ? "Showing the last known layout until the grid answers" : null,
      };
    case "reconnecting":
      return {
        label: "Reconnecting",
        detail: c.port ?? "",
        tone: "warn",
        pulsing: true,
        live: false,
        banner: `The grid was unplugged. Reconnecting${c.port ? ` to ${c.port}` : ""}… (every key was released)`,
      };
    default:
      return {
        label: "Disconnected",
        detail: c.reason ?? "",
        tone: "bad",
        pulsing: false,
        live: false,
        banner:
          Object.keys(s.nodes).length > 0
            ? "No grid connected. Showing the last known layout."
            : `No grid connected${c.reason ? `: ${c.reason}` : ""}. Plug in the ESP32, or pick a port in Settings.`,
      };
  }
}
