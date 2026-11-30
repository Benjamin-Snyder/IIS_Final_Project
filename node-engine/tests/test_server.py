"""The local server, end to end against the simulator: REST profiles and
settings, hot reload safety, the WebSocket stream (snapshot + seq, never
coalescing button/switch transitions, coalescing analog floods), panic, and
the Host/Origin guard."""

import json

import httpx
import pytest
from websockets.exceptions import InvalidStatus

from engine.keys import KEY_NAMES
from server_helpers import Env, changes, recv, recv_until


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    yield e
    e.close()


def profile(env, file="default.json"):
    return env.http.get(f"/api/profiles/{file}").json()["data"]


# ---- state / catalog -------------------------------------------------------------

def test_state_shows_grid_keys_profile_and_connection(env):
    env.do("add 0 buttons4", "press 0 1")
    s = env.http.get("/api/state").json()
    assert s["type"] == "snapshot" and isinstance(s["seq"], int)
    assert s["connection"]["status"] == "simulated" and s["connection"]["slots"] == 4
    assert s["grid"]["nodes"]["0"] == {"node": "buttons4", "values": [0, 1, 0, 0]}
    assert s["keys_held"] == ["shift"] and s["profile"] == {"file": "default.json", "name": "Default"}
    assert s["recent_actions"][-1]["text"].startswith("hold shift down")


def test_catalog_lets_the_gui_render_without_hardcoding(env):
    c = env.http.get("/api/catalog").json()
    nodes = {n["name"]: n for n in c["node_types"]}
    assert [x["symbol"] for x in nodes["buttons4"]["controls"]] == ["△", "○", "✕", "□"]
    assert nodes["buttons4"]["display"] == "Buttons"
    assert c["kinds"]["switch"]["mapping"]["shape"] == "on_off"
    assert "hold" not in c["kinds"]["switch"]["mapping"]["off"]["actions"]
    dist = c["kinds"]["distance"]
    assert dist["unit"] == "cm" and dist["no_detection"] == 400.0 and dist["range"] == [2.0, 400.0]
    assert dist["mapping"]["modes"]["zones"]["boundaries"] == "custom"
    assert dist["mapping"]["modes"]["steps"]["settings"]["step"]["default"] == 5.0
    assert c["kinds"]["knob"]["mapping"]["modes"]["zones"]["boundaries"] == "equal"
    assert c["kinds"]["axis"]["mapping"]["directions"] == {"x": ["left", "right"], "y": ["up", "down"]}
    assert set(c["keys"]["all"]) == KEY_NAMES
    assert set(c["keys"]["browser_codes"].values()) <= KEY_NAMES          # every code maps to a real key
    assert {"volumeup", "mute"} <= set(c["keys"]["not_capturable"])
    assert c["defaults"]["deadzone"] == 0.3


# ---- profiles ----------------------------------------------------------------------

def test_profiles_list_and_get(env):
    listing = env.http.get("/api/profiles").json()
    assert listing == [{"file": "default.json", "active": True, "name": "Default", "valid": True,
                        "error_count": 0}]
    got = env.http.get("/api/profiles/default.json").json()
    assert got["errors"] == [] and got["data"]["name"] == "Default" and got["active"]


def test_invalid_save_is_rejected_with_paths_and_nothing_is_written(env):
    data = profile(env)
    before = (env.store.dir / "default.json").read_text()
    data["mappings"][0]["action"]["keys"] = "comand"
    r = env.http.put("/api/profiles/default.json", json=data)
    assert r.status_code == 422
    assert r.json()["errors"] == [{"path": "mappings[0].action.keys",
                                   "message": "unknown key 'comand' (did you mean 'cmd'?)"}]
    assert (env.store.dir / "default.json").read_text() == before
    r = env.http.put("/api/profiles/default.json", content=b"{not json")
    assert r.status_code == 422 and r.json()["errors"][0]["path"] == "(json)"


