"""Starts the MCP bridge inside the FreeCAD GUI. `fctk_core` sits next to this file."""


def start():
    from fctk_core import bridge

    return bridge.start_gui()
