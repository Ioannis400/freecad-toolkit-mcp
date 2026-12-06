"""3D-printing tools: orientation, overhangs, splitting, material estimate, fit tests."""

import math

from .. import fc
from ..registry import tool
from ..util import ToolError, get_doc, get_obj, shape_of, tight_bbox

_DENSITY = {"pla": 1.24, "petg": 1.27, "abs": 1.04, "asa": 1.07, "tpu": 1.21, "pa": 1.14}
_AXES = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}


def _face_normals(shape):
    """(face name, face, outward normal at the face middle) for every face."""
    found = []
    for index, face in enumerate(shape.Faces, start=1):
        u0, u1, v0, v1 = face.ParameterRange
        found.append((f"Face{index}", face, face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)))
    return found


def _rate(shape, normals, down, limit):
    """Bed contact area, overhang area and height when `down` points at the bed."""
    heights = [v.Point.dot(down) for v in shape.Vertexes] or [0.0]
    bed, top = max(heights), min(heights)
    contact = overhang = 0.0
    for _, face, normal in normals:
        if normal.dot(down) <= limit:
            continue
        lowest = min((v.Point.dot(down) for v in face.Vertexes), default=bed - 1)
        if abs(lowest - bed) < 1e-4 and type(face.Surface).__name__ == "Plane":
            contact += face.Area
        else:
            overhang += face.Area
    return contact, overhang, bed - top


@tool("print", mutates=False)
def print_overhangs(obj: str, overhang_angle: float = 45, doc: str | None = None) -> dict:
    """List the faces that would need support in the current orientation (Z up).

    overhang_angle: faces that lean out more than this from vertical count (45 is the
    usual limit; 60 for well tuned printers). Shows where the problem is, so you can add
    a chamfer, turn the part (print_orient) or split it (print_split).
    """
    target = get_obj(obj, doc)
    shape = shape_of(target)
    limit = math.sin(math.radians(overhang_angle)) + 1e-6  # exactly at the limit is fine
    bed = shape.BoundBox.ZMin
    down = fc.vec(0, 0, -1)
    faces = []
    for name, face, normal in _face_normals(shape):
        facing = normal.dot(down)
        if facing <= limit:
            continue
        flat_on_bed = abs(face.BoundBox.ZMax - bed) < 1e-4
        if flat_on_bed:
            continue
        faces.append(
            {
                "face": name,
                "area": round(face.Area, 2),
                "angle_from_vertical": round(math.degrees(math.asin(min(1.0, facing))), 1),
                "z": round(face.BoundBox.ZMin - bed, 3),
                "kind": type(face.Surface).__name__.lower(),
            }
        )
    faces.sort(key=lambda f: -f["area"])
    total = sum(f["area"] for f in faces)
    return {
        "object": target.Name,
        "needs_support": total > 1,
        "overhang_mm2": round(total, 1),
        "faces": faces[:25],
        "more_faces": max(0, len(faces) - 25),
    }


