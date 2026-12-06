"""Sketch geometry tools: create sketches and add shapes.

Dimension arguments accept a number (mm) or an expression string such as
"Params.Width - 2*Params.Wall". Shapes added with dimensions come out fully constrained.
"""

from .. import fc
from ..registry import tool
from ..util import ToolError, get_obj, require_type, resolve, set_value
from ._pd_common import plane_ref
from ._sketch_common import get_sketch, place_point, set_datum, summary


@tool("sketch")
def sketch_create(
    body: str,
    plane: str = "XY",
    name: str = "Sketch",
    offset: float | str = 0,
    doc: str | None = None,
) -> dict:
    """Create an empty sketch in a body, attached to one of the body's origin planes.

    plane:  "XY", "XZ" or "YZ", or the name of a datum plane made with pd_datum_plane
            (for sketches on tilted planes).
    offset: distance along the plane normal (number or expression). Use it instead of
            attaching to a face: origin planes never change, face names do.
            Example: a pocket sketch on top of a part -> plane="XY", offset="Params.Height".
    """
    b = require_type(get_obj(body, doc), "PartDesign::Body", "a PartDesign body")
    support, _ = plane_ref(b, plane, doc)
    sketch = b.newObject("Sketcher::SketchObject", name)
    sketch.AttachmentSupport = [(support, "")]
    sketch.MapMode = "FlatFace"
    if offset != 0:
        if isinstance(offset, str):
            resolve(b, offset)
            sketch.setExpression(".AttachmentOffset.Base.z", offset)
        else:
            placement = sketch.AttachmentOffset
            placement.Base.z = float(offset)
            sketch.AttachmentOffset = placement
    return {"sketch": sketch.Name, "body": b.Name, "plane": plane}


@tool("sketch")
def sketch_add_rectangle(
    sketch: str,
    x: float | str,
    y: float | str,
    width: float | str,
    height: float | str,
    construction: bool = False,
    doc: str | None = None,
) -> dict:
    """Add an axis-aligned rectangle, fully constrained.

    x, y: lower-left corner. width (along X) and height (along Y) must be positive.
    Any of the four may be an expression, e.g. x="2*Params.Wall + Params.Slot".
    Returns the four line indices (bottom, right, top, left).
    """
    sk = get_sketch(sketch, doc)
    x0, y0 = resolve(sk, x), resolve(sk, y)
    w, h = resolve(sk, width), resolve(sk, height)
    if w <= 0 or h <= 0:
        raise ToolError(f"width and height must be positive, got {w} x {h}")
    first = sk.GeometryCount
    corners = [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]
    for i in range(4):
        start, end = corners[i], corners[(i + 1) % 4]
        sk.addGeometry(fc.Part.LineSegment(fc.vec(*start), fc.vec(*end)), construction)
    constraint = fc.Sketcher.Constraint
    sk.addConstraint(
        [constraint("Coincident", first + i, 2, first + (i + 1) % 4, 1) for i in range(4)]
        + [constraint("Horizontal", first), constraint("Horizontal", first + 2)]
        + [constraint("Vertical", first + 1), constraint("Vertical", first + 3)]
    )
    place_point(sk, first, 1, x, y)
    set_datum(sk, sk.addConstraint(constraint("DistanceX", first, 1, first, 2, w)), width)
    set_datum(sk, sk.addConstraint(constraint("DistanceY", first + 1, 1, first + 1, 2, h)), height)
    return {"lines": list(range(first, first + 4)), **summary(sk)}


@tool("sketch")
def sketch_add_circle(
    sketch: str,
    cx: float | str,
    cy: float | str,
    diameter: float | str,
    construction: bool = False,
    doc: str | None = None,
) -> dict:
    """Add a circle, fully constrained by center position and diameter.

    For holes prefer this plus pd_pocket, or pd_hole for threaded/counterbored holes.
    """
    sk = get_sketch(sketch, doc)
    x0, y0, d = resolve(sk, cx), resolve(sk, cy), resolve(sk, diameter)
    if d <= 0:
        raise ToolError(f"diameter must be positive, got {d}")
    index = sk.addGeometry(fc.Part.Circle(fc.vec(x0, y0), fc.vec(0, 0, 1), d / 2), construction)
    place_point(sk, index, 3, cx, cy)
    set_datum(sk, sk.addConstraint(fc.Sketcher.Constraint("Diameter", index, d)), diameter)
    return {"circle": index, **summary(sk)}


