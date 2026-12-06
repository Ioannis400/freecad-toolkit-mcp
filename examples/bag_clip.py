"""Example: a two-part bag clip. Fold the bag over the rod, slide the sleeve on.

Sleeve: a square bar with a bore and a slot along its length. Rod: an octagonal bar
(prints lying flat) with a grip. The rod is modelled inside the sleeve to check the gap,
then moved aside for printing.

    build(call)
"""


def build(call, sleeve="Sleeve", rod="Rod"):
    for name, value, info in (
        ("Len", 120, "usable clip length"),
        ("Outer", 10, "sleeve outer size (square)"),
        ("Bore", 6.4, "sleeve bore diameter"),
        ("SlotW", 2.2, "slot width; two layers of bag foil pass through"),
        ("RodAF", 5, "rod size across flats (octagon)"),
        ("Grip", 12, "grip length at the rod end"),
        ("Mid", "=Outer / 2", "height of the bore center above the bed"),
    ):
        call("param_define", name=name, value=value, info=info)

    # sleeve: profile on the XZ plane, extruded along Y
    call("pd_body", name=sleeve)
    call("sketch_create", body=sleeve, plane="XZ", name="SleeveProfile")
    call(
        "sketch_add_rounded_rectangle",
        sketch="SleeveProfile",
        x="-Params.Outer / 2",
        y=0,
        width="Params.Outer",
        height="Params.Outer",
        radius=2,
    )
    call("sketch_add_circle", sketch="SleeveProfile", cx=0, cy="Params.Mid", diameter="Params.Bore")
    call("pd_pad", sketch="SleeveProfile", length="Params.Len", reversed=True, name="Bar")
    call("sketch_create", body=sleeve, plane="XZ", name="SlotProfile")
    call(
        "sketch_add_rectangle",
        sketch="SlotProfile",
        x="-Params.SlotW / 2",
        y="Params.Mid",
        width="Params.SlotW",
        height="Params.Outer",
    )
    call("pd_pocket", sketch="SlotProfile", through_all=True, symmetric=True, name="Slot")
    call(
        "pd_chamfer",
        body=sleeve,
        size=0.8,
        where={"z": "Params.Outer", "parallel": "y", "x_min": -2, "x_max": 2},
        name="LeadIn",
    )

    # rod: octagon so it lies flat on the bed, plus a grip block
    call("pd_body", name=rod)
    call("sketch_create", body=rod, plane="XZ", name="RodProfile")
    call(
        "sketch_add_polygon",
        sketch="RodProfile",
        cx=0,
        cy="Params.Mid",
        sides=8,
        size="Params.RodAF",
        across_flats=True,
    )
    call("pd_pad", sketch="RodProfile", length="Params.Len + 6", reversed=True, name="Shaft")
    call("sketch_create", body=rod, plane="XZ", name="GripProfile")
    # as tall as the shaft, so the whole rod lies flat on the bed
    call(
        "sketch_add_rounded_rectangle",
        sketch="GripProfile",
        x="-Params.Outer / 2",
        y="Params.Mid - Params.RodAF / 2",
        width="Params.Outer",
        height="Params.RodAF",
        radius=1.5,
    )
    call("pd_pad", sketch="GripProfile", length="Params.Grip", name="GripBlock")


def lay_out_for_printing(call, rod="Rod"):
    """Take the rod out of the sleeve and lay it on the bed next to it."""
    params = call("param_get_all")["parameters"]
    lift = params["Mid"]["value"] - params["RodAF"]["value"] / 2
    call("part_place", obj=rod, x=20, z=-lift)
