"""Sketch shape tools: every shape must come out fully constrained and padable."""

import math

import pytest


@pytest.fixture
def sk(fc):
    fc("param_define", name="Rad", value=4)
    fc("param_define", name="Wid", value=40)
    fc("pd_body", name="B")
    fc("sketch_create", body="B", name="S")
    return fc


def volume(fc):
    """Volume in mm3 of a 100 mm pad, i.e. 100 x the profile area."""
    report = fc("check")
    assert report["ok"], report
    return report["objects"][0]["volume_cm3"] * 10  # per mm of height


def test_arc_is_fully_constrained(sk):
    result = sk("sketch_add_arc", sketch="S", cx=5, cy=0, radius="Params.Rad",
                start_angle=30, end_angle=200)  # fmt: skip
    assert result["dof"] == 0
    sk("param_set", name="Rad", value=9)
    arc = sk("sketch_info", sketch="S")["geometry"][0]
    assert arc["radius"] == pytest.approx(9)
    assert arc["start"] == pytest.approx([5 + 9 * math.cos(math.radians(30)), 4.5], abs=1e-4)


def test_slot(sk):
    result = sk("sketch_add_slot", sketch="S", x=0, y=0, length=20, width="2 * Params.Rad")
    assert result["dof"] == 0
    sk("pd_pad", sketch="S", length=100)
    assert volume(sk) == pytest.approx(20 * 8 + math.pi * 16, rel=1e-3)


def test_slot_at_an_angle(sk):
    assert sk("sketch_add_slot", sketch="S", x=3, y=2, length=20, width=6, angle=30)["dof"] == 0
    sk("pd_pad", sketch="S", length=100)
    assert volume(sk) == pytest.approx(20 * 6 + math.pi * 9, rel=1e-3)


def test_ellipse(sk):
    result = sk("sketch_add_ellipse", sketch="S", cx=0, cy=0, major="Params.Wid", minor=20)
    assert result["dof"] == 0
    sk("pd_pad", sketch="S", length=100)
    assert volume(sk) == pytest.approx(math.pi * 20 * 10, rel=1e-3)


def test_hexagon_across_flats(sk):
    result = sk("sketch_add_polygon", sketch="S", cx=0, cy=0, sides=6, size="Params.Wid",
                across_flats=True)  # fmt: skip
    assert result["dof"] == 0
    sk("pd_pad", sketch="S", length=100)
    size = sk("check")["objects"][0]["bbox"]["size"]
    assert size[1] == pytest.approx(40, abs=1e-3)  # flats are at the bottom and the top
    sk("param_set", name="Wid", value=30)
    assert sk("check")["objects"][0]["bbox"]["size"][1] == pytest.approx(30, abs=1e-3)


def test_rotated_polygon(sk):
    assert (
        sk("sketch_add_polygon", sketch="S", cx=5, cy=5, sides=5, size=20, rotation=15)["dof"] == 0
    )


def test_rounded_rectangle(sk):
    result = sk("sketch_add_rounded_rectangle", sketch="S", x=0, y=0, width="Params.Wid",
                height=30, radius="Params.Rad")  # fmt: skip
    assert result["dof"] == 0
    sk("pd_pad", sketch="S", length=100)
    assert volume(sk) == pytest.approx(40 * 30 - (4 - math.pi) * 16, rel=1e-4)
    assert sk("param_sweep", name="Rad", values=[1, 10])["all_ok"]


def test_too_large_corner_radius_is_refused(sk):
    envelope = sk.raw("sketch_add_rounded_rectangle", sketch="S", x=0, y=0, width=10,
                      height=10, radius=5)  # fmt: skip
    assert envelope["error"]["type"] == "ToolError"


def test_point_and_spline(sk):
    assert sk("sketch_add_point", sketch="S", x=3, y="Params.Rad")["dof"] == 0
    points = [[0, 0], [10, 5], [20, 0], [10, -5]]
    assert sk("sketch_add_spline", sketch="S", points=points, closed=True)["dof"] == 0
    sk("pd_pad", sketch="S", length=100)
    assert volume(sk) > 100


def test_shapes_return_to_exact_size_after_a_sweep(sk):
    """The solver must have only one solution, or a sweep leaves the part distorted."""
    sk("sketch_add_rounded_rectangle", sketch="S", x="-Params.Wid / 2", y=-15,
       width="Params.Wid", height=30, radius="Params.Rad")  # fmt: skip
    sk("sketch_add_slot", sketch="S", x=-5, y=0, length="Params.Wid / 4", width=4)
    sk("sketch_add_polygon", sketch="S", cx=0, cy=9, sides=6, size="Params.Rad", across_flats=True)
    sk("pd_pad", sketch="S", length=10)
    before = sk("measure_solid", obj="B")
    assert before["bbox"]["size"] == [40.0, 30.0, 10.0]
    for name, values in (("Wid", [30, 90, 200]), ("Rad", [2, 6])):
        assert sk("param_sweep", name=name, values=values)["all_ok"]
    after = sk("measure_solid", obj="B")
    assert after["bbox"] == before["bbox"]
    assert after["volume_mm3"] == pytest.approx(before["volume_mm3"], rel=1e-9)


def test_pinned_polyline_is_parametric(sk):
    points = [[0, 0], ["Params.Wid", 0], ["Params.Wid", "Params.Rad"], [0, 10]]
    assert sk("sketch_add_polyline", sketch="S", points=points, pin=True)["dof"] == 0
    sk("pd_pad", sketch="S", length=1)
    assert sk("measure_solid", obj="B")["volume_mm3"] == pytest.approx(40 * (4 + 10) / 2)
    sk("param_set", name="Wid", value=20)
    assert sk("measure_solid", obj="B")["volume_mm3"] == pytest.approx(20 * (4 + 10) / 2)
    assert not sk.raw("sketch_add_polyline", sketch="S", points=[[0, 0], ["Params.Wid", 1]])["ok"]
