"""Check tools: is the model valid, how big is it, will it print."""

import math

from ..registry import tool
from ..runner import object_errors
from ..util import bbox_dict, get_doc, get_obj, shape_of, tight_bbox

PLA_DENSITY = 1.24  # g/cm3; PETG is about 1.27


def _solids(doc, names):
    if names:
        return [get_obj(n, doc.Name) for n in names]
    bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    return bodies or [
        o for o in doc.Objects if getattr(o, "Shape", None) is not None and o.Shape.Solids
    ]


@tool("check", mutates=False)
def check(objects: list[str] | None = None, density: float = PLA_DENSITY, doc: str | None = None):
    """Verify the model. Call this after every build step that matters and before export.

    Reports per body: validity, number of solids (should be 1), bounding box, volume and
    mass. Also lists features in an error state and sketches that are not fully
    constrained. "ok" is true only if nothing is wrong.

    objects: names to check; default is every body.
    density: g/cm3 for the mass estimate (PLA 1.24, PETG 1.27).
    """
    d = get_doc(doc)
    d.recompute()
    report = []
    for obj in _solids(d, objects):
        shape = getattr(obj, "Shape", None)
        if shape is None or shape.isNull():
            report.append({"object": obj.Name, "valid": False, "problem": "no shape"})
            continue
        volume_cm3 = shape.Volume / 1000
        entry = {
            "object": obj.Name,
            "valid": shape.isValid(),
            "solids": len(shape.Solids),
            "bbox": bbox_dict(tight_bbox(shape)),
            "volume_cm3": round(volume_cm3, 2),
            "mass_g": round(volume_cm3 * density, 1),
        }
        if len(shape.Solids) != 1:
            entry["problem"] = "expected exactly one solid"
        report.append(entry)
    open_sketches = []
    for sketch in (o for o in d.Objects if o.TypeId == "Sketcher::SketchObject"):
        dof = sketch.solve()
        if dof != 0:
            open_sketches.append({"sketch": sketch.Name, "dof": dof})
    errors = object_errors(d)
    ok = not errors and bool(report) and all(r.get("valid") and "problem" not in r for r in report)
    return {
        "ok": ok,
        "objects": report,
        "errors": errors,
        "sketches_not_fully_constrained": open_sketches,
    }


@tool("print", mutates=False)
def print_check(
    obj: str,
    build_volume: list[float] | None = None,
    overhang_angle: float = 45,
    density: float = PLA_DENSITY,
    doc: str | None = None,
) -> dict:
    """Check a part for FDM printing in its current orientation (Z up).

    build_volume: [x, y, z] in mm; default 256 x 256 x 256 (Bambu Lab P1S/X1).
    overhang_angle: faces steeper than this from vertical count as overhangs (45 is typical).

    Reports: fits the bed (also tried rotated 90 degrees), flat contact area on the bed,
    overhang area that would need support, and solid mass as an upper bound for filament.
    """
    target = get_obj(obj, doc)
    shape = shape_of(target)
    bb = tight_bbox(shape)
    build = build_volume or [256.0, 256.0, 256.0]
    size = [bb.XLength, bb.YLength, bb.ZLength]
    fits_as_is = all(size[i] <= build[i] + 1e-6 for i in range(3))
    fits_rotated = size[1] <= build[0] and size[0] <= build[1] and size[2] <= build[2]
    limit = -math.sin(math.radians(overhang_angle)) - 1e-6  # exactly at the limit is fine
    contact = overhang = 0.0
    for face in shape.Faces:
        u0, u1, v0, v1 = face.ParameterRange
        normal = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
        if normal.z >= limit:
            continue
        if abs(face.BoundBox.ZMax - bb.ZMin) < 1e-5:
            contact += face.Area
        else:
            overhang += face.Area
    volume_cm3 = shape.Volume / 1000
    notes = []
    if not (fits_as_is or fits_rotated):
        notes.append("does not fit the build volume")
    elif max(size[0], size[1]) > 0.95 * max(build[0], build[1]):
        notes.append("very close to the bed limit; align it straight, not diagonally")
    if contact < 100:
        notes.append("small contact area; consider a brim or another orientation")
    if overhang > 1:
        notes.append("has overhangs; needs support or a different orientation")
    return {
        "object": target.Name,
        "size": [round(s, 2) for s in size],
        "fits": fits_as_is or fits_rotated,
        "fits_only_rotated": fits_rotated and not fits_as_is,
        "bed_contact_mm2": round(contact, 1),
        "overhang_mm2": round(overhang, 1),
        "needs_support": overhang > 1,
        "volume_cm3": round(volume_cm3, 2),
        "mass_solid_g": round(volume_cm3 * density, 1),
        "notes": notes,
    }
