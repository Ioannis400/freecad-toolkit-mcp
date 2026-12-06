"""End to end: build the example part through the tools and verify it."""

import importlib.util
from pathlib import Path

import pytest

EXAMPLE = Path(__file__).parent.parent / "examples" / "cutlery_tray.py"
spec = importlib.util.spec_from_file_location("cutlery_tray", EXAMPLE)
cutlery_tray = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cutlery_tray)


@pytest.fixture
def tray(fc):
    cutlery_tray.build(fc)
    return fc


def test_geometry_matches_reference(tray):
    report = tray("check")
    assert report["ok"], report
    body = report["objects"][0]
    assert body["bbox"]["size"] == [180.0, 250.0, 70.0]
    assert body["solids"] == 1
    # 286.6 cm3 is the volume of the hand-written reference model
    assert body["volume_cm3"] == pytest.approx(286.6, abs=0.1)
    assert report["sketches_not_fully_constrained"] == []


def test_derived_parameter(tray):
    params = tray("param_get_all")["parameters"]
    assert params["Side"]["value"] == 54
    assert params["Side"]["formula"].startswith("=")


def test_everything_is_parametric(tray):
    sweep = tray("param_sweep", name="Width", values=[160, 200, 240])
    assert sweep["all_ok"], sweep
    assert [r["bodies"]["Tray"]["size"][0] for r in sweep["runs"]] == [160.0, 200.0, 240.0]
    assert tray("param_get_all")["parameters"]["Width"]["value"] == 180  # restored
    for name, values in (("Wall", [1.2, 3]), ("Radius", [2, 12]), ("Knife", [40, 80])):
        assert tray("param_sweep", name=name, values=values)["all_ok"], name


def test_breaking_change_is_rolled_back(tray):
    # a 40 mm cove cannot fit into a 54 mm compartment
    envelope = tray.raw("param_set", name="Radius", value=40)
    assert not envelope["ok"]
    assert envelope["error"]["type"] == "RolledBack"
    assert tray("param_get_all")["parameters"]["Radius"]["value"] == 6
    assert tray("check")["ok"]


def test_undo_removes_last_step(tray):
    tray("undo")
    names = [f["name"] for f in tray("get_tree")["bodies"][0]["features"]]
    assert "Cove" not in names and "Cut3" in names


def test_print_check_and_export(tray, tmp_path):
    report = tray("print_check", obj="Tray")
    assert report["fits"] and not report["needs_support"]
    assert report["bed_contact_mm2"] == pytest.approx(180 * 250, rel=0.01)
    for extension in ("step", "stl", "3mf"):
        result = tray("export", path=str(tmp_path / f"tray.{extension}"))
        assert result["bytes"] > 1000


def test_save_and_reopen(tray, tmp_path):
    path = str(tmp_path / "tray.FCStd")
    tray("doc_save", path=path)
    tray("doc_close")
    tray("doc_open", path=path)
    assert tray("check")["ok"]
    assert tray("expressions_list")["expressions"]["Block"] == {"Length": "Params.Height"}
