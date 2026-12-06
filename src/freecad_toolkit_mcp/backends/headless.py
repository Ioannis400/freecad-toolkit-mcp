"""Start `freecadcmd` as a background worker that serves the bridge."""

import json
import os
import secrets
import subprocess
import tempfile
import time
from pathlib import Path

from ..config import CORE_DIR, Config
from .client import BackendError, BridgeClient


def spawn(config: Config, wait: float = 30.0) -> tuple[BridgeClient, subprocess.Popen]:
    if not config.freecad_cmd:
        raise BackendError("freecadcmd not found; install FreeCAD or set FCTK_FREECAD_CMD")
    token = secrets.token_hex(16)
    workdir = Path(tempfile.mkdtemp(prefix="fctk-"))
    info_file = workdir / "bridge.json"
    log_file = workdir / "worker.log"
    env = dict(os.environ, FCTK_TOKEN=token, FCTK_INFO=str(info_file), FCTK_CORE_DIR=str(CORE_DIR))
    with open(log_file, "w") as log:
        process = subprocess.Popen(
            [config.freecad_cmd, str(CORE_DIR / "worker.py")],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise BackendError(f"freecadcmd exited early:\n{_tail(log_file)}")
        if info_file.exists():
            try:
                info = json.loads(info_file.read_text())
            except ValueError:
                info = None
            if info:
                return BridgeClient(info["port"], token, config.timeout, mode="headless"), process
        time.sleep(0.05)
    process.kill()
    raise BackendError(f"freecadcmd did not start its bridge in time:\n{_tail(log_file)}")


def _tail(path: Path, lines: int = 20) -> str:
    try:
        return "\n".join(path.read_text(errors="replace").splitlines()[-lines:])
    except OSError:
        return "(no log)"
