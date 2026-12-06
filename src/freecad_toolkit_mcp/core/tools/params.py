"""Parameter tools: a spreadsheet as the single source of truth for dimensions.

Layout of the sheet: column A = name, B = value (aliased by name), C = info.
Features reference parameters as "<sheet>.<name>", e.g. "Params.Wall".
"""

from ..registry import tool
from ..reselect import recompute
from ..runner import object_errors
from ..util import ToolError, bbox_dict, get_doc, get_obj, jsonable, tight_bbox

_MAX_ROWS = 500


def _sheet(doc, sheet, create=False):
    d = get_doc(doc)
    obj = d.getObject(sheet)
    if obj is None and create:
        obj = d.addObject("Spreadsheet::Sheet", sheet)
        for cell, text in (("A1", "Parameter"), ("B1", "Value"), ("C1", "Info")):
            obj.set(cell, text)
    if obj is None:
        raise ToolError(f"no spreadsheet {sheet!r}; create parameters with param_define")
    return obj


def _row_of(sheet, name):
    cell = sheet.getCellFromAlias(name)
    return int(cell[1:]) if cell else None


def _free_row(sheet):
    for row in range(2, _MAX_ROWS):
        if not sheet.getContents(f"A{row}"):
            return row
    raise ToolError("spreadsheet is full")


def _write(sheet, row, name, value, info=None):
    sheet.set(f"A{row}", name)
    sheet.set(f"B{row}", str(value))
    if info is not None:
        sheet.set(f"C{row}", info)
    if sheet.getCellFromAlias(name) != f"B{row}":
        try:
            sheet.setAlias(f"B{row}", name)
        except Exception as exc:
            sheet.clear(f"A{row}:C{row}")
            raise ToolError(
                f"{name!r} is not usable as a parameter name ({exc}). Use a plain identifier "
                "that is not a unit or reserved word (avoid e.g. A, m, mm, e, pi)."
            ) from exc


def _read_all(sheet):
    sheet.recompute()
    params = {}
    for row in range(2, _MAX_ROWS):
        name = sheet.getContents(f"A{row}").lstrip("'")
        if not name:
            break
        raw = sheet.getContents(f"B{row}")
        try:
            value = jsonable(sheet.get(f"B{row}"))
        except Exception:
            value = None
        entry = {"value": value}
        if raw.startswith("="):
            entry["formula"] = raw
        info = sheet.getContents(f"C{row}")
        if info:
            entry["info"] = info.lstrip("'")
        params[name] = entry
    return params


@tool("params")
def param_define(
    name: str, value: float | str, info: str = "", sheet: str = "Params", doc: str | None = None
) -> dict:
    """Create a parameter (or update it if it exists). Creates the spreadsheet on first use.

    name:  identifier used in expressions, e.g. "Wall" -> "Params.Wall".
    value: a number in mm (or degrees), or a formula starting with "=" that derives it
           from other parameters, e.g. "=(Width - 4*Wall - Knife) / 2".
    info:  short note shown next to the value; say what the dimension means.

    Keep numbers unitless. Mixing "2 mm" with unitless parameters breaks expressions.
    """
    s = _sheet(doc, sheet, create=True)
    row = _row_of(s, name) or _free_row(s)
    _write(s, row, name, value, info or None)
    return {"sheet": s.Name, "name": name, "cell": f"B{row}", "reference": f"{s.Name}.{name}"}


@tool("params")
def param_set(name: str, value: float | str, sheet: str = "Params", doc: str | None = None) -> dict:
    """Change an existing parameter; everything bound to it updates on recompute.

    If the new value breaks the model the change is rolled back and the failing
    features are reported.
    """
    s = _sheet(doc, sheet)
    row = _row_of(s, name)
    if row is None:
        raise ToolError(f"no parameter {name!r}; known: {sorted(_read_all(s))}")
    s.set(f"B{row}", str(value))
    return {"name": name, "value": value}


@tool("params")
def param_set_many(values: dict, sheet: str = "Params", doc: str | None = None) -> dict:
    """Change several parameters in one step (one undo step, one recompute).

    values: {"Width": 200, "Wall": 3}. Use this instead of repeated param_set when a
    single change would pass through an invalid intermediate state.
    """
    s = _sheet(doc, sheet)
    missing = [n for n in values if _row_of(s, n) is None]
    if missing:
        raise ToolError(f"unknown parameters: {missing}; known: {sorted(_read_all(s))}")
    for name, value in values.items():
        s.set(f"B{_row_of(s, name)}", str(value))
    return {"changed": sorted(values)}


@tool("params", mutates=False)
def param_get_all(sheet: str = "Params", doc: str | None = None) -> dict:
    """List all parameters with current value, formula (if derived) and info."""
    s = _sheet(doc, sheet)
    return {"sheet": s.Name, "parameters": _read_all(s)}


@tool("params")
def param_delete(name: str, sheet: str = "Params", doc: str | None = None) -> dict:
    """Remove a parameter. Fails (and rolls back) if something still references it."""
    s = _sheet(doc, sheet)
    row = _row_of(s, name)
    if row is None:
        raise ToolError(f"no parameter {name!r}")
    s.setAlias(f"B{row}", "")
    s.clear(f"A{row}:C{row}")
    return {"deleted": name}


@tool("params")
def param_bind(obj: str, prop: str, expression: str | None, doc: str | None = None) -> dict:
    """Bind an object property to an expression, or pass null to unbind.

    obj/prop: e.g. obj="Pad", prop="Length"; for placements use ".Placement.Base.z".
    expression: e.g. "Params.Height - Params.Wall".
    """
    target = get_obj(obj, doc)
    target.setExpression(prop, expression)
    return {"object": target.Name, "property": prop, "expression": expression}


@tool("params", mutates=False)
def expressions_list(obj: str | None = None, doc: str | None = None) -> dict:
    """List every expression binding in the document (or on one object).

    Use it to find hard-coded dimensions: a feature missing here is not parametric.
    """
    d = get_doc(doc)
    objects = [get_obj(obj, doc)] if obj else d.Objects
    found = {o.Name: {p: e for p, e in o.ExpressionEngine} for o in objects if o.ExpressionEngine}
    return {"expressions": found}


@tool("params")
def param_sweep(
    name: str, values: list[float], sheet: str = "Params", doc: str | None = None
) -> dict:
    """Try several values for one parameter and report whether the model survives each.

    For every value: recompute, then report errors plus size and volume of each body.
    The original value is restored afterwards. Run this after building a part to prove
    it is really parametric.
    """
    s = _sheet(doc, sheet)
    row = _row_of(s, name)
    if row is None:
        raise ToolError(f"no parameter {name!r}")
    d = s.Document
    original = s.getContents(f"B{row}")
    runs = []
    try:
        for value in values:
            s.set(f"B{row}", str(value))
            recompute(d)
            errors = object_errors(d)
            bodies = {}
            for body in (o for o in d.Objects if o.TypeId == "PartDesign::Body"):
                shape = body.Shape
                if shape.isNull():
                    bodies[body.Name] = None
                    continue
                bodies[body.Name] = {
                    "valid": shape.isValid(),
                    "size": bbox_dict(tight_bbox(shape))["size"],
                    "volume_cm3": round(shape.Volume / 1000, 2),
                }
            runs.append({"value": value, "ok": not errors, "errors": errors, "bodies": bodies})
    finally:
        s.set(f"B{row}", original)
        recompute(d)
    return {"parameter": name, "all_ok": all(r["ok"] for r in runs), "runs": runs}
