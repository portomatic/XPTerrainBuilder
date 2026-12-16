"""A pack's AUTHORED GROUND (its shipped terraforming, the MSFS port, owner
2026-12-16): read from ``<pack>/msfs_terrain.geojson``, composed in layer
order over the ground, written into the tile raster, drawn into the patch
on every vertex but the runway's (kept exactly where our law holds it), and
every object of the pack kept as authored and never read (spec
msfs-authored-ground-design-20261216 §1/§2/§4/§0.5, twins T1-T8).
Synthetic files in ``tmp_path``; no airport, no corpus, no network."""
from __future__ import annotations

import json
import math
import types

import numpy as np
import pytest

from auto_patch_v2.airport import authored_ground as AG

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


def _planar(roles, xy):
    return types.SimpleNamespace(
        vertices={v: types.SimpleNamespace(xy=xy[v], incident_faces=(v,)) for v in xy},
        roles_at=lambda v: (roles[v],))


def _airport(g, base=300.0):
    from auto_patch_v2.model.frame import Frame
    return types.SimpleNamespace(
        authored_ground=g, frame=Frame("ZZZZ", (LAT0, LON0), 7),
        dem=types.SimpleNamespace(z_many=lambda xs, ys: np.full(len(xs), base)))


def test_the_patch_takes_the_ground_everywhere_but_the_runway(tmp_path):
    from auto_patch_v2.constraints import authored_ground as CA
    from auto_patch_v2.law.tables import load_default
    g = AG.read(AG.path_in(_pack(tmp_path, [_square(100, 340.0, 50)])))
    roles = {0: "apron", 1: "service_road", 2: "primary_parallel", 3: "runway",
             4: "apron", 5: "groundside_pavement"}
    xy = {0: (0.0, 0.0), 1: (20.0, 0.0), 2: (40.0, 0.0), 3: (60.0, 0.0),
          4: (120.0, 0.0), 5: (500.0, 0.0)}              # 4: in the falloff; 5: outside
    rows = CA.authored_ground_rows(_planar(roles, xy), load_default(), _airport(g))
    assert sorted(r.terms[0][0] for r in rows) == [0, 1, 2]     # the taxiway too (A2)
    assert all(r.lo == r.hi == pytest.approx(340.0) for r in rows)


def test_no_ground_no_rows():
    from auto_patch_v2.constraints import authored_ground as CA
    airport = types.SimpleNamespace(authored_ground=None)
    assert CA.authored_ground_rows(types.SimpleNamespace(vertices={1: None}), None, airport) == []


# ── T1: the switch (spec §1) ─────────────────────────────────────────────
@pytest.mark.parametrize("top,authored", [
    ({}, True), ({"source": "msfs", "objects": "authored"}, True),
    ({"source": "xplane_mesh"}, False), ({"source": "msfs", "objects": "graded"}, False)])
def test_the_switch_reads_the_contract(tmp_path, top, authored):
    g = AG.read(AG.path_in(_pack(tmp_path, [_square(50, 1.0, 0)], **top)))
    assert AG.objects_authored(g) is authored
    assert not AG.objects_authored(None)
    assert ("in a kept core are the pack's" in AG.log_line("ZZZZ", g)) is authored


# ── T-class: one verdict per feature, in DEM prep (hybrid spec §3.1) ─────
def _law():
    from auto_patch_v2.law.tables import load_default
    return load_default()


def _airside_box(half_m):
    import shapely
    return shapely.Polygon([_ll(-half_m, -half_m), _ll(half_m, -half_m),
                            _ll(half_m, half_m), _ll(-half_m, half_m)])


@pytest.mark.parametrize("feature,airside,cls", [
    (_square(50, 0.4, 0), True, AG.JOIN),          # 0.4 m step, no falloff: joins
    (_square(50, 4.0, 30), True, AG.NO_JOIN),      # 4 m over 30 m: past the ceiling
    (_ribbon(-5.0, -5.0, 100, 20, 1), True, AG.CUT),   # 5 m below behind 1 m: a cut
    (_square(50, 4.0, 30), False, AG.JOIN)])       # no airside pavement meets it
