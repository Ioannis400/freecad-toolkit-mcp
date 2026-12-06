"""Session tools: what FreeCAD are we talking to."""

import os

from .. import CORE_VERSION, fc
from ..registry import tool
from ..util import list_doc_names


@tool("session", mutates=False)
def session_status() -> dict:
    """Report the FreeCAD process the tools run in.

    Returns mode ("gui" = live in the open window, "headless" = background process),
    FreeCAD version, open documents and the active document. Call this first when unsure
    whether the user can see your changes.
    """
    active = fc.App.ActiveDocument
    return {
        "mode": "gui" if fc.App.GuiUp else "headless",
        "freecad": ".".join(fc.App.Version()[:3]),
        "core_version": CORE_VERSION,
        "pid": os.getpid(),
        "documents": list_doc_names(),
        "active_document": active.Name if active else None,
    }