def test_saving_the_active_profile_hot_reloads_and_releases_held_keys(env):
    env.do("add 0 buttons4", "press 0 1")                 # circle = hold shift
    assert env.held() == ["shift"]
    data = profile(env)
    data["mappings"][1]["action"] = {"type": "hold", "keys": "cmd"}
    r = env.http.put("/api/profiles/default.json", json=data)
    assert r.json() == {"file": "default.json", "saved": True, "reloaded": True}
    assert env.held() == [] and env.out.physically_down() == []        # released on reload
    assert env.out.events == [("down", "shift"), ("up", "shift")]      # ...and nothing fired
    env.do("press 0 2")                                    # other controls work at once
    assert env.out.events[-1] == ("type", "Hello from the grid!")
    env.do("release 0 1", "press 0 1")                     # still-held circle acts after it changes
    assert env.held() == ["cmd"]


def test_switching_profiles_releases_keys_and_invalid_profiles_never_activate(env):
    other = env.http.post("/api/profiles", json={"name": "Other"}).json()["file"]
    env.do("add 0 buttons4", "press 0 1")
    assert env.held() == ["shift"]
    r = env.http.post(f"/api/profiles/{other}/activate")
    assert r.json() == {"file": "other.json", "active": True}
    assert env.held() == [] and env.host.profile_file == "other.json"
    assert env.store.load_settings()["active_profile"] == "other.json"
    # A broken file on disk is refused, and the active profile stays.
    (env.store.dir / "broken.json").write_text(json.dumps({"version": 1, "mappings": [{"slot": 0}]}))
    r = env.http.post("/api/profiles/broken.json/activate")
    assert r.status_code == 422 and r.json()["errors"][0]["path"] == "mappings[0]"
    assert env.host.profile_file == "other.json"


def test_create_import_rename_duplicate_delete(env):
    files = lambda: [p["file"] for p in env.http.get("/api/profiles").json()]
    assert env.http.post("/api/profiles", json={"name": "My Setup!"}).json() == {"file": "my-setup.json"}
    assert env.http.post("/api/profiles", json={"name": "My Setup"}).json() == {"file": "my-setup-2.json"}
    imported = {"version": 1, "mappings": [{"slot": 2, "node": "switch", "control": 0,
                                            "on": {"type": "tap", "keys": "a"}}]}
    r = env.http.post("/api/profiles", json={"name": "Imported", "data": imported})
    assert r.status_code == 201 and profile(env, "imported.json")["name"] == "Imported"
    bad = env.http.post("/api/profiles", json={"name": "Bad", "data": {"version": 2, "mappings": []}})
    assert bad.status_code == 422 and bad.json()["errors"][0]["path"] == "version"
    assert env.http.post("/api/profiles/imported.json/duplicate", json={"name": "Copy"}).json() == \
        {"file": "copy.json"}
    assert env.http.post("/api/profiles/copy.json/rename", json={"name": "Renamed"}).json() == \
        {"file": "renamed.json"}
    assert "copy.json" not in files() and profile(env, "renamed.json")["name"] == "Renamed"
    assert env.http.delete("/api/profiles/renamed.json").json() == {"deleted": "renamed.json"}
    assert env.http.delete("/api/profiles/default.json").status_code == 409     # the active one
    assert set(files()) == {"default.json", "my-setup.json", "my-setup-2.json", "imported.json"}


def test_renaming_the_active_profile_keeps_it_active(env):
    r = env.http.post("/api/profiles/default.json/rename", json={"name": "Gaming"})
    assert r.json() == {"file": "gaming.json"}
    assert env.host.profile_file == "gaming.json"
    assert env.store.load_settings()["active_profile"] == "gaming.json"
    assert env.http.get("/api/state").json()["profile"]["file"] == "gaming.json"


