"""Shared helpers for tool modules: lookup, value resolution, JSON conversion."""

from . import fc


class ToolError(Exception):
    """An error the AI can act on. The message is returned as-is."""


def get_doc(doc=None):
    """Return the named document, or the active one."""
    if doc:
        try:
            return fc.App.getDocument(doc)
        except Exception as exc:
            raise ToolError(f"no document named {doc!r}; open: {list_doc_names()}") from exc
    active = fc.App.ActiveDocument
    if active is None:
        raise ToolError("no document open; call doc_new or doc_open first")
    return active


def list_doc_names():
    return sorted(fc.App.listDocuments().keys())


def get_obj(name, doc=None):
    """Find an object by internal Name, falling back to its Label."""
    d = get_doc(doc)
    obj = d.getObject(name)
    if obj is None:
        matches = d.getObjectsByLabel(name)
        obj = matches[0] if matches else None
    if obj is None:
        raise ToolError(f"no object {name!r} in {d.Name}; objects: {[o.Name for o in d.Objects]}")
    return obj


def require_type(obj, prefix, what):
    if not obj.TypeId.startswith(prefix):
        raise ToolError(f"{obj.Name} is a {obj.TypeId}, expected {what}")
    return obj


def resolve(context, value):
    """Turn a number or an expression string ("Params.Wall * 2") into a float."""
    if isinstance(value, bool):
        raise ToolError("expected a number or an expression, got a boolean")
    if isinstance(value, (int, float)):
        return float(value)
    try:
        result = context.evalExpression(str(value))
    except Exception as exc:
        raise ToolError(f"cannot evaluate expression {value!r}: {exc}") from exc
    return float(getattr(result, "Value", result))


def set_value(obj, prop, value):
    """Set a property to a number, or bind it to an expression if value is a string."""
    if isinstance(value, str):
        resolve(obj, value)  # fail early with a clear message
        obj.setExpression(prop, value)
    else:
        obj.setExpression(prop, None)
        setattr(obj, prop, value)


def jsonable(value):
    """Convert FreeCAD values to plain JSON types."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return round(value, 6)
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(v) for v in value]
    if hasattr(value, "Value") and hasattr(value, "Unit"):  # Quantity
        return round(float(value.Value), 6)
    if all(hasattr(value, a) for a in ("x", "y", "z")):  # Vector
        return [round(value.x, 6), round(value.y, 6), round(value.z, 6)]
    if hasattr(value, "Name") and hasattr(value, "TypeId"):  # DocumentObject
        return value.Name
    return str(value)


def bbox_dict(bb):
    return {
        "size": [round(bb.XLength, 4), round(bb.YLength, 4), round(bb.ZLength, 4)],
        "min": [round(bb.XMin, 4), round(bb.YMin, 4), round(bb.ZMin, 4)],
        "max": [round(bb.XMax, 4), round(bb.YMax, 4), round(bb.ZMax, 4)],
    }


def tight_bbox(shape):
    """Exact bounding box. Shape.BoundBox is too large for helixes and splines."""
    try:
        return shape.optimalBoundingBox(False, False)
    except Exception:
        return shape.BoundBox


def shape_of(obj):
    shape = getattr(obj, "Shape", None)
    if shape is None or shape.isNull():
        raise ToolError(f"{obj.Name} has no shape (yet); recompute or check for errors")
    return shape
