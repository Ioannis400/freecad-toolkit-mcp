"""More sketch shapes: arc, slot, ellipse, polygon, rounded rectangle, point, spline.

Dimension arguments accept a number (mm) or an expression string. Angles are plain
numbers in degrees. Shapes come out fully constrained unless the docstring says otherwise.
"""

import math

from .. import fc
from ..registry import tool
from ..util import ToolError, resolve
from ._sketch_common import (
    add_dimension,
    expr,
    get_sketch,
    place_coord,
    place_point,
    set_datum,
    summary,
)


def _positive(name, value):
    if value <= 0:
        raise ToolError(f"{name} must be positive, got {value}")
    return value


def _is_expr(*values):
    return any(isinstance(v, str) for v in values)


def _pin_on_circle(sk, arc, pos, radius, r, angle):
    """Fix an arc end point at `angle` degrees, parametric in the radius."""
    constraint = fc.Sketcher.Constraint
    cos_a, sin_a = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    use_x = abs(sin_a) >= abs(cos_a)
    component, func = (cos_a, "cos") if use_x else (sin_a, "sin")
    if abs(component) < 1e-9:
        sk.addConstraint(constraint("Vertical" if use_x else "Horizontal", arc, 3, arc, pos))
        return
    refs = (arc, 3, arc, pos) if component > 0 else (arc, pos, arc, 3)
    sign = "" if component > 0 else "-"
    formula = f"{sign}{expr(radius)} * {func}({float(angle)} deg)" if _is_expr(radius) else None
    add_dimension(sk, "DistanceX" if use_x else "DistanceY", refs, abs(r * component), formula)


def _arc(cx, cy, r, start, end):
    circle = fc.Part.Circle(fc.vec(cx, cy), fc.vec(0, 0, 1), r)
    return fc.Part.ArcOfCircle(circle, math.radians(start), math.radians(end))


def _set_line_angle(sk, line, angle):
    """Constrain a line's direction: horizontal, vertical or an angle to the X axis."""
    constraint = fc.Sketcher.Constraint
    quarter = angle % 180
    if abs(quarter) < 1e-9:
        sk.addConstraint(constraint("Horizontal", line))
    elif abs(quarter - 90) < 1e-9:
        sk.addConstraint(constraint("Vertical", line))
    else:
        sk.addConstraint(constraint("Angle", line, math.radians(angle)))


@tool("sketch")
def sketch_add_arc(
    sketch: str,
    cx: float | str,
    cy: float | str,
    radius: float | str,
    start_angle: float,
    end_angle: float,
    lock_ends: bool = True,
    construction: bool = False,
    doc: str | None = None,
) -> dict:
    """Add a circular arc, counter-clockwise from start_angle to end_angle (degrees).

    0 degrees points along +X. Center and radius accept expressions.
    lock_ends: true fixes both end points at the given angles (fully constrained).
               Pass false when the ends will be joined to other geometry with
               sketch_constrain (Coincident / Tangent), otherwise they are over-constrained.
    Points: 1 = start, 2 = end, 3 = center.
    """
    sk = get_sketch(sketch, doc)
    x0, y0, r = resolve(sk, cx), resolve(sk, cy), _positive("radius", resolve(sk, radius))
    if abs((end_angle - start_angle) % 360) < 1e-9:
        raise ToolError("start and end angle are the same; use sketch_add_circle for a full turn")
    index = sk.addGeometry(_arc(x0, y0, r, start_angle, end_angle), construction)
    place_point(sk, index, 3, cx, cy)
    set_datum(sk, sk.addConstraint(fc.Sketcher.Constraint("Radius", index, r)), radius)
    if lock_ends:
        _pin_on_circle(sk, index, 1, radius, r, start_angle)
        _pin_on_circle(sk, index, 2, radius, r, end_angle)
    return {"arc": index, **summary(sk)}