def test_a_feature_takes_one_class_from_its_edge(tmp_path, feature, airside, cls):
    import shapely
    g = AG.read(AG.path_in(_pack(tmp_path, [feature])))
    air = _airside_box(400.0) if airside else shapely.Polygon()
    got = AG.classify(g, lambda lo, la: np.zeros(np.shape(lo)), air, _law())
    assert got[0].cls == cls
    kept = AG.with_classes(g, got)
    assert bool(kept.features) is (cls in AG.KEPT_CLASSES)
    assert AG.CoreClass.from_stamp(0, got[0].stamp()) == got[0]


def test_an_empty_need_plate_off_real_ground_is_handed_back(tmp_path):
    """OWNER CALL 3: an empty-need plate under the cover test is class 3
    unless it stands within the visual bar of the real ground."""
    near = _square(20, 0.0, 0)
    need = [[list(_ll(-10, -10)), list(_ll(10, -10)), list(_ll(10, 10)), list(_ll(-10, 10))]]
    near["properties"]["need"] = {"type": "Polygon", "coordinates": need}
    far = _square(30, 3.0, 0)
    ring = far["geometry"]["coordinates"][0]
    far["geometry"]["coordinates"] = [[[p[0] + 0.01, p[1]] for p in ring]]
    flat = json.loads(json.dumps(far))
    flat["properties"]["z_m"] = 0.2
    flat["geometry"]["coordinates"] = [[[p[0] + 0.02, p[1]] for p in ring]]
    import shapely
    g = AG.read(AG.path_in(_pack(tmp_path, [near, far, flat])))
    assert g.empty_need == {1: 0.0, 2: 0.0}
    got = AG.classify(g, lambda lo, la: np.zeros(np.shape(lo)), shapely.Polygon(), _law())
    assert (got[0].cls, got[1].cls, got[2].cls) == (AG.JOIN, AG.NO_JOIN, AG.JOIN)


def test_an_authored_pack_feeds_no_inset_footprint(tmp_path):
    """G4 (OWNER CALL 4): the lidar inset mask reads no MSFS pack's DSF."""
    import O4_File_Names as FNAMES
    import O4_Airport_Elevation_Insets as INS
    cs = tmp_path / "Custom Scenery"
    pack = cs / "ZZZZ pack"
    nav = pack / "Earth nav data"
    dsf = nav / (FNAMES.long_latlon(33, -112) + ".dsf")
    dsf.parent.mkdir(parents=True)
    dsf.write_bytes(b"")
    (nav / "apt.dat").write_text("I\n", encoding="utf-8", newline="\n")
    box = (-112.01, 33.42, -111.99, 33.44)
    assert INS._airport_pack_dsf_paths(str(tmp_path), box) == [str(dsf)]
    _pack(pack, [_square(50, 1.0, 0)])
    assert INS._airport_pack_dsf_paths(str(tmp_path), box) == []


# ── schema tolerance (spec §7.2) ─────────────────────────────────────────
def test_the_v10_fields_are_tolerated(tmp_path):
    hm = _heightmap()
    hm["properties"].update(line=[[LON0, LAT0], [LON0 + 0.001, LAT0]], line_width_m=30.0,
                            line_profile=[1.0, 2.0], falloff_m=12.0)
    plate = _square(50, 340.0, 10)
    plate["properties"].update(need={"type": "MultiPolygon", "coordinates": []},
                               need_margin_m=0)
    g = AG.read(AG.path_in(_pack(tmp_path, [plate, hm], geoid_undulation_m=-30.2)))
    assert len(g.features) == 1 and g.skipped == {"heightmap (footprint unconfirmed)": 1}
    assert g.source == "msfs" and g.clipped == ()


# ── T6/T7: the shortcut repair (spec §0.5 S2, OWNER CALL 7) ──────────────
def _need(plate, *boxes):
    polys = [[[_ll(x0, y0), _ll(x1, y0), _ll(x1, y1), _ll(x0, y1), _ll(x0, y0)]]
             for x0, y0, x1, y1 in boxes]
    plate["properties"]["need"] = {"type": "MultiPolygon", "coordinates": polys}
    return plate


