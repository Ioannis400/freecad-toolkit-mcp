"""End to end: the second example combines the newer tools and must stay parametric."""

import importlib.util
from pathlib import Path

import pytest

EXAMPLE = Path(__file__).parent.parent / "examples" / "screw_box.py"
spec = importlib.util.spec_from_file_location("screw_box", EXAMPLE)
screw_box = importlib.util.module_from_spec(spec)
spec.loader.exec_module(screw_box)


@pytest.fixture
def box(fc):
    screw_box.build(fc)
    return fc


def test_box_is_valid_and_sized(box):
    report = box("check")
    assert report["ok"], report
    assert report["sketches_not_fully_constrained"] == []
    solid = box("measure_solid", obj="Box")
    assert solid["bbox"]["size"] == pytest.approx([80, 50, 30], abs=0.7)  # label sticks in
    assert solid["solids"] == 1
    assert 15000 < solid["volume_mm3"] < 30000


def test_box_survives_parameter_changes(box):
    for name, values in (("Length", [60, 120]), ("Height", [20, 45]), ("Wall", [1.6, 3])):
        sweep = box("param_sweep", name=name, values=values)
        assert sweep["all_ok"], (name, sweep)


def test_box_print_checks(box):
    assert not box("measure_wall_thickness", obj="Box", minimum=1.2)["ok"]  # letter ridges
    box("pd_suppress", feature="Label")
    walls = box("measure_wall_thickness", obj="Box", minimum=1.2)
    assert walls["ok"] and walls["min_thickness"] == pytest.approx(2, abs=0.01), walls
    box("pd_suppress", feature="Label", suppressed=False)
    assert box("print_check", obj="Box")["fits"]
    estimate = box("print_estimate", obj="Box")
    assert 5 < estimate["mass_g"] < 40