@tool("print", mutates=False)
def print_orient(
    obj: str,
    overhang_angle: float = 45,
    build_volume: list[float] | None = None,
    doc: str | None = None,
) -> dict:
    """Compare ways to lay a part on the print bed and rank them.

    Tries each axis direction and each large flat face as the bottom. Per orientation:
    bed contact area, overhang area that needs support, height, and whether it fits.
    Less overhang is better, then more contact, then less height.
    Returns the candidates best first, each with the rotation that puts it on the bed;
    apply one with part_place(obj, axis=..., angle=...). build_volume: [x, y, z] in mm,
    default 256 x 256 x 256.
    Strength is not considered: layers are weakest when pulled apart along Z.
    """
    target = get_obj(obj, doc)
    shape = shape_of(target)
    build = build_volume or [256.0, 256.0, 256.0]
    normals = _face_normals(shape)
    limit = math.sin(math.radians(overhang_angle)) + 1e-6  # exactly at the limit is fine
    candidates = [fc.vec(*a) * s for a in _AXES.values() for s in (1, -1)]
    big = 0.05 * shape.Area
    for _, face, normal in normals:
        if type(face.Surface).__name__ == "Plane" and face.Area >= big:
            if all(normal.getAngle(c) > 1e-3 for c in candidates):
                candidates.append(normal)
    ranked = []
    up = fc.vec(0, 0, -1)
    for down in candidates:
        contact, overhang, height = _rate(shape, normals, down, limit)
        turn = fc.App.Rotation(down, up)
        turned = shape.copy()
        turned.Placement = fc.App.Placement(fc.vec(0, 0), turn).multiply(shape.Placement)
        bb = tight_bbox(turned)
        fits = bb.ZLength <= build[2] + 1e-6 and (
            (bb.XLength <= build[0] and bb.YLength <= build[1])
            or (bb.YLength <= build[0] and bb.XLength <= build[1])
        )
        ranked.append(
            {
                "down": [round(v, 4) for v in down],
                "bed_contact_mm2": round(contact, 1),
                "overhang_mm2": round(overhang, 1),
                "height": round(height, 2),
                "fits": fits,
                "rotation_axis": [round(v, 4) for v in turn.Axis],
                "rotation_angle": round(math.degrees(turn.Angle), 2),
            }
        )
    ranked.sort(
        key=lambda r: (not r["fits"], r["overhang_mm2"], -r["bed_contact_mm2"], r["height"])
    )
    current = next(r for r in ranked if r["down"] == [0.0, 0.0, -1.0])
    return {
        "object": target.Name,
        "current_is_best": ranked[0] is current,
        "current": current,
        "candidates": ranked[:6],
    }


@tool("print")
def print_split(
    obj: str,
    axis: str = "z",
    at: list[float] | None = None,
    pieces: int = 2,
    doc: str | None = None,
) -> dict:
    """Cut a part into pieces with flat cuts, e.g. because it is too big for the bed.

    axis: the cuts are perpendicular to this axis ("x", "y" or "z").
    at:   cut positions along the axis in model coordinates; or leave it out and give
          `pieces` for equal parts.
    Creates new objects <name>_1, <name>_2, ... holding frozen copies of the pieces and
    hides the original. The pieces do not follow later changes of the original: split
    last. Add alignment holes or pegs to the pieces yourself if they must be glued.
    """
    d = get_doc(doc)
    target = get_obj(obj, doc)
    shape = shape_of(target)
    if axis not in _AXES:
        raise ToolError('axis must be "x", "y" or "z"')
    index = "xyz".index(axis)
    bb = tight_bbox(shape)
    low = [bb.XMin, bb.YMin, bb.ZMin][index]
    high = [bb.XMax, bb.YMax, bb.ZMax][index]
    if at:
        cuts = sorted(float(c) for c in at)
        if cuts[0] <= low + 1e-6 or cuts[-1] >= high - 1e-6:
            raise ToolError(f"cut positions must lie strictly between {low:.3f} and {high:.3f}")
    else:
        if pieces < 2:
            raise ToolError("pieces must be at least 2")
        cuts = [low + (high - low) * i / pieces for i in range(1, pieces)]
    bounds = [low - 1, *cuts, high + 1]
    margin = bb.DiagonalLength + 2
    created = []
    for number, (start, end) in enumerate(zip(bounds, bounds[1:], strict=False), start=1):
        size = [2 * margin] * 3
        corner = [bb.Center.x - margin, bb.Center.y - margin, bb.Center.z - margin]
        size[index], corner[index] = end - start, start
        piece = shape.common(fc.Part.makeBox(*size, fc.vec(*corner)))
        if piece.isNull() or piece.Volume < 1e-9:
            continue
        part = d.addObject("Part::Feature", f"{target.Name}_{number}")
        part.Shape = piece
        created.append(
            {
                "object": part.Name,
                "size": [
                    round(v, 3)
                    for v in (
                        piece.BoundBox.XLength,
                        piece.BoundBox.YLength,
                        piece.BoundBox.ZLength,
                    )
                ],  # fmt: skip
                "volume_cm3": round(piece.Volume / 1000, 2),
            }
        )
    if len(created) < 2:
        raise ToolError("the cuts did not divide the part")
    target.Visibility = False
    return {"source": target.Name, "axis": axis, "cuts": [round(c, 3) for c in cuts],
            "pieces": created}  # fmt: skip