def test_validate_a_draft_without_saving(env):
    draft = {"version": 1, "mappings": [{"slot": 3, "node": "ultrasonic", "control": 0, "mode": "zones",
                                         "boundaries": [30, 10], "zones": [None, None, None]}]}
    r = env.http.post("/api/profiles/validate", json=draft).json()
    assert r["errors"] == [{"path": "mappings[0].boundaries[1]",
                            "message": "10 must be larger than the boundary before it (30)"}]
    assert env.http.post("/api/profiles/validate", json=profile(env)).json() == {"errors": []}


@pytest.mark.parametrize("file, statuses", [
    ("..%2F..%2Fetc%2Fpasswd", (400, 404)),       # decoded to slashes: no route matches at all
    ("..%5C..%5Cx.json", (400,)),                  # backslashes reach the name check
    ("settings.json", (400,)), ("nope.json", (404,)), (".hidden.json", (400,)),
])
def test_file_names_are_checked(env, file, statuses):
    assert env.http.get(f"/api/profiles/{file}").status_code in statuses
    assert env.http.put(f"/api/profiles/{file}", json={"version": 1, "mappings": []}).status_code \
        in statuses + (405,)


# ---- settings --------------------------------------------------------------------------

def test_settings_show_the_profiles_folder(env):
    s = env.http.get("/api/settings").json()
    assert s["profiles_dir"] == str(env.store.dir)
    assert s["settings_file"] == str(env.store.dir / "settings.json")
    assert s["defaults"]["deadzone"] == 0.3 and s["overrides"] == {}
    assert s["serial"]["mode"] == "sim"


def test_changing_defaults_persists_and_reloads_the_active_profile(env):
    r = env.http.put("/api/settings", json={"defaults": {"deadzone": 0.4, "deactivate_at": 0.3}})
    assert r.status_code == 200 and r.json()["defaults"]["deadzone"] == 0.4
    assert env.store.load_settings()["defaults"] == {"deadzone": 0.4, "deactivate_at": 0.3}
    assert env.host.engine.profile.lookup(1, "joystick", 0).deadzone == 0.4    # re-parsed
    env.do("add 1 joystick", "joy 1 0.35 0")
    assert env.held() == []                                 # 0.35 is inside the new 0.4 deadzone


@pytest.mark.parametrize("body, path", [
    ({"defaults": {"deactivate_at": 0.5}}, "defaults.deactivate_at"),
    ({"defaults": {"deadzone": "big"}}, "defaults.deadzone"),
    ({"defaults": {"nope": 1}}, "defaults.nope"),
    ({"defaults": [1]}, "defaults"),
    ({"dry_run": "yes"}, "dry_run"),
    ({"colour": "red"}, "colour"),
])
def test_bad_settings_are_rejected(env, body, path):
    r = env.http.put("/api/settings", json=body)
    assert r.status_code == 422 and r.json()["errors"][0]["path"] == path
    assert env.store.load_settings()["defaults"] == {}


def test_dry_run_can_be_switched_at_runtime_and_releases_keys_first(env):
    env.do("add 0 buttons4", "press 0 1")
    assert env.out.physically_down() == ["shift"]
    r = env.http.put("/api/settings", json={"dry_run": True})
    assert r.json()["dry_run"] is True and env.store.load_settings()["dry_run"] is True
    assert env.out.physically_down() == []                 # released on the OLD output
    assert env.http.get("/api/state").json()["dry_run"] is True


# ---- panic / serial in sim mode -------------------------------------------------------------

def test_panic(env):
    env.do("add 0 buttons4", "press 0 1")
    with env.ws() as ws:
        recv(ws)                                           # snapshot
        assert env.http.post("/api/panic").json() == {"panic": True}
        seen = recv_until(ws, lambda m: m["type"] == "panic")
    assert env.held() == []
    assert {"type": "keys_held", "keys": []} in [{k: m[k] for k in ("type", "keys")} for m in seen
                                                 if m["type"] == "keys_held"]


