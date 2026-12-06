# freecad-toolkit-mcp addon: start the bridge when the FreeCAD window comes up.
try:
    import fctk_boot

    fctk_boot.start()
except Exception as exc:  # never break FreeCAD startup
    import FreeCAD

    FreeCAD.Console.PrintError(f"freecad-toolkit-mcp: bridge failed to start: {exc}\n")
