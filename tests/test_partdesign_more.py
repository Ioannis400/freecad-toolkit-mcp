"""PartDesign features beyond pad and pocket."""

import math

import pytest


@pytest.fixture
def block(fc):
    """A 40 x 30 x 10 block named B with its top at z = 10."""
    fc("pd_body", name="B")
    fc("sketch_create", body="B", name="Base")
    fc("sketch_add_rectangle", sketch="Base", x=0, y=0, width=40, height=30)
    fc("pd_pad", sketch="Base", length=10)
    return fc


def body(fc):
    report = fc("check")
    assert report["ok"], report
    return report["objects"][0]


def volume(fc, name="B"):
    body(fc)
    return fc("measure_solid", obj=name)["volume_mm3"]


def test_revolution_and_groove(fc):
    fc("pd_body", name="B")
    fc("sketch_create", body="B", plane="XZ", name="Half")
    fc("sketch_add_rectangle", sketch="Half", x=0, y=0, width=10, height=20)
    fc("pd_revolution", sketch="Half", axis="v")
    assert volume(fc) == pytest.approx(math.pi * 100 * 20, rel=1e-3)
    fc("sketch_create", body="B", plane="XZ", name="Neck")
    fc("sketch_add_rectangle", sketch="Neck", x=8, y=8, width=2, height=4)
    fc("pd_groove", sketch="Neck", axis="v")
    assert volume(fc) == pytest.approx(math.pi * (100 * 20 - (100 - 64) * 4), rel=1e-3)


def test_loft(fc):
    fc("pd_body", name="B")
    fc("sketch_create", body="B", name="Bottom")
    fc("sketch_add_rectangle", sketch="Bottom", x=-10, y=-10, width=20, height=20)
    fc("sketch_create", body="B", name="Top", offset=30)
    fc("sketch_add_rectangle", sketch="Top", x=-5, y=-5, width=10, height=10)
    fc("pd_loft", sections=["Bottom", "Top"], ruled=True)
    assert body(fc)["bbox"]["size"] == [20.0, 20.0, 30.0]
    assert volume(fc) == pytest.approx(30 / 3 * (400 + 100 + 200), rel=1e-3)  # frustum


def test_sweep(fc):
    fc("pd_body", name="B")
    fc("sketch_create", body="B", plane="XZ", name="Path")
    fc("sketch_add_line", sketch="Path", x1=0, y1=0, x2=0, y2=40)
    fc("sketch_create", body="B", plane="XY", name="Section")
    fc("sketch_add_circle", sketch="Section", cx=0, cy=0, diameter=6)
    fc("pd_sweep", profile="Section", path="Path")
    assert volume(fc) == pytest.approx(math.pi * 9 * 40, rel=1e-3)


def test_helix(fc):
    fc("pd_body", name="B")
    fc("sketch_create", body="B", plane="XZ", name="Wire")
    fc("sketch_add_circle", sketch="Wire", cx=10, cy=0, diameter=2)
    fc("pd_helix", sketch="Wire", pitch=5, height=20)
    turns = 4 * math.hypot(2 * math.pi * 10, 5)  # length of the wire's center line
    assert volume(fc) == pytest.approx(math.pi * turns, rel=0.01)
    assert fc("measure_solid", obj="B")["bbox"]["size"][0] == pytest.approx(22, abs=0.05)


def test_plain_and_blind_holes(block):
    block("sketch_create", body="B", name="Marks", offset=10)
    block("sketch_add_circle", sketch="Marks", cx=10, cy=15, diameter=1)
    block("sketch_add_circle", sketch="Marks", cx=30, cy=15, diameter=1)
    block("pd_hole", sketch="Marks", diameter=4)
    assert volume(block) == pytest.approx(12000 - 2 * math.pi * 4 * 10, rel=1e-4)
    blind = {"DepthType": "Dimension", "Depth": 5, "DrillPoint": "Flat"}
    block("pd_edit", feature="Hole", values=blind)
    assert volume(block) == pytest.approx(12000 - 2 * math.pi * 4 * 5, rel=1e-4)


def test_screw_hole_with_counterbore(block):
    block("sketch_create", body="B", name="Marks", offset=10)
    block("sketch_add_circle", sketch="Marks", cx=20, cy=15, diameter=1)
    result = block("pd_hole", sketch="Marks", thread="M4", head="counterbore",
                   head_diameter=8, head_depth=4)  # fmt: skip
    assert result["diameter"] == 4.5
    expected = 12000 - math.pi * (2.25**2 * 6 + 16 * 4)
    assert volume(block) == pytest.approx(expected, rel=1e-3)


def test_unknown_thread_lists_sizes(block):
    block("sketch_create", body="B", name="Marks", offset=10)
    block("sketch_add_circle", sketch="Marks", cx=20, cy=15, diameter=1)
    envelope = block.raw("pd_hole", sketch="Marks", thread="M4.2")
    assert "M4x0.7" in envelope["error"]["message"]


def test_thickness_makes_an_open_box(block):
    block("pd_thickness", body="B", thickness=2, where={"normal": "+z", "z": 10})
    assert body(block)["bbox"]["size"] == [40.0, 30.0, 10.0]
    assert volume(block) == pytest.approx(12000 - 36 * 26 * 8, rel=1e-4)


