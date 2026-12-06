"""Configuration from environment variables. All optional."""

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

CORE_DIR = Path(__file__).parent / "core"
ADDON_DIR = Path(__file__).parent / "addon"
ADDON_NAME = "FreecadToolkitMCP"
GUI_INFO_FILE = Path.home() / ".config" / "freecad-toolkit-mcp" / "bridge.json"


def _find(env_var: str, *candidates: str) -> str | None:
    override = os.environ.get(env_var)
    if override:
        return override
    for name in candidates:
        found = shutil.which(name)
        if found:
            return found
    return None


@dataclass
class Config:
    # auto: use an open FreeCAD window if its bridge answers, otherwise start headless
    mode: str = field(default_factory=lambda: os.environ.get("FCTK_MODE", "auto"))
    # comma-separated tool groups to expose; empty means all
    toolsets: tuple[str, ...] = field(
        default_factory=lambda: tuple(
            t.strip() for t in os.environ.get("FCTK_TOOLSETS", "").split(",") if t.strip()
        )
    )
    timeout: float = field(default_factory=lambda: float(os.environ.get("FCTK_TIMEOUT", "300")))
    freecad_cmd: str | None = field(
        default_factory=lambda: _find("FCTK_FREECAD_CMD", "freecadcmd", "FreeCADCmd")
    )
    freecad_gui: str | None = field(
        default_factory=lambda: _find("FCTK_FREECAD_GUI", "freecad", "FreeCAD")
    )
