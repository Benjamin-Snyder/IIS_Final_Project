"""The local HTTP + WebSocket API for the GUI (FastAPI).

create_app(host, store, port) returns the ASGI app. It knows nothing about
the GUI's files: the launcher (app/ at the repo root) passes `static_dir`
if it wants the built GUI served too, so node-engine never depends on gui/.

Every request that changes engine state goes through host.acall(), which runs
it on the engine thread (see server/host.py). File work (the profile store)
runs on the asyncio thread; it never touches engine state.

LOCAL ONLY: the server binds to 127.0.0.1, and LocalOnly below also rejects
any request whose Host isn't 127.0.0.1/localhost or whose Origin isn't the
app itself (or the Vite dev server). Without that, any website open in your
browser could call this API, e.g. to save a profile that types text.

Errors:
    422 {"errors": [{"path": "mappings[2].action.keys", "message": "..."}]}
        a profile or setting that doesn't validate (nothing was saved)
    400 / 404 / 409 {"error": "..."}  bad name, no such profile, not allowed now
"""

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.websockets import WebSocketDisconnect

from engine.defaults import Defaults, with_overrides
from engine.profile import ProfileError, parse_profile
from engine.serial_source import list_serial_ports
from server.catalog_api import build_catalog
from server.store import StoreError

DEV_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")   # Vite dev server


def _errors(items, prefix=""):
    return JSONResponse({"errors": [{"path": f"{prefix}{p}", "message": m} for p, m in items]}, status_code=422)


def _error(message, status):
    return JSONResponse({"error": message}, status_code=status)


class LocalOnly:
    """ASGI middleware: refuse anything not from this machine's own app.
    Covers HTTP and WebSocket (a plain FastAPI middleware would miss WS)."""

    def __init__(self, app, port):
        self.app = app
        self.hosts = {f"127.0.0.1:{port}", f"localhost:{port}", "127.0.0.1", "localhost"}
        self.origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}", *DEV_ORIGINS}

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            headers = dict(scope.get("headers") or [])
            host = headers.get(b"host", b"").decode("latin-1")
            origin = headers.get(b"origin")
            if host not in self.hosts or (origin is not None and origin.decode("latin-1") not in self.origins):
                if scope["type"] == "http":
                    await JSONResponse({"error": "forbidden: local app only"}, status_code=403)(scope, receive, send)
                else:
                    await receive()                                   # websocket.connect
                    await send({"type": "websocket.close", "code": 1008})
                return
        await self.app(scope, receive, send)


