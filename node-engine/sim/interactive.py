"""Interactive fake grid. Run from node-engine/:   python sim/interactive.py"""

try:
    import _paths  # noqa: F401  needed when run as a script
except ImportError:
    pass

try:
    import readline  # noqa: F401  enables up-arrow history
except ImportError:
    readline = None

from sim.commands import CommandError, Quit, run_command
from sim.session import Session
from sim.simulator import SimError


def main():
    print("Fake grid simulator. Type 'help' for commands, 'quit' to exit.\n")
    session = Session(realtime=True, echo=True)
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
    main()
