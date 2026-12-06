"""Keeps `where` selections alive when the model changes.

Fillet, chamfer, thickness and draft reference edges or faces by name, and FreeCAD
renames those when the geometry changes. A feature created from a `where` query stores
the query in a property; after every recompute the query is evaluated again on the
feature's input shape and the references are updated if they no longer match.
"""

import json

from .tools.selection import find_edges, find_faces

PROPERTY = "FctkWhere"
_FINDERS = {"edges": find_edges, "faces": find_faces}


def remember(feature, kind, where):
    """Store the query that selected this feature's edges or faces."""
    if PROPERTY not in feature.PropertiesList:
        feature.addProperty(
            "App::PropertyString",
            PROPERTY,
            "Toolkit",
            "Selection query (freecad-toolkit-mcp). Re-evaluated after every change.",
        )
    setattr(feature, PROPERTY, json.dumps({"kind": kind, "where": where}))


def _context(feature):
    parent = feature.getParentGeoFeatureGroup()
    return parent if parent is not None else feature


def refresh(doc, retried=None):
    """Re-evaluate stored queries. Returns the names of the features that were updated.

    retried: names of features already rewritten once; a feature that stays broken with
    the same selection (a radius that is simply too large) is not rewritten again.
    """
    retried = set() if retried is None else retried
    updated = []
    for feature in doc.Objects:
        stored = getattr(feature, PROPERTY, "") if PROPERTY in feature.PropertiesList else ""
        if not stored or not getattr(feature, "Base", None):
            continue
        base, current = feature.Base
        if base is None or base.Shape.isNull():
            continue
        try:
            query = json.loads(stored)
            found = _FINDERS[query["kind"]](base.Shape, query["where"], _context(feature))
        except Exception:
            continue  # a broken query must never block the recompute
        names = [name for name, _ in found]
        # a broken link can still show the right short names: rewrite it as well
        broken = bool(set(feature.State) & {"Invalid", "Error"})
        same = sorted(names) == sorted(current)
        if names and (not same or (broken and feature.Name not in retried)):
            retried.add(feature.Name)
            feature.Base = (base, names)
            updated.append(feature.Name)
    return updated


def recompute(doc, max_passes=8):
    """Recompute, then repair stored selections until nothing changes any more.

    Features build on each other: repairing one can rename the edges the next one
    refers to, so each pass may uncover one more feature to repair.
    """
    doc.recompute()
    repaired, retried = [], set()
    for _ in range(max_passes):
        updated = refresh(doc, retried)
        if not updated:
            break
        repaired += updated
        doc.recompute()
    return repaired