def test_draft(block):
    block("pd_draft", body="B", angle=5, where={"normal": "+x"})
    assert volume(block) < 12000
    assert body(block)["bbox"]["size"][0] == pytest.approx(40, abs=1e-3)


def hole(block, x=5, y=5):
    block("sketch_create", body="B", name="H", offset=10)
    block("sketch_add_circle", sketch="H", cx=x, cy=y, diameter=4)
    block("pd_pocket", sketch="H", through_all=True)
    return 12000, math.pi * 4 * 10


def test_linear_pattern_grid(block):
    full, one = hole(block)
    block("param_define", name="Cols", value=4)
    block("pd_linear_pattern", features=["Pocket"], direction="x", spacing=10,
          count="Params.Cols", direction2="y", spacing2=20, count2=2)  # fmt: skip
    assert volume(block) == pytest.approx(full - 8 * one, rel=1e-4)
    block("param_set", name="Cols", value=2)
    assert volume(block) == pytest.approx(full - 4 * one, rel=1e-4)


def test_polar_pattern_around_datum_line(block):
    full, one = hole(block, x=12, y=15)
    block("pd_datum_line", body="B", direction="z", x=20, y=15, name="Center")
    block("pd_polar_pattern", features=["Pocket"], count=3, axis="Center")
    assert volume(block) == pytest.approx(full - 3 * one, rel=1e-4)


def test_mirror_and_multi_transform(block):
    full, one = hole(block)
    block("pd_datum_plane", body="B", base="YZ", offset=20, name="Middle")
    block("pd_mirror", features=["Pocket"], plane="Middle")
    assert volume(block) == pytest.approx(full - 2 * one, rel=1e-4)
    block("pd_delete", name="Mirrored")
    block("pd_multi_transform", features=["Pocket"], steps=[
        {"type": "mirror", "plane": "Middle"},
        {"type": "linear", "direction": "y", "spacing": 10, "count": 3},
    ])  # fmt: skip
    assert volume(block) == pytest.approx(full - 6 * one, rel=1e-4)


def test_sketch_on_tilted_datum_plane(block):
    block("pd_datum_plane", body="B", base="XY", offset=10, tilt_axis="x", tilt=30, name="Slant")
    block("sketch_create", body="B", plane="Slant", name="OnSlant")
    block("sketch_add_circle", sketch="OnSlant", cx=20, cy=10, diameter=6)
    block("pd_pad", sketch="OnSlant", length=20, symmetric=True)
    top = block("measure_solid", obj="B")["bbox"]["max"][2]
    assert top == pytest.approx(10 + 10 * math.sin(math.radians(30)) + 10 * math.cos(
        math.radians(30)) + 3 * math.sin(math.radians(30)), abs=0.01)  # fmt: skip


def test_suppress_tip_and_reorder(block):
    full, one = hole(block)
    block("pd_fillet", body="B", radius=2, where={"parallel": "z", "kind": "line"})
    rounded = volume(block)
    block("pd_suppress", feature="Fillet")
    assert volume(block) == pytest.approx(full - one, rel=1e-4)
    block("pd_suppress", feature="Fillet", suppressed=False)
    block("pd_set_tip", body="B", feature="Pocket")
    assert volume(block) == pytest.approx(full - one, rel=1e-4)
    block("pd_set_tip", body="B", feature="Fillet")
    assert volume(block) == pytest.approx(rounded, rel=1e-6)


def test_body_boolean(block):
    block("pd_body", name="Plug")
    block("sketch_create", body="Plug", name="P")
    block("sketch_add_circle", sketch="P", cx=20, cy=15, diameter=10)
    block("pd_pad", sketch="P", length=30)
    block("pd_boolean", body="B", tools=["Plug"], operation="cut")
    solid = block("measure_solid", obj="B")
    assert solid["volume_mm3"] == pytest.approx(12000 - math.pi * 25 * 10, rel=1e-4)


def test_where_selection_survives_renamed_edges(fc):
    """A revolved body renames its edges when the diameter changes."""
    fc("param_define", name="Dia", value=50)
    fc("pd_body", name="B")
    fc("sketch_create", body="B", plane="XZ", name="Half")
    points = [[0, 0], ["Params.Dia / 2", 0], ["Params.Dia / 2", 20], [0, 20]]
    fc("sketch_add_polyline", sketch="Half", points=points, pin=True)
    fc("pd_revolution", sketch="Half")
    fc("pd_thickness", body="B", thickness=2, where={"normal": "+z", "z": 20})
    fc("pd_chamfer", body="B", size=1, where={"z": 0, "kind": "circle"})
    before = volume(fc)
    sweep = fc("param_sweep", name="Dia", values=[30, 80])
    assert sweep["all_ok"], sweep
    assert volume(fc) == pytest.approx(before, rel=1e-9)
    fc("param_set", name="Dia", value=30)
    assert fc("measure_solid", obj="B")["bbox"]["size"] == pytest.approx([30, 30, 20], abs=1e-3)
