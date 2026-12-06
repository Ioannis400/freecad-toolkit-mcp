"""Owns the connection to FreeCAD and picks GUI or headless."""

import atexit

from . import __version__
from .backends import gui, headless
from .backends.client import BackendError, BridgeClient
from .config import Config


class Session:
    def __init__(self, config: Config | None = None):
        self.config = config or Config()
        self._client: BridgeClient | None = None
        self._worker = None
        atexit.register(self.close)

    def connect(self, mode: str | None = None) -> BridgeClient:
        """(Re)connect. mode: auto, gui or headless."""
        mode = mode or self.config.mode
        self.close()
        client = gui.discover(self.config) if mode in ("auto", "gui") else None
        if client is None and mode == "gui":
            raise BackendError("no FreeCAD window with a running bridge; call gui_launch")
        if client is None:
            client, self._worker = headless.spawn(self.config)
        self._client = client
        return client

    def client(self) -> BridgeClient:
        return self._client or self.connect()

    def call(self, name: str, kwargs: dict) -> dict:
        try:
            return self.client().call(name, kwargs)
        except BackendError:
            self.close()  # next call reconnects
            raise

    def launch_gui(self, path: str | None = None) -> BridgeClient:
        self.close()
        self._client = gui.launch(self.config, path)
        return self._client

    def status(self) -> dict:
        info = self.client().ping()
        info.update(mode=self._client.mode, server_version=__version__)
        if info["core_version"] != __version__:
            info["warning"] = (
                "addon is a different version than the server; "
                "run: freecad-toolkit-mcp install-addon"
            )
        return info

    def close(self) -> None:
        if self._worker is not None:
            if self._client:
                self._client.shutdown()
            try:
                self._worker.wait(timeout=3)
            except Exception:
                self._worker.kill()
            self._worker = None
        self._client = None
