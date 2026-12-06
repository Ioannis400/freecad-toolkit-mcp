"""PartDesign pattern tools: repeat features in a line, around an axis, or mirrored."""

from ..registry import tool
from ..util import ToolError, resolve, set_value
from ._pd_common import axis_ref, plane_ref, result
from ._pd_common import features as features_of


def _count(body, value):
    count = resolve(body, value)
    if count < 2 or abs(count - round(count)) > 1e-9:
        raise ToolError(f"count must be a whole number of at least 2, got {count}")
    return value


def _finish(body, feature):
    body.Tip = feature
    return result(feature, body)


def _linear(feature, body, direction, spacing, count, doc, suffix=""):
    """Set one pattern direction. FreeCAD's own "Spacing" mode ignores the second
    direction, so the total length is set instead: spacing x (count - 1)."""
    step = resolve(body, spacing)
    if abs(step) < 1e-9:
        raise ToolError("spacing cannot be 0")
    total = abs(step) * (resolve(body, _count(body, count)) - 1)
    setattr(feature, f"Direction{suffix}", axis_ref(body, direction, None, doc))
    setattr(feature, f"Mode{suffix}", "Extent")
    setattr(feature, f"Reversed{suffix}", step < 0)
    if isinstance(spacing, str) or isinstance(count, str):
        total = f"abs({spacing}) * (({count}) - 1)"
    set_value(feature, f"Length{suffix}", total)
    set_value(feature, f"Occurrences{suffix}", count)


def _polar(feature, body, axis, count, angle, doc):
    feature.Axis = axis_ref(body, axis, None, doc)
    feature.Mode = "Extent"
    set_value(feature, "Angle", angle)
    set_value(feature, "Occurrences", _count(body, count))


@tool("partdesign")
def pd_linear_pattern(
    features: list[str],
    direction: str,
    spacing: float | str,
    count: int | str,
    direction2: str | None = None,
    spacing2: float | str | None = None,
    count2: int | str | None = None,
    name: str = "LinearPattern",
    doc: str | None = None,
) -> dict:
    """Repeat features along a line, or in a grid with a second direction.

    features: what to repeat, e.g. ["Pocket"] or ["Pad001", "Fillet"]; not the first
              feature of the body.
    direction: "x", "y", "z" or a datum line. spacing: distance between neighbours
               (negative to go the other way). count: total including the original.
    direction2 / spacing2 / count2: optional second direction for a grid.
    spacing and count accept expressions: count="Params.Slots".
    Example: 5 vent slots every 6 mm along X -> direction="x", spacing=6, count=5.
    """
    originals, body = features_of(features, doc)
    feature = body.newObject("PartDesign::LinearPattern", name)
    feature.Originals = originals
    _linear(feature, body, direction, spacing, count, doc)
    if direction2:
        if spacing2 is None or count2 is None:
            raise ToolError("direction2 needs spacing2 and count2")
        _linear(feature, body, direction2, spacing2, count2, doc, suffix="2")
    return _finish(body, feature)


@tool("partdesign")
def pd_polar_pattern(
    features: list[str],
    count: int | str,
    axis: str = "z",
    angle: float | str = 360,
    name: str = "PolarPattern",
    doc: str | None = None,
) -> dict:
    """Repeat features around an axis (bolt circles, spokes, gear-like shapes).

    count: total number including the original; accepts an expression.
    axis:  "x", "y", "z" or a datum line (pd_datum_line) for an axis elsewhere.
    angle: total angle in degrees; 360 spaces the instances evenly around a full turn.
    """
    originals, body = features_of(features, doc)
    feature = body.newObject("PartDesign::PolarPattern", name)
    feature.Originals = originals
    _polar(feature, body, axis, count, angle, doc)
    return _finish(body, feature)


@tool("partdesign")
def pd_mirror(
    features: list[str],
    plane: str = "YZ",
    name: str = "Mirrored",
    doc: str | None = None,
) -> dict:
    """Mirror features across a plane, keeping the originals.

    plane: "XY", "XZ", "YZ" or a datum plane. Model one half of a symmetric part around
    the origin, then mirror the features across the middle plane.
    """
    originals, body = features_of(features, doc)
    feature = body.newObject("PartDesign::Mirrored", name)
    feature.Originals = originals
    feature.MirrorPlane = plane_ref(body, plane, doc)
    return _finish(body, feature)


@tool("partdesign")
def pd_multi_transform(
    features: list[str],
    steps: list[dict],
    name: str = "MultiTransform",
    doc: str | None = None,
) -> dict:
    """Combine several pattern steps: each step repeats the result of the one before.

    steps: list of
      {"type": "linear", "direction": "x", "spacing": 10, "count": 3}
      {"type": "polar", "axis": "z", "count": 6, "angle": 360}
      {"type": "mirror", "plane": "YZ"}
    Example: a hole mirrored left/right, then repeated 4 times along Y ->
      [{"type": "mirror", "plane": "YZ"},
       {"type": "linear", "direction": "y", "spacing": 20, "count": 4}]
    """
    originals, body = features_of(features, doc)
    if not steps:
        raise ToolError("steps is empty")
    feature = body.newObject("PartDesign::MultiTransform", name)
    feature.Originals = originals
    transformations = []
    for number, step in enumerate(steps):
        kind = step.get("type")
        try:
            if kind == "linear":
                sub = body.newObject("PartDesign::LinearPattern", f"{name}_Linear")
                _linear(sub, body, step["direction"], step["spacing"], step["count"], doc)
            elif kind == "polar":
                sub = body.newObject("PartDesign::PolarPattern", f"{name}_Polar")
                _polar(sub, body, step.get("axis", "z"), step["count"], step.get("angle", 360), doc)
            elif kind == "mirror":
                sub = body.newObject("PartDesign::Mirrored", f"{name}_Mirror")
                sub.MirrorPlane = plane_ref(body, step.get("plane", "YZ"), doc)
            else:
                raise ToolError(f'step {number}: type must be "linear", "polar" or "mirror"')
        except KeyError as exc:
            raise ToolError(f"step {number} ({kind}) is missing {exc}") from exc
        transformations.append(sub)
    feature.Transformations = transformations
    return {**_finish(body, feature), "steps": [t.Name for t in transformations]}
