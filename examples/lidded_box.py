"""Example: the screw box plus a matching lid with a locating lip and countersunk holes.

Two bodies that must fit: the lid is modelled in place on the box, checked for
collisions, then turned over and moved aside for printing.

    build(call)
"""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "screw_box", Path(__file__).with_name("screw_box.py")
)
screw_box = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(screw_box)


def build(call, box="Box", lid="Lid"):
    screw_box.build(call, body=box)
    for name, value, info in (
        ("LidT", 2, "lid plate thickness"),
        ("LipH", 1.8, "height of the lip that reaches into the box"),
        ("LipW", 1.6, "lip wall width"),
        ("Clear", 0.25, "gap between lip and box wall, per side"),
        ("LipIn", "=Wall + Clear", "lip distance from the outer wall"),
    ):
        call("param_define", name=name, value=value, info=info)

    call("pd_body", name=lid)
    call("sketch_create", body=lid, name="LidOutline", offset="Params.Height")
    call(
        "sketch_add_rounded_rectangle",
        sketch="LidOutline",
        x="-Params.Length / 2",
        y="-Params.Depth / 2",
        width="Params.Length",
        height="Params.Depth",
        radius="Params.Corner",
    )
    call("pd_pad", sketch="LidOutline", length="Params.LidT", name="Plate")

    # the lip: a ring just inside the box walls, hanging down from the plate
    call("sketch_create", body=lid, name="LipSketch", offset="Params.Height")
    for inset, radius in (
        ("Params.LipIn", "Params.Corner - Params.LipIn"),
        ("(Params.LipIn + Params.LipW)", "Params.Corner - Params.LipIn - Params.LipW"),
    ):
        call(
            "sketch_add_rounded_rectangle",
            sketch="LipSketch",
            x=f"-Params.Length / 2 + {inset}",
            y=f"-Params.Depth / 2 + {inset}",
            width=f"Params.Length - 2 * {inset}",
            height=f"Params.Depth - 2 * {inset}",
            radius=radius,
        )
    call("pd_pad", sketch="LipSketch", length="Params.LipH", reversed=True, name="Lip")

    call("sketch_create", body=lid, name="LidHoles", offset="Params.Height + Params.LidT")
    for sx in ("", "-"):
        for sy in ("", "-"):
            call(
                "sketch_add_circle",
                sketch="LidHoles",
                cx=f"{sx}(Params.Length / 2 - Params.Inset)",
                cy=f"{sy}(Params.Depth / 2 - Params.Inset)",
                diameter=1,
            )
    call(
        "pd_hole",
        sketch="LidHoles",
        thread="M3",
        head="countersink",
        head_diameter=6.3,
        name="LidScrews",
    )
    call(
        "pd_text",
        body=lid,
        text="M3 x 4",
        depth=0.6,
        size=8,
        offset="Params.Height + Params.LidT",
        align="middle",
        name="LidLabel",
    )


def lay_out_for_printing(call, lid="Lid"):
    """Turn the lid upside down and put it next to the box, flat on the bed."""
    params = call("param_get_all")["parameters"]
    top = params["Height"]["value"] + params["LidT"]["value"]
    call("part_place", obj=lid, x=params["Length"]["value"] + 10, z=top, axis="x", angle=180)
