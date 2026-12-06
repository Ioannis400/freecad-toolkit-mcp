"""Connect to a FreeCAD window whose addon bridge is running, or launch one."""

import json
import subprocess
import time

from ..config import GUI_INFO_FILE, Config
from .client import BackendError, BridgeClient


def discover(config: Config) -> BridgeClient | None:
    """Return a client if an open FreeCAD answers, else None."""
    try:
        info = json.loads(GUI_INFO_FILE.read_text())
    except (OSError, ValueError):
        return None
    client = BridgeClient(info["port"], info["token"], config.timeout, mode="gui")
    try:
        client.ping()
    except BackendError:
        return None
    return client


def launch(config: Config, path: str | None = None, wait: float = 60.0) -> BridgeClient:
    """Start the FreeCAD GUI (optionally with a file) and wait for its bridge."""
    existing = discover(config)
    if existing:
        return existing
    if not config.freecad_gui:
        raise BackendError("FreeCAD GUI executable not found; set FCTK_FREECAD_GUI")
    command = [config.freecad_gui] + ([path] if path else [])
    subprocess.Popen(
        command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True
    )
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        client = discover(config)
        if client:
            return client
        time.sleep(0.5)
    raise BackendError(
        "FreeCAD started but its bridge did not answer. "
        "Is the addon installed? Run: freecad-toolkit-mcp install-addon"
    )
