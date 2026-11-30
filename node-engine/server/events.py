"""EventBus: engine events -> WebSocket clients.

publish() may be called from ANY thread: the engine thread (grid changes,
warnings), the runner's worker (actions fired, keys held), or a request
handler. Each event gets the next sequence number, and delivery hops onto the
asyncio loop with call_soon_threadsafe. Both happen under one lock, so every
client receives events in sequence order.

Each WebSocket client has a Subscription:

  * RESYNC: a new client is subscribed BEFORE its snapshot is taken. Until the
    snapshot is sent, events are only buffered. Then everything the snapshot
    already includes (seq <= snapshot seq) is dropped and the rest is
    replayed. So the GUI always starts from the engine's full state, misses
    nothing after it, and never applies anything twice.

  * COALESCING (render floods): ANALOG values (axis, distance, knob) can
    arrive 200 times a second per control. Only the latest value per control
    is kept, and they're flushed at most FLUSH_HZ times a second, so the
    latest value is never lost but the GUI isn't flooded.

  * NEVER COALESCED: button and switch transitions. Every press/release and
    on/off is sent, in order, as its own message, so a tap shorter than one
    frame still reaches the GUI (and still flashes).

  * ORDER: pending analog values are flushed before any other message, so
    e.g. "stick moved" can never arrive after "node removed".

  * BACKPRESSURE: a client that falls MAX_QUEUE messages behind is
    disconnected instead of being fed stale data; when it reconnects it gets
    a fresh snapshot (the GUI and engine never silently disagree).
"""

import asyncio
import threading
from collections import deque

from protocol.catalog import BINARY_KINDS, KIND_RANGES

ANALOG_KINDS = frozenset(k for k in KIND_RANGES if k not in BINARY_KINDS)
FLUSH_HZ = 60
MAX_QUEUE = 5000
RECENT_ACTIONS = 20


class EventBus:
    def __init__(self):
        self._lock = threading.Lock()
        self._seq = 0
        self._subs = set()
        self._loop = None
        self.recent_actions = deque(maxlen=RECENT_ACTIONS)   # for the snapshot

    def attach(self, loop):
        """Set (or clear, with None) the asyncio loop that clients live on."""
        with self._lock:
            self._loop = loop

    def current_seq(self):
        with self._lock:
            return self._seq

    def publish(self, event):
        """Thread-safe. Returns the event with its sequence number added."""
        with self._lock:
            self._seq += 1
            event = dict(event, seq=self._seq)
            if event["type"] == "action":
                self.recent_actions.append(event)
            if self._loop is not None and self._subs:
                try:
                    self._loop.call_soon_threadsafe(_deliver, tuple(self._subs), event)
                except RuntimeError:
                    pass                          # the loop is closing (shutdown)
        return event

    def subscribe(self, loop, flush_hz=FLUSH_HZ, max_queue=MAX_QUEUE):
        sub = Subscription(loop, flush_hz, max_queue)
        with self._lock:
            self._subs.add(sub)
        return sub

    def unsubscribe(self, sub):
        with self._lock:
            self._subs.discard(sub)
        sub.close()

    def subscriber_count(self):
        with self._lock:
            return len(self._subs)


def _deliver(subs, event):
    for sub in subs:
        sub.push(event)


def _change(event):
    return {"slot": event["slot"], "control": event["control"], "value": event["value"]}


class Subscription:
    """One client's view of the bus. Lives on the asyncio loop thread."""

    def __init__(self, loop, flush_hz, max_queue):
        self.loop = loop
        self.queue = asyncio.Queue()
        self.interval = 1.0 / flush_hz
        self.max_queue = max_queue
        self.overflowed = False
        self._live = False
        self._buffer = []          # events that arrive before the snapshot is sent
        self._pending = {}         # (slot, control) -> latest analog value event
        self._flush_handle = None
        self._last_flush = float("-inf")

    def go_live(self, snapshot_seq):
        """The snapshot (which includes everything up to snapshot_seq) has been
        sent: replay what came after it, then deliver normally."""
        self._live = True
        buffered, self._buffer = self._buffer, None
        for event in buffered:
            if event["seq"] > snapshot_seq:
                self.push(event)

    def push(self, event):
        if not self._live:
            if self._buffer is not None:
                self._buffer.append(event)
            return
        if event["type"] == "value" and event.get("kind") in ANALOG_KINDS:
            self._pending[(event["slot"], event["control"])] = event     # latest wins
            self._schedule_flush()
            return
        self.flush()                     # keep order: earlier analog values go first
        if event["type"] == "value":     # a button/switch transition: never merged
            self._put({"type": "values", "seq": event["seq"], "changes": [_change(event)]})
        else:
            self._put(event)

    def flush(self):
        if self._flush_handle is not None:
            self._flush_handle.cancel()
            self._flush_handle = None
        if not self._pending:
            return
        events = sorted(self._pending.values(), key=lambda e: e["seq"])
        self._pending.clear()
        self._last_flush = self.loop.time()
        self._put({"type": "values", "seq": events[-1]["seq"], "changes": [_change(e) for e in events]})

    def close(self):
        if self._flush_handle is not None:
            self._flush_handle.cancel()
            self._flush_handle = None

    def _schedule_flush(self):
        if self._flush_handle is not None:
            return
        # At most FLUSH_HZ flushes a second: the first value after a quiet
        # spell goes out at once, the rest wait for the next slot.
        delay = max(0.0, self._last_flush + self.interval - self.loop.time())
        self._flush_handle = self.loop.call_later(delay, self.flush)

    def _put(self, message):
        if self.overflowed:
            return
        if self.queue.qsize() >= self.max_queue:
            # Too far behind: stop queueing. The WebSocket handler checks this
            # flag before every send and closes the client, which reconnects
            # and gets a fresh snapshot.
            self.overflowed = True
            self.queue.put_nowait({"type": "_overflow"})     # wakes a waiting sender
            return
        self.queue.put_nowait(message)
