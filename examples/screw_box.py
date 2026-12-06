"""Example: a small parametric box with screw posts and an engraved label.

Shows the tools beyond pad and pocket: rounded outline, shell, patterns, holes, text.
Run through any callable that executes a tool, e.g. the test fixture:

    build(fc)
"""


def build(call, body="Box"):
    for name, value, info in (
        ("Length", 80, "outer length (X)"),
        ("Depth", 50, "outer depth (Y)"),
        ("Height", 30, "outer height (Z)"),
        ("Wall", 2, "wall and floor thickness"),
        ("Corner", 6, "outer corner radius"),
        ("Post", 8, "screw post diameter"),
        # the post sinks 0.5 mm into the walls: touching faces would not fuse reliably
        ("Inset", "=Wall + Post / 2 - 0.5", "post center distance from the outer wall"),
    ):
        call("param_define", name=name, value=value, info=info)

    call("pd_body", name=body)
    call("sketch_create", body=body, name="Outline")
    call(
        "sketch_add_rounded_rectangle",
        sketch="Outline",
        x="-Params.Length / 2",
        y="-Params.Depth / 2",
        width="Params.Length",
        height="Params.Depth",
        radius="Params.Corner",
    )
    call("pd_pad", sketch="Outline", length="Params.Height", name="Block")
    call(
        "pd_thickness",
        body=body,
        thickness="Params.Wall",
        where={"normal": "+z", "z": "Params.Height"},
        name="Shell",
    )

    # one screw post in a corner, mirrored to the other three
    call("sketch_create", body=body, name="PostSketch", offset="Params.Wall")
    call(
        "sketch_add_circle",
        sketch="PostSketch",
        cx="Params.Length / 2 - Params.Inset",
        cy="Params.Depth / 2 - Params.Inset",
        diameter="Params.Post",
    )
    call("pd_pad", sketch="PostSketch", length="Params.Height - 2 * Params.Wall", name="Post")
    call("sketch_create", body=body, name="HoleSketch", offset="Params.Height - Params.Wall")
    call(
        "sketch_add_circle",
        sketch="HoleSketch",
        cx="Params.Length / 2 - Params.Inset",
        cy="Params.Depth / 2 - Params.Inset",
        diameter=1,
    )
    call("pd_hole", sketch="HoleSketch", thread="M3", tapped=True, depth=10, name="ScrewHole")
    call(
        "pd_multi_transform",
        features=["Post", "ScrewHole"],
        steps=[{"type": "mirror", "plane": "YZ"}, {"type": "mirror", "plane": "XZ"}],
        name="Posts",
    )

    # ventilation slots through the floor
    call("sketch_create", body=body, name="VentSketch", offset="Params.Wall")
    call("sketch_add_slot", sketch="VentSketch", x=-12, y=-8, length=16, width=3, angle=90)
    call("pd_pocket", sketch="VentSketch", through_all=True, name="Vent")
    call("pd_linear_pattern", features=["Vent"], direction="x", spacing=6, count=5, name="Vents")

    call(
        "pd_text",
        body=body,
        text="FCTK",
        depth=0.6,
        size=7,
        plane="XZ",
        offset="Params.Depth / 2",
        x=0,
        y="Params.Height / 2",
        align="middle",
        name="Label",
    )
