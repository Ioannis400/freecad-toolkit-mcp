"""Script run by `freecadcmd` for headless mode. Loads core/ as `fctk_core` and serves."""

import importlib.util
import os
import sys

core_dir = os.environ.get("FCTK_CORE_DIR") or os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    "fctk_core", os.path.join(core_dir, "__init__.py"), submodule_search_locations=[core_dir]
)
module = importlib.util.module_from_spec(spec)
sys.modules["fctk_core"] = module
spec.loader.exec_module(module)

from fctk_core import bridge  # noqa: E402

bridge.run_headless()
