"""Text features and file import."""

import pytest


@pytest.fixture
def plate(fc):
    fc("pd_body", name="B")
    fc("sketch_create", body="B", name="S")
    fc("sketch_add_rectangle", sketch="S", x=0, y=0, width=60, height=20)
    fc("pd_pad", sketch="S", length=5)
    return fc


def volume(fc):
    report = fc("check")
    assert report["ok"], report
    return fc("measure_solid", obj="B")["volume_mm3"]


def test_engraved_and_raised_text(plate):
    plate("pd_text", body="B", text="M4", depth=0.6, size=10, offset=5, x=30, y=5,
          align="center", name="Engraved")  # fmt: skip
    engraved = volume(plate)
    assert 6000 - 80 < engraved < 6000 - 5
    assert plate("measure_solid", obj="B")["bbox"]["size"][2] == 5.0
    plate("pd_edit", feature="Engraved_Text", values={"String": "M10"})
    assert volume(plate) < engraved  # more letters, more material removed
    plate("pd_delete", name="Engraved")
    plate("pd_text", body="B", text="A", depth=1, size=10, engrave=False, offset=5, x=5, y=5,
          name="Raised")  # fmt: skip
    assert plate("measure_solid", obj="B")["bbox"]["size"][2] == 6.0


def test_text_profile_and_unknown_font(plate):
    label = plate("text_create", body="B", text="OK", size="2 * 4", offset=5, x=5, y=5)
    assert label["font"].lower().endswith((".ttf", ".otf"))
    plate("pd_pocket", sketch=label["text"], depth=1)
    assert volume(plate) < 6000
    envelope = plate.raw("text_create", body="B", text="x", font="/no/such/font.ttf")
    assert envelope["error"]["type"] == "ToolError"


def test_step_roundtrip(plate, tmp_path):
    plate("export", path=str(tmp_path / "plate.step"))
    plate("export", path=str(tmp_path / "plate.stl"))
    solid = plate("import_file", path=str(tmp_path / "plate.step"))["objects"]
    assert solid[-1]["size"] == [60.0, 20.0, 5.0]
    name = next(o["object"] for o in solid if plate("get_object", name=o["object"]))
    assert plate("measure_distance", a="B", b=name)["distance"] == 0
    mesh = plate("import_file", path=str(tmp_path / "plate.stl"))["objects"][0]
    assert mesh["triangles"] == 12
    assert not plate.raw("import_file", path=str(tmp_path / "missing.step"))["ok"]
