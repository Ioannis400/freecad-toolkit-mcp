"""Helpers shared by the PartDesign tool modules (not a tool module itself)."""

from ..reselect import remember
from ..util import ToolError, get_obj, require_type
from .selection import find_edges, find_faces

PLANES = {"XY": "XY_Plane", "XZ": "XZ_Plane", "YZ": "YZ_Plane"}
AXES = {"X": "X_Axis", "Y": "Y_Axis", "Z": "Z_Axis"}


def get_body(name, doc=None):
    return require_type(get_obj(name, doc), "PartDesign::Body", "a PartDesign body")


def body_of(obj):
    parent = obj.getParentGeoFeatureGroup()
    if parent is None or parent.TypeId != "PartDesign::Body":
        raise ToolError(f"{obj.Name} is not inside a PartDesign body")
    return parent


def get_sketch_obj(name, doc=None):
    return require_type(get_obj(name, doc), "Sketcher::SketchObject", "a sketch")


def closed_profile(sketch, doc=None):
    """A sketch or text object, checked to contain only closed wires."""
    sk = get_obj(sketch, doc)
    if not sk.isDerivedFrom("Part::Part2DObject"):
        raise ToolError(f"{sk.Name} is a {sk.TypeId}, expected a sketch or a text object")
    wires = sk.Shape.Wires if not sk.Shape.isNull() else []
    if not wires or not all(w.isClosed() for w in wires):
        raise ToolError(f"{sk.Name} has no closed profile; check it with sketch_info")
    return sk


def origin_feature(body, role):
    return next(f for f in body.Origin.OriginFeatures if f.Role == role)


def plane_ref(body, plane, doc=None):
    """Link to an origin plane ("XY", "XZ", "YZ") or a datum plane by name."""
    role = PLANES.get(str(plane).upper())
    if role:
        return (origin_feature(body, role), [""])
    obj = get_obj(plane, doc)
    if obj.TypeId != "PartDesign::Plane":
        raise ToolError(f'plane must be "XY", "XZ", "YZ" or a datum plane, not {obj.TypeId}')
    return (obj, [""])


def axis_ref(body, axis, sketch=None, doc=None):
    """Link to a body axis ("x", "y", "z"), a sketch axis ("h", "v") or a datum line."""
    key = str(axis).upper()
    if key in AXES:
        return (origin_feature(body, AXES[key]), [""])
    if key in ("H", "V"):
        if sketch is None:
            raise ToolError('"h" and "v" need a sketch; use "x", "y" or "z" here')
        return (sketch, [f"{key}_Axis"])
    obj = get_obj(axis, doc)
    if obj.TypeId != "PartDesign::Line":
        raise ToolError(f'axis must be "x", "y", "z", "h", "v" or a datum line, not {obj.TypeId}')
    return (obj, [""])


def set_direction(feature, symmetric, reversed_):
    if symmetric:
        if hasattr(feature, "SideType"):
            feature.SideType = "Symmetric"
        else:
            feature.Midplane = True
    feature.Reversed = reversed_


def result(feature, body):
    return {"feature": feature.Name, "type": feature.TypeId, "body": body.Name}


def tip_of(body):
    if body.Tip is None:
        raise ToolError(f"{body.Name} has no features yet")
    return body.Tip


def pick_edges(body, edges, where):
    """Edge names from an explicit list or a `where` query on the body's current shape."""
    if edges:
        return list(edges)
    if not where:
        raise ToolError("pass `edges` (names) or `where` (a query, see select_edges)")
    names = [name for name, _ in find_edges(tip_of(body).Shape, where, body)]
    if not names:
        raise ToolError("no edges matched; test the query with select_edges first")
    return names


def pick_faces(body, faces, where):
    """Face names from an explicit list or a `where` query on the body's current shape."""
    if faces:
        return list(faces)
    if not where:
        raise ToolError("pass `faces` (names) or `where` (a query, see select_faces)")
    names = [name for name, _ in find_faces(tip_of(body).Shape, where, body)]
    if not names:
        raise ToolError("no faces matched; test the query with select_faces first")
    return names


def features(names, doc=None):
    """Look up features by name and return them with their common body."""
    if not names:
        raise ToolError("pass at least one feature name (see get_tree)")
    objs = [get_obj(n, doc) for n in names]
    bodies = {body_of(o).Name for o in objs}
    if len(bodies) != 1:
        raise ToolError("all features must belong to the same body")
    return objs, body_of(objs[0])


def keep_query(feature, kind, explicit, where):
    """Remember the `where` query so the selection is re-evaluated when the model changes."""
    if not explicit and where:
        remember(feature, kind, where)
