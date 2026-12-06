"""View tools (need the FreeCAD window): screenshots, camera, visibility."""

import os
import tempfile

from .. import fc
from ..registry import tool
from ..util import ToolError, get_doc, get_obj

# Camera orientations as quaternions.
_H = 0.7071067811865476
_VIEWS = {
    "isometric": (0.424708, 0.17592, 0.339851, 0.820473),
    "front": (_H, 0, 0, _H),
    "rear": (0, _H, _H, 0),
    "top": (0, 0, 0, 1),
    "bottom": (1, 0, 0, 0),
    "left": (0.5, -0.5, -0.5, 0.5),
    "right": (0.5, 0.5, 0.5, 0.5),
}


def _active_view(doc):
    d = get_doc(doc)
    gui_doc = fc.gui().getDocument(d.Name)
    view = gui_doc.ActiveView
    if view is None or not hasattr(view, "saveImage"):
        raise ToolError("no 3D view open for this document")
    return view


def _orient(view, name, fit=False):
    """Turn the camera at once. FreeCAD animates camera moves by default, and a picture
    taken right afterwards would show the camera half way, so animation is paused."""
    quaternion = _VIEWS.get(name.lower()) if name else None
    if name and quaternion is None:
        raise ToolError(f"view must be one of {sorted(_VIEWS)}")
    params = fc.App.ParamGet("User parameter:BaseApp/Preferences/View")
    animated = params.GetBool("UseNavigationAnimations", True)
    params.SetBool("UseNavigationAnimations", False)
    try:
        if quaternion:
            view.setCameraOrientation(fc.App.Rotation(*quaternion))
        if fit:
            view.fitAll()
    finally:
        params.SetBool("UseNavigationAnimations", animated)


@tool("view", mutates=False, gui_only=True)
def screenshot(
    view: str | None = "isometric",
    fit: bool = True,
    width: int = 1000,
    height: int = 750,
    doc: str | None = None,
) -> dict:
    """Take a picture of the 3D view and return it. Use it to verify shapes visually.

    view: isometric, front, rear, top, bottom, left, right; null keeps the user's camera.
    fit:  zoom so everything is visible.
    Images cost many tokens: prefer check and get_tree for facts, screenshot for looks.
    """
    active = _active_view(doc)
    _orient(active, view, fit)
    handle, path = tempfile.mkstemp(prefix="fctk-", suffix=".png")
    os.close(handle)
    active.saveImage(path, int(width), int(height), "White")
    return {"view": view, "width": width, "height": height, "_image": path}


@tool("view", mutates=False, gui_only=True)
def view_set(view: str = "isometric", fit: bool = True, doc: str | None = None) -> dict:
    """Point the camera so the user sees what you are working on."""
    active = _active_view(doc)
    _orient(active, view, fit)
    return {"view": view}


@tool("view", mutates=False, gui_only=True)
def view_show(objects: list[str], visible: bool = True, doc: str | None = None) -> dict:
    """Show or hide objects in the 3D view (e.g. hide a body to look at another)."""
    names = []
    for name in objects:
        obj = get_obj(name, doc)
        obj.Visibility = visible
        names.append(obj.Name)
    return {"objects": names, "visible": visible}
