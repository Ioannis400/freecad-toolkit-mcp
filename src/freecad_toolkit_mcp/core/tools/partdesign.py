"""PartDesign tools: bodies and features (pad, pocket, fillet, chamfer).

Length-like arguments accept a number (mm) or an expression string.
"""

from ..registry import tool
from ..util import ToolError, get_doc, get_obj, set_value
from ._pd_common import (
    body_of,
    closed_profile,
    get_body,
    keep_query,
    pick_edges,
    result,
    set_direction,
    tip_of,
)


@tool("partdesign")
def pd_body(name: str = "Body", doc: str | None = None) -> dict:
    """Create a PartDesign body: one solid part built from a sequence of features.

    Use one body per printable part.
    """
    body = get_doc(doc).addObject("PartDesign::Body", name)
    return {"body": body.Name}


@tool("partdesign")
def pd_pad(
    sketch: str,
    length: float | str,
    name: str = "Pad",
    symmetric: bool = False,
    reversed: bool = False,
    doc: str | None = None,
) -> dict:
    """Extrude a closed sketch profile into material (adds to the body).

    length: number or expression, e.g. "Params.Height".
    symmetric: extrude half to each side of the sketch plane.
    reversed: extrude against the sketch normal.
    """
    sk = closed_profile(sketch, doc)
    body = body_of(sk)
    feature = body.newObject("PartDesign::Pad", name)
    feature.Profile = sk
    set_value(feature, "Length", length)
    set_direction(feature, symmetric, reversed)
    sk.Visibility = False
    return result(feature, body)


@tool("partdesign")
def pd_pocket(
    sketch: str,
    depth: float | str | None = None,
    through_all: bool = False,
    name: str = "Pocket",
    symmetric: bool = False,
    reversed: bool = False,
    doc: str | None = None,
) -> dict:
    """Cut a closed sketch profile out of the body.

    depth: number or expression; the cut goes against the sketch normal, so a sketch
           placed on top of the part (sketch_create with offset) cuts downwards.
    through_all: cut through the whole body instead of using depth.
    """
    if depth is None and not through_all:
        raise ToolError("give a depth or set through_all=true")
    sk = closed_profile(sketch, doc)
    body = body_of(sk)
    feature = body.newObject("PartDesign::Pocket", name)
    feature.Profile = sk
    if through_all:
        feature.Type = "ThroughAll"
    else:
        set_value(feature, "Length", depth)
    set_direction(feature, symmetric, reversed)
    sk.Visibility = False
    return result(feature, body)


def _dress_up(type_id, prop, body, size, edges, where, name, doc):
    b = get_body(body, doc)
    base = tip_of(b)
    names = pick_edges(b, edges, where)
    feature = b.newObject(type_id, name)
    feature.Base = (base, names)
    set_value(feature, prop, size)
    keep_query(feature, "edges", edges, where)
    return {**result(feature, b), "edges": len(names)}


@tool("partdesign")
def pd_fillet(
    body: str,
    radius: float | str,
    edges: list[str] | None = None,
    where: dict | None = None,
    name: str = "Fillet",
    doc: str | None = None,
) -> dict:
    """Round edges of the body's current shape.

    radius: number or expression.
    where:  edge query (same keys as select_edges), e.g. {"z": "Params.Wall"}.
            Preferred: the query is stored and evaluated again whenever the model
            changes, so the fillet keeps finding its edges.
    edges:  explicit names like ["Edge3"] as an alternative.
    Add fillets last: later features that change the topology can break them. If the
    radius is too large for the geometry the call is rolled back.
    """
    return _dress_up("PartDesign::Fillet", "Radius", body, radius, edges, where, name, doc)


@tool("partdesign")
def pd_chamfer(
    body: str,
    size: float | str,
    edges: list[str] | None = None,
    where: dict | None = None,
    name: str = "Chamfer",
    doc: str | None = None,
) -> dict:
    """Bevel edges of the body's current shape. Same edge selection as pd_fillet.

    For 3D printing a chamfer on bottom edges prints cleanly where a fillet would
    need support.
    """
    return _dress_up("PartDesign::Chamfer", "Size", body, size, edges, where, name, doc)


@tool("partdesign")
def pd_delete(name: str, doc: str | None = None) -> dict:
    """Delete a feature, sketch or body. Rolled back if other features depend on it."""
    d = get_doc(doc)
    obj = get_obj(name, doc)
    if obj.TypeId == "PartDesign::Body":
        obj.removeObjectsFromDocument()
    else:
        parent = obj.getParentGeoFeatureGroup()
        if parent is not None and parent.TypeId == "PartDesign::Body" and parent.Tip == obj:
            solids = [o for o in parent.Group if o.isDerivedFrom("PartDesign::Feature")]
            position = solids.index(obj)
            parent.Tip = solids[position - 1] if position > 0 else None
    removed = obj.Name
    d.removeObject(removed)
    return {"deleted": removed}
