"""The profiles folder: where it is per OS, first-run seeding, safe names,
atomic writes, and a broken settings.json."""

import json
from pathlib import Path

import pytest

from server.store import ProfileStore, StoreError, default_dir, slugify

SEED = Path(__file__).parent.parent.parent / "profiles" / "default.json"


def test_default_folder_per_os(tmp_path, monkeypatch):
    monkeypatch.delenv("APPDATA", raising=False)
    assert default_dir("posix", home=tmp_path) == tmp_path / ".modular-grid"
    roaming = tmp_path / "AppData" / "Roaming"
    assert default_dir("nt", appdata=str(roaming)) == roaming / "modular-grid"
    assert default_dir("nt", appdata="", home=tmp_path) == roaming / "modular-grid"   # no %APPDATA%


def test_first_run_seeds_the_example_once(tmp_path):
    s = ProfileStore(tmp_path / "p", seed=SEED)
    assert s.seeded and s.files() == ["default.json"]
    assert json.loads((s.dir / "default.json").read_text()) == json.loads(SEED.read_text())
    (s.dir / "default.json").unlink()
    (s.dir / "mine.json").write_text('{"version": 1, "mappings": []}')
    again = ProfileStore(tmp_path / "p", seed=SEED)
    assert not again.seeded and again.files() == ["mine.json"]      # never re-seeds over yours


def test_settings_round_trip_and_broken_file(tmp_path):
    s = ProfileStore(tmp_path)
    assert s.load_settings() == {"active_profile": None, "dry_run": False, "defaults": {}, "serial_port": None}
    s.update_settings(active_profile="x.json", defaults={"deadzone": 0.4})
    assert s.load_settings()["defaults"] == {"deadzone": 0.4}
    s.settings_path.write_text("{oops")
    assert s.load_settings()["active_profile"] is None                # falls back, doesn't crash
    assert (tmp_path / "settings.json.bad").read_text() == "{oops"    # kept for you to look at


def test_names_and_uniqueness(tmp_path):
    s = ProfileStore(tmp_path)
    assert slugify("My Gaming Profile!") == "my-gaming-profile" and slugify("!!!") == "profile"
    assert s.create("Work") == "work.json" and s.create("work") == "work-2.json"
    assert s.rename("work-2.json", "Play") == "play.json"
    assert s.rename("play.json", "Play") == "play.json"               # same name: same file
    assert s.read("play.json")["name"] == "Play"
    assert s.files() == ["play.json", "work.json"]


@pytest.mark.parametrize("bad", ["../x.json", "a/b.json", "settings.json", ".tmp-1.json", "x.txt", "", None])
def test_bad_file_names_are_refused(tmp_path, bad):
    with pytest.raises(StoreError) as e:
        ProfileStore(tmp_path).path(bad, must_exist=False)
    assert e.value.status == 400


def test_writes_are_atomic_and_leave_no_temp_files(tmp_path):
    s = ProfileStore(tmp_path)
    s.write("a.json", {"version": 1, "mappings": []})
    s.write("a.json", {"version": 1, "mappings": [], "name": "A"})
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.json"]
    assert s.read("a.json")["name"] == "A"
