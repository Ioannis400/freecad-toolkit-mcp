"""PartDesign tools that modify the current solid or the feature tree: shell, draft,
body booleans, editing, reordering and suppressing features."""

from .. import fc
from ..registry import tool
from ..util import ToolError, get_obj, resolve, set_value
from ._pd_common import body_of, get_body, keep_query, pick_faces, plane_ref, result, tip_of

_TEXT_TYPES = {"App::PropertyEnumeration", "App::PropertyString", "App::PropertyBool"}
_OPERATIONS = {"fuse": "Fuse", "cut": "Cut", "common": "Common"}


@tool("partdesign")
def pd_thickness(
    body: str,
    thickness: float | str,
    faces: list[str] | None = None,
    where: dict | None = None,
    outward: bool = False,
    name: str = "Thickness",
    doc: str | None = None,
) -> dict:
    """Hollow out the body, leaving walls of the given thickness (boxes, housings, cups).

    thickness: number or expression, e.g. "Params.Wall".
    where / faces: the faces to remove, i.e. the open sides. Usually the top:
                   where={"normal": "+z", "z": "Params.Height"}.
    outward: false keeps the outer size and hollows inwards; true grows the walls outwards.
    Apply it before fillets and small details; it fails on complicated shapes.
    """
    b = get_body(body, doc)
    base = tip_of(b)
    names = pick_faces(b, faces, where)
    if resolve(b, thickness) <= 0:
        raise ToolError("thickness must be positive")
    feature = b.newObject("PartDesign::Thickness", name)
    feature.Base = (base, names)
    set_value(feature, "Value", thickness)
    feature.Reversed = not outward
    feature.Join = "Intersection"
    keep_query(feature, "faces", faces, where)
    return {**result(feature, b), "open_faces": len(names)}


@tool("partdesign")
def pd_draft(
    body: str,
    angle: float | str,
    faces: list[str] | None = None,
    where: dict | None = None,
    neutral_plane: str = "XY",
    reversed: bool = False,
    name: str = "Draft",
    doc: str | None = None,
) -> dict:
    """Tilt side faces by an angle (taper), e.g. so stacked parts nest or come off a mould.

    angle: degrees, number or expression.
    where / faces: the faces to tilt, e.g. all vertical sides with where={"normal": "+x"}
                   one direction at a time, or explicit names from select_faces.
    neutral_plane: "XY", "XZ", "YZ" or a datum plane; where the faces cross this plane
                   they keep their position.
    reversed: tilt the other way (outwards instead of inwards).
    """
    b = get_body(body, doc)
    base = tip_of(b)
    names = pick_faces(b, faces, where)
    feature = b.newObject("PartDesign::Draft", name)
    feature.Base = (base, names)
    set_value(feature, "Angle", angle)
    feature.NeutralPlane = plane_ref(b, neutral_plane, doc)
    feature.Reversed = reversed
    keep_query(feature, "faces", faces, where)
    return {**result(feature, b), "faces": len(names)}


@tool("partdesign")
def pd_boolean(
    body: str,
    tools: list[str],
    operation: str = "cut",
    name: str = "Boolean",
    doc: str | None = None,
) -> dict:
    """Combine a body with other bodies: fuse them in, cut them out, or keep the overlap.

    tools: names of the other bodies; they become part of `body` and are hidden.
    operation: "fuse", "cut" or "common".
    Typical use: model a negative shape (a plug, a nut trap) as its own body and cut it
    out of several parts. For independent solids that are not PartDesign bodies use
    part_boolean.
    """
    b = get_body(body, doc)
    if operation not in _OPERATIONS:
        raise ToolError(f"operation must be one of {sorted(_OPERATIONS)}")
    others = [get_body(t, doc) for t in tools]
    if not others or b in others:
        raise ToolError("pass one or more other bodies as tools")
    tip_of(b)
    feature = b.newObject("PartDesign::Boolean", name)
    feature.Type = _OPERATIONS[operation]
    feature.addObjects(others)
    for other in others:
        other.Visibility = False
    return result(feature, b)


@tool("partdesign")
def pd_edit(feature: str, values: dict, doc: str | None = None) -> dict:
    """Change properties of an existing feature instead of deleting and rebuilding it.

    values: property -> new value. Numbers are set directly, strings on dimensions become
    expressions. Common properties: Pad/Pocket "Length", "Type" ("Length", "ThroughAll"),
    "Reversed"; Fillet "Radius"; Chamfer "Size"; Revolution "Angle"; patterns
    "Occurrences", "Length", "Angle"; Hole "Diameter", "Depth".
    Example: {"Length": "Params.Height * 2", "Reversed": true}
    get_object lists every property of a feature.
    """
    obj = get_obj(feature, doc)
    if not values:
        raise ToolError("values is empty")
    for prop, value in values.items():
        if prop not in obj.PropertiesList:
            raise ToolError(f"{obj.Name} has no property {prop!r}; see get_object")
        kind = obj.getTypeIdOfProperty(prop)
        if kind in _TEXT_TYPES or not isinstance(value, (int, float, str)):
            try:
                setattr(obj, prop, value)
            except Exception as exc:
                options = ""
                if kind == "App::PropertyEnumeration":
                    options = f"; allowed: {obj.getEnumerationsOfProperty(prop)}"
                raise ToolError(f"cannot set {prop} to {value!r}: {exc}{options}") from exc
        else:
            set_value(obj, prop, value)
    return {"feature": obj.Name, "changed": sorted(values)}


