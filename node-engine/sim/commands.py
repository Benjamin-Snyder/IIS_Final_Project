"""Command parser shared by the prompt and scenario files.

Raises CommandError (bad syntax), SimError (refused action), or Quit.
"""

from protocol.catalog import BINARY_KINDS, NODE_TYPES
from sim import config, status
from sim.simulator import SimError


class CommandError(Exception):
    pass


class Quit(Exception):
    pass


# name -> (usage, description, example); used by `help`.
HELP = {
    "add":     ("add <slot> <node> [values...]",
                "attach buttons4|knob|joystick; optional starting value per control (default 0)",
                "add 1 knob 0.42"),
    "remove":  ("remove <slot>", "detach a node (held buttons get NO release)", "remove 0"),
    "press":   ("press <slot> <control>", "press a button control (incl. joystick 2)", "press 0 2"),
    "release": ("release <slot> <control>", "release a button control", "release 0 2"),
    "spam":    ("spam <slot> <control> <n> [ms]",
                f"n press/release pairs, ms apart (default {config.SPAM_DEFAULT_MS})", "spam 0 1 50 5"),
    "knob":    ("knob <slot> <value> | knob sweep <slot> <from> <to> <sec>",
                "set or sweep a knob (0.0-1.0)", "knob sweep 1 0 1 2"),
    "joy":     ("joy <slot> <x> <y> | joy sweep <slot> <x0> <y0> <x1> <y1> <sec>",
                "move or sweep a joystick (-1.0-1.0); only moved axes are sent", "joy sweep 1 0 0 1 -1 1.5"),
    "click":   ("click <slot> [down|up]", "joystick click; no argument = press then release", "click 1"),
    "switch":  ("switch <slot> on|off", "flip a switch node on or off (it stays there)", "switch 2 on"),
    "dist":    ("dist <slot> <cm> | dist sweep <slot> <from> <to> <sec>",
                "move a hand in front of an ultrasonic node (2-400 cm; 400 = no hand)", "dist sweep 3 60 5 1"),
    "status":  ("status", "simulator vs engine grid, side by side; ≠ marks disagreement", "status"),
    "hello":   ("hello", "resend hello mid-session (reconnect); engine should resync", "hello"),
    "error":   ("error [slot=N] <text...>", "send an error message, optionally for a slot",
                "error slot=1 read timeout"),
    "raw":     ("raw <text...>", "send text exactly as typed. NO validation, sim state unchanged",
                'raw {"t":"inp'),
    "engine":  ("engine ping | engine get_state", "make the engine send a pc → grid message", "engine ping"),
    "noise":   ("noise <amp> [seed] | noise dist <cm> [seed] | noise off",
                "add random noise to knob/axis readings (±amp) or distance readings (±cm)", "noise 0.02 1"),
    "rest":    ("rest <slot> <sec>", "hold a knob/stick/hand still for sec, sampling it (noise shows here)",
                "rest 3 2"),
    "panic":   ("panic", "release every held key and cancel queued actions (needs --profile)", "panic"),
    "wait":    ("wait <sec>", "pause (used in scenarios for timing)", "wait 0.5"),
    "log":     ("log on|off", "show/hide the live line log", "log off"),
    "help":    ("help [command]", "list commands, or show one", "help joy"),
    "quit":    ("quit", "exit", "quit"),
}


def _int(text, what):
    try:
        return int(text)
    except ValueError:
        raise CommandError(f"{what} must be an integer, got {text!r}")


def _float(text, what):
    try:
        return float(text)
    except ValueError:
        raise CommandError(f"{what} must be a number, got {text!r}")


def _nargs(args, n, cmd):
    if len(args) != n:
        raise CommandError(f"usage: {HELP[cmd][0]}")


def help_text(name=None):
    if name:
        if name not in HELP:
            raise CommandError(f"no such command {name!r}")
        usage, desc, example = HELP[name]
        return f"{usage}\n  {desc}\n  e.g. {example}"
    width = max(len(u) for u, _, _ in HELP.values())
    return "\n".join(f"{u:<{width}}  {d}" for u, d, _ in HELP.values())


