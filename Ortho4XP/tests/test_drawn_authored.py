"""The drawn gate's AUTHORED-GROUND layer (owner 2026-12-16): the drawn
ground under each kept object of a pack that ships its terraforming,
against the ground its author meant.  Synthetic pack in ``tmp_path``."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "tools" / "harness"), str(HERE.parent / "tools")]

import drawn_authored as DA  # noqa: E402
from auto_patch_v2.airport import authored_ground as AG  # noqa: E402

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


def _obj(tmp_path, name, y_low):
    """A 4 m box OBJ whose base sits ``y_low`` from its origin."""
    vt = [(x, y, z) for y in (y_low, y_low + 3.0) for x in (-2.0, 2.0) for z in (-2.0, 2.0)]
    lines = ["A", "800", "OBJ", "", f"POINT_COUNTS {len(vt)} 0 0 6", ""]
    lines += [f"VT {x} {y} {z} 0 1 0 0 0" for x, y, z in vt]
    lines += ["IDX10 0 1 2 1 3 2 4 5 6 5", "IDX 7", "IDX 6", "TRIS 0 12", ""]
    (tmp_path / "objects").mkdir(exist_ok=True)
    (tmp_path / "objects" / name).write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return f"objects/{name}"


def test_the_skirt_aware_seat_credits_a_foundation_and_refuses_a_float(tmp_path):
    """Spec msfs-authored-ground §5: seated where the ground at every base-
    ring vertex lies between the lowest vertex - 0.3 and the origin + 0.3."""
    from auto_patch_v2.airport.dsf import DsfPlacement
    root = _pack(tmp_path, [])
    flush, footed = _obj(tmp_path, "flush.obj", 0.0), _obj(tmp_path, "footed.obj", -1.5)
    rows = [DsfPlacement(flush, LON0, LAT0, 0.0, 340.0, "OBJECT_MSL"),       # on the plate
            DsfPlacement(footed, LON0, LAT0, 0.0, 341.0, "OBJECT_MSL"),      # foundation in it
            DsfPlacement(flush, LON0, LAT0, 0.0, 340.6, "OBJECT_MSL"),       # floats 0.6 m
            DsfPlacement(flush, LON0, LAT0, 0.0, None, "OBJECT"),            # plain: on the ground
            DsfPlacement(flush, LON0, LAT0, 0.0, 349.0, "OBJECT_MSL")]       # a roof: elevated
    ground = lambda lon, lat: [340.0] * len(lon)                             # noqa: E731
    rep = DA.seat_layer(root, rows, ground, ground, {})
    assert rep["regions"]["in-core"]["n"] == 4
    assert rep["regions"]["in-core"]["drawn_pct"] == 75.0 and rep["misses"] == 1
    msl = DA.seat_layer(root, rows, ground, ground, {}, kinds=("OBJECT_MSL",))
    assert msl["regions"]["in-core"]["n"] == 3
    # a region's "in core" population leaves out a row off every core
    rows.append(DsfPlacement(flush, LON0 + 300.0 / KX, LAT0, 0.0, 340.0, "OBJECT_MSL"))
    every = {"all": lambda lat, lon: True}
    assert DA.seat_layer(root, rows, ground, ground, every)["regions"]["all"]["n"] == 5
    inner = DA.seat_layer(root, rows, ground, ground, every, core_only=True)
    assert inner["regions"]["all"]["n"] == 4
    # hybrid spec §6.3: DEM prep's verdict splits kept / withdrawn / off-core
    split = DA.seat_layer(root, rows, ground, ground, every, core_only=True, classes={0: 3})
    assert {k: split["regions"][k]["n"] for k in ("kept", "withdrawn", "off-core")} == \
        {"kept": 0, "withdrawn": 4, "off-core": 1}
    assert split["regions"]["all"]["n"] == 0                 # a site counts kept rows only
    kept = DA.seat_layer(root, rows, ground, ground, every, core_only=True, classes={0: 1})
    assert kept["regions"]["kept"]["n"] == kept["regions"]["all"]["n"] == 4
