# Adding a tool

One function, one test. Nothing to register by hand.

## 1. Write the function

Pick the module in `src/freecad_toolkit_mcp/core/tools/` that fits, or create a new one
and add its name to `TOOL_MODULES` in `core/registry.py`.

```python
from ..registry import tool
from ..util import ToolError, get_doc, get_obj, resolve, shape_of


@tool("part")
def part_scale(
    obj: str,
    factor: float | str,
    name: str | None = None,
    doc: str | None = None,
) -> dict:
    """Create a scaled copy of an object (the original is kept and hidden).

    factor: number or expression, e.g. 1.005 to compensate shrinkage, or
            "Params.Scale". Must be positive.
    The copy is frozen: it does not follow later changes of the original.
    """
    source = get_obj(obj, doc)
    scale = resolve(source, factor)
    if scale <= 0:
        raise ToolError("factor must be positive")
    copy = get_doc(doc).addObject("Part::Feature", name or f"{source.Name}_Scaled")
    copy.Shape = shape_of(source).copy().scale(scale)
    source.Visibility = False
    return {"object": copy.Name, "factor": scale}
```

What you get for free from `core/runner.py`:

- an undo transaction around the call
- a recompute afterwards
- automatic rollback if the call leaves new errors
- the `health` block in the result
- conversion of FreeCAD values (Quantity, Vector, objects) to JSON

## 2. Decorator options

| Option | Default | Use |
|---|---|---|
| `mutates` | `True` | set `False` for read-only tools: no transaction, no recompute |
| `gui_only` | `False` | set `True` if the tool needs the FreeCAD window (views, screenshots) |

## 3. Rules

- Type every parameter. `float | str` for dimensions, `str | None = None` for `doc`.
- Use `fc.App` / `fc.Part` / `fc.Sketcher`, not `import FreeCAD`.
- Look objects up with `get_obj`, check them with `require_type`.
- Return a small dict with the names the AI needs for the next call.
- Shared helpers go into a module starting with `_` (see `_sketch_common.py` and
  `_pd_common.py`: body lookup, plane and axis references, edge and face queries).

## 4. Test it

```python
def test_scale(fc):
    fc("part_box", length=10, width=20, height=30, name="A")
    copy = fc("part_scale", obj="A", factor=2)["object"]
    assert fc("measure_solid", obj=copy)["bbox"]["size"] == [20.0, 40.0, 60.0]
```

`measure_solid` gives exact volumes and extents; `check` tells whether the model is valid.

## 5. Regenerate the reference

```bash
.venv/bin/python scripts/gen_tool_docs.py
```
