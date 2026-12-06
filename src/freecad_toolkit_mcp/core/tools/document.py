"""Document tools: create, open, save, close, recompute, undo."""

import os

from .. import fc
from ..registry import tool
from ..util import ToolError, get_doc, list_doc_names


def _path(path):
    return os.path.abspath(os.path.expanduser(path))


def _describe(doc):
    return {"doc": doc.Name, "file": doc.FileName or None, "objects": len(doc.Objects)}


@tool("document", mutates=False)
def doc_new(name: str = "Part") -> dict:
    """Create a new empty document and make it active.

    name: internal document name (letters, digits, underscore).
    Save it later with doc_save(path).
    """
    doc = fc.App.newDocument(name)
    doc.UndoMode = 1
    fc.App.setActiveDocument(doc.Name)
    return _describe(doc)


@tool("document", mutates=False)
def doc_open(path: str) -> dict:
    """Open a .FCStd file (or return it if already open) and make it active."""
    full = _path(path)
    if not os.path.isfile(full):
        raise ToolError(f"file not found: {full}")
    for doc in fc.App.listDocuments().values():
        if doc.FileName and os.path.abspath(doc.FileName) == full:
            break
    else:
        doc = fc.App.openDocument(full)
    doc.UndoMode = 1
    fc.App.setActiveDocument(doc.Name)
    return _describe(doc)


@tool("document", mutates=False)
def doc_save(path: str | None = None, doc: str | None = None) -> dict:
    """Save the document. path is required the first time; ~ is expanded.

    Do not overwrite a file the user has open in another FreeCAD window.
    """
    d = get_doc(doc)
    d.recompute()
    if path:
        full = _path(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        d.saveAs(full)
    elif d.FileName:
        d.save()
    else:
        raise ToolError("document was never saved; pass a path")
    return _describe(d)


@tool("document", mutates=False)
def doc_close(doc: str | None = None) -> dict:
    """Close a document without saving. Call doc_save first if changes should be kept."""
    d = get_doc(doc)
    name = d.Name
    fc.App.closeDocument(name)
    return {"closed": name, "open": list_doc_names()}


@tool("document", mutates=False)
def doc_list() -> dict:
    """List open documents and which one is active."""
    active = fc.App.ActiveDocument
    return {
        "active": active.Name if active else None,
        "documents": [_describe(d) for d in fc.App.listDocuments().values()],
    }


@tool("document", mutates=False)
def doc_activate(doc: str) -> dict:
    """Make another open document the active one. Tools act on the active document."""
    d = get_doc(doc)
    fc.App.setActiveDocument(d.Name)
    return _describe(d)


@tool("document", mutates=False)
def doc_recompute(doc: str | None = None) -> dict:
    """Force a full recompute. Errors show up in the returned health block."""
    d = get_doc(doc)
    for obj in d.Objects:
        obj.touch()
    d.recompute()
    return _describe(d)


@tool("document", mutates=False)
def undo(steps: int = 1, doc: str | None = None) -> dict:
    """Undo the last tool calls (each mutating tool call is one undo step)."""
    d = get_doc(doc)
    done = 0
    for _ in range(max(0, steps)):
        if d.UndoCount == 0:
            break
        d.undo()
        done += 1
    d.recompute()
    return {"undone": done, "undo_left": d.UndoCount, "redo_available": d.RedoCount}


@tool("document", mutates=False)
def redo(steps: int = 1, doc: str | None = None) -> dict:
    """Redo steps that were undone with `undo`. Returns how many undo/redo steps remain."""
    d = get_doc(doc)
    done = 0
    for _ in range(max(0, steps)):
        if d.RedoCount == 0:
            break
        d.redo()
        done += 1
    d.recompute()
    return {"redone": done, "undo_left": d.UndoCount, "redo_available": d.RedoCount}
