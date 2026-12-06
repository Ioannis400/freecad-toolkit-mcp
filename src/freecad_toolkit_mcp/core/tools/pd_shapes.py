"""PartDesign shape features: revolve, loft, sweep, helix and holes.

Each feature either adds material or, with cut=true, removes it.
"""

from ..registry import tool
from ..util import ToolError, set_value
from ._pd_common import axis_ref, body_of, closed_profile, get_sketch_obj, result, set_direction

_HEADS = {"none": "None", "counterbore": "Counterbore", "countersink": "Countersink"}
_FITS = {"close": "Fine", "normal": "Medium", "loose": "Coarse"}


def _revolve(type_id, sketch, axis, angle, name, symmetric, reversed_, doc):
    sk = closed_profile(sketch, doc)
    body = body_of(sk)
    feature = body.newObject(type_id, name)
    feature.Profile = sk
    feature.ReferenceAxis = axis_ref(body, axis, sk, doc)
    set_value(feature, "Angle", angle)
    set_direction(feature, symmetric, reversed_)
    sk.Visibility = False
    return result(feature, body)


@tool("partdesign")
def pd_revolution(
    sketch: str,
    axis: str = "v",
    angle: float | str = 360,
    name: str = "Revolution",
    symmetric: bool = False,
    reversed: bool = False,
    doc: str | None = None,
) -> dict:
    """Spin a closed sketch profile around an axis to add material (knobs, wheels, cups).

    axis: "v" or "h" = the sketch's own vertical/horizontal axis, "x"/"y"/"z" = a body
          axis, or the name of a datum line. The profile must lie on one side of the
          axis and must not cross it.
    angle: degrees, number or expression; 360 makes a full turn.
    """
    return _revolve("PartDesign::Revolution", sketch, axis, angle, name, symmetric, reversed, doc)


@tool("partdesign")
def pd_groove(
    sketch: str,
    axis: str = "v",
    angle: float | str = 360,
    name: str = "Groove",
    symmetric: bool = False,
    reversed: bool = False,
    doc: str | None = None,
) -> dict:
    """Spin a closed sketch profile around an axis and cut it out (O-ring grooves, necks).

    Same arguments as pd_revolution. The sketch is usually on a plane that contains the
    axis of the round part, e.g. plane "XZ" with axis "v" for a part turned around Z.
    """
    return _revolve("PartDesign::Groove", sketch, axis, angle, name, symmetric, reversed, doc)


@tool("partdesign")
def pd_loft(
    sections: list[str],
    ruled: bool = False,
    closed: bool = False,
    cut: bool = False,
    name: str = "Loft",
    doc: str | None = None,
) -> dict:
    """Blend through two or more closed sketches on different planes (funnels, adapters).

    sections: sketch names in order; put them on parallel planes with sketch_create and
              different offsets. Each sketch needs exactly one closed profile.
    ruled: straight surfaces between sections instead of smooth ones.
    closed: connect the last section back to the first.
    cut: remove the lofted volume instead of adding it.
    """
    if len(sections) < 2:
        raise ToolError("a loft needs at least two section sketches")
    sketches = [closed_profile(s, doc) for s in sections]
    body = body_of(sketches[0])
    kind = "PartDesign::SubtractiveLoft" if cut else "PartDesign::AdditiveLoft"
    feature = body.newObject(kind, name)
    feature.Profile = sketches[0]
    feature.Sections = sketches[1:]
    feature.Ruled, feature.Closed = ruled, closed
    for sk in sketches:
        sk.Visibility = False
    return result(feature, body)


@tool("partdesign")
def pd_sweep(
    profile: str,
    path: str,
    cut: bool = False,
    name: str = "Sweep",
    doc: str | None = None,
) -> dict:
    """Move a closed profile sketch along a path sketch (pipes, handles, cable channels).

    profile: closed sketch, placed at the start of the path and perpendicular to it.
    path:    open or closed sketch with one continuous line; use tangent arcs for bends,
             sharp corners are mitred.
    cut: remove the swept volume instead of adding it.
    """
    section = closed_profile(profile, doc)
    spine = get_sketch_obj(path, doc)
    if spine.Shape.isNull() or not spine.Shape.Edges:
        raise ToolError(f"{spine.Name} is empty; draw the path first")
    body = body_of(section)
    kind = "PartDesign::SubtractivePipe" if cut else "PartDesign::AdditivePipe"
    feature = body.newObject(kind, name)
    feature.Profile = section
    feature.Spine = (spine, [])
    feature.Mode = "Frenet"
    feature.Transition = "Right corner"
    section.Visibility = spine.Visibility = False
    return result(feature, body)