@tool("partdesign")
def pd_set_tip(body: str, feature: str, doc: str | None = None) -> dict:
    """Choose the feature that represents the body's shape; new features go after it.

    Features after the tip are ignored. Use it to insert a feature earlier in the
    history: set the tip back, add the feature, then set the tip to the last one again.
    """
    b = get_body(body, doc)
    target = get_obj(feature, doc)
    if body_of(target) != b:
        raise ToolError(f"{target.Name} does not belong to {b.Name}")
    b.Tip = target
    return {"body": b.Name, "tip": target.Name}


@tool("partdesign")
def pd_move_feature(feature: str, after: str, doc: str | None = None) -> dict:
    """Move a feature to a different position in the body's history, right after `after`.

    Only valid if the feature does not depend on anything that would then come later;
    otherwise the call is rolled back. Fillets and chamfers belong at the end.
    """
    obj, target = get_obj(feature, doc), get_obj(after, doc)
    b = body_of(obj)
    if body_of(target) != b or obj == target:
        raise ToolError("feature and `after` must be two different features of the same body")
    was_tip = b.Tip == obj
    b.removeObject(obj)
    b.insertObject(obj, target, True)
    solids = [o for o in b.Group if o.isDerivedFrom("PartDesign::Feature")]
    if was_tip or b.Tip is None:
        b.Tip = solids[-1]
    for item in solids:
        item.touch()
    return {"feature": obj.Name, "after": target.Name, "order": [o.Name for o in solids]}


@tool("partdesign")
def pd_suppress(feature: str, suppressed: bool = True, doc: str | None = None) -> dict:
    """Switch a feature off without deleting it (or on again with suppressed=false).

    Good for trying a variant, e.g. the part without its fillets, or for finding out
    which feature causes a problem.
    """
    obj = get_obj(feature, doc)
    if "Suppressed" not in obj.PropertiesList:
        raise ToolError(f"{obj.Name} ({obj.TypeId}) cannot be suppressed")
    obj.Suppressed = suppressed
    return {"feature": obj.Name, "suppressed": suppressed}


def _datum(body, type_id, name, position, doc):
    b = get_body(body, doc)
    datum = b.newObject(type_id, name)
    datum.MapMode = "Deactivated"
    for axis, value in zip("xyz", position, strict=True):
        if isinstance(value, str):
            resolve(b, value)
            datum.setExpression(f".Placement.Base.{axis}", value)
    return b, datum


def _numbers(context, position):
    return [resolve(context, v) for v in position]


@tool("partdesign")
def pd_datum_plane(
    body: str,
    base: str = "XY",
    offset: float | str = 0,
    tilt_axis: str = "x",
    tilt: float = 0,
    name: str = "DatumPlane",
    doc: str | None = None,
) -> dict:
    """Create a reference plane, parallel to an origin plane or tilted, to sketch on.

    base: "XY", "XZ" or "YZ". offset: distance along the base plane's normal (number or
    expression). tilt: degrees to rotate the plane around tilt_axis ("x", "y" or "z"),
    for features on slanted surfaces.
    Use the returned name as `plane` in sketch_create, as mirror plane or neutral plane.
    A plain parallel offset does not need a datum: sketch_create has `offset`.
    """
    rotations = {"XY": (0, 0, 0), "XZ": (0, 0, 90), "YZ": (90, 0, 90)}  # yaw, pitch, roll
    normals = {"XY": "z", "XZ": "y", "YZ": "x"}
    key = base.upper()
    if key not in rotations or tilt_axis.lower() not in "xyz":
        raise ToolError('base must be "XY", "XZ" or "YZ" and tilt_axis "x", "y" or "z"')
    position = [offset if axis == normals[key] else 0 for axis in "xyz"]
    b, datum = _datum(body, "PartDesign::Plane", name, position, doc)
    spin = fc.App.Rotation(fc.vec(*[float(a == tilt_axis.lower()) for a in "xyz"]), tilt)
    rotation = spin.multiply(fc.App.Rotation(*rotations[key]))
    datum.Placement = fc.App.Placement(fc.vec(*_numbers(b, position)), rotation)
    return {"plane": datum.Name, "body": b.Name}


@tool("partdesign")
def pd_datum_line(
    body: str,
    direction: str = "z",
    x: float | str = 0,
    y: float | str = 0,
    z: float | str = 0,
    name: str = "DatumLine",
    doc: str | None = None,
) -> dict:
    """Create a reference axis through point (x, y, z), parallel to a body axis.

    direction: "x", "y" or "z". Coordinates accept expressions.
    Use the returned name as `axis` in pd_revolution, pd_groove, pd_helix or
    pd_polar_pattern when the rotation axis is not one of the body's own axes.
    """
    turns = {"x": ((0, 1, 0), 90), "y": ((1, 0, 0), -90), "z": ((0, 0, 1), 0)}
    if direction.lower() not in turns:
        raise ToolError('direction must be "x", "y" or "z"')
    b, datum = _datum(body, "PartDesign::Line", name, [x, y, z], doc)
    axis, angle = turns[direction.lower()]
    rotation = fc.App.Rotation(fc.vec(*axis), angle)
    datum.Placement = fc.App.Placement(fc.vec(*_numbers(b, [x, y, z])), rotation)
    return {"line": datum.Name, "body": b.Name}


@tool("partdesign")
def pd_datum_point(
    body: str,
    x: float | str = 0,
    y: float | str = 0,
    z: float | str = 0,
    name: str = "DatumPoint",
    doc: str | None = None,
) -> dict:
    """Create a reference point at (x, y, z); coordinates accept expressions.

    Mostly a visible marker for the user, or a measuring reference for measure_distance.
    """
    b, datum = _datum(body, "PartDesign::Point", name, [x, y, z], doc)
    datum.Placement = fc.App.Placement(fc.vec(*_numbers(b, [x, y, z])), fc.App.Rotation())
    return {"point": datum.Name, "body": b.Name}
