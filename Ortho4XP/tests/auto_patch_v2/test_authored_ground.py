"""A pack's AUTHORED GROUND (its shipped terraforming, the MSFS port, owner
2026-12-16): read from ``<pack>/msfs_terrain.geojson``, composed in layer
order over the ground, written into the tile raster, drawn into the patch
on groundside and apron vertices only, and every object of the pack kept
as authored and never read.  Synthetic files in ``tmp_path``; no airport,
no corpus, no network."""
from __future__ import annotations

import json
import math
import types

import numpy as np
import pytest

from auto_patch_v2.airport import authored_ground as AG


@pytest.fixture(autouse=True)
def _authored_ground_on(monkeypatch):
    """The dormant MSFS authored-ground path stays tested while the owner
    has it disabled (2026-12-17)."""
    from auto_patch_v2.airport import authored_ground as _AG
    monkeypatch.setattr(_AG, "ENABLED", True)


LON0, LAT0 = -112.0, 33.43
#: metres per degree at LAT0 (the module's own local plane)
KX = 111_320.0 * math.cos(math.radians(LAT0))
KY = 111_320.0


def _ll(x_m, y_m):
    """(lon, lat) of a point ``x_m`` east and ``y_m`` north of the origin."""
    return (LON0 + x_m / KX, LAT0 + y_m / KY)


def _square(half_m, z, falloff, layer=0):
    ring = [_ll(-half_m, -half_m), _ll(half_m, -half_m), _ll(half_m, half_m),
            _ll(-half_m, half_m), _ll(-half_m, -half_m)]
    return {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {"kind": "flatten", "z_m": z, "falloff_m": falloff, "layer": layer}}


def _ribbon(z0, z1, length_m, width, falloff):
    a, b = _ll(0.0, 0.0), _ll(length_m, 0.0)
    return {"type": "Feature",
            "geometry": {"type": "LineString", "coordinates": [[*a, z0], [*b, z1]]},
            "properties": {"kind": "ribbon", "width_m": width, "falloff_m": falloff}}


def _heightmap(confirmed=False):
    return {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[]]},
            "properties": {"kind": "heightmap", "rows": 2, "cols": 2, "z_m": [1, 2, 3, 4],
                           "footprint_confirmed": confirmed}}


def _pack(tmp_path, features, **top):
    doc = {"type": "FeatureCollection", "schema": AG.SCHEMA, "source": "msfs",
           "icao": "ZZZZ", "height_datum": "msl", "features": features}
    doc.update(top)
    (tmp_path / AG.FILENAME).write_text(json.dumps(doc), encoding="utf-8", newline="\n")
    return str(tmp_path)


def _at(feats, pts, base=0.0):
    lon, lat = zip(*(_ll(*p) for p in pts), strict=True)
    return AG.compose(feats, list(lon), list(lat), base)


def test_the_file_is_read_in_layer_order_and_heightmaps_are_skipped(tmp_path):
    root = _pack(tmp_path, [_square(50, 340.0, 20, layer=2), _square(100, 330.0, 0, layer=1),
                            _heightmap(), _heightmap(confirmed=True),
                            {"type": "Feature", "properties": {"kind": "cliff"}}])
    g = AG.read(AG.path_in(root))
    assert [f.z_m for f in g.features] == [330.0, 340.0]
    assert g.skipped == {"heightmap (footprint unconfirmed)": 1,
                         "heightmap (footprint confirmed, not yet read)": 1,
                         "unknown kind 'cliff'": 1}
    assert AG.pack_has_ground(root) and len(AG.digest(root)) == 16
    assert "2 flatten" in AG.log_line("ZZZZ", g)


@pytest.mark.parametrize("top", [{"schema": "other/1"}, {"height_datum": "ellipsoid"}])
def test_another_schema_or_datum_is_not_read(tmp_path, top):
    assert AG.read(AG.path_in(_pack(tmp_path, [_square(50, 1.0, 0)], **top))) is None


def test_no_file_no_ground(tmp_path):
    assert not AG.pack_has_ground(str(tmp_path)) and AG.digest(str(tmp_path)) == ""
    assert not AG.pack_has_ground(None)


def test_a_plate_holds_its_height_and_blends_over_its_falloff(tmp_path):
    g = AG.read(AG.path_in(_pack(tmp_path, [_square(50, 340.0, 20)])))
    z, core = _at(g.features, [(0, 0), (49, 0), (60, 0), (80, 0)], base=300.0)
    assert z[0] == pytest.approx(340.0) and z[1] == pytest.approx(340.0)
    assert z[2] == pytest.approx(320.0, abs=0.1)          # halfway: smoothstep 0.5
    assert z[3] == pytest.approx(300.0)                   # past the falloff: the ground
    assert core.tolist() == [True, True, False, False]