def create_app(host, store, port=8737, static_dir=None):
    @asynccontextmanager
    async def lifespan(app):
        host.bus.attach(asyncio.get_running_loop())
        yield
        host.bus.attach(None)

    app = FastAPI(title="Modular Grid engine", lifespan=lifespan, docs_url="/api/docs", redoc_url=None,
                  openapi_url="/api/openapi.json")

    def parse(data, file):
        return parse_profile(data, file, host.defaults)

    async def body_json(request):
        try:
            return json.loads(await request.body() or b"null"), None
        except ValueError as e:
            return None, _errors([("(json)", f"not valid JSON ({e})")])

    def settings_payload():
        s = store.load_settings()
        return {
            "defaults": host.defaults.to_dict(),
            "builtin_defaults": Defaults().to_dict(),
            "overrides": s.get("defaults") or {},
            "dry_run": host.dry_run,
            "serial": {"mode": host.mode, **(host.serial.describe() if host.serial else {"port": None, "auto": False})},
            "profiles_dir": str(store.dir),
            "settings_file": str(store.settings_path),
        }

    # ---- state / catalog / settings ------------------------------------------

    @app.get("/api/state")
    async def get_state():
        return await host.acall(host.snapshot)

    @app.get("/api/catalog")
    async def get_catalog():
        return build_catalog(host.defaults)

    @app.get("/api/settings")
    async def get_settings():
        return settings_payload()

    @app.put("/api/settings")
    async def put_settings(request: Request):
        body, err = await body_json(request)
        if err:
            return err
        if not isinstance(body, dict):
            return _errors([("(body)", "must be an object")])
        unknown = set(body) - {"defaults", "dry_run"}
        if unknown:
            return _errors([(k, "unknown setting (allowed: defaults, dry_run)") for k in sorted(unknown)])
        if "defaults" in body:
            if not isinstance(body["defaults"], dict):
                return _errors([("defaults", "must be an object of setting: number")])
            overrides = {**(store.load_settings().get("defaults") or {}), **body["defaults"]}
            new_defaults, problems = with_overrides(Defaults(), overrides)
            if problems:
                return _errors(problems)
            try:
                profile = parse_profile(store.read(host.profile_file), host.profile_file, new_defaults)
            except ProfileError as e:
                # A profile with errors is never activated, so the defaults aren't either.
                return _errors(e.items, prefix=f"active profile {host.profile_file}: ")
            await host.acall(host.set_defaults, new_defaults, profile)
            store.update_settings(defaults=overrides)
        if "dry_run" in body:
            if not isinstance(body["dry_run"], bool):
                return _errors([("dry_run", "must be true or false")])
            try:
                await host.acall(host.set_dry_run, body["dry_run"])
            except Exception as e:                       # noqa: BLE001 - e.g. pynput missing
                return _errors([("dry_run", f"can't switch output: {e}")])
            store.update_settings(dry_run=body["dry_run"])
        return settings_payload()

    # ---- profiles ---------------------------------------------------------------

    @app.get("/api/profiles")
    async def list_profiles():
        out = []
        for file in store.files():
            entry = {"file": file, "active": file == host.profile_file, "name": file[:-5], "valid": True,
                     "error_count": 0}
            try:
                data = store.read(file)
                entry["name"] = data.get("name", entry["name"]) if isinstance(data, dict) else entry["name"]
                parse(data, file)
            except (ProfileError, StoreError) as e:
                entry["valid"] = False
                entry["error_count"] = len(getattr(e, "items", [])) or 1
            out.append(entry)
        return out

    @app.get("/api/profiles/{file}")
    async def get_profile(file: str):
        data = store.read(file)
        try:
            parse(data, file)
            errors = []
        except ProfileError as e:
            errors = [{"path": p, "message": m} for p, m in e.items]
        return {"file": file, "active": file == host.profile_file, "data": data, "errors": errors}

    @app.put("/api/profiles/{file}")
    async def save_profile(file: str, request: Request):
        """Save. Invalid -> 422 and NOTHING is written (the file on disk is
        always the last valid version). Saving the active profile hot-reloads
        it safely (every key released, nothing fires)."""
        store.path(file)                                 # checks the name; must exist (create = POST)
        data, err = await body_json(request)
        if err:
            return err
        try:
            profile = parse(data, file)
        except ProfileError as e:
            return _errors(e.items)
        store.write(file, data)
        reloaded = file == host.profile_file
        if reloaded:
            await host.acall(host.activate, profile, file, "reloaded")
        return {"file": file, "saved": True, "reloaded": reloaded}

    @app.post("/api/profiles", status_code=201)
    async def create_profile(request: Request):
        body, err = await body_json(request)
        if err:
            return err
        if not isinstance(body, dict) or not isinstance(body.get("name"), str) or not body["name"].strip():
            return _errors([("name", "must be a non-empty string")])
        data = body.get("data")
        if data is not None:                              # import
            try:
                parse({**data, "name": body["name"]} if isinstance(data, dict) else data, "(import)")
            except ProfileError as e:
                return _errors(e.items)
        file = store.create(body["name"].strip(), data)
        return JSONResponse({"file": file}, status_code=201)

    @app.post("/api/profiles/validate")
    async def validate_profile(request: Request):
        data, err = await body_json(request)
        if err:
            return err
        try:
            parse(data, "(draft)")
            return {"errors": []}
        except ProfileError as e:
            return {"errors": [{"path": p, "message": m} for p, m in e.items]}

    @app.post("/api/profiles/{file}/rename")
    async def rename_profile(file: str, request: Request):
        body, err = await body_json(request)
        if err:
            return err
        name = body.get("name") if isinstance(body, dict) else None
        if not isinstance(name, str) or not name.strip():
            return _errors([("name", "must be a non-empty string")])
        new_file = store.rename(file, name.strip())
        if file == host.profile_file:
            await host.acall(host.rename_active, new_file, name.strip())
            store.update_settings(active_profile=new_file)
        return {"file": new_file}

    @app.post("/api/profiles/{file}/duplicate", status_code=201)
    async def duplicate_profile(file: str, request: Request):
        body, err = await body_json(request)
        if err:
            return err
        name = body.get("name") if isinstance(body, dict) else None
        if not isinstance(name, str) or not name.strip():
            return _errors([("name", "must be a non-empty string")])
        return JSONResponse({"file": store.duplicate(file, name.strip())}, status_code=201)

    @app.delete("/api/profiles/{file}")
    async def delete_profile(file: str):
        store.path(file)
        if file == host.profile_file:
            return _error("that's the active profile; switch to another one first", 409)
        store.delete(file)
        return {"deleted": file}

    @app.post("/api/profiles/{file}/activate")
    async def activate_profile(file: str):
        try:
            profile = parse(store.read(file), file)
        except ProfileError as e:
            return _errors(e.items)                       # never activated
        await host.acall(host.activate, profile, file, "activated")
        store.update_settings(active_profile=file)
        return {"file": file, "active": True}

    # ---- serial / panic ----------------------------------------------------------

    @app.get("/api/serial/ports")
    async def serial_ports():
        try:
            return await asyncio.to_thread(list_serial_ports)
        except Exception as e:                            # noqa: BLE001
            return _error(f"can't list serial ports: {e}", 500)

    @app.post("/api/serial/connect")
    async def serial_connect(request: Request):
        if host.mode == "sim":
            return _error("running with --sim: the simulator is the grid", 409)
        body, err = await body_json(request)
        if err:
            return err
        port = body.get("port") if isinstance(body, dict) else None
        if not isinstance(port, str) or not port:
            return _errors([("port", "must be a port name, e.g. /dev/cu.usbserial-0001 or COM3")])
        await asyncio.to_thread(host.start_serial, port, False)   # blocks briefly (thread joins)
        store.update_settings(serial_port=port)
        return {"port": port}

    @app.post("/api/serial/disconnect")
    async def serial_disconnect():
        if host.mode == "sim":
            return _error("running with --sim: the simulator is the grid", 409)
        await asyncio.to_thread(host.stop_serial, "disconnected from the GUI")
        store.update_settings(serial_port=None)
        return {"disconnected": True}

    @app.post("/api/panic")
    async def panic():
        await host.acall(host.panic)
        return {"panic": True}

    # ---- the live stream ---------------------------------------------------------

    @app.websocket("/ws")
    async def stream(ws: WebSocket):
        """Snapshot first, then events. Subscribing BEFORE taking the snapshot
        (and dropping what the snapshot already includes) means nothing is
        missed and nothing is applied twice; see server/events.py."""
        await ws.accept()
        sub = host.bus.subscribe(asyncio.get_running_loop())
        try:
            snap = await host.acall(host.snapshot)
            await ws.send_json(snap)
            sub.go_live(snap["seq"])

            async def send_events():
                while True:
                    msg = await sub.queue.get()
                    if sub.overflowed:
                        await ws.close(code=1013)        # too far behind: reconnect + resync
                        return
                    await ws.send_json(msg)

            async def watch_client():
                while True:                              # also notices the client leaving
                    await ws.receive_text()

            tasks = [asyncio.create_task(send_events()), asyncio.create_task(watch_client())]
            done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for t in pending:
                t.cancel()
            for t in done:
                if t.exception() and not isinstance(t.exception(), WebSocketDisconnect):
                    raise t.exception()
        except WebSocketDisconnect:
            pass
        finally:
            host.bus.unsubscribe(sub)

    @app.exception_handler(StoreError)
    async def store_error(request, exc):
        return _error(str(exc), exc.status)

    # ---- the built GUI (optional) ----------------------------------------------------

    index = Path(static_dir) / "index.html" if static_dir else None
    if index is not None and index.exists():
        from fastapi.staticfiles import StaticFiles
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="gui")
    else:
        @app.get("/", response_class=HTMLResponse)
        async def no_gui():
            return _PLACEHOLDER

    return LocalOnly(app, port)


_PLACEHOLDER = """<!doctype html><meta charset="utf-8"><title>Modular Grid</title>
<style>body{font:15px system-ui;margin:3rem;max-width:40rem;color:#ddd;background:#16171a}
code{background:#2a2c31;padding:.1em .3em;border-radius:4px}a{color:#7aa2ff}</style>
<h1>Modular Grid engine is running</h1>
<p>The GUI hasn't been built yet. The engine and its API are working:</p>
<ul><li><a href="/api/state">/api/state</a> (current grid)</li>
<li><a href="/api/catalog">/api/catalog</a></li><li><a href="/api/docs">/api/docs</a> (every endpoint)</li></ul>
<p>Build the GUI with <code>cd gui && npm install && npm run build</code>.</p>"""