def test_serial_endpoints_are_refused_in_sim_mode(env):
    assert env.http.post("/api/serial/connect", json={"port": "COM3"}).status_code == 409
    assert env.http.post("/api/serial/disconnect").status_code == 409
    assert isinstance(env.http.get("/api/serial/ports").json(), list)


# ---- WebSocket -------------------------------------------------------------------------------------

def test_ws_sends_a_snapshot_then_live_events(env):
    env.do("add 0 buttons4")
    with env.ws() as ws:
        snap = recv(ws)
        assert snap["type"] == "snapshot" and snap["grid"]["nodes"]["0"]["node"] == "buttons4"
        env.do("add 1 joystick")
        added = recv_until(ws, lambda m: m["type"] == "node_added")[-1]
        assert added["slot"] == 1 and added["node"] == "joystick" and added["seq"] > snap["seq"]
        env.do("press 0 1")
        seen = recv_until(ws, lambda m: m["type"] == "keys_held")
        assert changes(seen) == [{"slot": 0, "control": 1, "value": 1}]
        assert any(m["type"] == "action" and m["slot"] == 0 and m["control"] == 1 for m in seen)
        env.do("remove 0")
        seen = recv_until(ws, lambda m: m["type"] == "node_removed")
        assert seen[-1]["slot"] == 0


def test_a_tap_shorter_than_one_frame_still_reaches_the_gui_as_two_events(env):
    env.do("add 0 buttons4", "add 1 joystick", "add 2 switch")
    with env.ws() as ws:
        recv(ws)
        # An analog move, then a press+release and on+off within the same
        # flush interval (no wait at all between them).
        env.do("joy 1 0.5 0", "press 0 0", "release 0 0", "switch 2 on", "switch 2 off")
        seen = recv_until(ws, lambda m: m["type"] == "values" and m["changes"][-1]["slot"] == 2
                          and m["changes"][-1]["value"] == 0)
    assert changes(seen) == [
        {"slot": 1, "control": 0, "value": 0.5},           # analog flushed first (order kept)
        {"slot": 0, "control": 0, "value": 1},
        {"slot": 0, "control": 0, "value": 0},
        {"slot": 2, "control": 0, "value": 1},
        {"slot": 2, "control": 0, "value": 0},
    ]
    assert all(len(m["changes"]) == 1 for m in seen if m["type"] == "values")   # never merged


def test_an_analog_flood_is_coalesced_but_the_latest_value_always_arrives(env):
    env.do("add 1 joystick", "add 3 ultrasonic")
    with env.ws() as ws:
        recv(ws)
        env.do("joy sweep 1 0 0 1 -1 1", "dist sweep 3 300 5 1")     # hundreds of grid lines, instantly
        lines = len([l for l in env.host.log.lines("grid → pc") if '"input"' in l])
        seen = recv_until(ws, lambda m: m["type"] == "values" and
                          {"slot": 3, "control": 0, "value": 5.0} in m["changes"])
    values_msgs = [m for m in seen if m["type"] == "values"]
    assert len(values_msgs) < lines / 5                    # far fewer messages than grid lines
    last = {}
    for c in changes(seen):
        last[(c["slot"], c["control"])] = c["value"]
    assert last == {(1, 0): 1.0, (1, 1): -1.0, (3, 0): 5.0}


def test_reconnecting_client_gets_a_fresh_full_snapshot(env):
    with env.ws() as ws:
        recv(ws)
    env.do("add 0 buttons4", "press 0 1", "add 2 switch 1")
    with env.ws() as ws:
        snap = recv(ws)
    assert snap["grid"]["nodes"]["0"]["values"] == [0, 1, 0, 0]
    assert snap["grid"]["nodes"]["2"] == {"node": "switch", "values": [1]}
    assert snap["keys_held"] == ["shift"]


