"""Selection tools: find edges and faces by what they are, not by their name.

Names like "Edge7" change when the model changes. A query such as
{"z": "Params.Wall", "kind": "line"} keeps matching the same edges.
"""

from ..registry import tool
from ..util import ToolError, get_obj, resolve, shape_of

_TOL = 1e-5
_AXES = "xyz"
_BOUND_KEYS = {a for a in _AXES} | {f"{a}_{s}" for a in _AXES for s in ("min", "max")}
_EDGE_KEYS = _BOUND_KEYS | {"parallel", "kind", "length_min", "length_max"}
_FACE_KEYS = _BOUND_KEYS | {"normal", "kind", "area_min", "area_max"}
_NORMALS = {"+x": (1, 0, 0), "-x": (-1, 0, 0), "+y": (0, 1, 0), "-y": (0, -1, 0),
            "+z": (0, 0, 1), "-z": (0, 0, -1)}  # fmt: skip


def _check_keys(where, allowed):
    unknown = set(where) - allowed
    if unknown:
        raise ToolError(f"unknown query keys {sorted(unknown)}; allowed: {sorted(allowed)}")


def _in_bounds(bb, where, ctx):
    for axis in _AXES:
        low = getattr(bb, f"{axis.upper()}Min")
        high = getattr(bb, f"{axis.upper()}Max")
        if axis in where:
            at = resolve(ctx, where[axis])
            if abs(low - at) > _TOL or abs(high - at) > _TOL:
                return False
        if f"{axis}_min" in where and low < resolve(ctx, where[f"{axis}_min"]) - _TOL:
            return False
        if f"{axis}_max" in where and high > resolve(ctx, where[f"{axis}_max"]) + _TOL:
            return False
    return True


def _edge_kind(edge):
    name = type(edge.Curve).__name__
    return {"Line": "line", "Circle": "circle"}.get(name, name.lower())


def find_edges(shape, where, ctx):
    """Return [(name, edge)] matching the query. Shared with fillet/chamfer."""
    where = where or {}
    _check_keys(where, _EDGE_KEYS)
    found = []
    for index, edge in enumerate(shape.Edges, start=1):
        if not _in_bounds(edge.BoundBox, where, ctx):
            continue
        kind = _edge_kind(edge)
        if "kind" in where and kind != where["kind"]:
            continue
        if "parallel" in where:
            axis = _AXES.index(str(where["parallel"]).lower())
            if kind != "line" or abs(abs(edge.Curve.Direction[axis]) - 1) > _TOL:
                continue
        if "length_min" in where and edge.Length < resolve(ctx, where["length_min"]) - _TOL:
            continue
        if "length_max" in where and edge.Length > resolve(ctx, where["length_max"]) + _TOL:
            continue
        found.append((f"Edge{index}", edge))
    return found


def _face_kind(face):
    name = type(face.Surface).__name__
    return {"Plane": "plane", "Cylinder": "cylinder"}.get(name, name.lower())


def find_faces(shape, where, ctx):
    where = where or {}
    _check_keys(where, _FACE_KEYS)
    found = []
    for index, face in enumerate(shape.Faces, start=1):
        if not _in_bounds(face.BoundBox, where, ctx):
            continue
        kind = _face_kind(face)
        if "kind" in where and kind != where["kind"]:
            continue
        if "normal" in where:
            wanted = _NORMALS.get(str(where["normal"]).lower())
            if wanted is None:
                raise ToolError(f"normal must be one of {sorted(_NORMALS)}")
            u0, u1, v0, v1 = face.ParameterRange
            normal = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
            if kind != "plane" or normal.dot(type(normal)(*wanted)) < 1 - _TOL:
                continue
        if "area_min" in where and face.Area < resolve(ctx, where["area_min"]) - _TOL:
            continue
        if "area_max" in where and face.Area > resolve(ctx, where["area_max"]) + _TOL:
            continue
        found.append((f"Face{index}", face))
    return found


def _round3(values):
    return [round(v, 3) for v in values]


@tool("select", mutates=False)
def select_edges(obj: str, where: dict | None = None, doc: str | None = None) -> dict:
    """Find edges of an object (body or feature) by position, direction, type or length.

    where keys (all optional, combined with AND; values may be numbers or expressions):
      x / y / z              edge lies entirely at this coordinate
      x_min, x_max, ...      edge lies within these bounds
      parallel               "x", "y" or "z": straight edges along that axis
      kind                   "line" or "circle"
      length_min, length_max
    Example: bottom inner edges of pockets with a 2 mm floor -> {"z": 2}.
    Returns names usable in pd_fillet / pd_chamfer. Without `where`, lists all edges.
    """
    target = get_obj(obj, doc)
    matches = find_edges(shape_of(target), where, target)
    return {
        "object": target.Name,
        "count": len(matches),
        "edges": [
            {
                "name": name,
                "kind": _edge_kind(edge),
                "length": round(edge.Length, 3),
                "from": _round3([edge.BoundBox.XMin, edge.BoundBox.YMin, edge.BoundBox.ZMin]),
                "to": _round3([edge.BoundBox.XMax, edge.BoundBox.YMax, edge.BoundBox.ZMax]),
            }
            for name, edge in matches
        ],
    }


@tool("select", mutates=False)
def select_faces(obj: str, where: dict | None = None, doc: str | None = None) -> dict:
    """Find faces of an object by position, orientation, type or area.

    where keys (all optional, AND-combined; numbers or expressions):
      x / y / z              face lies entirely at this coordinate (flat faces)
      x_min, x_max, ...      face lies within these bounds
      normal                 "+x", "-x", "+y", "-y", "+z", "-z" (planar faces only)
      kind                   "plane" or "cylinder"
      area_min, area_max
    Example: the top face -> {"normal": "+z", "z": "Params.Height"}.
    """
    target = get_obj(obj, doc)
    matches = find_faces(shape_of(target), where, target)
    return {
        "object": target.Name,
        "count": len(matches),
        "faces": [
            {
                "name": name,
                "kind": _face_kind(face),
                "area": round(face.Area, 3),
                "center": _round3(list(face.CenterOfMass)),
            }
            for name, face in matches
        ],
    }
