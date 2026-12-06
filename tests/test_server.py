"""The MCP layer: tools are exposed with the right schema and reach FreeCAD."""

import asyncio
import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from freecad_toolkit_mcp.config import Config
from freecad_toolkit_mcp.core.registry import load_all
from freecad_toolkit_mcp.server import build


def _text(result) -> str:
    return result.content[0].text


def test_all_tools_are_exposed_with_schema():
    mcp = build(Config(mode="headless"))
    tools = {t.name: t for t in asyncio.run(mcp.list_tools())}
    assert set(load_all()) <= set(tools)
    assert {"session_connect", "gui_launch"} <= set(tools)
    rectangle = tools["sketch_add_rectangle"]
    assert set(rectangle.input_schema["required"]) == {"sketch", "x", "y", "width", "height"}
    assert "fully constrained" in rectangle.description


def test_toolsets_filter():
    mcp = build(Config(mode="headless", toolsets=("params",)))
    names = {t.name for t in asyncio.run(mcp.list_tools())}
    assert "param_define" in names and "pd_pad" not in names


def test_call_through_mcp(freecad_session):
    mcp = build(freecad_session.config, freecad_session)

    async def scenario():
        await mcp.call_tool("doc_new", {"name": "ViaMcp"})
        await mcp.call_tool("param_define", {"name": "Size", "value": 10})
        listed = await mcp.call_tool("param_get_all", {})
        with pytest.raises(ToolError, match="no parameter"):
            await mcp.call_tool("param_set", {"name": "Nope", "value": 1})
        await mcp.call_tool("doc_close", {})
        return listed

    payload = json.loads(_text(asyncio.run(scenario())))
    assert payload["result"]["parameters"]["Size"]["value"] == 10
    assert payload["health"]["ok"]
