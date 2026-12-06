"""XML-RPC client for the bridge running inside FreeCAD."""

import json
import xmlrpc.client


class BackendError(Exception):
    """FreeCAD could not be reached or stopped answering."""


class _TimeoutTransport(xmlrpc.client.Transport):
    def __init__(self, timeout: float):
        super().__init__()
        self._timeout = timeout

    def make_connection(self, host):
        connection = super().make_connection(host)
        connection.timeout = self._timeout
        return connection


class BridgeClient:
    def __init__(self, port: int, token: str, timeout: float, mode: str):
        self.port = port
        self.mode = mode  # "gui" or "headless"
        self._token = token
        self._proxy = xmlrpc.client.ServerProxy(
            f"http://127.0.0.1:{port}", transport=_TimeoutTransport(timeout), allow_none=True
        )

    def _rpc(self, method: str, *args):
        try:
            return getattr(self._proxy, method)(self._token, *args)
        except (OSError, xmlrpc.client.Error) as exc:
            raise BackendError(f"FreeCAD bridge ({self.mode}) failed: {exc}") from exc

    def ping(self) -> dict:
        return json.loads(self._rpc("ping"))

    def call(self, name: str, kwargs: dict) -> dict:
        return json.loads(self._rpc("call", name, json.dumps(kwargs)))

    def shutdown(self) -> None:
        try:
            self._rpc("shutdown")
        except BackendError:
            pass
