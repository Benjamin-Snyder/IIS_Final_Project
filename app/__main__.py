"""One command: the engine, the local server, and the GUI.

Run from the repo root with node-engine's virtual environment:

    node-engine/.venv/bin/python -m app --sim           macOS / Linux
    node-engine\\.venv\\Scripts\\python -m app --sim      Windows

    --sim              fake grid; type sim commands (help, add 0 buttons4, ...) here
    --port PORT        real grid on PORT (e.g. /dev/cu.usbserial-0001 or COM3)
    (neither)          real grid, auto-detected if exactly one ESP32 is plugged in
    --dry-run          show actions, press no keys
    --profile FILE     activate this profile from the profiles folder (e.g. default.json)
    --profiles-dir DIR where profiles and settings.json live (default: ~/.modular-grid)
    --http-port N      local web port (default 8737)
    --no-browser       don't open the browser
    --raw-log [FILE]   log every line to/from the grid, timestamped: in this
                       terminal, or appended to FILE (e.g. logs/session.txt)
    --dev              also accept the Vite dev server (localhost:5173); GUI development only

Ctrl+C (or `quit` at the sim prompt) stops everything and releases every key.

This launcher lives OUTSIDE node-engine on purpose: it is the one place that
knows about both the engine and the GUI's built files (gui/prebuilt), so
node-engine itself never depends on gui/.
"""

import argparse
import os
import sys
import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NODE_ENGINE = ROOT / "node-engine"
GUI_DIR = ROOT / "gui" / "prebuilt"          # the committed GUI build (see gui/README.md)
SEED_PROFILE = ROOT / "profiles" / "default.json"
if str(NODE_ENGINE) not in sys.path:
    sys.path.insert(0, str(NODE_ENGINE))


MIN_PYTHON = (3, 11)


def check_python():
    """Fail early, in words, on a Python that's too old (instead of a syntax error)."""
    if sys.version_info < MIN_PYTHON:
        need = ".".join(map(str, MIN_PYTHON))
        print(f"This app needs Python {need} or newer; this is {sys.version.split()[0]} "
              f"({sys.executable}). See HANDOFF.md, \"Setup\".", file=sys.stderr)
        raise SystemExit(2)


class RawLog:
    """--raw-log: every line to and from the grid, timestamped, exactly as sent.
    "<" = from the grid, ">" = to the grid, "#" = connection change, "!" = an
    action fired or the set of held keys changed. With a
    FILE it's appended there (folders are created), so it can be sent to
    whoever is debugging."""

    def __init__(self, target, argv):
        self._lock = threading.Lock()
        self.path = None if target == "-" else Path(target)
        if self.path is not None:
            # The log records the text of "type" actions and which keys were
            # held, so only you may read it (0600), and a symlink planted at
            # that path isn't followed. The header's command line only holds
            # flags, ports and paths: nothing secret, and needed for debugging.
            self.path.parent.mkdir(parents=True, exist_ok=True)
            flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0)
            try:
                fd = os.open(self.path, flags, 0o600)
            except OSError as e:
                raise SystemExit(f"can't write the raw log {self.path}: {e}") from None
            self._file = os.fdopen(fd, "a", encoding="utf-8", buffering=1)
            import platform
            self._file.write(f"\n# ---- {datetime.now().isoformat(timespec='seconds')}  python -m app "
                             f"{' '.join(argv)}  ({platform.platform()}, Python {platform.python_version()})\n")

    def __call__(self, direction, text):
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        line = f"{stamp} {direction} {text}"
        with self._lock:
            if self.path is None:
                print(f"[raw] {line}", flush=True)
            else:
                self._file.write(line + "\n")


def parse_args(argv):
    p = argparse.ArgumentParser(prog="python -m app", description="Modular Grid: engine + GUI.")
    source = p.add_mutually_exclusive_group()
    source.add_argument("--sim", action="store_true", help="use the fake grid (sim prompt in this terminal)")
    source.add_argument("--port", help="real grid on this serial port")
    p.add_argument("--dry-run", action="store_true", help="show actions, press no keys")
    p.add_argument("--profile", help="profile file to activate, from the profiles folder")
    p.add_argument("--profiles-dir", help="folder for profiles and settings.json (default ~/.modular-grid)")
    p.add_argument("--http-port", type=int, default=8737, help="local web port (default 8737)")
    p.add_argument("--no-browser", action="store_true", help="don't open the browser")
    p.add_argument("--raw-log", nargs="?", const="-", metavar="FILE",
                   help="log every line to/from the grid with timestamps: to this terminal, "
                        "or appended to FILE (e.g. logs/session.txt)")
    p.add_argument("--dev", action="store_true",
                   help="also accept requests from the Vite dev server (GUI development only)")
    return p.parse_args(argv)


def say(text):
    print(f"{datetime.now().strftime('%H:%M:%S')} {text}", flush=True)


