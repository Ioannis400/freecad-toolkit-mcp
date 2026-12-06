"""Part primitives and booleans, measuring, and the printing helpers."""

import math

import pytest


def solid(fc, name):
    return fc("measure_solid", obj=name)


def test_primitives_and_booleans(fc):
    fc("param_define", name="Side", value=20)
    fc("part_box", length="Params.Side", width=20, height=10, name="Block")
    fc("part_cylinder", radius=4, height=10, x=10, y=10, name="Drill")
    fc("part_sphere", radius=3, name="Ball")
    fc("part_cone", radius_bottom=5, radius_top=0, height=9, x=50, name="Tip")
    fc("part_torus", radius=10, tube_radius=2, x=80, name="Ring")
    assert solid(fc, "Tip")["volume_mm3"] == pytest.approx(math.pi * 25 * 9 / 3, rel=1e-5)
    assert solid(fc, "Ring")["volume_mm3"] == pytest.approx(2 * math.pi**2 * 10 * 4, rel=1e-5)
    cut = fc("part_boolean", operation="cut", base="Block", tools=["Drill", "Ball"])["object"]
    expected = 4000 - math.pi * 16 * 10 - 4 / 3 * math.pi * 27 / 8
    assert solid(fc, cut)["volume_mm3"] == pytest.approx(expected, rel=1e-4)
    fc("param_set", name="Side", value=30)  # the cut follows its inputs
    assert solid(fc, cut)["volume_mm3"] == pytest.approx(expected + 2000, rel=1e-4)


def test_place_copy_compound(fc):
    fc("part_box", length=10, width=20, height=30, name="A")
    placed = fc("part_place", obj="A", x=5, axis="x", angle=90)
    assert placed["position"] == [5.0, 0.0, 0.0]
    assert solid(fc, "A")["bbox"]["size"] == [10.0, 30.0, 20.0]
    fc("part_place", obj="A", x=10, relative=True)
    assert solid(fc, "A")["bbox"]["min"][0] == pytest.approx(15)
    frozen = fc("part_copy", obj="A")["object"]
    link = fc("part_copy", obj="A", linked=True)["object"]
    fc("part_place", obj=link, x=100)
    group = fc("part_compound", objects=["A", frozen])["object"]
    assert solid(fc, group)["solids"] == 2


def test_distance_and_clearance(fc):
    fc("part_box", length=10, width=10, height=10, name="A")
    fc("part_box", length=10, width=10, height=10, x=10.3, name="B")
    fc("part_box", length=10, width=10, height=10, x=5, y=5, name="C")
    gap = fc("measure_distance", a="A", b="B")
    assert gap["distance"] == pytest.approx(0.3) and gap["delta"][0] == pytest.approx(0.3)
    assert fc("measure_distance", a="A", b=[0, 0, 25])["distance"] == pytest.approx(15)
    top = fc("select_faces", obj="A", where={"normal": "+z"})["faces"][0]["name"]
    assert fc("measure_distance", a=f"A.{top}", b=[5, 5, 12])["distance"] == pytest.approx(2)
    report = fc("measure_clearance", objects=["A", "B", "C"])
    by_pair = {(p["a"], p["b"]): p for p in report["pairs"]}
    assert not by_pair[("A", "B")]["collides"]
    assert by_pair[("A", "C")]["overlap_mm3"] == pytest.approx(250)
    assert report["any_collision"]


def test_wall_thickness(fc):
    fc("pd_body", name="Cup")
    fc("sketch_create", body="Cup", name="S")
    fc("sketch_add_rectangle", sketch="S", x=0, y=0, width=40, height=30)
    fc("pd_pad", sketch="S", length=20)
    fc("pd_thickness", body="Cup", thickness=0.6, where={"normal": "+z", "z": 20})
    report = fc("measure_wall_thickness", obj="Cup", minimum=0.8)
    assert report["min_thickness"] == pytest.approx(0.6, abs=1e-3)
    assert not report["ok"] and report["too_thin_faces"]
    fc("pd_edit", feature="Thickness", values={"Value": 1.6})
    assert fc("measure_wall_thickness", obj="Cup", minimum=0.8)["ok"]


@pytest.fixture
def tee(fc):
    """A T shape lying so that the bar of the T overhangs."""
    fc("part_box", length=10, width=10, height=30, x=10, name="Stem")
    fc("part_box", length=30, width=10, height=10, z=30, name="Bar")
    name = fc("part_boolean", operation="fuse", base="Stem", tools=["Bar"], name="Tee")["object"]
    return fc, name


def test_overhangs_and_orientation(tee):
    fc, name = tee
    report = fc("print_overhangs", obj=name)
    assert report["needs_support"]
    assert report["overhang_mm2"] == pytest.approx(200)
    assert {f["z"] for f in report["faces"]} == {30.0}
    ranking = fc("print_orient", obj=name)
    assert not ranking["current_is_best"]
    best = ranking["candidates"][0]
    assert best["overhang_mm2"] == 0 and best["bed_contact_mm2"] >= 300
    fc("part_place", obj=name, axis="x", angle=180)  # bar on the bed
    assert not fc("print_overhangs", obj=name)["needs_support"]


def test_split(fc):
    fc("part_box", length=300, width=20, height=10, name="Long")
    result = fc("print_split", obj="Long", axis="x", pieces=3)
    assert [p["size"][0] for p in result["pieces"]] == [100.0, 100.0, 100.0]
    again = fc("print_split", obj="Long", axis="x", at=[50])
    assert [p["size"][0] for p in again["pieces"]] == [50.0, 250.0]
    assert not fc.raw("print_split", obj="Long", axis="x", at=[400])["ok"]


def test_estimate_and_fit_test(fc):
    fc("part_box", length=40, width=40, height=40, name="Cube")
    full = fc("print_estimate", obj="Cube", infill=100)
    sparse = fc("print_estimate", obj="Cube", infill=15)
    assert full["mass_g"] == pytest.approx(64 * 1.24, abs=0.1)
    assert 0.2 * full["mass_g"] < sparse["mass_g"] < 0.5 * full["mass_g"]
    test = fc("print_fit_test", diameter=5)
    assert [h["diameter"] for h in test["holes"]] == [5.0, 5.1, 5.2, 5.3, 5.4]
    plate = solid(fc, test["plate"])
    assert plate["solids"] == 1 and plate["valid"]
    assert solid(fc, test["peg"])["valid"]
