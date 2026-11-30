// The live stream from the engine (/ws).
//
// RESYNC: the server sends a full `snapshot` first on EVERY connection, then
// events. So after any drop (engine restarted, laptop slept, the server
// closed a client that fell behind), the GUI reconnects and rebuilds its
// whole state from that snapshot: the GUI and engine never silently disagree.
//
// RECONNECT: exponential backoff (250 ms doubling, at most 5 s, plus jitter),
// so a stopped engine isn't hammered. Each attempt refetches the token,
// because it changes whenever the app restarts.

import { getToken } from "./api";
import type { ServerEvent } from "./types";

export type SocketStatus = "connecting" | "open" | "closed";

export interface SocketDeps {
  makeSocket?: (url: string) => WebSocket;
  token?: (refresh: boolean) => Promise<string>;
  schedule?: (fn: () => void, ms: number) => unknown;
  cancel?: (handle: unknown) => void;
  random?: () => number;
}

const MIN_DELAY = 250;
const MAX_DELAY = 5000;

export function backoff(attempt: number, random = Math.random): number {
  const base = Math.min(MAX_DELAY, MIN_DELAY * 2 ** attempt);
  return Math.round(base * (0.8 + 0.4 * random()));
}

export class EngineSocket {
  private ws: WebSocket | null = null;
  private attempt = 0;
  private timer: unknown = null;
  private stopped = false;
  private readonly makeSocket: (url: string) => WebSocket;
  private readonly token: (refresh: boolean) => Promise<string>;
  private readonly schedule: (fn: () => void, ms: number) => unknown;
  private readonly cancel: (handle: unknown) => void;
  private readonly random: () => number;

  constructor(
    private onEvent: (event: ServerEvent) => void,
    private onStatus: (status: SocketStatus) => void,
    deps: SocketDeps = {},
  ) {
    this.makeSocket = deps.makeSocket ?? ((url) => new WebSocket(url));
    this.token = deps.token ?? getToken;
    this.schedule = deps.schedule ?? ((fn, ms) => setTimeout(fn, ms));
    this.cancel = deps.cancel ?? ((h) => clearTimeout(h as ReturnType<typeof setTimeout>));
    this.random = deps.random ?? Math.random;
  }

  start() {
    this.stopped = false;
    void this.connect();
  }

  stop() {
    this.stopped = true;
    if (this.timer !== null) this.cancel(this.timer);
    this.ws?.close();
    this.ws = null;
  }

  private async connect() {
    if (this.stopped) return;
    this.onStatus("connecting");
    let token: string;
    try {
      token = await this.token(this.attempt > 0); // a restarted app has a new token
    } catch {
      this.retry();
      return;
    }
    if (this.stopped) return;
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = this.makeSocket(`${proto}://${location.host}/ws?token=${encodeURIComponent(token)}`);
    this.ws = ws;
    ws.onopen = () => {
      this.attempt = 0;
      this.onStatus("open");
    };
    ws.onmessage = (e: MessageEvent) => {
      try {
        this.onEvent(JSON.parse(e.data as string) as ServerEvent);
      } catch {
        // a malformed message is ignored; the next snapshot fixes everything
      }
    };
    ws.onclose = () => {
      if (this.ws !== ws) return;
      this.ws = null;
      this.onStatus("closed");
      this.retry();
    };
  }

  private retry() {
    if (this.stopped) return;
    const delay = backoff(this.attempt++, this.random);
    this.timer = this.schedule(() => {
      this.timer = null;
      void this.connect();
    }, delay);
  }
}
