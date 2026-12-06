"""XML-RPC bridge between the MCP server and FreeCAD.

One protocol, two hosts:
- headless: `freecadcmd worker.py` serves requests on its main thread
- GUI:      the addon serves on a thread and hands each call to the Qt main thread

Listens on 127.0.0.1 only and requires a random token for every call.
"""

import atexit
import hmac
import json
import os
import secrets
import threading
from pathlib import Path
from xmlrpc.server import SimpleXMLRPCServer

from . import CORE_VERSION, fc, runner

GUI_INFO_FILE = Path.home() / ".config" / "freecad-toolkit-mcp" / "bridge.json"


class Bridge:
    """The RPC surface. Every method takes the token first and returns a JSON string."""

    def __init__(self, token, dispatch):
        self._token = token
        self._on_main = dispatch  # runs a callable on the thread FreeCAD needs
        # (not named _dispatch: xmlrpc treats that name as a custom request handler)
        self.server = None

    def _check(self, token):
        if not hmac.compare_digest(str(token), self._token):
            raise PermissionError("invalid bridge token")

    def ping(self, token):
        self._check(token)
        return json.dumps(
            {
                "core_version": CORE_VERSION,
                "freecad": ".".join(fc.App.Version()[:3]),
                "gui": bool(fc.App.GuiUp),
                "pid": os.getpid(),
            }
        )

    def call(self, token, name, kwargs_json):
        self._check(token)
        kwargs = json.loads(kwargs_json)
        return json.dumps(self._on_main(lambda: runner.call(name, kwargs)))

    def shutdown(self, token):
        self._check(token)
        threading.Thread(target=self.server.shutdown, daemon=True).start()
        return "bye"


def _make_server(bridge, port=0):
    server = SimpleXMLRPCServer(("127.0.0.1", port), logRequests=False, allow_none=True)
    server.register_instance(bridge)
    bridge.server = server
    return server


def _write_info(path, port, token):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"port": port, "token": token, "pid": os.getpid()}))
    path.chmod(0o600)


def run_headless():
    """Entry point for the freecadcmd worker. Blocks until shutdown or parent exit."""
    token = os.environ["FCTK_TOKEN"]
    bridge = Bridge(token, dispatch=lambda fn: fn())
    server = _make_server(bridge)
    _write_info(os.environ["FCTK_INFO"], server.server_address[1], token)
    _exit_with_parent(server)
    server.serve_forever()


def _exit_with_parent(server):
    parent = os.getppid()

    def watch():
        import time

        while os.getppid() == parent:
            time.sleep(1.0)
        os._exit(0)

    threading.Thread(target=watch, daemon=True).start()


_gui_state = {}


def start_gui():
    """Start the bridge inside a running FreeCAD GUI. Safe to call twice."""
    if _gui_state:
        return _gui_state["port"]
    from .gui_dispatch import Dispatcher

    dispatcher = Dispatcher()
    token = secrets.token_hex(16)
    bridge = Bridge(token, dispatch=dispatcher.run)
    server = _make_server(bridge)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True, name="fctk-bridge").start()
    _write_info(GUI_INFO_FILE, port, token)
    atexit.register(lambda: GUI_INFO_FILE.unlink(missing_ok=True))
    _gui_state.update(port=port, server=server, dispatcher=dispatcher)
    fc.App.Console.PrintMessage(f"freecad-toolkit-mcp bridge listening on 127.0.0.1:{port}\n")
    return port
