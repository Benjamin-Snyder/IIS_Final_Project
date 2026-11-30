"""Usage: python sim/run_scenario.py <file> [--fast] [--quiet] [--profile FILE [--dry-run]]

Exit code: 0 in sync, 1 mismatch, 2 scenario failed.
"""

try:
    import _paths  # noqa: F401  needed when run as a script
except ImportError:
    pass

import argparse
import sys

from sim.commands import CommandError, Quit, run_command
from sim.engine_args import add_engine_args, session_options
from sim.session import Session
from sim.simulator import SimError
from sim.status import render


class ScenarioError(Exception):
    pass


def run_scenario(path, realtime=True, echo=True, **session_kwargs):
    """Run every command in the file and return the Session.

    session_kwargs (profile, dry_run, executor, ...) go to Session. If the
    scenario fails part-way, every key is released before the error propagates.
    The caller owns the returned session and should close() it when done.
    """
    session = Session(realtime=realtime, echo=echo, **session_kwargs)
    try:
        with open(path, encoding="utf-8") as f:
            for number, line in enumerate(f, 1):
                try:
                    out = run_command(session, line)
                except Quit:
                    break
                except (SimError, CommandError) as e:
                    # A refused command means the scenario itself is wrong.
                    raise ScenarioError(f"{path}:{number}: {line.strip()!r}: {e}") from e
                if out and echo:
                    print(out)
        session.pump()
        session.drain(timeout=30)   # let queued actions finish before returning
    except BaseException:
        session.close()             # SAFETY PATH: never leave keys held
        raise
    return session


def main(argv):
    parser = argparse.ArgumentParser(description="Play a scenario file against the engine.")
    parser.add_argument("file")
    parser.add_argument("--fast", action="store_true", help="skip waits")
    parser.add_argument("--quiet", action="store_true", help="only print the final status")
    add_engine_args(parser)
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return 2
    options = session_options(args)
    if options is None:
        return 2
    try:
        session = run_scenario(args.file, realtime=not args.fast, echo=not args.quiet, **options)
    except ScenarioError as e:
        print(f"SCENARIO FAILED: {e}")
        return 2
    try:
        print("\n" + render(session))
        return 0 if session.in_sync() else 1
    finally:
        session.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