def test_profile_and_warning_events(env):
    with env.ws() as ws:
        recv(ws)
        other = env.http.post("/api/profiles", json={"name": "Other"}).json()["file"]
        env.http.post(f"/api/profiles/{other}/activate")
        seen = recv_until(ws, lambda m: m["type"] == "profile")
        assert seen[-1]["file"] == "other.json" and seen[-1]["reason"] == "activated"
        env.http.post("/api/profiles/default.json/activate")
        env.do("add 1 knob")                              # default maps slot 1 for a joystick
        seen = recv_until(ws, lambda m: m["type"] == "warning")
        assert "maps slot 1 for joystick, not knob" in seen[-1]["msg"]


# ---- local only ------------------------------------------------------------------------------

@pytest.mark.parametrize("headers", [{"Host": "evil.com"}, {"Origin": "http://evil.com"},
                                     {"Host": "127.0.0.1:1"}])
def test_requests_from_elsewhere_are_refused(env, headers):
    assert env.http.get("/api/state", headers=headers).status_code == 403
    assert env.http.post("/api/panic", headers=headers).status_code == 403


def test_vite_dev_origin_is_only_allowed_with_dev(env, tmp_path):
    assert env.http.get("/api/state", headers={"Origin": "http://localhost:5173"}).status_code == 403
    dev = Env(tmp_path / "dev", allow_dev_origins=True)
    try:
        assert dev.http.get("/api/state", headers={"Origin": "http://localhost:5173"}).status_code == 200
    finally:
        dev.close()


def test_changes_need_this_runs_token(env):
    bare = httpx.Client(base_url=f"http://127.0.0.1:{env.port}", timeout=5)      # no token
    try:
        assert bare.post("/api/panic").status_code == 403
        assert bare.post("/api/panic", headers={"X-Grid-Token": "wrong"}).status_code == 403
        assert bare.put("/api/settings", json={"dry_run": True}).status_code == 403
        assert bare.delete("/api/profiles/default.json").status_code == 403
        assert bare.get("/api/state").status_code == 200       # reads: the browser's same-origin rule
        token = bare.get("/api/session").json()["token"]        # what the GUI does first
        assert bare.post("/api/panic", headers={"X-Grid-Token": token}).status_code == 200
    finally:
        bare.close()
    assert env.host.dry_run is False


def test_responses_carry_security_headers(env):
    r = env.http.get("/api/session")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["cross-origin-resource-policy"] == "same-origin"
    assert "access-control-allow-origin" not in r.headers      # never any CORS


def test_cross_site_browser_requests_are_refused_even_without_origin(env):
    assert env.http.get("/api/state", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert env.http.get("/api/state", headers={"Sec-Fetch-Site": "same-site"}).status_code == 403
    assert env.http.get("/api/state", headers={"Sec-Fetch-Site": "same-origin"}).status_code == 200


@pytest.mark.parametrize("token", [None, "wrong"])
def test_websocket_needs_the_token(env, token):
    with pytest.raises(InvalidStatus):
        with env.ws(token=token):
            pass


def test_serial_connect_only_accepts_ports_this_computer_has(env, monkeypatch):
    import server.api
    monkeypatch.setattr(server.api, "list_serial_ports", lambda: [
        {"device": "/dev/cu.usbserial-0001", "likely_esp32": True}])
    started = []
    monkeypatch.setattr(env.host, "start_serial", lambda port, auto=False: started.append(port))
    env.host.mode = "serial"
    r = env.http.post("/api/serial/connect", json={"port": "/dev/disk0"})
    assert r.status_code == 422 and r.json()["errors"][0]["path"] == "port"
    assert started == []                                        # never opened
    assert env.http.post("/api/serial/connect", json={"port": "/dev/cu.usbserial-0001"}).status_code == 200
    assert started == ["/dev/cu.usbserial-0001"]
    env.host.mode = "sim"


def test_websocket_from_another_origin_is_refused(env):
    with pytest.raises(InvalidStatus):
        with env.ws(origin="http://evil.com"):
            pass


def test_placeholder_page_without_a_built_gui(env):
    r = env.http.get("/")
    assert r.status_code == 200 and "no GUI build" in r.text and "npm" not in r.text
