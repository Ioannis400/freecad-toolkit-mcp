"""Builds the MCP server: one proxy per registered core tool, plus a few local tools."""

import inspect
import json
from pathlib import Path

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import __version__
from .backends.client import BackendError
from .config import Config
from .core.registry import ToolSpec, load_all
from .session import Session

INSTRUCTIONS = (Path(__file__).parent / "instructions.md").read_text()


def _to_content(envelope: dict):
    """Turn the runner envelope into an MCP result.

    Failures raise ToolError: its text is what the AI reads, so it carries the full error.
    """
    if not envelope.get("ok"):
        raise ToolError(json.dumps(envelope["error"], indent=2))
    result = envelope.get("result")
    image_path = result.pop("_image", None) if isinstance(result, dict) else None
    text = json.dumps({"result": result, "health": envelope.get("health")}, indent=2)
    return [text, Image(path=image_path)] if image_path else text


def make_proxy(spec: ToolSpec, session: Session):
    """A function with the core tool's signature and docstring that forwards to FreeCAD."""
    signature = inspect.signature(spec.fn).replace(return_annotation=inspect.Signature.empty)

    def proxy(**kwargs):
        try:
            envelope = session.call(spec.name, kwargs)
        except BackendError as exc:
            raise ToolError(str(exc)) from exc
        return _to_content(envelope)

    proxy.__name__ = spec.name
    proxy.__doc__ = spec.fn.__doc__
    proxy.__signature__ = signature
    proxy.__annotations__ = {k: v for k, v in spec.fn.__annotations__.items() if k != "return"}
    return proxy


def _register_local_tools(mcp: MCPServer, session: Session) -> None:
    @mcp.tool()
    def session_connect(mode: str = "auto") -> str:
        """Choose where tools run: "gui" (open FreeCAD window), "headless" or "auto".

        auto picks the open window if its bridge answers, otherwise starts headless.
        Documents are not shared between the two; save and doc_open to move over.
        """
        session.connect(mode)
        return json.dumps(session.status(), indent=2)

    @mcp.tool()
    def gui_launch(path: str | None = None) -> str:
        """Start the FreeCAD window (optionally opening a file) and switch to GUI mode.

        Use this when the user wants to watch, or before screenshot tools.
        Needs the addon: `freecad-toolkit-mcp install-addon`.
        """
        session.launch_gui(path)
        return json.dumps(session.status(), indent=2)


def build(config: Config | None = None, session: Session | None = None) -> MCPServer:
    config = config or Config()
    session = session or Session(config)
    mcp = MCPServer("freecad-toolkit", instructions=INSTRUCTIONS, version=__version__)
    for spec in load_all().values():
        if config.toolsets and spec.group not in config.toolsets:
            continue
        mcp.add_tool(
            make_proxy(spec, session),
            name=spec.name,
            annotations=ToolAnnotations(readOnlyHint=not spec.mutates),
            structured_output=False,
        )
    _register_local_tools(mcp, session)
    return mcp


def main() -> None:
    build().run()
