"""The multi-part examples: both parts valid, fitting together, and printable."""

import importlib.util
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).parent.parent / "examples"


def load(name):
    spec = importlib.util.spec_from_file_location(name, EXAMPLES / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def assert_fits(fc, a, b):
    report = fc("check")
    assert report["ok"], report
    assert report["sketches_not_fully_constrained"] == []
    pair = fc("measure_clearance", objects=[a, b])["pairs"][0]
    assert not pair["collides"], pair
    return pair["gap"]


def test_lidded_box(fc):
    example = load("lidded_box")
    example.build(fc)
    assert_fits(fc, "Box", "Lid")
    assert fc("param_sweep", name="Clear", values=[0.15, 0.4])["all_ok"]
    example.lay_out_for_printing(fc)
    lid = fc("measure_solid", obj="Lid")["bbox"]
    assert lid["min"][2] == pytest.approx(0, abs=1e-6) and lid["min"][0] > 40


def test_bag_clip(fc):
    example = load("bag_clip")
    example.build(fc)
    assert_fits(fc, "Sleeve", "Rod")
    assert fc("param_sweep", name="Outer", values=[9, 12])["all_ok"]
    example.lay_out_for_printing(fc)
    for part in ("Sleeve", "Rod"):
        report = fc("print_check", obj=part)
        assert report["fits"] and not report["needs_support"], report


def test_thread_jar(fc):
    example = load("thread_jar")
    example.build(fc)
    gap = assert_fits(fc, "Jar", "Lid")
    assert 0.25 < gap < 0.5  # the threads mesh with play and do not touch
    assert fc("param_sweep", name="Dia", values=[35])["all_ok"]
    example.lay_out_for_printing(fc)
    for part in ("Jar", "Lid"):
        report = fc("print_check", obj=part)
        assert report["fits"] and not report["needs_support"], report


def test_bag_clamp(fc):
    example = load("bag_clamp")
    example.build(fc)
    latched = assert_fits(fc, "Lower", "Upper")
    assert 0.1 < latched < 0.3  # the hook holds the arms just apart: foil gets clamped
    example.lay_out_for_printing(fc)
    pair = fc("measure_clearance", objects=["Lower", "Upper"])["pairs"][0]
    assert not pair["collides"] and pair["gap"] > 0.25  # prints in place without fusing
    for part in ("Lower", "Upper"):
        assert not fc("print_check", obj=part)["needs_support"]
