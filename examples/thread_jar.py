"""Example: a round jar with a screw lid and a real, printable thread.

Both parts are revolved profiles; the threads are helix sweeps of a 45 degree trapezoid
(prints without support). The lid is modelled screwed on, so the thread gap can be
checked, then turned over and moved aside for printing.

    build(call)
"""

R = "Params.Dia / 2"
RI = "(Params.Dia / 2 + Params.ThreadD + Params.Gap)"  # lid inner radius
RO = f"({RI} + Params.LidWall)"
Z0 = "(Params.Height - 9)"  # where the jar thread starts
LID_Z0 = f"({Z0} + Params.Pitch / 2)"  # the lid thread runs in the jar thread's groove
LID_BOTTOM = "(Params.Height - 9.5)"
LID_INSIDE = "(Params.Height + Params.Gap)"
LID_TOP = "(Params.Height + Params.Gap + Params.LidTop)"


def _thread_profile(root, crest, z):
    """45 degree trapezoid from `root` (0.2 inside the wall) to `crest`."""
    return [
        [root, f"{z} - 0.2"],
        [crest, f"{z} + 1.0"],
        [crest, f"{z} + 1.4"],
        [root, f"{z} + 2.6"],
    ]


def build(call, jar="Jar", lid="Lid"):
    for name, value, info in (
        ("Dia", 50, "jar outer diameter"),
        ("Height", 40, "jar height"),
        ("Wall", 2, "jar wall and floor"),
        ("Pitch", 3, "thread pitch"),
        ("ThreadD", 1, "thread depth"),
        ("Gap", 0.4, "radial play between the threads"),
        ("LidWall", 2.4, "lid wall thickness"),
        ("LidTop", 2, "lid top thickness"),
    ):
        call("param_define", name=name, value=value, info=info)

    call("pd_body", name=jar)
    call("sketch_create", body=jar, plane="XZ", name="JarProfile")
    call(
        "sketch_add_polyline",
        sketch="JarProfile",
        pin=True,
        points=[
            [0, 0],
            [R, 0],
            [R, "Params.Height"],
            [f"{R} - Params.Wall", "Params.Height"],
            [f"{R} - Params.Wall", "Params.Wall"],
            [0, "Params.Wall"],
        ],
    )
    call("pd_revolution", sketch="JarProfile", axis="v", name="Cup")
    call("pd_chamfer", body=jar, size=1, where={"z": 0, "kind": "circle"}, name="Foot")
    call("sketch_create", body=jar, plane="XZ", name="JarThreadProfile")
    call(
        "sketch_add_polyline",
        sketch="JarThreadProfile",
        pin=True,
        points=_thread_profile(f"{R} - 0.2", f"{R} + Params.ThreadD", Z0),
    )
    call(
        "pd_helix",
        sketch="JarThreadProfile",
        pitch="Params.Pitch",
        height="2 * Params.Pitch",
        name="JarThread",
    )

    call("pd_body", name=lid)
    call("sketch_create", body=lid, plane="XZ", name="LidProfile")
    call(
        "sketch_add_polyline",
        sketch="LidProfile",
        pin=True,
        points=[
            [0, LID_INSIDE],
            [RI, LID_INSIDE],
            [RI, LID_BOTTOM],
            [RO, LID_BOTTOM],
            [RO, LID_TOP],
            [0, LID_TOP],
        ],
    )
    call("pd_revolution", sketch="LidProfile", axis="v", name="Cap")
    call("pd_chamfer", body=lid, size=1, where={"z": LID_TOP, "kind": "circle"}, name="Edge")
    call("sketch_create", body=lid, plane="XZ", name="LidThreadProfile")
    call(
        "sketch_add_polyline",
        sketch="LidThreadProfile",
        pin=True,
        points=_thread_profile(f"{RI} + 0.2", f"{RI} - Params.ThreadD", LID_Z0),
    )
    call(
        "pd_helix",
        sketch="LidThreadProfile",
        pitch="Params.Pitch",
        height="1.5 * Params.Pitch",
        name="LidThread",
    )
    # finger grooves around the lid
    call("sketch_create", body=lid, name="GripSketch", offset=LID_TOP)
    call("sketch_add_circle", sketch="GripSketch", cx=f"{RO} + 0.7", cy=0, diameter=3)
    call("pd_pocket", sketch="GripSketch", through_all=True, name="Groove")
    call("pd_polar_pattern", features=["Groove"], count=24, axis="z", name="Grip")


def lay_out_for_printing(call, lid="Lid"):
    """Turn the lid upside down and put it next to the jar, top on the bed."""
    p = {k: v["value"] for k, v in call("param_get_all")["parameters"].items()}
    top = p["Height"] + p["Gap"] + p["LidTop"]
    call("part_place", obj=lid, x=p["Dia"] + 15, z=top, axis="x", angle=180)
