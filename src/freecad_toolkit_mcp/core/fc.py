"""Single access point to FreeCAD modules.

Outside FreeCAD the names are None, so tool modules still import cleanly
and the MCP server can read their signatures and docstrings.
"""

try:
    import FreeCAD as App
    import Part
    import Sketcher
except ImportError:  # running in the MCP server process
    App = Part = Sketcher = None


def gui():
    """Return FreeCADGui when a GUI is running, else None."""
    if App is None or not App.GuiUp:
        return None
    import FreeCADGui

    return FreeCADGui


def vec(x, y, z=0.0):
    return App.Vector(float(x), float(y), float(z))
