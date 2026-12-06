"""Part tools: primitive solids, booleans between objects, placement, copies.

These work on whole objects outside the PartDesign feature tree. Use them for quick
helper solids, for combining imported geometry, and for arranging bodies.
"""

from .. import fc
from ..registry import tool
from ..util import ToolError, get_doc, get_obj, resolve, set_value, shape_of

_BOOLEANS = {"fuse": "Part::MultiFuse", "cut": "Part::Cut", "common": "Part::MultiCommon"}
_AXES = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}


def _primitive(type_id, name, dimensions, position, doc):
    d = get_doc(doc)
    obj = d.addObject(type_id, name)
    for prop, value in dimensions.items():
        if resolve(obj, value) <= 0 and prop != "Radius2":
            raise ToolError(f"{prop} must be positive")
        set_value(obj, prop, value)
    _move(obj, position, None, 0)
    return {"object": obj.Name, "type": type_id}


def _move(obj, position, axis, angle):
    """Set the placement; position entries may be expressions."""
    numbers = [resolve(obj, v) for v in position]
    rotation = fc.App.Rotation(fc.vec(*_AXES[axis]), angle) if axis else obj.Placement.Rotation
    obj.Placement = fc.App.Placement(fc.vec(*numbers), rotation)
    for key, value in zip("xyz", position, strict=True):
        obj.setExpression(f".Placement.Base.{key}", value if isinstance(value, str) else None)


@tool("part")
def part_box(
    length: float | str,
    width: float | str,
    height: float | str,
    x: float | str = 0,
    y: float | str = 0,
    z: float | str = 0,
    name: str = "Box",
    doc: str | None = None,
) -> dict:
    """Create a box: length along X, width along Y, height along Z; corner at (x, y, z).

    All values accept expressions. For printable parts prefer a PartDesign body
    (pd_body + sketch + pd_pad); use primitives for helper and cutting solids.
    """
    dimensions = {"Length": length, "Width": width, "Height": height}
    return _primitive("Part::Box", name, dimensions, [x, y, z], doc)


@tool("part")
def part_cylinder(
    radius: float | str,
    height: float | str,
    x: float | str = 0,
    y: float | str = 0,
    z: float | str = 0,
    name: str = "Cylinder",
    doc: str | None = None,
) -> dict:
    """Create a cylinder standing on (x, y, z) with its axis along Z.

    Turn it with part_place to point along another axis.
    """
    return _primitive("Part::Cylinder", name, {"Radius": radius, "Height": height}, [x, y, z], doc)


@tool("part")
def part_sphere(
    radius: float | str,
    x: float | str = 0,
    y: float | str = 0,
    z: float | str = 0,
    name: str = "Sphere",
    doc: str | None = None,
) -> dict:
    """Create a sphere centered at (x, y, z)."""
    return _primitive("Part::Sphere", name, {"Radius": radius}, [x, y, z], doc)


@tool("part")
def part_cone(
    radius_bottom: float | str,
    radius_top: float | str,
    height: float | str,
    x: float | str = 0,
    y: float | str = 0,
    z: float | str = 0,
    name: str = "Cone",
    doc: str | None = None,
) -> dict:
    """Create a cone or truncated cone standing on (x, y, z), axis along Z.

    radius_top = 0 gives a pointed cone. The two radii must differ.
    """
    dimensions = {"Radius1": radius_bottom, "Height": height}
    result = _primitive("Part::Cone", name, dimensions, [x, y, z], doc)
    obj = get_obj(result["object"], doc)
    if resolve(obj, radius_top) < 0:
        raise ToolError("radius_top cannot be negative")
    set_value(obj, "Radius2", radius_top)
    return result


@tool("part")
def part_torus(
    radius: float | str,
    tube_radius: float | str,
    x: float | str = 0,
    y: float | str = 0,
    z: float | str = 0,
    name: str = "Torus",
    doc: str | None = None,
) -> dict:
    """Create a torus (ring) lying flat around (x, y, z).

    radius: from the center to the middle of the tube; tube_radius: the tube itself.
    """
    dimensions = {"Radius1": radius, "Radius2": tube_radius}
    return _primitive("Part::Torus", name, dimensions, [x, y, z], doc)


