"""View tools for appearance and inspection (need the FreeCAD window): colors,
transparency, zoom, section cuts and multi-view pictures."""

import os
import tempfile

from .. import fc
from ..registry import tool
from ..util import ToolError, get_doc, get_obj, shape_of
from .view import _active_view, _orient

_COLORS = {
    "red": "#d62728", "green": "#2ca02c", "blue": "#1f77b4", "orange": "#ff7f0e",
    "yellow": "#f2c80f", "purple": "#9467bd", "black": "#202020", "white": "#f5f5f5",
    "grey": "#8c8c8c", "gray": "#8c8c8c", "brown": "#8c564b", "pink": "#e377c2",
    "cyan": "#17becf",
}  # fmt: skip
_NORMALS = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}


def _rgb(color):
    code = _COLORS.get(color.lower(), color)
    if not (code.startswith("#") and len(code) == 7):
        raise ToolError(f"color must be '#rrggbb' or one of {sorted(_COLORS)}")
    try:
        return tuple(int(code[i : i + 2], 16) / 255 for i in (1, 3, 5))
    except ValueError as exc:
        raise ToolError(f"{color!r} is not a valid hex color") from exc


@tool("view", mutates=False, gui_only=True)
def view_color(
    objects: list[str],
    color: str | None = None,
    transparency: int | None = None,
    doc: str | None = None,
) -> dict:
    """Set the display color and/or transparency of objects.

    color: "#rrggbb" or a name (red, green, blue, orange, yellow, purple, grey, ...).
    transparency: 0 (solid) to 100 (invisible); around 60 lets you see inside a housing.
    Display only: it does not change the printed part, but colors survive in the file
    and help the user tell parts apart.
    """
    if color is None and transparency is None:
        raise ToolError("give a color, a transparency, or both")
    if transparency is not None and not 0 <= transparency <= 100:
        raise ToolError("transparency must be between 0 and 100")
    names = []
    for name in objects:
        view = get_obj(name, doc).ViewObject
        if color is not None:
            view.ShapeColor = _rgb(color)
        if transparency is not None:
            view.Transparency = int(transparency)
        names.append(view.Object.Name)
    return {"objects": names, "color": color, "transparency": transparency}


@tool("view", mutates=False, gui_only=True)
def view_zoom(objects: list[str], view: str | None = None, doc: str | None = None) -> dict:
    """Zoom the camera onto specific objects so the user sees the detail in question.

    view: optionally also turn the camera (isometric, front, top, ...).
    """
    gui = fc.gui()
    active = _active_view(doc)
    targets = [get_obj(n, doc) for n in objects]
    if not targets:
        raise ToolError("pass at least one object")
    _orient(active, view)
    gui.Selection.clearSelection()
    for target in targets:
        gui.Selection.addSelection(target)
    gui.SendMsgToActiveView("ViewSelection")
    gui.Selection.clearSelection()
    return {"objects": [t.Name for t in targets], "view": view}


@tool("view", mutates=False, gui_only=True)
def view_section(
    axis: str | None = "x",
    at: float | None = None,
    flip: bool = False,
    doc: str | None = None,
) -> dict:
    """Cut the 3D view open with a clipping plane to look inside (the model is unchanged).

    axis: "x", "y" or "z" = the plane's normal; null switches the section off again.
    at:   position along that axis; default is the middle of the model.
    flip: false keeps the half on the positive side of the plane, true the other half.
    Look at the cut from the removed side: axis "y" -> screenshot view "front",
    axis "x" -> "left", axis "z" -> "bottom"; with flip=true use "rear", "right", "top".
    Take a screenshot afterwards to inspect wall thickness, pockets and inner features.
    Always switch it off when done (axis=null), otherwise the user sees half a model.
    """
    active = _active_view(doc)
    if axis is None:
        active.toggleClippingPlane(0)
        return {"section": False}
    if axis not in _NORMALS:
        raise ToolError('axis must be "x", "y", "z" or null')
    d = get_doc(doc)
    if at is None:
        boxes = [o.Shape.BoundBox for o in d.Objects if o.TypeId == "PartDesign::Body"]
        boxes = boxes or [shape_of(o).BoundBox for o in d.Objects if hasattr(o, "Shape")]
        if not boxes:
            raise ToolError("nothing to cut; the document has no shapes")
        index = "xyz".index(axis)
        low = min([b.XMin, b.YMin, b.ZMin][index] for b in boxes)
        high = max([b.XMax, b.YMax, b.ZMax][index] for b in boxes)
        at = (low + high) / 2
    # FreeCAD keeps the half behind the plane, so the plane looks down the axis
    normal = fc.vec(*_NORMALS[axis]) * (1 if flip else -1)
    base = fc.vec(*[at if a == axis else 0 for a in "xyz"])
    placement = fc.App.Placement(base, fc.App.Rotation(fc.vec(0, 0, 1), normal))
    active.toggleClippingPlane(0)
    active.toggleClippingPlane(1, False, True, placement)
    return {"section": True, "axis": axis, "at": round(at, 3), "flipped": flip}


@tool("view", mutates=False, gui_only=True)
def screenshot_views(
    views: list[str] | None = None,
    tile_width: int = 600,
    tile_height: int = 450,
    doc: str | None = None,
) -> dict:
    """Take several views and return them as ONE picture (a contact sheet).

    views: default ["isometric", "front", "top", "right"]; any of isometric, front, rear,
    top, bottom, left, right. Cheaper than separate screenshots and shows the part from
    all sides at once: use it for the final visual check. The camera is restored.
    """
    from PySide import QtCore, QtGui

    names = views or ["isometric", "front", "top", "right"]
    if not 1 <= len(names) <= 6:
        raise ToolError("pass between 1 and 6 views")
    active = _active_view(doc)
    camera = active.getCamera()
    columns = 1 if len(names) == 1 else (2 if len(names) <= 4 else 3)
    rows = -(-len(names) // columns)
    sheet = QtGui.QImage(columns * tile_width, rows * tile_height, QtGui.QImage.Format_RGB32)
    sheet.fill(QtGui.QColor("white"))
    painter = QtGui.QPainter(sheet)
    folder = tempfile.mkdtemp(prefix="fctk-")
    try:
        for index, name in enumerate(names):
            _orient(active, name, fit=True)
            tile_path = os.path.join(folder, f"{index}.png")
            active.saveImage(tile_path, int(tile_width), int(tile_height), "White")
            left, top = (index % columns) * tile_width, (index // columns) * tile_height
            painter.drawImage(QtCore.QPoint(left, top), QtGui.QImage(tile_path))
            painter.drawText(left + 10, top + 20, name)
            os.remove(tile_path)
    finally:
        painter.end()
        active.setCamera(camera)
    path = os.path.join(folder, "views.png")
    sheet.save(path)
    return {"views": names, "width": sheet.width(), "height": sheet.height(), "_image": path}
