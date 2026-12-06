"""Measure tools: exact numbers about solids and the space between them."""

from .. import fc
from ..registry import tool
from ..util import ToolError, bbox_dict, get_obj, shape_of, tight_bbox

_SUB_PREFIXES = ("Face", "Edge", "Vertex")


def _round(values, digits=4):
    return [round(v, digits) for v in values]


def _target(ref, doc):
    """Shape for "Body", "Body.Face3" or a point [x, y, z]."""
    if isinstance(ref, (list, tuple)):
        if len(ref) != 3:
            raise ToolError("a point needs three numbers [x, y, z]")
        return fc.Part.Vertex(fc.vec(*ref)), f"point {list(ref)}"
    name, _, sub = str(ref).partition(".")
    obj = get_obj(name, doc)
    shape = shape_of(obj)
    if not sub:
        return shape, obj.Name
    if not sub.startswith(_SUB_PREFIXES):
        raise ToolError(f"{ref!r}: the part after the dot must be FaceN, EdgeN or VertexN")
    try:
        return shape.getElement(sub), f"{obj.Name}.{sub}"
    except Exception as exc:
        raise ToolError(f"{obj.Name} has no element {sub}") from exc


@tool("measure", mutates=False)
def measure_solid(obj: str, density: float = 1.24, doc: str | None = None) -> dict:
    """Exact size figures of one object: volume, surface area, center of mass, extents.

    density: g/cm3 for the mass (PLA 1.24, PETG 1.27, ABS 1.04, TPU 1.21).
    The bounding box is computed precisely, also for curved shapes. Use the center of
    mass to judge whether a part will stand or tip over.
    """
    target = get_obj(obj, doc)
    shape = shape_of(target)
    box = tight_bbox(shape)
    info = {
        "object": target.Name,
        "valid": shape.isValid(),
        "solids": len(shape.Solids),
        "faces": len(shape.Faces),
        "edges": len(shape.Edges),
        "volume_mm3": round(shape.Volume, 3),
        "area_mm2": round(shape.Area, 3),
        "mass_g": round(shape.Volume / 1000 * density, 2),
        "bbox": bbox_dict(box),
    }
    if shape.Solids and shape.Volume > 0:
        center = fc.vec(0, 0)
        for solid in shape.Solids:  # a compound has no center of its own
            center += solid.CenterOfMass * solid.Volume
        info["center_of_mass"] = _round(center * (1 / shape.Volume))
    return info


@tool("measure", mutates=False)
def measure_distance(a: str | list[float], b: str | list[float], doc: str | None = None) -> dict:
    """Shortest distance between two things, with the closest points and the offset.

    a, b: an object ("Body"), one element of it ("Body.Face3", "Pad.Edge7",
          "Body.Vertex2"; names from select_faces / select_edges) or a point [x, y, z].
    Returns distance 0 when they touch or overlap. "delta" is the offset from a to b per
    axis, which tells you the gap in one direction.
    """
    shape_a, label_a = _target(a, doc)
    shape_b, label_b = _target(b, doc)
    distance, points, _ = shape_a.distToShape(shape_b)
    near_a, near_b = points[0]
    return {
        "a": label_a,
        "b": label_b,
        "distance": round(distance, 5),
        "point_a": _round(near_a),
        "point_b": _round(near_b),
        "delta": _round(near_b - near_a),
    }


@tool("measure", mutates=False)
def measure_clearance(objects: list[str], doc: str | None = None) -> dict:
    """Check every pair of objects for collisions and report the gap between them.

    For parts that must fit together: lid and box, peg and hole. Per pair you get the
    smallest gap (0 = touching) and, if they intersect, the overlapping volume.
    A printed sliding fit needs about 0.2 to 0.3 mm of gap per side.
    """
    if len(objects) < 2:
        raise ToolError("pass at least two object names")
    items = [get_obj(n, doc) for n in objects]
    shapes = [shape_of(o) for o in items]
    pairs = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            gap = shapes[i].distToShape(shapes[j])[0]
            entry = {"a": items[i].Name, "b": items[j].Name, "gap": round(gap, 4)}
            if gap < 1e-6:
                overlap = shapes[i].common(shapes[j])
                volume = overlap.Volume if not overlap.isNull() else 0.0
                entry["overlap_mm3"] = round(volume, 3)
                entry["collides"] = volume > 1e-6
            else:
                entry["collides"] = False
            pairs.append(entry)
    return {"pairs": pairs, "any_collision": any(p["collides"] for p in pairs)}


def _samples(face, per_side):
    """Points and outward normals spread over a face."""
    u0, u1, v0, v1 = face.ParameterRange
    found = []
    for i in range(per_side):
        for j in range(per_side):
            u = u0 + (u1 - u0) * (i + 0.5) / per_side
            v = v0 + (v1 - v0) * (j + 0.5) / per_side
            if face.isPartOfDomain(u, v):
                found.append((face.valueAt(u, v), face.normalAt(u, v)))
    return found


@tool("measure", mutates=False)
def measure_wall_thickness(
    obj: str,
    minimum: float = 0.8,
    samples: int = 3,
    doc: str | None = None,
) -> dict:
    """Find the thinnest places of a solid by probing inwards from its surfaces.

    minimum: walls thinner than this (mm) are reported as too thin. 0.8 mm is two lines
             of a 0.4 mm nozzle; 1.2 mm is a sturdier lower limit.
    samples: probe points per face side (3 means up to 9 per face). Raise it for parts
             with large faces and small features; it gets slower with the square.
    This is a sampled estimate: it can miss a thin spot between probe points, but what
    it reports is real. Returns the thinnest spots with their position. Engraved text
    and knurling show up as thin ridges between the grooves; judge those by position.
    """
    target = get_obj(obj, doc)
    shape = shape_of(target)
    if not shape.Solids:
        raise ToolError(f"{target.Name} is not a solid")
    if not 1 <= samples <= 8:
        raise ToolError("samples must be between 1 and 8")
    reach = shape.BoundBox.DiagonalLength + 1
    spots = []
    for index, face in enumerate(shape.Faces, start=1):
        for point, normal in _samples(face, samples):
            start = point - normal * 1e-4
            ray = fc.Part.makeLine(start, point - normal * reach)
            hits = [v.Point.distanceToPoint(point) for v in ray.section(shape).Vertexes]
            hits = [h for h in hits if h > 1e-3]
            if hits:
                spots.append((min(hits), f"Face{index}", point))
    if not spots:
        raise ToolError("could not probe any wall; is the shape a closed solid?")
    spots.sort(key=lambda s: s[0])
    thinnest = []
    for thickness, face_name, point in spots:
        if all(face_name != t["face"] for t in thinnest):
            thinnest.append(
                {"thickness": round(thickness, 3), "face": face_name, "at": _round(point, 3)}
            )
        if len(thinnest) == 5:
            break
    too_thin = sorted({name for thickness, name, _ in spots if thickness < minimum - 1e-6})
    return {
        "object": target.Name,
        "min_thickness": round(spots[0][0], 3),
        "ok": not too_thin,
        "minimum": minimum,
        "too_thin_faces": too_thin,
        "thinnest": thinnest,
        "probes": len(spots),
    }