@tool("partdesign")
def pd_helix(
    sketch: str,
    pitch: float | str,
    height: float | str,
    axis: str = "v",
    left_handed: bool = False,
    cut: bool = False,
    name: str = "Helix",
    doc: str | None = None,
) -> dict:
    """Sweep a profile along a helix: springs, and threads that actually print.

    sketch: closed profile next to the axis, e.g. a small triangle for a thread, drawn on
            a plane that contains the axis (plane "XZ" with axis "v" for a thread along Z).
    pitch:  distance between turns; height: total length along the axis.
    cut: true cuts the helix out of the body (a thread on a rod or in a hole).
    The profile must be smaller than the pitch or the turns overlap and the call fails.
    """
    sk = closed_profile(sketch, doc)
    body = body_of(sk)
    kind = "PartDesign::SubtractiveHelix" if cut else "PartDesign::AdditiveHelix"
    feature = body.newObject(kind, name)
    feature.Profile = sk
    feature.ReferenceAxis = axis_ref(body, axis, sk, doc)
    feature.Mode = "pitch-height-angle"
    set_value(feature, "Pitch", pitch)
    set_value(feature, "Height", height)
    feature.LeftHanded = left_handed
    sk.Visibility = False
    return result(feature, body)


def _thread_size(feature, thread):
    sizes = feature.getEnumerationsOfProperty("ThreadSize")
    wanted = thread.upper().replace(" ", "")
    exact = [s for s in sizes if s.upper() == wanted]
    coarse = [s for s in sizes if s.upper().startswith(wanted + "X")]
    if not (exact or coarse):
        raise ToolError(f"unknown thread {thread!r}; available: {', '.join(sizes)}")
    return (exact or coarse)[0]


@tool("partdesign")
def pd_hole(
    sketch: str,
    diameter: float | str | None = None,
    depth: float | str | None = None,
    thread: str | None = None,
    tapped: bool = False,
    model_thread: bool = False,
    fit: str = "normal",
    head: str = "none",
    head_diameter: float | str | None = None,
    head_depth: float | str | None = None,
    countersink_angle: float = 90,
    name: str = "Hole",
    reversed: bool = False,
    doc: str | None = None,
) -> dict:
    """Drill a hole at the center of every circle in a sketch.

    Put the sketch on the surface to drill into (sketch_create with offset) and mark each
    position with sketch_add_circle; the circle's own diameter does not matter.
    diameter: plain hole diameter. Leave it out when `thread` is given.
    depth: number or expression; omit to drill through everything.
    thread: metric size such as "M3" or "M8x1.0". Without `tapped` you get a clearance
            hole for that screw (fit: "close", "normal" or "loose").
    tapped: make the core hole for cutting a thread instead of a clearance hole.
    model_thread: with tapped=true, model the real thread so it can be printed (M6 and
            larger print well; smaller threads are better cut or formed by the screw).
    head: "none", "counterbore" (cylinder head screws) or "countersink" (flat head);
          give head_diameter, and head_depth for a counterbore.
    Example: M4 screw with sunk cylinder head -> thread="M4", head="counterbore",
             head_diameter=7.5, head_depth=4.4
    """
    sk = get_sketch_obj(sketch, doc)
    if diameter is None and thread is None:
        raise ToolError("give a diameter or a thread size such as 'M4'")
    if head not in _HEADS or fit not in _FITS:
        raise ToolError(f"head must be one of {sorted(_HEADS)}, fit one of {sorted(_FITS)}")
    if head != "none" and head_diameter is None:
        raise ToolError(f"head={head!r} needs head_diameter")
    if not any(type(g).__name__ == "Circle" for g in sk.Geometry):
        raise ToolError(f"{sk.Name} has no circles; add one with sketch_add_circle per hole")
    body = body_of(sk)
    feature = body.newObject("PartDesign::Hole", name)
    feature.Profile = sk
    if thread:
        feature.ThreadType = "ISOMetricFineProfile" if "x" in thread.lower() else "ISOMetricProfile"
        feature.ThreadSize = _thread_size(feature, thread)
        feature.ThreadFit = _FITS[fit]
        feature.Threaded = tapped
        feature.ModelThread = tapped and model_thread
    else:
        feature.ThreadType = "None"
        set_value(feature, "Diameter", diameter)
    if depth is None:
        feature.DepthType = "ThroughAll"
    else:
        feature.DepthType = "Dimension"
        feature.DrillPoint = "Flat"
        set_value(feature, "Depth", depth)
    feature.HoleCutType = _HEADS[head]
    if head != "none":
        set_value(feature, "HoleCutDiameter", head_diameter)
        if head == "counterbore":
            if head_depth is None:
                raise ToolError("a counterbore needs head_depth")
            set_value(feature, "HoleCutDepth", head_depth)
        else:
            feature.HoleCutCountersinkAngle = countersink_angle
    feature.Reversed = reversed
    sk.Visibility = False
    return {**result(feature, body), "diameter": round(float(feature.Diameter), 4)}
