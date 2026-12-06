"""Tool registry. A tool is a plain function decorated with @tool.

The function name is the MCP tool name; its signature and docstring are what the AI sees.
"""

import importlib
from collections.abc import Callable
from dataclasses import dataclass

# One module per tool group, in the order they should be listed.
TOOL_MODULES = [
    "session",
    "document",
    "tree",
    "params",
    "sketch_geometry",
    "sketch_shapes",
    "sketch_constraints",
    "sketch_edit",
    "partdesign",
    "pd_shapes",
    "pd_modify",
    "pd_patterns",
    "part",
    "selection",
    "check",
    "measure",
    "print_tools",
    "export",
    "text",
    "view",
    "view_style",
    "execute",
]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    group: str
    fn: Callable
    mutates: bool
    gui_only: bool


REGISTRY: dict[str, ToolSpec] = {}


def tool(group: str, *, mutates: bool = True, gui_only: bool = False):
    """Register a function as a tool.

    mutates:  wrap the call in an undo transaction, recompute, roll back on new errors.
    gui_only: tool needs a running FreeCAD window.
    """

    def decorator(fn: Callable) -> Callable:
        existing = REGISTRY.get(fn.__name__)
        if existing and existing.fn.__module__ != fn.__module__:
            raise ValueError(f"duplicate tool name: {fn.__name__}")
        REGISTRY[fn.__name__] = ToolSpec(fn.__name__, group, fn, mutates, gui_only)
        return fn

    return decorator


def load_all() -> dict[str, ToolSpec]:
    """Import every tool module so its tools register themselves."""
    for module in TOOL_MODULES:
        importlib.import_module(f"{__package__}.tools.{module}")
    return REGISTRY
