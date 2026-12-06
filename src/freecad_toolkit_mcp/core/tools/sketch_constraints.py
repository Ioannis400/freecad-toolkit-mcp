"""Sketch constraint tools: add, change, delete constraints and inspect a sketch."""

import math

from .. import fc
from ..registry import tool
from ..util import ToolError, jsonable
from ._sketch_common import ANGLE_TYPES, constraint_value, get_sketch, set_datum, summary

_DIMENSIONAL = {"Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle"}
_GEOMETRIC = {
    "Coincident", "PointOnObject", "Horizontal", "Vertical", "Parallel", "Perpendicular",
    "Tangent", "Equal", "Symmetric", "Block",
}  # fmt: skip


@tool("sketch")
def sketch_constrain(
    sketch: str,
    kind: str,
    refs: list[int],
    value: float | str | None = None,
    doc: str | None = None,
) -> dict:
    """Add one constraint to a sketch.

    kind: Coincident, PointOnObject, Horizontal, Vertical, Parallel, Perpendicular, Tangent,
          Equal, Symmetric, Block, Distance, DistanceX, DistanceY, Radius, Diameter, Angle.
    refs: FreeCAD's reference list. A geometry is its index (from sketch_info); a point is
          a pair (geometry, pos) with pos 1=start, 2=end, 3=center. Origin is (-1, 1),
          the X axis is geometry -1, the Y axis is geometry -2.
          Examples:
            Horizontal line 3            -> refs=[3]
            Coincident end of 0, start 1 -> refs=[0, 2, 1, 1]
            Length of line 3             -> kind="Distance", refs=[3], value=40
            X distance origin -> start 0 -> kind="DistanceX", refs=[-1, 1, 0, 1], value=10
            Radius of circle 4           -> kind="Radius", refs=[4], value="Params.R"
            Angle between lines 0 and 1  -> kind="Angle", refs=[0, 1], value=45
    value: number (mm, or degrees for Angle) or expression; required for dimensional kinds.
           Angle expressions need a unit, e.g. "Params.Angle * 1 deg".
    """
    sk = get_sketch(sketch, doc)
    if kind not in _DIMENSIONAL | _GEOMETRIC:
        raise ToolError(f"unknown kind {kind!r}; use one of {sorted(_DIMENSIONAL | _GEOMETRIC)}")
    if kind in _DIMENSIONAL:
        if value is None:
            raise ToolError(f"{kind} needs a value")
        constraint = fc.Sketcher.Constraint(kind, *refs, constraint_value(sk, kind, value))
        index = sk.addConstraint(constraint)
        set_datum(sk, index, value, kind)
    else:
        index = sk.addConstraint(fc.Sketcher.Constraint(kind, *refs))
    result = {"constraint": index, **summary(sk)}
    if result["dof"] < 0:
        raise ToolError("constraint conflicts with existing ones (over-constrained)")
    return result


@tool("sketch")
def sketch_set_constraint(
    sketch: str, index: int, value: float | str, doc: str | None = None
) -> dict:
    """Change the value of an existing dimensional constraint (number or expression)."""
    sk = get_sketch(sketch, doc)
    if not 0 <= index < sk.ConstraintCount:
        raise ToolError(f"constraint index out of range (0..{sk.ConstraintCount - 1})")
    kind = sk.Constraints[index].Type
    if kind not in _DIMENSIONAL:
        raise ToolError(f"constraint {index} is {kind}, which has no value")
    if not isinstance(value, str):
        sk.setExpression(f"Constraints[{index}]", None)
    set_datum(sk, index, value, kind)
    return {"constraint": index, **summary(sk)}


@tool("sketch")
def sketch_delete(
    sketch: str,
    constraints: list[int] | None = None,
    geometry: list[int] | None = None,
    doc: str | None = None,
) -> dict:
    """Delete constraints and/or geometry by index.

    Indices shift after deletion; call sketch_info again before further edits.
    Deleting geometry also removes the constraints that reference it.
    """
    sk = get_sketch(sketch, doc)
    for index in sorted(constraints or [], reverse=True):
        sk.delConstraint(index)
    if geometry:
        sk.delGeometries(sorted(geometry))
    return summary(sk)


def _describe_geometry(geo):
    kind = type(geo).__name__
    entry = {"type": kind}
    if hasattr(geo, "StartPoint"):
        entry["start"] = jsonable(geo.StartPoint)[:2]
        entry["end"] = jsonable(geo.EndPoint)[:2]
    if hasattr(geo, "Center"):
        entry["center"] = jsonable(geo.Center)[:2]
    if hasattr(geo, "Radius"):
        entry["radius"] = round(geo.Radius, 6)
    return entry


@tool("sketch", mutates=False)
def sketch_info(sketch: str, doc: str | None = None) -> dict:
    """Describe a sketch: geometry with indices, constraints, degrees of freedom, profile.

    dof 0 = fully constrained (the goal). closed_profile tells whether the non-construction
    geometry forms closed wires, which pad and pocket require.
    """
    sk = get_sketch(sketch, doc)
    expressions = dict(sk.ExpressionEngine)
    geometry = []
    for index, geo in enumerate(sk.Geometry):
        entry = {"index": index, **_describe_geometry(geo)}
        if sk.getConstruction(index):
            entry["construction"] = True
        geometry.append(entry)
    constraints = []
    for index, con in enumerate(sk.Constraints):
        entry = {"index": index, "type": con.Type}
        if con.Type in _DIMENSIONAL:
            raw = con.Value
            entry["value"] = round(math.degrees(raw) if con.Type in ANGLE_TYPES else raw, 6)
        expression = expressions.get(f"Constraints[{index}]")
        if expression:
            entry["expression"] = expression
        constraints.append(entry)
    wires = sk.Shape.Wires if not sk.Shape.isNull() else []
    return {
        **summary(sk),
        "geometry": geometry,
        "constraints": constraints,
        "closed_profile": bool(wires) and all(w.isClosed() for w in wires),
        "wires": len(wires),
    }
