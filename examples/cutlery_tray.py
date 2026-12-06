"""Example: a parametric cutlery tray, built only through toolkit tools.

`build(call)` takes any function `call(tool_name, **kwargs)`. The tests pass a
headless session; an AI client would issue the same calls over MCP.
Run directly:  python examples/cutlery_tray.py out.FCStd
"""

PARAMS = [
    ("Width", 180, "outer width"),
    ("Depth", 250, "outer depth (P1S bed is 256)"),
    ("Height", 70, "outer height"),
    ("Wall", 2, "outer wall, floor and dividers"),
    ("Radius", 6, "cove at the compartment floor"),
    ("Knife", 64, "middle compartment"),
    ("Side", "=(Width - 4*Wall - Knife) / 2", "outer compartments (derived)"),
]

COMPARTMENTS = [  # (x expression, width expression)
    ("Params.Wall", "Params.Side"),
    ("2*Params.Wall + Params.Side", "Params.Knife"),
    ("3*Params.Wall + Params.Side + Params.Knife", "Params.Side"),
]


def build(call, body="Tray"):
    for name, value, info in PARAMS:
        call("param_define", name=name, value=value, info=info)
    call("pd_body", name=body)

    call("sketch_create", body=body, plane="XY", name="Outline")
    call("sketch_add_rectangle", sketch="Outline", x=0, y=0,
         width="Params.Width", height="Params.Depth")  # fmt: skip
    call("pd_pad", sketch="Outline", length="Params.Height", name="Block")

    for i, (x, width) in enumerate(COMPARTMENTS, start=1):
        sketch = f"Compartment{i}"
        call("sketch_create", body=body, plane="XY", name=sketch, offset="Params.Height")
        call("sketch_add_rectangle", sketch=sketch, x=x, y="Params.Wall",
             width=width, height="Params.Depth - 2*Params.Wall")  # fmt: skip
        call("pd_pocket", sketch=sketch, depth="Params.Height - Params.Wall", name=f"Cut{i}")

    call("pd_fillet", body=body, radius="Params.Radius", where={"z": "Params.Wall"}, name="Cove")
    return body


if __name__ == "__main__":
    import sys

    from freecad_toolkit_mcp.session import Session

    session = Session()

    def call(tool, /, **kwargs):
        envelope = session.call(tool, kwargs)
        if not envelope["ok"]:
            raise SystemExit(f"{tool} failed: {envelope['error']}")
        return envelope["result"]

    call("doc_new", name="CutleryTray")
    build(call)
    print(call("check"))
    if len(sys.argv) > 1:
        print(call("doc_save", path=sys.argv[1]))
    session.close()
