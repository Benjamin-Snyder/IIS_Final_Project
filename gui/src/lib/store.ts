// The GUI's live state, fed by the WebSocket.
//
// RENDER THROTTLING: a joystick or ultrasonic sweep can send dozens of
// updates per frame. Every message is applied to `state` immediately (so
// nothing is ever lost), but React only sees a new snapshot (`published`)
// at most once per animation frame. Whatever is newest at that frame is what
// gets drawn: the latest value always wins, and the GUI stays smooth.
//
// SUB-FRAME TAPS: a button tapped faster than one frame would be pressed AND
// released before the next render, so it would never light up. Every time a
// button or switch turns on, its press time is recorded as a "pulse"; the
// drawing keeps it lit for a moment after (usePulse), even if it's already up.

import { useEffect, useState, useSyncExternalStore } from "react";
import type { SocketStatus } from "./socket";
import type { ActionEvent, Catalog, Connection, NodeState, ServerEvent } from "./types";

export const DEFAULT_SLOTS = 4;
const MAX_ACTIONS = 20;
const MAX_TOASTS = 4;
const TOAST_DEDUPE_MS = 4000;

export interface Toast {
  id: number;
  kind: "warning" | "error" | "info";
  text: string;
  count: number;
  at: number;
}

export interface GridState {
  socket: SocketStatus;
  synced: boolean; // a snapshot has arrived on the current connection
  connection: Connection;
  slots: number;
  stale: boolean; // the grid is the last known layout, not live
  nodes: Record<number, NodeState>;
  keysHeld: string[];
  profile: { file: string; name: string } | null;
  dryRun: boolean;
  actions: ActionEvent[]; // newest last
  pulses: Record<string, number>; // "slot:control" -> when a button/switch last turned on
  actionPulses: Record<string, number>; // "slot:control" -> when an action last fired from it
  toasts: Toast[];
  profileVersion: number; // bumps whenever the profile may have changed: refetch it
  lastSeq: number;
}

export const key = (slot: number, control: number) => `${slot}:${control}`;

const emptyConnection: Connection = {
  status: "disconnected",
  transport: null,
  port: null,
  fw: null,
  slots: null,
  reason: null,
};

export function initialState(): GridState {
  return {
    socket: "connecting",
    synced: false,
    connection: emptyConnection,
    slots: DEFAULT_SLOTS,
    stale: false,
    nodes: {},
    keysHeld: [],
    profile: null,
    dryRun: false,
    actions: [],
    pulses: {},
    actionPulses: {},
    toasts: [],
    profileVersion: 0,
    lastSeq: 0,
  };
}

function toNodes(raw: Record<string, NodeState>): Record<number, NodeState> {
  const out: Record<number, NodeState> = {};
  for (const [slot, n] of Object.entries(raw)) out[Number(slot)] = { node: n.node, values: [...n.values] };
  return out;
}

type Raf = (cb: () => void) => unknown;
const defaultRaf: Raf = (cb) =>
  typeof requestAnimationFrame === "function" ? requestAnimationFrame(cb) : setTimeout(cb, 16);

export class GridStore {
  private state: GridState = initialState();
  private published: GridState = this.state;
  private listeners = new Set<() => void>();
  private frame: unknown = null;
  private nextToastId = 1;
  private binaryControls = new Map<string, Set<number>>(); // node type -> binary control indices

  constructor(
    private raf: Raf = defaultRaf,
    private now: () => number = () => performance.now(),
  ) {}

  // ---- for React --------------------------------------------------------

  getSnapshot = () => this.published;

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  /** Publish the latest state now (the animation-frame callback; tests call it directly). */
  flush() {
    this.frame = null;
    if (this.published === this.state) return;
    this.published = this.state;
    for (const l of this.listeners) l();
  }

  // ---- inputs -----------------------------------------------------------

  setCatalog(catalog: Catalog) {
    this.binaryControls.clear();
    for (const nt of catalog.node_types) {
      const binary = nt.controls.filter((c) => catalog.kinds[c.kind]?.binary).map((c) => c.index);
      this.binaryControls.set(nt.name, new Set(binary));
    }
  }

  setSocket(socket: SocketStatus) {
    // Whatever happened to the connection, nothing is trusted again until
    // the next snapshot arrives (the server sends one first on every connect).
    this.commit({ ...this.state, socket, synced: false });
  }

