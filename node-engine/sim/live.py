"""Live-keys mode: your keyboard is the grid. Run from node-engine/:

    .venv/bin/python sim/live.py --profile default.json            (REAL key output)
    .venv/bin/python sim/live.py --profile default.json --dry-run  (nothing pressed)

Options: --keys FILE (key layout, default sim/live_keys.json), --noise AMP
[--seed N] (jittery hardware). macOS only. See sim/README.md, "Live mode".

This is a TESTING STAND-IN for the real grid. The real product reads the
grid from the ESP32 over USB and never captures or swallows the keyboard.
"""

try:
    import _paths  # noqa: F401  needed when run as a script
except ImportError:
    pass

import argparse
import shutil
import sys
import time

from sim import config, live_tap
from sim.engine_args import add_engine_args, session_options
from sim.live_control import LiveController
from sim.live_keys import LiveKeysError, load_live_keys
from sim.live_view import render
from sim.session import Session

ALT_SCREEN_ON, ALT_SCREEN_OFF = "\x1b[?1049h\x1b[?25l", "\x1b[?25h\x1b[?1049l"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Live-keys mode: drive the fake grid with your keyboard.")
    add_engine_args(parser)
    parser.add_argument("--keys", metavar="FILE", help="key layout (default sim/live_keys.json)")
    parser.add_argument("--noise", type=float, default=0.0, metavar="AMP", help="add ±AMP jitter")
    parser.add_argument("--seed", type=int, default=None, help="noise seed")
    args = parser.parse_args(argv)
    if args.profile is None:
        print("error: live mode needs --profile (e.g. --profile default.json)", file=sys.stderr)
        return 2
    if not 0 <= args.noise <= config.NOISE_MAX:
        print(f"error: --noise must be 0 to {config.NOISE_MAX}", file=sys.stderr)
        return 2

    problems = live_tap.permission_problems()
    if problems:
        print("refusing to start live mode:", *problems, sep="\n  - ", file=sys.stderr)
        print("\nFix: System Settings → Privacy & Security → Input Monitoring AND Accessibility →\n"
              "turn on the app you run this from (Terminal, iTerm, or Visual Studio Code),\n"
              "then fully quit that app (Cmd+Q) and reopen it.", file=sys.stderr)
        return 2
    try:
        keys = load_live_keys(args.keys)
    except LiveKeysError as e:
        print(f"refusing to start: bad key layout\n{e}", file=sys.stderr)
        return 2
    options = session_options(args)
    if options is None:
        return 2

    output = "DRY-RUN: actions are shown, NO keys are pressed" if args.dry_run else \
        "REAL KEYS: mapped actions press real keys in the focused app"
    print("\n" + "=" * 64 + f"\n  LIVE MODE   OUTPUT = {output}\n" + "=" * 64)
    print(f"  Your keyboard drives the grid. {keys.pause.describe()} pauses, "
          f"{keys.panic} = panic, {'/'.join(keys.exit)} = exit.")
    try:
        input("  Press Enter to start (Ctrl+C to cancel) ")
    except (EOFError, KeyboardInterrupt):
        print()
        return 0

    session = Session(realtime=True, echo=False, **options)
    if args.noise:
        session.sim.set_noise(args.noise, args.seed)
    controller = LiveController(session, keys)
    controller.setup()
    return _run(controller)


def _run(controller):
    listener = None
    term = _Terminal()
    try:
        listener = live_tap.start(controller)
        term.enter()
        tick = 1 / config.LIVE_TICK_HZ
        frame = 1 / config.LIVE_RENDER_HZ
        next_frame = 0.0
        while not controller.exit_requested:
            now = time.monotonic()
            controller.tick(now)
            if now >= next_frame:
                term.draw(render(controller, term.width()))
                next_frame = now + frame
            time.sleep(max(0.0, tick - (time.monotonic() - now)))
    except KeyboardInterrupt:
        pass
    finally:
        # SAFETY PATH: stop swallowing keys FIRST, then release everything.
        if listener is not None:
            listener.stop()
        controller.shutdown()
        term.leave()
    held = controller.session.runner.held_keys()
    print(f"live mode ended; every key released (still held: {held or 'none'}); "
          f"{controller.session.runner.stats.executed} actions ran.")
    return 0


class _Terminal:
    """Full-screen readout. Turns off echo so stray keys typed into this
    terminal don't scribble over it; restores everything on exit."""

    def __init__(self):
        self._saved = None

    def enter(self):
        try:
            import termios
            fd = sys.stdin.fileno()
            self._saved = termios.tcgetattr(fd)
            new = termios.tcgetattr(fd)
            new[3] &= ~(termios.ECHO | termios.ICANON)   # keep ISIG: Ctrl+C still works
            termios.tcsetattr(fd, termios.TCSANOW, new)
        except (ImportError, OSError, ValueError):
            self._saved = None
        sys.stdout.write(ALT_SCREEN_ON)
        sys.stdout.flush()

    def draw(self, text):
        lines = text.split("\n")
        sys.stdout.write("\x1b[H" + "\n".join(l + "\x1b[K" for l in lines) + "\x1b[J")
        sys.stdout.flush()

    def width(self):
        return shutil.get_terminal_size((100, 30)).columns

    def leave(self):
        sys.stdout.write(ALT_SCREEN_OFF)
        sys.stdout.flush()
        if self._saved is not None:
            import termios
            fd = sys.stdin.fileno()
            termios.tcflush(fd, termios.TCIFLUSH)     # drop keys typed into the terminal
            termios.tcsetattr(fd, termios.TCSANOW, self._saved)


if __name__ == "__main__":
    sys.exit(main())
