# Rules for AI agents working on this repository

Read [docs/architecture.md](docs/architecture.md) first. It is short.

## Hard rules

1. **No file over 350 lines.** `tests/test_structure.py` fails otherwise. Split by topic.
2. **`core/` runs inside FreeCAD.** Standard library and FreeCAD only, relative imports
   only. Access FreeCAD through `fc.App`, `fc.Part`, `fc.Sketcher`, never `import FreeCAD`
   at module level. The server imports these modules without FreeCAD to read signatures.
3. **One tool = one decorated function** in `core/tools/<group>.py`. Nothing else needs
   editing: the server builds the MCP tool from the signature and docstring.
4. **Never write transaction, recompute or rollback code in a tool.** `core/runner.py`
   does it for every tool.
5. **Dimensions accept `float | str`.** A string is an expression. Use `util.resolve` to
   read and `util.set_value` to write.
6. **Raise `ToolError` for anything the AI can fix**, with a message that says how.
7. **Keep versions in sync**: `pyproject.toml`, `__init__.py`, `core/__init__.py`,
   `addon/package.xml`.

## Docstrings are the product

The AI only sees the tool name, the parameters and the docstring. Write the first line as
a summary, then say when to use the tool, what each non-obvious parameter means, and give
an example for anything structured. Mention the failure mode worth knowing.

## Commands

```bash
uv venv --python 3.12 && uv pip install -e . pytest ruff
.venv/bin/pytest -q                       # integration tests need freecadcmd
.venv/bin/ruff check src tests examples scripts
.venv/bin/ruff format src tests examples scripts
.venv/bin/python scripts/gen_tool_docs.py # after adding or renaming tools
.venv/bin/freecad-toolkit-mcp tools       # list tools
.venv/bin/freecad-toolkit-mcp doctor      # check the FreeCAD connection
```

## Testing

Every new tool gets a test that calls it through the `fc` fixture (see
`tests/conftest.py`), which talks to a real headless FreeCAD. Assert on geometry
(bounding box, volume, counts), not on object names. If a tool can break the model, add a
test that the break is rolled back.

## Conventions

- Python 3.10+ syntax, ruff with line length 100.
- Tool names: `<group prefix>_<verb or noun>`: `doc_`, `param_`, `sketch_`, `pd_`,
  `select_`, `view_`, `print_`.
- Conventional commits (`feat:`, `fix:`, `docs:`), one logical change per commit.
- Code, comments and docs in English.