@tool("sketch")
def sketch_add_slot(
    sketch: str,
    x: float | str,
    y: float | str,
    length: float | str,
    width: float | str,
    angle: float = 0,
    construction: bool = False,
    doc: str | None = None,
) -> dict:
    """Add a slot (two half circles joined by straight sides), fully constrained.

    x, y:   center of the first rounded end.
    length: distance between the two end centers; overall length is length + width.
    width:  slot width (the end diameter).
    angle:  direction from the first to the second center in degrees (0 = +X, 90 = +Y).
    Typical use: adjustable screw slots, cable pass-throughs.
    """
    sk = get_sketch(sketch, doc)
    x0, y0 = resolve(sk, x), resolve(sk, y)
    span = _positive("length", resolve(sk, length))
    r = _positive("width", resolve(sk, width)) / 2
    ux, uy = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    x1, y1 = x0 + span * ux, y0 + span * uy
    nx, ny = -uy * r, ux * r
    first = sk.GeometryCount
    line = fc.Part.LineSegment
    for geo in (
        _arc(x0, y0, r, angle + 90, angle + 270),
        line(fc.vec(x0 - nx, y0 - ny), fc.vec(x1 - nx, y1 - ny)),
        _arc(x1, y1, r, angle - 90, angle + 90),
        line(fc.vec(x1 + nx, y1 + ny), fc.vec(x0 + nx, y0 + ny)),
    ):
        sk.addGeometry(geo, construction)
    constraint = fc.Sketcher.Constraint
    sk.addConstraint(
        [constraint("Tangent", first + i, 2, first + (i + 1) % 4, 1) for i in range(4)]
        + [constraint("Equal", first, first + 2)]
    )
    place_point(sk, first, 3, x, y)
    formula = f"{expr(width)} / 2" if _is_expr(width) else None
    add_dimension(sk, "Radius", (first,), r, formula)
    set_datum(sk, sk.addConstraint(constraint("Distance", first, 3, first + 2, 3, span)), length)
    _set_line_angle(sk, first + 1, angle)
    return {"arcs": [first, first + 2], "lines": [first + 1, first + 3], **summary(sk)}


@tool("sketch")
def sketch_add_ellipse(
    sketch: str,
    cx: float | str,
    cy: float | str,
    major: float | str,
    minor: float | str,
    angle: float = 0,
    construction: bool = False,
    doc: str | None = None,
) -> dict:
    """Add an ellipse, fully constrained.

    major, minor: full axis lengths (diameters); major must be larger than minor.
    angle: direction of the major axis in degrees (0 = along X).
    Adds helper geometry for the two axes (construction lines), so indices after the
    ellipse are taken: read them with sketch_info.
    """
    sk = get_sketch(sketch, doc)
    x0, y0 = resolve(sk, cx), resolve(sk, cy)
    a, b = resolve(sk, major) / 2, resolve(sk, minor) / 2
    if not a > b > 0:
        raise ToolError(f"need major > minor > 0, got {2 * a} and {2 * b}")
    ux, uy = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    ellipse = fc.Part.Ellipse(
        fc.vec(x0 + a * ux, y0 + a * uy), fc.vec(x0 - b * uy, y0 + b * ux), fc.vec(x0, y0)
    )
    index = sk.addGeometry(ellipse, construction)
    sk.exposeInternalGeometry(index)
    place_point(sk, index, 3, cx, cy)
    axes = {}
    for con in sk.Constraints:
        if con.Type == "InternalAlignment" and con.Second == index:
            axes[str(con).split(":")[-1].strip("'>")] = con.First
    major_line, minor_line = axes.get("EllipseMajorDiameter"), axes.get("EllipseMinorDiameter")
    if major_line is None or minor_line is None:
        raise ToolError("FreeCAD did not create the ellipse axes; cannot constrain it")
    constraint = fc.Sketcher.Constraint
    set_datum(sk, sk.addConstraint(constraint("Distance", major_line, 2 * a)), major)
    set_datum(sk, sk.addConstraint(constraint("Distance", minor_line, 2 * b)), minor)
    _set_line_angle(sk, major_line, angle)
    return {"ellipse": index, "major_axis": major_line, "minor_axis": minor_line, **summary(sk)}