def test_a_ribbon_runs_its_heights_along_its_width(tmp_path):
    g = AG.read(AG.path_in(_pack(tmp_path, [_ribbon(330.0, 340.0, 100.0, 10.0, 10.0)])))
    z, core = _at(g.features, [(25, 0), (75, 4), (50, 10), (50, 30)], base=300.0)
    assert z[0] == pytest.approx(332.5, abs=0.05) and z[1] == pytest.approx(337.5, abs=0.05)
    assert z[2] == pytest.approx(317.5, abs=0.1)          # 5 m past the edge of a 10 m falloff
    assert z[3] == pytest.approx(300.0)
    assert core.tolist() == [True, True, False, False]


def test_a_higher_layer_is_drawn_over_a_lower(tmp_path):
    g = AG.read(AG.path_in(_pack(tmp_path, [_square(20, 350.0, 0, layer=5),
                                            _square(100, 330.0, 0, layer=1)])))
    z, _core = _at(g.features, [(0, 0), (60, 0)], base=300.0)
    assert z.tolist() == pytest.approx([350.0, 330.0])


def test_dem_prep_shapes_only_the_posts_the_ground_reaches(tmp_path):
    import O4_Authored_Ground_DEM as D
    g = AG.read(AG.path_in(_pack(tmp_path, [_square(200, 340.0, 50)])))
    # a 0.02 deg window of the tile around the origin, 0.001 deg posting
    tile_lat, tile_lon = math.floor(LAT0), math.floor(LON0)
    x0, y0 = LON0 - tile_lon - 0.01, LAT0 - tile_lat - 0.01
    dem = types.SimpleNamespace(x0=x0, x1=x0 + 0.02, y0=y0, y1=y0 + 0.02, nxdem=21, nydem=21,
                                alt_dem=np.full((21, 21), 300.0, dtype=np.float32))
    moved = D.apply_to_dem(dem, tile_lat, tile_lon, g.features)
    assert moved > 0
    assert dem.alt_dem[10, 10] == pytest.approx(340.0)    # the centre post
    assert dem.alt_dem[0, 0] == pytest.approx(300.0)      # ~1.3 km out: untouched


def test_every_row_of_a_shaped_pack_is_kept_as_authored(tmp_path):
    from auto_patch_v2.airport import terrain_feature as TF
    rows = [types.SimpleNamespace(def_path="objects/a.obj"),
            types.SimpleNamespace(def_path="objects/b.obj")]
    dump = types.SimpleNamespace(placements=rows)
    assert TF.feature_rows(dump, _pack(tmp_path, [_square(50, 1.0, 0)])) == frozenset({0, 1})


def test_the_object_read_reads_nothing_of_a_shaped_pack(tmp_path):
    from auto_patch_v2.airport import obj8 as O
    root = _pack(tmp_path, [_square(50, 1.0, 0)])
    objs, rep = O.read_placed_objects(
        [("dsf:obj0", "objects/missing.obj", (0.0, 0.0), 90.0, 2.5, "OBJECT_AGL"),
         ("dsf:obj1", "objects/missing.obj", (5.0, 0.0), 0.0, 341.0, "OBJECT_MSL")],
        root, None, lambda x, y: 300.0, 2.5, 0.2, 1.0, floor_plate_normal_y_min=0.9)
    assert [o.terrain_feature for o in objs] == [True, True]
    assert objs[0].agl_m == 2.5 and objs[1].agl_m == 0.0
    assert not any(o.witnesses for o in objs) and rep.placements == 2


def test_the_patch_takes_the_ground_on_groundside_and_apron_only(tmp_path):
    from auto_patch_v2.constraints import authored_ground as CA
    from auto_patch_v2.law.tables import load_default
    from auto_patch_v2.model.frame import Frame
    g = AG.read(AG.path_in(_pack(tmp_path, [_square(100, 340.0, 50)])))
    frame = Frame("ZZZZ", (LAT0, LON0), 7)
    roles = {0: "apron", 1: "service_road", 2: "primary_parallel", 3: "runway",
             4: "apron", 5: "groundside_pavement"}
    xy = {0: (0.0, 0.0), 1: (20.0, 0.0), 2: (40.0, 0.0), 3: (60.0, 0.0),
          4: (120.0, 0.0), 5: (500.0, 0.0)}              # 4: in the falloff; 5: outside
    planar = types.SimpleNamespace(
        vertices={v: types.SimpleNamespace(xy=xy[v], incident_faces=(v,)) for v in xy},
        roles_at=lambda v: (roles[v],))
    airport = types.SimpleNamespace(
        authored_ground=g, frame=frame,
        dem=types.SimpleNamespace(z_many=lambda xs, ys: np.full(len(xs), 300.0)))
    rows = CA.authored_ground_rows(planar, load_default(), airport)
    assert sorted(r.terms[0][0] for r in rows) == [0, 1]
    assert all(r.lo == r.hi == pytest.approx(340.0) for r in rows)


def test_no_ground_no_rows():
    from auto_patch_v2.constraints import authored_ground as CA
    airport = types.SimpleNamespace(authored_ground=None)
    assert CA.authored_ground_rows(types.SimpleNamespace(vertices={1: None}), None, airport) == []