@tool("part")
def part_boolean(
    operation: str,
    base: str,
    tools: list[str],
    name: str | None = None,
    doc: str | None = None,
) -> dict:
    """Combine whole objects: "fuse" (union), "cut" (base minus tools), "common" (overlap).

    base, tools: any solids: bodies, primitives, imported parts. The result is a new
    object that stays linked to its inputs (they are hidden, not deleted), so moving or
    changing an input updates the result.
    Inside one PartDesign body use pd_boolean instead.
    """
    d = get_doc(doc)
    if operation not in _BOOLEANS:
        raise ToolError(f"operation must be one of {sorted(_BOOLEANS)}")
    if not tools:
        raise ToolError("pass at least one tool object")
    first = get_obj(base, doc)
    others = [get_obj(t, doc) for t in tools]
    for item in [first, *others]:
        shape_of(item)
    if operation == "cut" and len(others) > 1:
        cutter = d.addObject("Part::MultiFuse", f"{name or 'Cut'}_Tools")
        cutter.Shapes = others
        others = [cutter]
    result = d.addObject(_BOOLEANS[operation], name or operation.capitalize())
    if operation == "cut":
        result.Base, result.Tool = first, others[0]
    else:
        result.Shapes = [first, *others]
    for item in [first, *others]:
        item.Visibility = False
    return {"object": result.Name, "type": result.TypeId}


@tool("part")
def part_place(
    obj: str,
    x: float | str = 0,
    y: float | str = 0,
    z: float | str = 0,
    axis: str | None = None,
    angle: float = 0,
    relative: bool = False,
    doc: str | None = None,
) -> dict:
    """Move and/or rotate a whole object (a body, a primitive, an imported part).

    x, y, z: new position of the object's origin; expressions allowed.
    axis, angle: rotation in degrees around "x", "y" or "z" through the object's origin.
                 Leave axis out to keep the current rotation.
    relative: true adds the move and the rotation to the current placement instead of
              replacing it.
    Examples: lay a part on its side for printing -> axis="x", angle=90.
              Put two bodies next to each other -> part_place("Lid", x=120).
    Do not use it on features or sketches inside a body.
    """
    target = get_obj(obj, doc)
    if axis is not None and axis not in _AXES:
        raise ToolError('axis must be "x", "y" or "z"')
    if target.TypeId.startswith(("PartDesign::", "Sketcher::")) and target.TypeId != (
        "PartDesign::Body"
    ):
        raise ToolError(f"{target.Name} is inside a body; move the body or edit the sketch")
    if relative:
        if any(isinstance(v, str) for v in (x, y, z)):
            raise ToolError("relative moves need plain numbers")
        step = fc.App.Placement(
            fc.vec(x, y, z), fc.App.Rotation(fc.vec(*_AXES[axis or "z"]), angle if axis else 0)
        )
        for key in "xyz":
            target.setExpression(f".Placement.Base.{key}", None)
        target.Placement = step.multiply(target.Placement)
    else:
        _move(target, [x, y, z], axis, angle)
    placement = target.Placement
    return {
        "object": target.Name,
        "position": [round(v, 4) for v in placement.Base],
        "rotation_axis": [round(v, 4) for v in placement.Rotation.Axis],
        "rotation_angle": round(placement.Rotation.Angle * 57.29577951308232, 4),
    }


@tool("part")
def part_copy(
    obj: str,
    name: str | None = None,
    linked: bool = False,
    doc: str | None = None,
) -> dict:
    """Duplicate an object.

    linked=false: a frozen copy of the current shape; it no longer follows the original.
                  Good for keeping a variant, or as input for print_split.
    linked=true:  a lightweight link that always shows the original's current shape and
                  can be placed separately (several identical parts on one print bed).
    """
    d = get_doc(doc)
    source = get_obj(obj, doc)
    shape = shape_of(source)
    if linked:
        copy = d.addObject("App::Link", name or f"{source.Name}_Link")
        copy.LinkedObject = source
    else:
        copy = d.addObject("Part::Feature", name or f"{source.Name}_Copy")
        copy.Shape = shape.copy()
    return {"object": copy.Name, "linked": linked, "source": source.Name}


@tool("part")
def part_compound(objects: list[str], name: str = "Compound", doc: str | None = None) -> dict:
    """Group several objects into one compound without merging them.

    The members keep their own shapes (unlike part_boolean "fuse"). Useful to export a
    multi-part print plate as one file or to move a set of parts together.
    """
    d = get_doc(doc)
    if len(objects) < 2:
        raise ToolError("pass at least two objects")
    members = [get_obj(n, doc) for n in objects]
    for member in members:
        shape_of(member)
    compound = d.addObject("Part::Compound", name)
    compound.Links = members
    return {"object": compound.Name, "members": [m.Name for m in members]}