@tool("sketch")
def sketch_add_polygon(
    sketch: str,
    cx: float | str,
    cy: float | str,
    sides: int,
    size: float | str,
    across_flats: bool = False,
    rotation: float = 0,
    construction: bool = False,
    doc: str | None = None,
) -> dict:
    """Add a regular polygon (triangle, square, hexagon, ...), fully constrained.

    size: diameter of the circle through the corners, or with across_flats=true the
          distance between opposite flat sides (the wrench size of a hex nut).
    rotation: degrees; 0 puts one side flat at the bottom.
    Example: pocket for an M3 nut -> sides=6, size=5.7, across_flats=true.
    Returns the side line indices and the construction circle.
    """
    sk = get_sketch(sketch, doc)
    if not 3 <= sides <= 60:
        raise ToolError("sides must be between 3 and 60")
    x0, y0 = resolve(sk, cx), resolve(sk, cy)
    given = _positive("size", resolve(sk, size))
    shrink = math.cos(math.pi / sides)
    r = given / 2 / shrink if across_flats else given / 2
    step = 360 / sides
    angles = [rotation - 90 - step / 2 + i * step for i in range(sides + 1)]
    corners = [
        (x0 + r * math.cos(math.radians(a)), y0 + r * math.sin(math.radians(a))) for a in angles
    ]
    first = sk.GeometryCount
    for i in range(sides):
        segment = fc.Part.LineSegment(fc.vec(*corners[i]), fc.vec(*corners[i + 1]))
        sk.addGeometry(segment, construction)
    circle = sk.addGeometry(fc.Part.Circle(fc.vec(x0, y0), fc.vec(0, 0, 1), r), True)
    constraint = fc.Sketcher.Constraint
    constraints = []
    for i in range(sides):
        constraints.append(constraint("Coincident", first + i, 2, first + (i + 1) % sides, 1))
        constraints.append(constraint("PointOnObject", first + i, 1, circle))
        if i:
            constraints.append(constraint("Equal", first, first + i))
    sk.addConstraint(constraints)
    place_point(sk, circle, 3, cx, cy)
    formula = None
    if _is_expr(size):
        formula = f"{expr(size)} / cos({180 / sides} deg)" if across_flats else size
    add_dimension(sk, "Diameter", (circle,), 2 * r, formula)
    _set_line_angle(sk, first, rotation)
    return {"lines": list(range(first, first + sides)), "circle": circle, **summary(sk)}