def main(argv=None):
    check_python()
    # Never crash on a character the console can't show (Windows consoles, pipes).
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    args = parse_args(argv)

    import uvicorn

    from engine import safety
    from engine.defaults import Defaults, with_overrides
    from engine.log import Log
    from engine.profile import ProfileError, parse_profile
    from server.api import create_app
    from server.host import HISTORY_LIMIT, EngineHost
    from server.store import ProfileStore, StoreError

    # ---- profiles folder, settings, active profile ----------------------------
    store = ProfileStore(args.profiles_dir, seed=SEED_PROFILE)
    settings = store.load_settings()
    defaults, problems = with_overrides(Defaults(), settings.get("defaults") or {})
    if problems:
        for path, message in problems:
            say(f"settings.json: {path}: {message} (using the built-in defaults)")
        defaults = Defaults()

    files = store.files()
    file = args.profile or settings.get("active_profile")
    if file not in files:
        if args.profile:
            print(f"refusing to start: no profile {args.profile!r} in {store.dir} "
                  f"(found: {', '.join(files) or 'none'})", file=sys.stderr)
            return 2
        file = "default.json" if "default.json" in files else (files[0] if files else None)
    if file is None:
        file = store.create("Default", {"version": 1, "mappings": []})
    try:
        profile = parse_profile(store.read(file), file, defaults)
    except (ProfileError, StoreError) as e:
        print(f"refusing to start: bad profile\n{store.dir / file}: {e}", file=sys.stderr)
        return 2
    store.update_settings(active_profile=file)

    dry_run = args.dry_run or bool(settings.get("dry_run"))
    warning = None
    if not dry_run:
        from engine.keyboard import accessibility_warning
        warning = accessibility_warning()       # printed after the banner, where it's seen

    # ---- engine ---------------------------------------------------------------
    log = Log(echo=args.sim, max_records=HISTORY_LIMIT)
    raw = RawLog(args.raw_log, argv if argv is not None else sys.argv[1:]) if args.raw_log else None
    host = EngineHost(profile, file, defaults=defaults, dry_run=dry_run, log=log, raw_log=raw)
    if not args.sim:
        host.announce = say               # connection changes go to the terminal
    host.start()
    safety.install(host.engine.runner)    # atexit + SIGTERM/SIGHUP release every key

    session = None
    if args.sim:
        from server.sim_device import DeviceSession, SimDevice
        session = DeviceSession(SimDevice(host))
        session.pump()

    def start_serial():                   # after the banner, so its messages come after it
        if args.port:
            host.start_serial(args.port)
        elif not args.sim:
            saved = settings.get("serial_port")
            host.start_serial(saved, auto=saved is None)

    # ---- web server (background thread; the main thread is the prompt) ---------
    app = create_app(host, store, port=args.http_port, static_dir=GUI_DIR, allow_dev_origins=args.dev)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=args.http_port,
                                           log_level="warning", lifespan="on"))
    web = threading.Thread(target=server.run, name="http", daemon=True)
    web.start()
    deadline = time.monotonic() + 10
    while not server.started and web.is_alive() and time.monotonic() < deadline:
        time.sleep(0.05)
    if not server.started:
        print(f"couldn't start the web server on 127.0.0.1:{args.http_port} "
              "(is something else using that port? try --http-port)", file=sys.stderr)
        host.stop()
        return 1

    url = f"http://127.0.0.1:{args.http_port}"
    gui = "built GUI" if (GUI_DIR / "index.html").exists() else "GUI not built yet (API only)"
    where = ("simulated grid" if args.sim else f"serial port {args.port}" if args.port
             else f"serial port {settings.get('serial_port')}" if settings.get("serial_port")
             else "auto-detecting an ESP32")
    print(f"\nModular Grid\n"
          f"  open:     {url}   ({gui})\n"
          f"  profile:  {profile.name} ({file})\n"
          f"  output:   {'DRY-RUN (no keys are pressed)' if dry_run else 'REAL KEYS'}\n"
          f"  grid:     {where}\n"
          f"  profiles and settings: {store.dir}\n"
          + (f"  raw log:  {raw.path.resolve() if raw.path else 'this terminal'}\n" if raw else "")
          + f"  Ctrl+C{' or quit' if args.sim else ''} to stop (every key is released)\n", flush=True)
    try:                                  # (Ctrl+C from here on still releases every key)
        if not args.sim and not args.port:
            _print_ports()
        if warning:
            print(f"WARNING: {warning}\n", file=sys.stderr, flush=True)
        start_serial()
        if not args.no_browser:
            webbrowser.open(url)
        if session is not None:
            _prompt(session)
        else:
            while web.is_alive():
                web.join(0.5)
    except KeyboardInterrupt:
        print()
    finally:
        server.should_exit = True
        web.join(5)
        host.stop()                       # SAFETY PATH: close the port, release every key
    return 0


def _print_ports():
    """Auto-detect mode: show what's plugged in, so a wrong guess is easy to fix with --port."""
    try:
        from engine.serial_source import list_serial_ports
        ports = list_serial_ports()
    except Exception as e:                 # noqa: BLE001 - only a hint
        print(f"  (couldn't list serial ports: {e})\n", flush=True)
        return
    if not [p for p in ports if not p["not_a_board"]]:
        print("  serial ports: no USB serial device. Plug the ESP32 in with a USB data cable.\n", flush=True)
        return
    print("  serial ports:", flush=True)
    for p in ports:
        tag = (f"looks like an ESP32 ({p['chip']})" if p["likely_esp32"]
               else "not the grid" if p["not_a_board"] else p["description"] or "unknown device")
        print(f"    {p['device']:<28} {tag}", flush=True)
    print(flush=True)


def _prompt(session):
    """The sim's interactive prompt, running against the app's engine."""
    try:
        import readline  # noqa: F401  up-arrow history
    except ImportError:
        pass
    from sim.commands import CommandError, Quit
    from sim.simulator import SimError

    print("Fake grid. Type 'help' for commands, 'quit' to exit.")
    while True:
        try:
            line = input("grid> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return
        try:
            out = session.run(line)
        except Quit:
            return
        except SimError as e:
            out = f"REFUSED: {e}"
        except CommandError as e:
            out = f"error: {e}"
        except KeyboardInterrupt:         # ctrl-c stops a sweep, not the app
            out = "(interrupted)"
        if out:
            print(out)


if __name__ == "__main__":
    sys.exit(main())