@tool("sketch")
def sketch_add_line(
    sketch: str,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    construction: bool = False,
    doc: str | None = None,
) -> dict:
    """Add a single line segment without constraints. Constrain it with sketch_constrain.

    construction=True makes a helper line that is not part of the profile.
    """
    sk = get_sketch(sketch, doc)
    index = sk.addGeometry(fc.Part.LineSegment(fc.vec(x1, y1), fc.vec(x2, y2)), construction)
    return {"line": index, **summary(sk)}


@tool("sketch")
def sketch_add_polyline(
    sketch: str,
    points: list[list[float | str]],
    closed: bool = True,
    pin: bool = False,
    construction: bool = False,
    doc: str | None = None,
) -> dict:
    """Add connected line segments through points [[x, y], ...].

    Consecutive segments are joined with coincident constraints; closed=True also joins
    the last point to the first.
    pin=false: coordinates are plain numbers; horizontal/vertical segments get that
               constraint and you add dimensions afterwards with sketch_constrain.
    pin=true:  every corner is fixed at its coordinates, which may be expressions, so the
               profile is fully constrained and parametric in one call. Best for free
               outlines such as a revolve profile:
               [[0, 0], ["Params.Dia / 2", 0], ["Params.Dia / 2", "Params.Height"], ...]
    """
    sk = get_sketch(sketch, doc)
    if len(points) < 2 or (closed and len(points) < 3):
        raise ToolError("need at least 2 points (3 for a closed profile)")
    if not pin and any(isinstance(v, str) for point in points for v in point):
        raise ToolError("expressions as coordinates need pin=true")
    xy = [(resolve(sk, p[0]), resolve(sk, p[1])) for p in points]
    last = len(points) if closed else len(points) - 1
    pairs = [(i, (i + 1) % len(points)) for i in range(last)]
    first = sk.GeometryCount
    constraint = fc.Sketcher.Constraint
    constraints = []
    for i, (a, b) in enumerate(pairs):
        start, end = xy[a], xy[b]
        if abs(start[0] - end[0]) + abs(start[1] - end[1]) < 1e-9:
            raise ToolError(f"points {a} and {b} are identical")
        sk.addGeometry(fc.Part.LineSegment(fc.vec(*start), fc.vec(*end)), construction)
        if not pin and abs(start[1] - end[1]) < 1e-9:
            constraints.append(constraint("Horizontal", first + i))
        elif not pin and abs(start[0] - end[0]) < 1e-9:
            constraints.append(constraint("Vertical", first + i))
        if i > 0:
            constraints.append(constraint("Coincident", first + i - 1, 2, first + i, 1))
    if closed:
        constraints.append(constraint("Coincident", first + len(pairs) - 1, 2, first, 1))
    sk.addConstraint(constraints)
    if pin:
        for i, (a, _) in enumerate(pairs):
            place_point(sk, first + i, 1, *points[a])
        if not closed:
            place_point(sk, first + len(pairs) - 1, 2, *points[-1])
    return {"lines": list(range(first, first + len(pairs))), **summary(sk)}


@tool("sketch")
def sketch_set_offset(sketch: str, offset: float | str, doc: str | None = None) -> dict:
    """Move a sketch along its plane normal (number or expression)."""
    sk = get_sketch(sketch, doc)
    if isinstance(offset, str):
        set_value(sk, ".AttachmentOffset.Base.z", offset)
    else:
        sk.setExpression(".AttachmentOffset.Base.z", None)
        placement = sk.AttachmentOffset
        placement.Base.z = float(offset)
        sk.AttachmentOffset = placement
    return {"sketch": sk.Name, "offset": offset}
