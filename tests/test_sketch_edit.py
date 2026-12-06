"""Sketch editing tools: mirror, arrays, fillet, construction, batch constraints."""

import pytest


@pytest.fixture
def sk(fc):
    fc("pd_body", name="B")
    fc("sketch_create", body="B", name="S")
    return fc


def area(fc):
    fc("pd_pad", sketch="S", length=100)
    body = fc("check")["objects"][0]  # several separate islands are fine here
    assert body["valid"]
    return body["volume_cm3"] * 10


def test_mirror_follows_the_original(sk):
    sk("sketch_add_circle", sketch="S", cx=20, cy=5, diameter=6)
    result = sk("sketch_mirror", sketch="S", geometry=[0], axis="y")
    assert result["dof"] == 0 and len(result["copies"]) == 1
    sk("sketch_set_constraint", sketch="S", index=0, value=30)  # move the original in x
    copy = sk("sketch_info", sketch="S")["geometry"][result["copies"][0]]
    assert copy["center"] == pytest.approx([-30, 5], abs=1e-6)


def test_mirror_half_profile(sk):
    sk("sketch_add_rounded_rectangle", sketch="S", x=5, y=0, width=20, height=10, radius=2)
    result = sk("sketch_mirror", sketch="S", geometry=list(range(8)), axis="y")
    assert result["dof"] == 0
    assert area(sk) == pytest.approx(2 * (200 - (4 - 3.14159265) * 4), rel=1e-4)


def test_array(sk):
    sk("sketch_add_rectangle", sketch="S", x=0, y=0, width=4, height=10)
    result = sk("sketch_array", sketch="S", geometry=[0, 1, 2, 3], dx=8, dy=0, columns=4)
    assert len(result["copies"]) >= 12
    assert area(sk) == pytest.approx(160, rel=1e-4)


def test_polar_array(sk):
    sk("sketch_add_circle", sketch="S", cx=0, cy=0, diameter=50)
    sk("sketch_add_circle", sketch="S", cx=15, cy=0, diameter=4)
    result = sk("sketch_polar_array", sketch="S", geometry=[1], count=6)
    assert result["dof"] == 0 and len(result["copies"]) == 5
    assert area(sk) == pytest.approx(3.14159265 * (625 - 6 * 4), rel=1e-3)


def test_fillet_corner(sk):
    sk("sketch_add_rectangle", sketch="S", x=0, y=0, width=20, height=10)
    result = sk("sketch_fillet", sketch="S", line1=0, line2=1, radius=3)
    assert "arc" in result
    assert area(sk) == pytest.approx(200 - (4 - 3.14159265) * 9 / 4, rel=1e-3)


def test_construction_and_batch_constraints(sk):
    sk("sketch_add_line", sketch="S", x1=0, y1=0, x2=10, y2=1)
    sk("sketch_set_construction", sketch="S", geometry=[0])
    assert sk("sketch_info", sketch="S")["geometry"][0]["construction"]
    result = sk("sketch_constrain_many", sketch="S", constraints=[
        {"kind": "Coincident", "refs": [0, 1, -1, 1]},
        {"kind": "Horizontal", "refs": [0]},
        {"kind": "Distance", "refs": [0], "value": 25},
    ])  # fmt: skip
    assert result["dof"] == 0 and len(result["constraints"]) == 3


def test_conflicting_batch_is_rolled_back(sk):
    sk("sketch_add_line", sketch="S", x1=0, y1=0, x2=10, y2=0)
    envelope = sk.raw("sketch_constrain_many", sketch="S", constraints=[
        {"kind": "Distance", "refs": [0], "value": 25},
        {"kind": "Distance", "refs": [0], "value": 30},
    ])  # fmt: skip
    assert not envelope["ok"]
    assert sk("sketch_info", sketch="S")["constraints"] == []


def test_chain_and_auto_constrain(sk):
    sk("sketch_add_circle", sketch="S", cx=0, cy=0, diameter=6)
    sk("sketch_add_line", sketch="S", x1=10, y1=0, x2=20, y2=0.001)
    sk("sketch_add_line", sketch="S", x1=20, y1=0.001, x2=20, y2=8)
    sk("sketch_add_line", sketch="S", x1=30, y1=3, x2=35, y2=9)
    sk("sketch_add_line", sketch="S", x1=40, y1=3, x2=45, y2=8)
    assert len(sk("sketch_constrain_chain", sketch="S", kind="Parallel", geometry=[3, 4])[
        "constraints"]) == 1  # fmt: skip
    added = sk("sketch_auto_constrain", sketch="S")["added"]
    assert added == {"Coincident": 1, "Horizontal": 1, "Vertical": 1}


def test_external_reference(sk):
    sk("sketch_add_rectangle", sketch="S", x=0, y=0, width=20, height=10)
    sk("pd_pad", sketch="S", length=5)
    sk("sketch_create", body="B", name="Top", offset=5)
    edge = sk("select_edges", obj="Pad", where={"z": 5, "parallel": "x", "y": 10})["edges"][0]
    result = sk("sketch_add_external", sketch="Top", obj="Pad", element=edge["name"])
    assert result["external"] == -3
    sk("sketch_add_line", sketch="Top", x1=3, y1=2, x2=4, y2=9)
    sk("sketch_constrain", sketch="Top", kind="PointOnObject", refs=[0, 2, -3])
    assert sk("sketch_info", sketch="Top")["geometry"][0]["end"][1] == pytest.approx(10)
