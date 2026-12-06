"""Sketch editing tools: mirror, arrays, corner fillets, external references, and
shortcuts for common constraint patterns."""

from .. import fc
from ..registry import tool
from ..util import ToolError, get_obj, resolve
from ._sketch_common import H_AXIS, V_AXIS, constraint_value, get_sketch, set_datum, summary

_DIMENSIONAL = {"Distance", "DistanceX", "DistanceY", "Radius", "Diameter", "Angle"}


def _indices(sk, geometry):
    if not geometry:
        raise ToolError("pass at least one geometry index (see sketch_info)")
    for index in geometry:
        if not 0 <= index < sk.GeometryCount:
            raise ToolError(f"geometry index {index} out of range (0..{sk.GeometryCount - 1})")
    return list(geometry)


def _kind(sk, index):
    return type(sk.Geometry[index]).__name__


def _checked(sk, result):
    """Return the summary, refusing a change that over-constrains the sketch."""
    info = summary(sk)
    if info["dof"] < 0:
        raise ToolError("the constraints conflict (over-constrained); nothing was changed")
    return {**result, **info}


@tool("sketch")
def sketch_mirror(
    sketch: str,
    geometry: list[int],
    axis: str | int = "y",
    doc: str | None = None,
) -> dict:
    """Mirror geometry and keep the copies symmetric to the originals.

    axis: "x" (mirror across the X axis), "y" (across the Y axis), "origin" (point
          mirror), or the index of a line in the sketch (usually a construction line).
    Lines, circles and arcs get Symmetric/Equal constraints, so the copies follow when
    the originals change. Draw half a symmetric profile, then mirror it.
    Returns the indices of the new geometry.
    """
    sk = get_sketch(sketch, doc)
    sources = _indices(sk, geometry)
    if axis == "origin":
        ref, ref_pos = H_AXIS, 1
    elif axis in ("x", "y"):
        ref, ref_pos = (H_AXIS if axis == "x" else V_AXIS), 0
    elif isinstance(axis, int) and not isinstance(axis, bool):
        ref, ref_pos = _indices(sk, [axis])[0], 0
    else:
        raise ToolError('axis must be "x", "y", "origin" or a line index')
    existing = sk.ConstraintCount
    copies = list(sk.addSymmetric(sources, ref, ref_pos))
    # FreeCAD copies sizes as fixed numbers; drop them, the copies follow the originals
    for index in range(sk.ConstraintCount - 1, existing - 1, -1):
        sk.delConstraint(index)
    constraint = fc.Sketcher.Constraint
    tail = (ref, ref_pos) if ref_pos else (ref,)
    constraints = []
    for source, copy in zip(sources, copies, strict=True):
        kind = _kind(sk, source)
        if kind == "LineSegment":
            pairs = [(1, 1), (2, 2)]
        elif kind == "ArcOfCircle":
            # a mirrored arc runs the other way round, unless it is a point mirror
            pairs = [(1, 1), (2, 2)] if ref_pos else [(1, 2), (2, 1)]
            constraints.append(constraint("Equal", source, copy))
        elif kind == "Circle":
            pairs = [(3, 3)]
            constraints.append(constraint("Equal", source, copy))
        elif kind == "Point":
            pairs = [(1, 1)]
        else:
            continue
        for a, b in pairs:
            constraints.append(constraint("Symmetric", source, a, copy, b, *tail))
    sk.addConstraint(constraints)
    return _checked(sk, {"copies": copies})


@tool("sketch")
def sketch_array(
    sketch: str,
    geometry: list[int],
    dx: float,
    dy: float,
    columns: int,
    rows: int = 1,
    doc: str | None = None,
) -> dict:
    """Repeat geometry in a grid inside the sketch (e.g. a row of vent slots).

    dx, dy:  step from one column to the next. Rows step perpendicular to that, by the
             same distance.
    columns, rows: total counts including the original.
    Copies are tied to the originals with constraints (equal size, constrained spacing);
    FreeCAD adds a few construction lines for that, which are part of the returned list.
    For repeating whole features prefer pd_linear_pattern: it stays editable.
    """
    sk = get_sketch(sketch, doc)
    sources = _indices(sk, geometry)
    if columns < 1 or rows < 1 or columns * rows < 2:
        raise ToolError("columns x rows must give at least 2 instances")
    if abs(dx) + abs(dy) < 1e-9:
        raise ToolError("dx and dy cannot both be 0")
    before = sk.GeometryCount
    sk.addRectangularArray(sources, fc.vec(dx, dy), False, int(columns), int(rows), True, 1.0)
    return {"copies": list(range(before, sk.GeometryCount)), **summary(sk)}


