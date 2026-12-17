"""The drawn gate's AUTHORED-GROUND layer (owner 2026-12-16): the drawn
ground under each kept object of a pack that ships its terraforming,
against the ground its author meant.  Synthetic pack in ``tmp_path``."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "tools" / "harness"), str(HERE.parent / "tools")]

import drawn_authored as DA  # noqa: E402
from auto_patch_v2.airport import authored_ground as AG  # noqa: E402


@pytest.fixture(autouse=True)
def _authored_ground_on(monkeypatch):
    """The dormant MSFS authored-ground path stays tested while the owner
    has it disabled (2026-12-17)."""
    from auto_patch_v2.airport import authored_ground as _AG
    monkeypatch.setattr(_AG, "ENABLED", True)


LON0, LAT0 = -112.0, 33.43
KX = 111_320.0 * math.cos(math.radians(LAT0))
HEADER = ("model,title,source,lat,lon,heading,msfs_alt_m,msfs_alt_is_agl,airport_alt_m,"
          "height_above_ground_m,final_parts")


def _pack(tmp_path, rows):
    d = 100.0 / KX
    ring = [[LON0 - d, LAT0 - 100 / 111_320.0], [LON0 + d, LAT0 - 100 / 111_320.0],
            [LON0 + d, LAT0 + 100 / 111_320.0], [LON0 - d, LAT0 + 100 / 111_320.0]]
    doc = {"type": "FeatureCollection", "schema": AG.SCHEMA, "height_datum": "msl",
           "features": [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]},
                         "properties": {"kind": "flatten", "z_m": 340.0, "falloff_m": 0}}]}
    (tmp_path / AG.FILENAME).write_text(json.dumps(doc), encoding="utf-8", newline="\n")
    (tmp_path / DA.CSV_NAME).write_text("\n".join([HEADER, *rows]) + "\n",
                                        encoding="utf-8", newline="\n")
    return str(tmp_path)


def _row(name, lon, alt, agl, hag="+0.000"):
    return f"{name},,SceneryObject,{LAT0},{lon},0,{alt},{agl},341,{hag},{name}@+0.00"


def test_core_rows_read_the_authored_height_and_msl_rows_their_own(tmp_path):
    far = LON0 + 0.01                                     # ~930 m east, outside the plate
    root = _pack(tmp_path, [_row("in", LON0, "0.000", "yes"),
                            _row("msl", far, "352.000", "no", "+2.000"),
                            _row("agl", far, "1.000", "yes")])
    rep = DA.authored_layer(root, lambda lon, lat: 340.1 if lon < far - 1e-6 else 350.0)
    assert rep["verdict"] == "PASS" and rep["measured"] == 2 and rep["in_core"] == 1
    assert rep["median_off_m"] == 0.05


def test_a_row_off_the_authored_ground_fails_and_is_named(tmp_path):
    root = _pack(tmp_path, [_row("in", LON0, "0.000", "yes")])
    rep = DA.authored_layer(root, lambda lon, lat: 339.0)
    assert rep["verdict"] == "FAIL" and rep["sites"][0]["off_m"] == -1.0
    assert rep["sites"][0]["model"] == "in"


def test_no_authored_ground_no_layer(tmp_path):
    assert DA.authored_layer(str(tmp_path), lambda lon, lat: 0.0) is None
