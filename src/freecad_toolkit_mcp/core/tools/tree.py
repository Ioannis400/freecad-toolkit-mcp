"""Inspection tools: read the feature tree and single objects."""

from ..registry import tool
from ..util import bbox_dict, get_doc, get_obj, jsonable

_SKIP_PROPS = {"Shape", "Proxy", "ExpressionEngine", "Label2", "Visibility"}


def _entry(obj, tip_names):
    state = sorted(set(obj.State) & {"Invalid", "Error", "Touched"})
    entry = {"name": obj.Name, "type": obj.TypeId}
    if obj.Label != obj.Name:
        entry["label"] = obj.Label
    if state:
        entry["state"] = state
    if obj.Name in tip_names:
        entry["tip"] = True
    return entry


@tool("inspect", mutates=False)
def get_tree(doc: str | None = None) -> dict:
    """Return the feature tree: bodies with their features in build order, plus loose objects.

    Start here before changing an existing document. "tip" marks the feature a body
    currently ends at; "state" lists problems (Invalid/Error) or pending recompute (Touched).
    """
    d = get_doc(doc)
    bodies = [o for o in d.Objects if o.TypeId == "PartDesign::Body"]
    tip_names = {b.Tip.Name for b in bodies if b.Tip}
    in_body = set()
    tree = []
    for body in bodies:
        features = [o for o in body.Group if not o.TypeId.startswith("App::Origin")]
        in_body.update(o.Name for o in body.Group)
        if body.Origin:
            in_body.add(body.Origin.Name)
            in_body.update(o.Name for o in body.Origin.OriginFeatures)
        item = _entry(body, tip_names)
        item["features"] = [_entry(f, tip_names) for f in features]
        tree.append(item)
    loose = [
        _entry(o, tip_names)
        for o in d.Objects
        if o.Name not in in_body and o.TypeId != "PartDesign::Body"
    ]
    return {"doc": d.Name, "bodies": tree, "other": loose}


@tool("inspect", mutates=False)
def get_object(name: str, doc: str | None = None) -> dict:
    """Return one object's properties, expressions and shape summary.

    Use it to read a feature's settings (Length, Radius, Profile ...) or to see which
    properties are driven by expressions.
    """
    obj = get_obj(name, doc)
    props = {}
    for prop in obj.PropertiesList:
        if prop in _SKIP_PROPS:
            continue
        try:
            props[prop] = jsonable(getattr(obj, prop))
        except Exception:
            continue
    info = {
        "name": obj.Name,
        "label": obj.Label,
        "type": obj.TypeId,
        "state": sorted(obj.State),
        "expressions": {path: expr for path, expr in obj.ExpressionEngine},
        "properties": props,
    }
    shape = getattr(obj, "Shape", None)
    if shape is not None and not shape.isNull():
        info["shape"] = {
            "valid": shape.isValid(),
            "solids": len(shape.Solids),
            "faces": len(shape.Faces),
            "edges": len(shape.Edges),
            "volume_mm3": round(shape.Volume, 3),
            "bbox": bbox_dict(shape.BoundBox),
        }
    return info