  toast(kind: Toast["kind"], text: string) {
    const now = this.now();
    const same = this.state.toasts.find((t) => t.kind === kind && t.text === text && now - t.at < TOAST_DEDUPE_MS);
    const toasts = same
      ? this.state.toasts.map((t) => (t === same ? { ...t, count: t.count + 1, at: now } : t))
      : [...this.state.toasts, { id: this.nextToastId++, kind, text, count: 1, at: now }].slice(-MAX_TOASTS);
    this.commit({ ...this.state, toasts });
  }

  dismissToast(id: number) {
    this.commit({ ...this.state, toasts: this.state.toasts.filter((t) => t.id !== id) });
  }

  apply(ev: ServerEvent) {
    const s = this.state;
    const now = this.now();
    switch (ev.type) {
      case "snapshot":
        // Rebuild EVERYTHING from the engine's full state (after any reconnect).
        this.commit({
          ...s,
          synced: true,
          connection: ev.connection,
          slots: ev.grid.slots ?? ev.connection.slots ?? DEFAULT_SLOTS,
          stale: ev.grid.stale,
          nodes: toNodes(ev.grid.nodes),
          keysHeld: ev.keys_held,
          profile: ev.profile,
          dryRun: ev.dry_run,
          actions: ev.recent_actions.slice(-MAX_ACTIONS),
          pulses: {},
          actionPulses: {},
          profileVersion: s.profileVersion + 1,
          lastSeq: ev.seq,
        });
        return;
      case "connection": {
        const { type: _t, seq: _s, ...connection } = ev;
        this.commit({ ...s, connection, slots: ev.slots ?? s.slots, lastSeq: ev.seq });
        return;
      }
      case "node_added":
        this.commit({ ...s, nodes: { ...s.nodes, [ev.slot]: { node: ev.node, values: [...ev.values] } }, lastSeq: ev.seq });
        return;
      case "node_removed": {
        const nodes = { ...s.nodes };
        delete nodes[ev.slot];
        this.commit({ ...s, nodes, lastSeq: ev.seq });
        return;
      }
      case "grid":
        this.commit({ ...s, nodes: toNodes(ev.nodes), stale: ev.stale, lastSeq: ev.seq });
        return;
      case "values": {
        const nodes = { ...s.nodes };
        let pulses = s.pulses;
        for (const c of ev.changes) {
          const n = nodes[c.slot];
          if (!n || c.control >= n.values.length) continue; // the next snapshot will fix it
          const values = [...n.values];
          values[c.control] = c.value;
          nodes[c.slot] = { node: n.node, values };
          if (c.value === 1 && this.binaryControls.get(n.node)?.has(c.control)) {
            pulses = { ...pulses, [key(c.slot, c.control)]: now };
          }
        }
        this.commit({ ...s, nodes, pulses, lastSeq: ev.seq });
        return;
      }
      case "keys_held":
        this.commit({ ...s, keysHeld: ev.keys, lastSeq: ev.seq });
        return;
      case "action": {
        const actions = [...s.actions, ev].slice(-MAX_ACTIONS);
        const actionPulses =
          ev.slot !== null && ev.control !== null
            ? { ...s.actionPulses, [key(ev.slot, ev.control)]: now }
            : s.actionPulses;
        this.commit({ ...s, actions, actionPulses, lastSeq: ev.seq });
        return;
      }
      case "warning":
        this.toast("warning", ev.msg);
        return;
      case "grid_error":
        this.toast("error", ev.slot !== null ? `Slot ${ev.slot}: ${ev.msg}` : ev.msg);
        return;
      case "profile":
        this.commit({ ...s, profile: { file: ev.file, name: ev.name }, profileVersion: s.profileVersion + 1 });
        if (ev.reason === "activated") this.toast("info", `Switched to ${ev.name}`);
        return;
      case "dry_run":
        this.commit({ ...s, dryRun: ev.enabled });
        return;
      case "panic":
        this.toast("info", "Panic: every key released");
        return;
    }
  }

  private commit(next: GridState) {
    this.state = next;
    if (this.frame === null) this.frame = this.raf(() => this.flush());
  }
}

export const store = new GridStore();

export function useGrid(s: GridStore = store): GridState {
  return useSyncExternalStore(s.subscribe, s.getSnapshot, s.getSnapshot);
}

/** True for `ms` after `time` (a pulse), re-rendering itself when it ends. */
export function usePulse(time: number | undefined, ms = 180): boolean {
  const [, rerender] = useState(0);
  useEffect(() => {
    if (time === undefined) return;
    const remaining = time + ms - performance.now();
    if (remaining <= 0) return;
    const t = setTimeout(() => rerender((n) => n + 1), remaining + 5);
    return () => clearTimeout(t);
  }, [time, ms]);
  return time !== undefined && performance.now() - time < ms;
}
