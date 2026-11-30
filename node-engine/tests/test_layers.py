"""Layering rules that must never break:
  * engine/ is headless: it never imports the server, the sim, or the GUI.
  * node-engine never depends on gui/: only the launcher (app/ at the repo
    root) knows where the built GUI lives."""

import re
from pathlib import Path

NODE_ENGINE = Path(__file__).parent.parent


def python_files(folder):
    return [p for p in (NODE_ENGINE / folder).rglob("*.py") if ".venv" not in p.parts]


def imports(path):
    return re.findall(r"^\s*(?:from|import)\s+([\w.]+)", path.read_text(), re.M)


def test_engine_never_imports_the_server_or_the_sim():
    for p in python_files("engine"):
        bad = [m for m in imports(p) if m.split(".")[0] in ("server", "sim", "app", "fastapi", "uvicorn")]
        assert bad == [], f"{p.name} imports {bad}"


def test_node_engine_never_depends_on_the_gui():
    for folder in ("engine", "server", "sim", "protocol"):
        for p in python_files(folder):
            text = p.read_text()
            assert "prebuilt" not in text, f"{p} refers to the GUI build"
            assert not any(m.split(".")[0] == "app" for m in imports(p)), f"{p} imports the launcher"
