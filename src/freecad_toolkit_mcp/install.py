"""Install the addon into FreeCAD's user Mod directory.

The Mod path differs per FreeCAD version (1.1 uses a versioned folder),
so we ask FreeCAD itself instead of guessing.
"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .backends.client import BackendError
from .config import ADDON_DIR, ADDON_NAME, CORE_DIR, Config

_PROBE = """import FreeCAD, os
open(os.environ['FCTK_OUT'], 'w').write(FreeCAD.getUserAppDataDir())
"""


def user_mod_dir(config: Config) -> Path:
    if not config.freecad_cmd:
        raise BackendError("freecadcmd not found; install FreeCAD or set FCTK_FREECAD_CMD")
    with tempfile.TemporaryDirectory() as tmp:
        script, out = Path(tmp) / "probe.py", Path(tmp) / "out.txt"
        script.write_text(_PROBE)
        subprocess.run(
            [config.freecad_cmd, str(script)],
            env={**os.environ, "FCTK_OUT": str(out)},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=60,
            check=False,
        )
        if not out.exists():
            raise BackendError("could not ask FreeCAD for its user data directory")
        return Path(out.read_text().strip()) / "Mod"


def _remove(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def install_addon(config: Config, link: bool = False) -> Path:
    """Copy (or symlink) the addon plus the core package. Returns the addon folder."""
    target = user_mod_dir(config) / ADDON_NAME
    _remove(target)
    target.mkdir(parents=True)
    for source in ADDON_DIR.iterdir():
        if source.name == "__pycache__":
            continue
        _place(source, target / source.name, link)
    _place(CORE_DIR, target / "fctk_core", link)
    return target


def _place(source: Path, destination: Path, link: bool) -> None:
    if link:
        destination.symlink_to(source.resolve(), target_is_directory=source.is_dir())
    elif source.is_dir():
        shutil.copytree(source, destination, ignore=shutil.ignore_patterns("__pycache__"))
    else:
        shutil.copy2(source, destination)


def uninstall_addon(config: Config) -> Path | None:
    target = user_mod_dir(config) / ADDON_NAME
    if not (target.exists() or target.is_symlink()):
        return None
    _remove(target)
    return target