def test_a_lazy_plate_shrinks_to_the_union_of_every_need(tmp_path):
    """Plate A (400 m) needs a 20 m pad at its west end; plate B, over A's
    east end, needs a pad there too: A keeps BOTH pads (the union strands
    none), each widened by ``need_margin_m``, and gives the rest back."""
    a = _need(_square(200, 340.0, 10), (-190, -10, -170, 10))
    b = _need(_square(30, 340.0, 10, layer=1), (150, -10, 170, 10))
    b["geometry"]["coordinates"] = [[_ll(140, -30), _ll(200, -30), _ll(200, 30),
                                     _ll(140, 30), _ll(140, -30)]]
    g = AG.read(AG.path_in(_pack(tmp_path, [a, b])))
    assert [c.order for c in g.clipped] == [0]
    assert g.clipped[0].kept_m2 < 0.5 * g.clipped[0].area_m2
    a_parts = [f for f in g.features if f.order == 0]
    z, core = _at(a_parts, [(-180, 0), (-180 - 14, 0), (160, 0), (0, 0), (-100, 100)],
                  base=300.0)
    assert core.tolist() == [True, True, True, False, False]
    assert z[3] < 340.0


def test_a_plate_with_no_need_or_enough_need_is_kept_whole(tmp_path):
    whole = _square(100, 340.0, 0)                                   # no need: kept
    busy = _need(_square(30, 341.0, 0), (-30, -30, 30, 10))           # 2/3 covered: kept
    busy["geometry"]["coordinates"] = [[_ll(300, -30), _ll(360, -30), _ll(360, 30),
                                        _ll(300, 30), _ll(300, -30)]]
    busy["properties"]["need"]["coordinates"] = [[[_ll(300, -30), _ll(360, -30),
                                                   _ll(360, 10), _ll(300, 10),
                                                   _ll(300, -30)]]]
    g = AG.read(AG.path_in(_pack(tmp_path, [whole, busy])))
    assert g.clipped == () and len(g.features) == 2


def test_dem_prep_embanks_a_clipped_edge_within_the_ramp_law(tmp_path):
    a = _need(_square(200, 310.0, 5), (-190, -10, -170, 10))
    g = AG.read(AG.path_in(_pack(tmp_path, [a])))
    e = AG.embanked(g, lambda lo, la: np.full(np.shape(lo), 300.0), 0.05)
    assert [f.falloff_m for f in e.features] == [pytest.approx(200.0)]   # 10 m / 5 %
    assert AG.embanked(g, lambda lo, la: np.full(np.shape(lo), 310.0), 0.05) \
        .features[0].falloff_m == 5.0


# ── T2: the sharp sampler (spec §2) ──────────────────────────────────────
class _FlatDem:
    posting_m = 30.0

    def z_many(self, xs, ys):
        return np.full(len(xs), 300.0)


def test_the_sampler_reads_the_cores_sharp_and_the_raster_elsewhere(tmp_path):
    import pickle
    from auto_patch_v2.model.frame import Frame
    g = AG.read(AG.path_in(_pack(tmp_path, [_ribbon(330.0, 340.0, 100.0, 10.0, 10.0)])))
    frame = Frame("ZZZZ", (LAT0, LON0), 7)
    inner = _FlatDem()
    dem = AG.sampler(inner, g, frame)
    to_xy, _ll2 = frame.transformers()
    pts = [to_xy(*_ll(25, 0)), to_xy(*_ll(50, 30))]
    xs, ys = zip(*pts, strict=True)
    assert dem.z_many(xs, ys).tolist() == pytest.approx([332.5, 300.0], abs=0.05)
    assert dem.z(*pts[0]) == pytest.approx(332.5, abs=0.05)
    assert dem.posting_m == 30.0
    assert AG.sampler(inner, None, frame) is inner
    back = pickle.loads(pickle.dumps(dem))              # a pool worker's copy
    assert back._surface is None
    assert back.z_many(xs, ys).tolist() == pytest.approx([332.5, 300.0], abs=0.05)