@tool("sketch")
def sketch_add_rounded_rectangle(
    sketch: str,
    x: float | str,
    y: float | str,
    width: float | str,
    height: float | str,
    radius: float | str,
    construction: bool = False,
    doc: str | None = None,
) -> dict:
    """Add an axis-aligned rectangle with rounded corners, fully constrained.

    x, y: lower-left corner of the bounding rectangle. radius must be smaller than half
    of the shorter side. Prefer this over a rectangle plus pd_fillet for outlines with
    vertical rounded corners: it is cheaper and never breaks.
    Geometry order: 4 x (corner arc, line), starting at the lower-left corner.
    """
    sk = get_sketch(sketch, doc)
    x0, y0 = resolve(sk, x), resolve(sk, y)
    w, h = _positive("width", resolve(sk, width)), _positive("height", resolve(sk, height))
    r = _positive("radius", resolve(sk, radius))
    if 2 * r >= min(w, h):
        raise ToolError(f"radius {r} is too large for a {w} x {h} rectangle")
    first = sk.GeometryCount
    line = fc.Part.LineSegment
    x1, y1 = x0 + w, y0 + h
    for geo in (
        _arc(x0 + r, y0 + r, r, 180, 270),
        line(fc.vec(x0 + r, y0), fc.vec(x1 - r, y0)),
        _arc(x1 - r, y0 + r, r, 270, 360),
        line(fc.vec(x1, y0 + r), fc.vec(x1, y1 - r)),
        _arc(x1 - r, y1 - r, r, 0, 90),
        line(fc.vec(x1 - r, y1), fc.vec(x0 + r, y1)),
        _arc(x0 + r, y1 - r, r, 90, 180),
        line(fc.vec(x0, y1 - r), fc.vec(x0, y0 + r)),
    ):
        sk.addGeometry(geo, construction)
    bottom, right, top, left = first + 1, first + 3, first + 5, first + 7
    constraint = fc.Sketcher.Constraint
    # Quarter arcs are pinned by "center level with one end, plumb with the other"
    # instead of Tangent: tangency alone leaves the solver a second, skewed solution.
    level_first = [True, False, True, False]  # is the arc's start level with its center?
    constraints = [constraint("Coincident", first + i, 2, first + (i + 1) % 8, 1) for i in range(8)]
    for corner, start_is_level in enumerate(level_first):
        arc = first + 2 * corner
        first_kind, second_kind = ("Horizontal", "Vertical") if start_is_level else (
            "Vertical", "Horizontal")  # fmt: skip
        constraints.append(constraint(first_kind, arc, 3, arc, 1))
        constraints.append(constraint(second_kind, arc, 3, arc, 2))
    constraints += [constraint("Equal", first, first + i) for i in (2, 4, 6)]
    constraints += [constraint("Horizontal", bottom), constraint("Horizontal", top)]
    constraints += [constraint("Vertical", right), constraint("Vertical", left)]
    sk.addConstraint(constraints)
    set_datum(sk, sk.addConstraint(constraint("Radius", first, r)), radius)
    place_coord(sk, left, 1, x, "x")
    place_coord(sk, bottom, 1, y, "y")
    set_datum(sk, sk.addConstraint(constraint("DistanceX", left, 1, right, 1, w)), width)
    set_datum(sk, sk.addConstraint(constraint("DistanceY", bottom, 1, top, 1, h)), height)
    return {
        "arcs": [first, first + 2, first + 4, first + 6],
        "lines": [bottom, right, top, left],
        **summary(sk),
    }


@tool("sketch")
def sketch_add_point(sketch: str, x: float | str, y: float | str, doc: str | None = None) -> dict:
    """Add a fully constrained reference point to hang other constraints on.

    The point is construction geometry: it does not become part of a profile.
    Reference it in constraints as (index, 1). For hole positions use circles.
    """
    sk = get_sketch(sketch, doc)
    index = sk.addGeometry(fc.Part.Point(fc.vec(resolve(sk, x), resolve(sk, y))), True)
    place_point(sk, index, 1, x, y)
    return {"point": index, **summary(sk)}


@tool("sketch")
def sketch_add_spline(
    sketch: str,
    points: list[list[float]],
    closed: bool = False,
    lock: bool = True,
    construction: bool = False,
    doc: str | None = None,
) -> dict:
    """Add a smooth curve (B-spline) through points [[x, y], ...].

    For organic outlines such as grips and handles. The curve is not parametric: with
    lock=true it is frozen in place (Block constraint) so the sketch stays fully
    constrained; with lock=false it is left free.
    closed: true closes the curve smoothly into a loop.
    """
    sk = get_sketch(sketch, doc)
    if len(points) < (3 if closed else 2):
        raise ToolError("need at least 2 points (3 for a closed curve)")
    curve = fc.Part.BSplineCurve()
    curve.interpolate([fc.vec(*p) for p in points], PeriodicFlag=closed)
    index = sk.addGeometry(curve, construction)
    if lock:
        sk.addConstraint(fc.Sketcher.Constraint("Block", index))
    return {"spline": index, **summary(sk)}