@tool("sketch")
def sketch_polar_array(
    sketch: str,
    geometry: list[int],
    count: int,
    cx: float = 0,
    cy: float = 0,
    angle: float = 360,
    lock: bool = True,
    doc: str | None = None,
) -> dict:
    """Repeat geometry around a center point inside the sketch.

    count: total number of instances including the original.
    angle: total angle covered; 360 spreads the instances evenly around a full circle.
    lock:  freeze the copies in place (Block constraint) so the sketch stays fully
           constrained. The copies are then NOT parametric; for a bolt circle that must
           follow parameters use one hole plus pd_polar_pattern instead.
    """
    sk = get_sketch(sketch, doc)
    sources = _indices(sk, geometry)
    if count < 2:
        raise ToolError("count must be at least 2")
    full = abs(angle % 360) < 1e-9
    step = angle / count if full else angle / (count - 1)
    copies = []
    for i in range(1, count):
        turn = fc.App.Placement(
            fc.vec(0, 0), fc.App.Rotation(fc.vec(0, 0, 1), i * step), fc.vec(cx, cy)
        )
        for source in sources:
            geo = sk.Geometry[source].copy()
            geo.rotate(turn)
            copies.append(sk.addGeometry(geo, sk.getConstruction(source)))
    if lock:
        sk.addConstraint([fc.Sketcher.Constraint("Block", c) for c in copies])
    return {"copies": copies, **summary(sk)}


@tool("sketch")
def sketch_fillet(
    sketch: str,
    line1: int,
    line2: int,
    radius: float | str,
    doc: str | None = None,
) -> dict:
    """Round the corner where two lines of a sketch meet.

    line1, line2: indices of two lines that share an end point.
    radius: number or expression; a Radius constraint is added to the new arc.
    Other dimensions that referenced the removed corner point may be lost: check the
    returned dof and re-add what is missing.
    """
    sk = get_sketch(sketch, doc)
    a, b = _indices(sk, [line1, line2])
    r = resolve(sk, radius)
    if r <= 0:
        raise ToolError("radius must be positive")
    corner = None
    for pos_a in (1, 2):
        for pos_b in (1, 2):
            if sk.getPoint(a, pos_a).distanceToPoint(sk.getPoint(b, pos_b)) < 1e-6:
                corner = (a, pos_a)
    if corner is None:
        raise ToolError(f"lines {line1} and {line2} do not share an end point")
    before = sk.GeometryCount
    sk.fillet(corner[0], corner[1], r, True, True)
    arcs = [i for i in range(before, sk.GeometryCount) if _kind(sk, i) == "ArcOfCircle"]
    if not arcs:
        raise ToolError("FreeCAD could not create the fillet; is the radius too large?")
    set_datum(sk, sk.addConstraint(fc.Sketcher.Constraint("Radius", arcs[0], r)), radius)
    return {"arc": arcs[0], **summary(sk)}


@tool("sketch")
def sketch_set_construction(
    sketch: str, geometry: list[int], construction: bool = True, doc: str | None = None
) -> dict:
    """Turn geometry into construction (helper) geometry or back into profile geometry.

    Construction geometry can be referenced by constraints but is ignored by pad,
    pocket and the other features.
    """
    sk = get_sketch(sketch, doc)
    for index in _indices(sk, geometry):
        sk.setConstruction(index, construction)
    return {"geometry": list(geometry), "construction": construction, **summary(sk)}


@tool("sketch")
def sketch_add_external(sketch: str, obj: str, element: str, doc: str | None = None) -> dict:
    """Project an edge or vertex of another object into the sketch as a reference.

    obj: the feature to reference; element: e.g. "Edge4" or "Vertex2" (find edges with
    select_edges). The reference becomes geometry index -3, -4, ... usable in
    sketch_constrain. Element names can change when the model changes; where possible
    position sketches with parameters instead and use this only when nothing else works.
    """
    sk = get_sketch(sketch, doc)
    target = get_obj(obj, doc)
    try:
        sk.addExternal(target.Name, element)
    except Exception as exc:
        raise ToolError(f"cannot reference {element} of {target.Name}: {exc}") from exc
    count = sum(len(subs) for _, subs in sk.ExternalGeometry)
    return {"external": -2 - count, "references": count, **summary(sk)}