def run_command(session, line):
    """Run one command line. Returns text to show the user, or None."""
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    name, _, rest = line.partition(" ")
    args = rest.split()
    sim = session.sim

    if name == "raw":
        # Send everything after "raw " verbatim.
        sim.send_raw(line[4:] if len(line) > 3 else "")
    elif name == "add":
        if len(args) < 2:
            raise CommandError(f"usage: {HELP['add'][0]}")
        slot, node_name = _int(args[0], "slot"), args[1]
        values = None
        if len(args) > 2:
            node = NODE_TYPES.get(node_name)
            if node is None:
                raise SimError(f"unknown node type {node_name!r} (known: {', '.join(NODE_TYPES)})")
            if len(args) - 2 != node.count:
                raise SimError(f"{node_name} needs {node.count} starting values, got {len(args) - 2}")
            # Buttons and switches must be ints, so "1.0" is rejected.
            values = [_int(v, f"{c.kind} value") if c.kind in BINARY_KINDS else _float(v, "value")
                      for c, v in zip(node.controls, args[2:])]
        sim.add(slot, node_name, values)
    elif name == "remove":
        _nargs(args, 1, name)
        sim.remove(_int(args[0], "slot"))
    elif name in ("press", "release"):
        _nargs(args, 2, name)
        getattr(sim, name)(_int(args[0], "slot"), _int(args[1], "control"))
    elif name == "spam":
        if len(args) not in (3, 4):
            raise CommandError(f"usage: {HELP['spam'][0]}")
        ms = _float(args[3], "ms") if len(args) == 4 else config.SPAM_DEFAULT_MS
        sim.spam(_int(args[0], "slot"), _int(args[1], "control"), _int(args[2], "n"), ms)
    elif name == "knob":
        if args[:1] == ["sweep"]:
            _nargs(args, 5, name)
            slot = _int(args[1], "slot")
            sim.require_type(slot, "knob")
            sim.sweep(slot, {0: (_float(args[2], "from"), _float(args[3], "to"))}, _float(args[4], "sec"))
        else:
            _nargs(args, 2, name)
            slot = _int(args[0], "slot")
            sim.require_type(slot, "knob")
            if not sim.move(slot, 0, _float(args[1], "value")):
                return "(not sent: within threshold of the last sent value)"
    elif name == "joy":
        if args[:1] == ["sweep"]:
            _nargs(args, 7, name)
            slot = _int(args[1], "slot")
            sim.require_type(slot, "joystick")
            x0, y0, x1, y1, sec = (_float(a, "value") for a in args[2:])
            sim.sweep(slot, {0: (x0, x1), 1: (y0, y1)}, sec)
        else:
            _nargs(args, 3, name)
            slot = _int(args[0], "slot")
            sim.require_type(slot, "joystick")
            x, y = _float(args[1], "x"), _float(args[2], "y")
            # Check both first so a bad y doesn't leave x moved.
            for v in (x, y):
                sim.check_value("axis", v)
            moved_x = sim.move(slot, 0, x)
            moved_y = sim.move(slot, 1, y)
            if not (moved_x or moved_y):
                return "(not sent: within threshold of the last sent value)"
    elif name == "click":
        if len(args) not in (1, 2) or args[1:] not in ([], ["down"], ["up"]):
            raise CommandError(f"usage: {HELP['click'][0]}")
        slot = _int(args[0], "slot")
        sim.require_type(slot, "joystick")
        if args[1:] == ["down"]:
            sim.press(slot, 2)
        elif args[1:] == ["up"]:
            sim.release(slot, 2)
        else:
            sim.press(slot, 2)
            session.pump()
            sim.release(slot, 2)
    elif name == "switch":
        if len(args) != 2 or args[1] not in ("on", "off"):
            raise CommandError(f"usage: {HELP['switch'][0]}")
        sim.set_switch(_int(args[0], "slot"), args[1] == "on")
    elif name == "dist":
        if args[:1] == ["sweep"]:
            _nargs(args, 5, name)
            slot = _int(args[1], "slot")
            control = sim.first_control(slot, "distance")
            sim.sweep(slot, {control: (_float(args[2], "from"), _float(args[3], "to"))}, _float(args[4], "sec"))
        else:
            _nargs(args, 2, name)
            slot = _int(args[0], "slot")
            if not sim.move(slot, sim.first_control(slot, "distance"), _float(args[1], "cm")):
                return "(not sent: within threshold of the last sent value)"
    elif name == "status":
        session.pump()
        text = status.render(session)
        held = session.held_keys()
        if held is not None:
            text += f"\nkeys held: {', '.join(held) or 'none'}"
        return text
    elif name == "noise":
        if args == ["off"]:
            sim.set_noise(0.0)
            sim.set_distance_noise(0.0)
        elif args[:1] == ["dist"] and len(args) in (2, 3):
            seed = _int(args[2], "seed") if len(args) == 3 else None
            sim.set_distance_noise(_float(args[1], "cm"), seed)
        elif len(args) in (1, 2) and args[0] != "dist":
            seed = _int(args[1], "seed") if len(args) == 2 else None
            sim.set_noise(_float(args[0], "amp"), seed)
        elif not args:
            parts = [f"knob/axis ±{sim.noise}" if sim.noise else "",
                     f"distance ±{sim.noise_cm} cm" if sim.noise_cm else ""]
            return "noise: " + (", ".join(p for p in parts if p) or "off")
        else:
            raise CommandError(f"usage: {HELP['noise'][0]}")
    elif name == "rest":
        _nargs(args, 2, name)
        sim.rest(_int(args[0], "slot"), _float(args[1], "sec"))
    elif name == "panic":
        _nargs(args, 0, name)
        # HARDWARE: this calls the engine directly because the sim and engine
        # share a process; PROTOCOL.md has no panic message. With a real grid,
        # panic needs a different trigger (a hotkey, or a profile action).
        if not session.panic():
            return "(no profile loaded, so no keys are ever pressed)"
    elif name == "hello":
        sim.send_hello()
    elif name == "error":
        slot = None
        if args and args[0].startswith("slot="):
            slot = _int(args[0][5:], "slot")
            args = args[1:]
        if not args:
            raise CommandError(f"usage: {HELP['error'][0]}")
        sim.send_error(" ".join(args), slot)
    elif name == "engine":
        if args == ["ping"]:
            session.engine.ping()
        elif args == ["get_state"]:
            session.engine.request_state()
        else:
            raise CommandError(f"usage: {HELP['engine'][0]}")
    elif name == "wait":
        _nargs(args, 1, name)
        session.wait(_float(args[0], "sec"))
    elif name == "log":
        if args not in (["on"], ["off"]):
            raise CommandError(f"usage: {HELP['log'][0]}")
        session.log.echo = args == ["on"]
    elif name == "help":
        return help_text(args[0] if args else None)
    elif name == "quit":
        raise Quit()
    else:
        raise CommandError(f"unknown command {name!r} (type 'help')")

    session.pump()
    return None
