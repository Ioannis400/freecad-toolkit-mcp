"""Runs one tool call inside FreeCAD and wraps the outcome in a fixed JSON envelope.

Envelope: {"ok": bool, "result": ..., "health": {...}} or {"ok": False, "error": {...}}.
Transaction, recompute and rollback live here, once, for every tool.
"""

import traceback

from . import fc
from .registry import load_all
from .reselect import recompute
from .util import ToolError, jsonable


def object_errors(doc):
    """Objects whose last recompute failed, plus bodies whose solid is broken.

    FreeCAD can report a feature as "Valid" while the resulting solid is corrupt
    (e.g. a fillet radius that is too large), so body shapes are checked as well.
    """
    errors = []
    for obj in doc.Objects:
        state = set(obj.State)
        if state & {"Invalid", "Error"}:
            try:
                message = obj.getStatusString()
            except Exception:
                message = ", ".join(sorted(state))
            errors.append({"object": obj.Name, "type": obj.TypeId, "message": message})
        elif obj.TypeId == "PartDesign::Body":
            problem = _shape_problem(obj)
            if problem:
                errors.append({"object": obj.Name, "type": obj.TypeId, "message": problem})
    return errors


def _shape_problem(body):
    shape = body.Shape
    if shape.isNull():
        return None  # empty body, nothing built yet
    if not shape.isValid():
        tip = body.Tip.Name if body.Tip else "?"
        return f"solid is geometrically invalid after feature {tip}"
    if shape.Volume <= 0:
        return "solid has no positive volume"
    return None


def health(doc):
    if doc is None:
        return {"doc": None, "ok": True, "errors": []}
    errors = object_errors(doc)
    return {"doc": doc.Name, "ok": not errors, "errors": errors}


def _fail(kind, message, **extra):
    return {"ok": False, "error": {"type": kind, "message": message, **extra}}


def call(name, kwargs):
    """Execute tool `name` with `kwargs`. Never raises."""
    spec = load_all().get(name)
    if spec is None:
        return _fail("UnknownTool", f"no tool named {name!r}")
    if spec.gui_only and fc.gui() is None:
        return _fail("NeedsGui", f"{name} needs a FreeCAD window; call gui_launch first")

    doc = fc.App.ActiveDocument
    before = {e["object"] for e in object_errors(doc)} if (doc and spec.mutates) else set()
    if doc and spec.mutates:
        doc.UndoMode = 1
        doc.openTransaction(name)
    try:
        result = spec.fn(**kwargs)
    except ToolError as exc:
        _abort(doc, spec)
        return _fail("ToolError", str(exc))
    except Exception as exc:
        _abort(doc, spec)
        return _fail(type(exc).__name__, str(exc), traceback=traceback.format_exc(limit=6))

    doc = fc.App.ActiveDocument
    if doc and spec.mutates:
        recompute(doc)
        new_errors = [e for e in object_errors(doc) if e["object"] not in before]
        if new_errors:
            doc.abortTransaction()
            doc.recompute()
            return _fail(
                "RolledBack",
                f"{name} left the model in an error state; the change was undone",
                caused=new_errors,
            )
        doc.commitTransaction()
    return {"ok": True, "result": jsonable(result), "health": health(doc)}


def _abort(doc, spec):
    if doc and spec.mutates:
        try:
            doc.abortTransaction()
            doc.recompute()
        except Exception:
            pass