@tool("sketch")
def sketch_constrain_many(sketch: str, constraints: list[dict], doc: str | None = None) -> dict:
    """Add several constraints in one call (one undo step).

    constraints: list of {"kind": ..., "refs": [...], "value": ...} with the same meaning
    as in sketch_constrain; "value" only for dimensional kinds.
    Example: [{"kind": "Horizontal", "refs": [0]},
              {"kind": "Distance", "refs": [0], "value": "Params.Width"}]
    If any constraint is invalid or the set conflicts, none is kept.
    """
    sk = get_sketch(sketch, doc)
    added = []
    for number, item in enumerate(constraints):
        kind, refs, value = item.get("kind"), item.get("refs"), item.get("value")
        if not kind or refs is None:
            raise ToolError(f"constraint {number} needs 'kind' and 'refs'")
        try:
            if kind in _DIMENSIONAL:
                if value is None:
                    raise ToolError(f"constraint {number} ({kind}) needs a value")
                args = (*refs, constraint_value(sk, kind, value))
                index = sk.addConstraint(fc.Sketcher.Constraint(kind, *args))
                set_datum(sk, index, value, kind)
            else:
                index = sk.addConstraint(fc.Sketcher.Constraint(kind, *refs))
        except ToolError:
            raise
        except Exception as exc:
            raise ToolError(f"constraint {number} ({kind} {refs}) is invalid: {exc}") from exc
        added.append(index)
    return _checked(sk, {"constraints": added})


@tool("sketch")
def sketch_constrain_chain(
    sketch: str, kind: str, geometry: list[int], doc: str | None = None
) -> dict:
    """Apply one relation along a list of geometry: Equal, Parallel or Tangent.

    Equal / Parallel: every element is tied to the first (all holes the same size, all
    slots parallel). Tangent: each element is made tangent to the next one, joining the
    end of one to the start of the following (a smooth chain of lines and arcs).
    """
    sk = get_sketch(sketch, doc)
    items = _indices(sk, geometry)
    if len(items) < 2:
        raise ToolError("need at least two geometry indices")
    constraint = fc.Sketcher.Constraint
    if kind in ("Equal", "Parallel"):
        new = [constraint(kind, items[0], other) for other in items[1:]]
    elif kind == "Tangent":
        new = [constraint("Tangent", a, 2, b, 1) for a, b in zip(items, items[1:], strict=False)]
    else:
        raise ToolError('kind must be "Equal", "Parallel" or "Tangent"')
    first = sk.ConstraintCount
    sk.addConstraint(new)
    return _checked(sk, {"constraints": list(range(first, sk.ConstraintCount))})


@tool("sketch")
def sketch_auto_constrain(sketch: str, tolerance: float = 0.01, doc: str | None = None) -> dict:
    """Find and add the obvious missing constraints in a sketch.

    Joins end points that lie on top of each other (Coincident) and marks lines that are
    horizontal or vertical within the tolerance (mm). Use it on imported or hand-drawn
    sketches; dimensions still have to be added. Returns what was added and the new dof.
    """
    sk = get_sketch(sketch, doc)
    before = sk.ConstraintCount
    constrained = {
        c.First for c in sk.Constraints if c.Type in ("Horizontal", "Vertical") and c.Second < 0
    }
    missing = sk.detectMissingPointOnPointConstraints(tolerance)
    if missing:
        sk.makeMissingPointOnPointCoincident()
    constraint = fc.Sketcher.Constraint
    for index, geo in enumerate(sk.Geometry):
        if type(geo).__name__ != "LineSegment" or index in constrained:
            continue
        delta = geo.EndPoint - geo.StartPoint
        if geo.length() < tolerance:
            continue
        if abs(delta.y) <= tolerance:
            sk.addConstraint(constraint("Horizontal", index))
        elif abs(delta.x) <= tolerance:
            sk.addConstraint(constraint("Vertical", index))
    kinds = [c.Type for c in sk.Constraints[before:]]
    return {"added": {k: kinds.count(k) for k in sorted(set(kinds))}, **summary(sk)}
