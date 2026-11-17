"""Interactive fake grid. Run from node-engine/:

    python sim/interactive.py                                    (no remapping)
    python sim/interactive.py --profile default.json --dry-run   (print actions)
    python sim/interactive.py --profile default.json             (press real keys)
"""

try:
    import _paths  # noqa: F401  needed when run as a script
except ImportError:
    pass

try:
    import readline  # noqa: F401  enables up-arrow history
except ImportError:
    readline = None

import argparse
import sys

from sim.commands import CommandError, Quit, run_command
from sim.engine_args import add_engine_args, session_options
from sim.session import Session
from sim.simulator import SimError


def main(argv=None):
    parser = argparse.ArgumentParser(description="Interactive fake grid.")
    add_engine_args(parser)
    options = session_options(parser.parse_args(argv))
    if options is None:
        return 2
    print("Fake grid simulator. Type 'help' for commands, 'quit' to exit.\n")
    session = Session(realtime=True, echo=True, **options)
    try:
        _loop(session)
    finally:
        session.close()   # SAFETY PATH: release every key however we leave
    return 0


def _loop(session):
    while True:
        try:
            line = input("grid> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        try:
            out = run_command(session, line)
        except Quit:
            break
        except SimError as e:
            out = f"REFUSED: {e}"
        except CommandError as e:
            out = f"error: {e}"
        except KeyboardInterrupt:  # ctrl-c stops a sweep, not the sim
            session.pump()
            out = "(interrupted)"
        if out:
            print(out)


if __name__ == "__main__":
    sys.exit(main())
