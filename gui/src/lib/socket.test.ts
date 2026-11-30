import { beforeEach, describe, expect, it } from "vitest";
import { backoff, EngineSocket, type SocketStatus } from "./socket";
import type { ServerEvent } from "./types";

class FakeWS {
  static made: FakeWS[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  closed = false;
  constructor(public url: string) {
    FakeWS.made.push(this);
  }
  close() {
    this.closed = true;
  }
}

let timers: { fn: () => void; ms: number }[];
let tokenCalls: boolean[];
let events: ServerEvent[];
let statuses: SocketStatus[];

function make(tokenFails = false) {
  return new EngineSocket(
    (e) => events.push(e),
    (s) => statuses.push(s),
    {
      makeSocket: (url) => new FakeWS(url) as unknown as WebSocket,
      token: async (refresh) => {
        tokenCalls.push(refresh);
        if (tokenFails) throw new Error("engine down");
        return refresh ? "fresh" : "first";
      },
      schedule: (fn, ms) => timers.push({ fn, ms }),
      cancel: () => {},
      random: () => 0.5,
    },
  );
}

const flush = () => new Promise((r) => setTimeout(r, 0));

beforeEach(() => {
  FakeWS.made = [];
  timers = [];
  tokenCalls = [];
  events = [];
  statuses = [];
});

describe("EngineSocket", () => {
  it("connects with the token and passes events on", async () => {
    make().start();
    await flush();
    const ws = FakeWS.made[0];
    expect(ws.url).toMatch(/\/ws\?token=first$/);
    ws.onopen!();
    ws.onmessage!({ data: JSON.stringify({ type: "panic", seq: 1 }) });
    ws.onmessage!({ data: "{not json" }); // ignored
    expect(statuses).toEqual(["connecting", "open"]);
    expect(events).toEqual([{ type: "panic", seq: 1 }]);
  });

  it("reconnects with backoff and a fresh token after a drop", async () => {
    make().start();
    await flush();
    FakeWS.made[0].onopen!();
    FakeWS.made[0].onclose!();
    expect(statuses.at(-1)).toBe("closed");
    expect(timers.map((t) => t.ms)).toEqual([250]);
    timers.shift()!.fn();
    await flush();
    expect(tokenCalls).toEqual([false, true]); // the app may have restarted: new token
    expect(FakeWS.made[1].url).toMatch(/token=fresh$/);
  });

  it("keeps retrying while the engine is unreachable", async () => {
    make(true).start();
    await flush();
    expect(FakeWS.made).toHaveLength(0);
    timers.shift()!.fn();
    await flush();
    timers.shift()!.fn();
    await flush();
    expect(tokenCalls.length).toBe(3);
  });

  it("stop() means no more reconnects", async () => {
    const s = make();
    s.start();
    await flush();
    s.stop();
    FakeWS.made[0].onclose!();
    expect(timers).toEqual([]);
    expect(FakeWS.made[0].closed).toBe(true);
  });

  it("backoff doubles up to 5 s", () => {
    expect([0, 1, 2, 3, 4, 5, 9].map((a) => backoff(a, () => 0.5))).toEqual([250, 500, 1000, 2000, 4000, 5000, 5000]);
  });
});
