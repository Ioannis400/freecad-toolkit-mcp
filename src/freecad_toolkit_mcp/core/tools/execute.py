"""Escape hatch: run arbitrary Python inside FreeCAD."""

import contextlib
import io

from .. import fc
from ..registry import tool


@tool("execute")
def run_python(code: str) -> dict:
    """Run Python code inside FreeCAD. Use only when no dedicated tool fits.

    Available names: App (FreeCAD), Part, Sketcher, Gui (None when headless) and
    doc (the active document). Assign to `result` to return a value; printed output
    is captured. The call is one undo step and is rolled back if it leaves the model
    in an error state.
    """
    namespace = {
        "App": fc.App,
        "FreeCAD": fc.App,
        "Part": fc.Part,
        "Sketcher": fc.Sketcher,
        "Gui": fc.gui(),
        "doc": fc.App.ActiveDocument,
        "result": None,
    }
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        exec(compile(code, "<run_python>", "exec"), namespace)  # noqa: S102
    return {"result": namespace.get("result"), "stdout": output.getvalue()[-4000:]}
