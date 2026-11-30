"""--profile / --dry-run, shared by sim/interactive.py and sim/run_scenario.py."""

import sys

from engine.profile import ProfileError, load_profile

# Log records / dry-run events kept in interactive and live runs (tests keep all).
HISTORY_LIMIT = 5000


def add_engine_args(parser):
    parser.add_argument("--profile", metavar="FILE",
                        help="mapping profile; a bare name like default.json is read from "
                             "the repo's profiles/ folder. Without it, nothing is remapped.")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the actions instead of pressing keys (needs --profile)")


def session_options(args):
    """Session keyword arguments from parsed args. Prints and returns None if
    the engine must refuse to start (bad profile, --dry-run alone)."""
    if args.profile is None:
        if args.dry_run:
            print("error: --dry-run needs --profile", file=sys.stderr)
            return None
        return {}
    try:
        profile = load_profile(args.profile)
    except ProfileError as e:
        print(f"refusing to start: bad profile\n{e}", file=sys.stderr)
        return None
    mode = "dry run: actions are printed, no keys are pressed" if args.dry_run else "REAL keyboard output"
    print(f"profile {profile.name!r} ({len(profile.mappings)} mappings) from {profile.path}; {mode}")
    if not args.dry_run:
        from engine.keyboard import accessibility_warning
        warning = accessibility_warning()
        if warning:
            print(f"WARNING: {warning}", file=sys.stderr)
    return {"profile": profile, "dry_run": args.dry_run, "install_safety": True,
            "history_limit": HISTORY_LIMIT}
