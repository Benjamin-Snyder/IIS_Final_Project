"""Usage: python sim/run_scenario.py <file> [--fast] [--quiet]

Exit code: 0 in sync, 1 mismatch, 2 scenario failed.
"""

try:
    import _paths  # noqa: F401  needed when run as a script
except ImportError:
    pass

import sys

from sim.commands import CommandError, Quit, run_command
from sim.session import Session
from sim.simulator import SimError
from sim.status import render


class ScenarioError(Exception):
    pass


def run_scenario(path, realtime=True, echo=True):
    """Run every command in the file and return the Session."""
    session = Session(realtime=realtime, echo=echo)
    with open(path) as f:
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
    return session


def main(argv):
    files = [a for a in argv if not a.startswith("--")]
    if len(files) != 1:
        print(__doc__)
        return 2
    try:
        session = run_scenario(files[0], realtime="--fast" not in argv, echo="--quiet" not in argv)
    except ScenarioError as e:
        print(f"SCENARIO FAILED: {e}")
        return 2
    print("\n" + render(session))
    return 0 if session.in_sync() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