@tool("print", mutates=False)
def print_estimate(
    obj: str,
    material: str = "pla",
    infill: float = 15,
    walls: int = 2,
    line_width: float = 0.42,
    layer_height: float = 0.2,
    top_bottom_layers: int = 4,
    doc: str | None = None,
) -> dict:
    """Rough filament estimate for a part: mass, filament length and a cost basis.

    material: pla, petg, abs, asa, tpu or pa. infill in percent.
    Models the print as a solid skin (walls and top/bottom layers) plus sparse infill.
    Accurate to roughly 15 %; the slicer has the real number. Supports are not included.
    """
    if material.lower() not in _DENSITY:
        raise ToolError(f"material must be one of {sorted(_DENSITY)}")
    if not 0 <= infill <= 100:
        raise ToolError("infill is a percentage between 0 and 100")
    target = get_obj(obj, doc)
    shape = shape_of(target)
    volume = shape.Volume
    skin_thickness = (walls * line_width + top_bottom_layers * layer_height) / 2
    skin = min(volume, shape.Area * skin_thickness)
    printed = skin + (volume - skin) * infill / 100
    density = _DENSITY[material.lower()]
    mass = printed / 1000 * density
    return {
        "object": target.Name,
        "material": material.lower(),
        "solid_volume_cm3": round(volume / 1000, 2),
        "printed_volume_cm3": round(printed / 1000, 2),
        "mass_g": round(mass, 1),
        "filament_m": round(printed / (math.pi * 0.875**2) / 1000, 2),
        "share_of_1kg_spool_percent": round(mass / 10, 1),
    }


@tool("print")
def print_fit_test(
    diameter: float,
    clearances: list[float] | None = None,
    thickness: float = 5,
    name: str = "FitTest",
    doc: str | None = None,
) -> dict:
    """Create a small test piece to find the right clearance for a hole/peg fit.

    Makes a plate with one hole per clearance (hole = diameter + clearance) and a peg of
    exactly `diameter`. Print both, try which hole fits the way you want, then use that
    clearance in the real model. Costs a few grams instead of a failed big print.
    clearances: extra hole diameter in mm, default [0.0, 0.1, 0.2, 0.3, 0.4].
    The smallest clearance is next to the plate corner that is cut off.
    """
    d = get_doc(doc)
    gaps = clearances or [0.0, 0.1, 0.2, 0.3, 0.4]
    if diameter <= 0 or thickness <= 0 or any(g < 0 for g in gaps):
        raise ToolError("diameter and thickness must be positive, clearances not negative")
    pitch = diameter + max(gaps) + 4
    width = diameter + max(gaps) + 6
    plate = fc.Part.makeBox(pitch * len(gaps) + 2, width, thickness)
    notch = fc.Part.makeBox(3, 3, thickness, fc.vec(-1.5, -1.5, 0))
    notch.rotate(fc.vec(0, 0, 0), fc.vec(0, 0, 1), 45)
    plate = plate.cut(notch)
    for i, gap in enumerate(gaps):
        center = fc.vec(1 + pitch * (i + 0.5), width / 2, 0)
        plate = plate.cut(fc.Part.makeCylinder((diameter + gap) / 2, thickness, center))
    plate_obj = d.addObject("Part::Feature", f"{name}_Plate")
    plate_obj.Shape = plate
    peg = fc.Part.makeCylinder(diameter / 2, thickness * 2 + 5, fc.vec(0, -diameter - 5, 0))
    grip = fc.Part.makeCylinder(diameter / 2 + 2, 2, fc.vec(0, -diameter - 5, 0))
    peg_obj = d.addObject("Part::Feature", f"{name}_Peg")
    peg_obj.Shape = peg.fuse(grip).removeSplitter()
    return {
        "plate": plate_obj.Name,
        "peg": peg_obj.Name,
        "holes": [{"clearance": g, "diameter": round(diameter + g, 3)} for g in gaps],
    }
