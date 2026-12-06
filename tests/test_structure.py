"""Project rules that must hold without FreeCAD installed."""

import ast
import inspect
from pathlib import Path

from freecad_toolkit_mcp import __version__
from freecad_toolkit_mcp.core import CORE_VERSION
from freecad_toolkit_mcp.core.registry import TOOL_MODULES, load_all

ROOT = Path(__file__).parent.parent
SOURCE = ROOT / "src" / "freecad_toolkit_mcp"
MAX_LINES = 350
ALLOWED_IN_CORE = {
    "FreeCAD",
    "FreeCADGui",
    "Part",
    "Sketcher",
    "Mesh",
    "MeshPart",
    "PySide",
    "Draft",
    "Import",
    "fctk_core",
}


def test_no_file_exceeds_line_limit():
    too_long = {
        str(path.relative_to(ROOT)): count
        for path in [*SOURCE.rglob("*.py"), *(ROOT / "tests").rglob("*.py")]
        if (count := len(path.read_text().splitlines())) > MAX_LINES
    }
    assert not too_long, f"split these files (max {MAX_LINES} lines): {too_long}"


def test_versions_match():
    assert CORE_VERSION == __version__
    assert f"<version>{__version__}</version>" in (SOURCE / "addon" / "package.xml").read_text()
    assert f'version = "{__version__}"' in (ROOT / "pyproject.toml").read_text()


def test_core_uses_only_stdlib_and_freecad():
    """core/ runs in FreeCAD's Python, which has none of the server's dependencies."""
    import sys

    offenders = []
    for path in (SOURCE / "core").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom) and node.level > 0:
                continue
            names = (
                [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else [node.module]
                if isinstance(node, ast.ImportFrom)
                else []
            )
            for name in names:
                top = name.split(".")[0]
                if top not in sys.stdlib_module_names and top not in ALLOWED_IN_CORE | {
                    "fctk_core"
                }:
                    offenders.append(f"{path.name}: {name}")
    assert not offenders


def test_every_tool_is_documented_and_typed():
    registry = load_all()
    assert len(registry) >= 100
    for spec in registry.values():
        doc = inspect.getdoc(spec.fn) or ""
        assert len(doc) > 30, f"{spec.name}: write a docstring the AI can act on"
        for name, param in inspect.signature(spec.fn).parameters.items():
            assert param.annotation is not inspect.Parameter.empty, f"{spec.name}.{name} untyped"


def test_every_tool_module_is_listed():
    files = {p.stem for p in (SOURCE / "core" / "tools").glob("*.py") if not p.stem.startswith("_")}
    assert files == set(TOOL_MODULES)