# ── T3/T4: kept where our law holds, soft where it does not (A2) ─────────
def test_a_legal_core_is_kept_and_an_illegal_one_stays_soft():
    from auto_patch_v2.constraints import authored_ground as CA
    from auto_patch_v2.law.tables import load_default
    from auto_patch_v2.model.constraints import Diff, Linear, Pin, Source
    law = load_default()
    head = "rulesets.taxi.longitudinal centreline"
    assert head in law.tables.emit.design.hard_rulings
    tgt = Source("authored_ground", CA.RULING, ("sha",))
    law_src = Source("taxi", head + " (test)", ())
    rows = [Linear(((v, 1.0),), z, z, tgt)
            for v, z in ((0, 340.0), (1, 340.2), (2, 345.0), (3, 341.0), (4, 341.0))]
    rows += [Diff(0, 1, 0.015, 20.0, law_src),     # 0.2 m over 20 m at 1.5 %: holds
             Diff(1, 2, 0.015, 20.0, law_src),     # 4.8 m over 20 m: fails
             Pin(3, 341.0, Source("seam", "seam (test)", ())),
             Pin(4, 342.0, Source("seam", "seam (test)", ()))]
    counts: dict = {}
    out = CA.keep_legal(rows, law, counts)
    kept = {r.v for r in out if isinstance(r, Pin) and r.source.ruling == CA.KEPT}
    assert kept == {0}
    soft = {r.terms[0][0] for r in out if isinstance(r, Linear)}
    assert soft == {1, 2, 3, 4}
    assert counts["authored_ground.kept"] == 1
    assert "authored_ground kept" in law.tables.emit.design.yielding_pin_rulings


# ── T5: released under the pack's structures (R2) ────────────────────────
def test_the_airside_over_a_pack_structure_takes_the_authored_ground(tmp_path):
    from auto_patch_v2.constraints import authored_ground as CA
    from auto_patch_v2.law.tables import load_default
    g = AG.read(AG.path_in(_pack(tmp_path, [_square(100, 330.0, 20)])))
    roles = {0: "primary_parallel", 1: "apron", 2: "runway", 3: "apron"}
    xy = {0: (0.0, 0.0), 1: (10.0, 0.0), 2: (20.0, 0.0), 3: (400.0, 0.0)}
    fixed, rep = CA.released_under_structures(
        _planar(roles, xy), load_default(), _airport(g),
        {0: 336.0, 1: 331.0, 2: 336.0, 3: 336.0})
    assert fixed == {0: pytest.approx(330.0)}
    assert rep["vertices"] == 1 and rep["max_drop_m"] == pytest.approx(6.0)


def test_a_ribbon_ends_in_square_caps(tmp_path):
    """Square end caps (coordinator 2026-12-16, measured on KPHX v11): the
    core runs W/2 past each end, its corners square; a short wide ribbon
    (the KPHX fire station's) holds ground 40 m past its end."""
    g = AG.read(AG.path_in(_pack(tmp_path, [_ribbon(330.0, 330.0, 10.0, 100.0, 10.0)])))
    z, core = _at(g.features, [(-40, 0), (-49, 49), (-55, 0), (-49, 55), (-65, 0)],
                  base=300.0)
    assert core.tolist() == [True, True, False, False, False]
    assert z[0] == pytest.approx(330.0) and z[1] == pytest.approx(330.0)
    assert z[2] == pytest.approx(315.0, abs=0.1)          # 5 m into a 10 m falloff
    assert z[4] == pytest.approx(300.0)


def test_an_interior_joint_stays_round(tmp_path):
    a, b, c = _ll(0.0, 0.0), _ll(100.0, 0.0), _ll(100.0, 100.0)
    bent = {"type": "Feature",
            "geometry": {"type": "LineString", "coordinates": [[*a, 330.0], [*b, 330.0],
                                                               [*c, 330.0]]},
            "properties": {"kind": "ribbon", "width_m": 20.0, "falloff_m": 0.0}}
    g = AG.read(AG.path_in(_pack(tmp_path, [bent])))
    _z, core = _at(g.features, [(107, -7), (109, -9)], base=300.0)
    assert core.tolist() == [True, False]                # 9.9 m / 12.7 m from the joint
