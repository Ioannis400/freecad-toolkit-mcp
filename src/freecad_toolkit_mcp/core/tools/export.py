"""Export and import tools: exchange and print formats."""

import os

from .. import fc
from ..registry import tool
from ..util import ToolError, get_doc, get_obj, shape_of

_CAD = {".step", ".stp", ".iges", ".igs", ".brep"}
_MESH = {".stl", ".3mf", ".obj"}


@tool("export", mutates=False)
def export(
    path: str,
    objects: list[str] | None = None,
    linear_deflection: float = 0.05,
    angular_deflection: float = 0.3,
    doc: str | None = None,
) -> dict:
    """Export objects to a file; the format follows the extension.

    .step/.stp/.iges/.brep  exact geometry, for other CAD programs
    .stl/.3mf/.obj          triangle mesh, for slicers
    objects: names to export; default is every body. Several objects go into one file.
    linear_deflection: mesh accuracy in mm (smaller = finer, bigger file).
    Run check first; exporting an invalid model produces broken prints.
    """
    d = get_doc(doc)
    full = os.path.abspath(os.path.expanduser(path))
    extension = os.path.splitext(full)[1].lower()
    if extension not in _CAD | _MESH:
        raise ToolError(f"unsupported extension {extension!r}; use one of {sorted(_CAD | _MESH)}")
    if objects:
        targets = [get_obj(n, doc) for n in objects]
    else:
        targets = [o for o in d.Objects if o.TypeId == "PartDesign::Body"]
    if not targets:
        raise ToolError("nothing to export; pass object names")
    d.recompute()
    shapes = [shape_of(t) for t in targets]
    os.makedirs(os.path.dirname(full), exist_ok=True)
    if extension in _CAD:
        fc.Part.export(targets, full)
        triangles = None
    else:
        import Mesh
        import MeshPart

        mesh = Mesh.Mesh()
        for shape in shapes:
            mesh.addMesh(
                MeshPart.meshFromShape(
                    Shape=shape,
                    LinearDeflection=linear_deflection,
                    AngularDeflection=angular_deflection,
                )
            )
        mesh.write(full)
        triangles = mesh.CountFacets
    result = {
        "file": full,
        "bytes": os.path.getsize(full),
        "objects": [t.Name for t in targets],
    }
    if triangles is not None:
        result["triangles"] = triangles
    return result


@tool("export")
def import_file(path: str, name: str | None = None, doc: str | None = None) -> dict:
    """Import a CAD or mesh file into the document as new objects.

    .step/.stp/.iges/.igs/.brep  exact solids: can be measured, cut, fused (part_boolean)
                                 and referenced; this is what you want.
    .stl/.3mf/.obj               triangle meshes: for looking at and for checking fit by
                                 eye. They are not solids and cannot be edited here.
    Imported geometry has no history: change it by adding material or cutting with
    part_boolean, or use it as a reference to model around (measure_distance).
    Returns the new object names with their sizes.
    """
    d = get_doc(doc)
    full = os.path.abspath(os.path.expanduser(path))
    if not os.path.isfile(full):
        raise ToolError(f"file not found: {full}")
    extension = os.path.splitext(full)[1].lower()
    if extension not in _CAD | _MESH:
        raise ToolError(f"unsupported extension {extension!r}; use one of {sorted(_CAD | _MESH)}")
    before = {o.Name for o in d.Objects}
    if extension in _CAD:
        if extension == ".brep":
            shape = fc.Part.Shape()
            shape.read(full)
            d.addObject("Part::Feature", name or "Imported").Shape = shape
        else:
            import Import

            Import.insert(full, d.Name)
    else:
        import Mesh

        Mesh.insert(full, d.Name)
    d.recompute()
    created = [o for o in d.Objects if o.Name not in before]
    if not created:
        raise ToolError(f"{full} contained nothing that could be imported")
    if name and len(created) == 1:
        created[0].Label = name
    report = []
    for obj in created:
        entry = {"object": obj.Name, "label": obj.Label, "type": obj.TypeId}
        shape = getattr(obj, "Shape", None)
        box = shape.BoundBox if shape is not None and not shape.isNull() else None
        if box is None and hasattr(obj, "Mesh"):
            box = obj.Mesh.BoundBox
            entry["triangles"] = obj.Mesh.CountFacets
        if box is not None:
            entry["size"] = [round(box.XLength, 3), round(box.YLength, 3), round(box.ZLength, 3)]
        report.append(entry)
    return {"file": full, "objects": report}
