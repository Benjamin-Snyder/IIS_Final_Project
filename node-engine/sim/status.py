"""Side-by-side grid view: simulator state vs engine state, per slot."""

from protocol.catalog import BINARY_WORDS, KIND_UNITS, NO_DETECTION, NODE_TYPES

COL = 56


def _number(kind, v):
    if kind in NO_DETECTION and v >= NO_DETECTION[kind]:
        return "no hand"
    return f"{v:.3f}{KIND_UNITS.get(kind, '')}"


def _describe(node_name, values, physical=None):
    if node_name is None:
        return "(empty)"
    node = NODE_TYPES[node_name]
    parts, held = [], []
    for i, (c, v) in enumerate(zip(node.controls, values)):
        if c.kind == "button":
            parts.append(f"{c.label}={v}")
            if v == 1:
                held.append(c.label)
        elif c.kind in BINARY_WORDS:                     # switch: on / off
            parts.append(f"{c.label}={BINARY_WORDS[c.kind][v]}")
        else:
            text = f"{c.label}={_number(c.kind, v)}"
            # Show unsent physical position.
            if physical is not None and physical[i] != v:
                text += f"[{_number(c.kind, physical[i])}]"
            parts.append(text)
    text = f"{node_name}  " + " ".join(parts)
    if held:
        text += "  held:" + ",".join(held)
    return text


def render(session):
    sim, engine = session.sim, session.engine
    # Include every slot either side knows about.
    slots = max([sim.slot_count, engine.slot_count or 0]
                + [s + 1 for s in (*sim.slots, *engine.nodes)])
    eng_hdr = f"engine (fw {engine.fw}, {engine.slot_count} slots)"
    lines = [f"slot  {'simulator (' + str(sim.slot_count) + ' slots)':<{COL}}  {eng_hdr}",
             "-" * (6 + COL + 2 + COL)]
    mismatches = 0
    for s in range(slots):
        sn = sim.slots.get(s)
        en = engine.nodes.get(s)
        left = _describe(sn.type.name, sn.sent, sn.physical) if sn else "(empty)"
        right = _describe(en["node"], en["values"]) if en else "(empty)"
        same = sim.snapshot().get(s) == engine.snapshot().get(s)
        mismatches += not same
        lines.append(f"{s:<4}{'  ' if same else '≠ '}{left:<{COL}}  {right}")
    lines.append("in sync" if not mismatches else f"MISMATCH in {mismatches} slot(s) (marked ≠)")
    if any(n.sent != n.physical for n in sim.slots.values()):
        lines.append("[x.xxx] = physical position not yet sent (moved less than the threshold)")
    return "\n".join(lines)
