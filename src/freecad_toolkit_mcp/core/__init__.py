"""Everything in `core/` runs inside FreeCAD (loaded there as `fctk_core`).

Rules: standard library + FreeCAD only, relative imports only.
The MCP server imports the same modules outside FreeCAD to read tool metadata,
so FreeCAD modules must be accessed through `fc` (see fc.py), never imported directly.
"""

CORE_VERSION = "0.2.0"
