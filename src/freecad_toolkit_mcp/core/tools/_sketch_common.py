"""Helpers shared by the sketch tool modules (not a tool module itself)."""

import math

from .. import fc
from ..util import get_obj, require_type, resolve

ORIGIN, H_AXIS, V_AXIS = -1, -1, -2  # FreeCAD's fixed geometry ids for origin and axes
ANGLE_TYPES = {"Angle"}


def get_sketch(name, doc=None):
    return require_type(get_obj(name, doc), "Sketcher::SketchObject", "a sketch")


def set_datum(sketch, index, value, kind="Distance"):
    """Give a dimensional constraint a number, or bind it to an expression."""
    if isinstance(value, str):
        sketch.setExpression(f"Constraints[{index}]", value)
    else:
        unit = "deg" if kind in ANGLE_TYPES else "mm"
        sketch.setDatum(index, fc.App.Units.Quantity(f"{float(value)} {unit}"))
    return index


def place_coord(sketch, geo, pos, value, axis):
    """Pin one coordinate ("x" or "y") of point (geo, pos) to a number or expression."""
    constraint = fc.Sketcher.Constraint
    if not isinstance(value, str) and float(value) == 0:
        on_axis = V_AXIS if axis == "x" else H_AXIS
        sketch.addConstraint(constraint("PointOnObject", geo, pos, on_axis))
        return
    kind = "DistanceX" if axis == "x" else "DistanceY"
    index = sketch.addConstraint(constraint(kind, ORIGIN, 1, geo, pos, resolve(sketch, value)))
    set_datum(sketch, index, value)


def place_point(sketch, geo, pos, x, y):
    """Pin point (geo, pos) to coordinates x, y (numbers or expressions)."""
    zero_x = not isinstance(x, str) and float(x) == 0
    zero_y = not isinstance(y, str) and float(y) == 0
    if zero_x and zero_y:
        sketch.addConstraint(fc.Sketcher.Constraint("Coincident", geo, pos, ORIGIN, 1))
        return
    place_coord(sketch, geo, pos, x, "x")
    place_coord(sketch, geo, pos, y, "y")


def expr(value):
    """A dimension as text usable inside a larger expression."""
    return f"({value})" if isinstance(value, str) else repr(float(value))


def add_dimension(sketch, kind, refs, value, expression=None):
    """Add a dimensional constraint; bind it to `expression` if one is given."""
    index = sketch.addConstraint(fc.Sketcher.Constraint(kind, *refs, float(value)))
    if expression is not None:
        sketch.setExpression(f"Constraints[{index}]", expression)
    return index


def constraint_value(sketch, kind, value):
    """Numeric value in the unit FreeCAD's Constraint constructor expects."""
    number = resolve(sketch, value)
    return math.radians(number) if kind in ANGLE_TYPES else number


def summary(sketch):
    """Degrees of freedom after solving: 0 means fully constrained."""
    dof = sketch.solve()
    status = "fully constrained" if dof == 0 else ("solver error" if dof < 0 else "open")
    return {"sketch": sketch.Name, "dof": dof, "status": status}
