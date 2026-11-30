"""ProfileStore: the folder where the GUI keeps profiles and settings.json.

Default location (one folder per user, outside the repo, so GUI edits never
show up in git):
    macOS / Linux   ~/.modular-grid/
    Windows         %APPDATA%\\modular-grid\\  (C:\\Users\\<you>\\AppData\\Roaming\\modular-grid)
--profiles-dir points it anywhere else (e.g. the repo's profiles/ folder).

On first run the folder is created and seeded with a copy of the repo's
profiles/default.json. The folder holds:
    <name>.json      one profile each (the file name is the profile's id)
    settings.json    active profile, dry-run, engine default overrides, port

Writes are atomic (temp file + rename), so a crash never leaves half a file.
File names from requests are checked against a strict pattern, so a request
can never reach outside the folder.
"""

import json
import os
import re
import shutil
import tempfile
from pathlib import Path

SETTINGS_FILE = "settings.json"
_FILE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,80}\.json$")
_SETTINGS_DEFAULTS = {"active_profile": None, "dry_run": False, "defaults": {}, "serial_port": None}


class StoreError(Exception):
    """A request the store can't do. `status` is the HTTP status to answer with."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def default_dir(os_name=None, appdata=None, home=None):
    """The per-user folder: ~/.modular-grid, or %APPDATA%\\modular-grid on Windows.
    (The arguments are only for tests; normally they come from this machine.)"""
    os_name = os_name or os.name
    home = Path(home) if home else Path.home()
    if os_name == "nt":
        base = appdata or os.environ.get("APPDATA") or str(home / "AppData" / "Roaming")
        return Path(base) / "modular-grid"
    return home / ".modular-grid"


def slugify(name):
    """'My Gaming Profile!' -> 'my-gaming-profile'."""
    slug = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")[:60]
    return slug or "profile"


class ProfileStore:
    def __init__(self, directory=None, seed=None):
        self.dir = Path(directory).expanduser().resolve() if directory else default_dir()
        self.dir.mkdir(parents=True, exist_ok=True)
        self.settings_path = self.dir / SETTINGS_FILE
        self.seeded = False
        if seed is not None and not self.files() and Path(seed).exists():
            shutil.copyfile(seed, self.dir / Path(seed).name)
            self.seeded = True

    # ---- settings -----------------------------------------------------------

    def load_settings(self):
        """settings.json merged over the defaults. A broken file is ignored
        (and kept as settings.json.bad) rather than stopping the app."""
        settings = json.loads(json.dumps(_SETTINGS_DEFAULTS))
        if self.settings_path.exists():
            try:
                data = json.loads(self.settings_path.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    raise ValueError("not an object")
                settings.update({k: v for k, v in data.items() if k in _SETTINGS_DEFAULTS})
            except (OSError, ValueError):
                shutil.copyfile(self.settings_path, self.settings_path.with_suffix(".json.bad"))
        return settings

    def save_settings(self, settings):
        self._write_json(self.settings_path, settings)

    def update_settings(self, **changes):
        settings = self.load_settings()
        settings.update(changes)
        self.save_settings(settings)
        return settings

    # ---- profiles -------------------------------------------------------------

    def files(self):
        return sorted(p.name for p in self.dir.glob("*.json")
                      if p.name != SETTINGS_FILE and _FILE_RE.match(p.name))

    def path(self, file, must_exist=True):
        if not isinstance(file, str) or not _FILE_RE.match(file) or file == SETTINGS_FILE:
            raise StoreError(f"not a profile file name: {file!r}", 400)
        p = self.dir / file
        if must_exist and not p.exists():
            raise StoreError(f"no profile {file!r}", 404)
        return p

    def read(self, file):
        """The profile's raw JSON (whatever is in the file, valid or not)."""
        p = self.path(file)
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except ValueError as e:
            raise StoreError(f"{file} is not valid JSON ({e})", 422) from None

    def write(self, file, data):
        self._write_json(self.path(file, must_exist=False), data)

    def create(self, name, data=None):
        """New profile file for `name` (made unique). Returns the file name."""
        file = self._unique_file(name)
        data = dict(data) if data is not None else {"version": 1, "mappings": []}
        data["name"] = str(name)
        self.write(file, data)
        return file

    def duplicate(self, file, name):
        return self.create(name, self.read(file))

    def rename(self, file, name):
        """Rename the profile (its "name") and its file. Returns the new file name."""
        data = self.read(file)
        data["name"] = str(name)
        new_file = file if slugify(name) + ".json" == file else self._unique_file(name)
        self.write(new_file, data)
        if new_file != file:
            self.path(file).unlink()
        return new_file

    def delete(self, file):
        self.path(file).unlink()

    def _unique_file(self, name):
        base = slugify(name)
        file, n = f"{base}.json", 2
        while (self.dir / file).exists():
            file, n = f"{base}-{n}.json", n + 1
        return file

    def _write_json(self, path, data):
        fd, tmp = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=self.dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
                f.write("\n")
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
