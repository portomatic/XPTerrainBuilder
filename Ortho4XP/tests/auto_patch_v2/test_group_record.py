"""Twins for the GROUP RECORD (spec beta12-seating-core-20261207 §2.1-§2.3,
§3.1, §3.4; RULINGS 2026-12-07a): the data module round-trips JSON exactly
and rides the rebake plan; the witness rules (``airport/level_witness``)
and the door-line read (``airport/group_perimeter``) on synthetic grids.
Headless: no capture, no pack."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from auto_patch_v2.airport import group_perimeter as GP  # noqa: E402
from auto_patch_v2.airport import group_record as GR  # noqa: E402
from auto_patch_v2.airport import level_witness as LW  # noqa: E402
from auto_patch_v2.airport import underside_levels as UL  # noqa: E402
from auto_patch_v2.model import group_record as M  # noqa: E402
from auto_patch_v2.model.rebake import RebakePlan  # noqa: E402


def _record(cls="building"):
    lv = M.Level("lower", -2.89, 353.0, 1, (((43.5, 16.2), (43.5, 16.3), (43.6, 16.3)),),
                 0.0, 0.0, 0.0, "none", True, "model", 1.319, (43.53, 16.29))
    root = M.Level("root", -0.93, 188.0, 1, (), 0.0, 0.0, 0.0, "none", True, "root:own",
                   None, (43.53, 16.29))
    return M.GroupRecord(
        2500, cls, (2500, 2501), ("dsf:obj127", "dsf:obj132"),
        (M.Member("dsf:obj127", (2500,), "rigid", "exact", 0.0),
         M.Member("dsf:obj132", (2501,), "connects:3,4", "assumed", 0.25)),
        (2501,), (root, lv),
        (M.Stretch("airside", 16, 1.052, 16.0, (43.537, 16.300)),),
        M.DoorLine(2.992, 47.0, 47, 0.038, (43.536, 16.298)),
        M.Ends(M.End(3, (43.1, 16.1), 0.5), M.End(-1, (43.2, 16.2), 0.0), 120.5,
               "deck.shear_max_grade"),
        "own", 14.772, ((43.5, 16.2, 0.1),), ((43.5, 16.2, -0.9),),
        {"z0": 14.77, "source": "airside"}, sloped_base=True, map_keys=(("dsf:obj127",),))


def test_record_round_trips_json_exactly():
    r = _record()
    text = json.dumps(r.to_dict(), sort_keys=True)
    back = M.GroupRecord.from_dict(json.loads(text))
    assert back == r                                   # map_keys stay in memory
    assert back.map_keys == () and json.dumps(back.to_dict(), sort_keys=True) == text
    assert not r.excepted and _record("soft").excepted


def test_every_class_counted_and_one_per_group():
    recs = [_record("building"), _record("soft"), _record("long_connector")]
    got = M.class_counts(recs)
    assert set(got) == set(M.CLASSES) and sum(got.values()) == len(recs)
    assert got["building"] == got["soft"] == got["long_connector"] == 1


def test_records_ride_the_rebake_plan():
    plan = RebakePlan(icao="ZZZZ", pack_name="p", pack_root="/p", units=(), skipped=(),
                      counts={}, groups=(_record().to_dict(),))
    back = RebakePlan.from_json(plan.to_json())
    assert back == plan
    assert M.records_of(back) == (_record(),)
    assert M.records_of(json.loads(plan.to_json())) == (_record(),)
    bare = RebakePlan(icao="ZZZZ", pack_name="p", pack_root="/p", units=(), skipped=(),
                      counts={})
    assert "groups" not in json.loads(bare.to_json())  # an older plan's bytes
    assert M.records_of(bare) == ()


# -- the witness rules (§3.4) -------------------------------------------------

def _grid(h, s=1.0):
    """A flat ``_Water`` of ``h`` (rows north, columns east) and its grid."""
    h = np.asarray(h, float)
    ii, jj = np.nonzero(np.isfinite(h))
    e, n = (jj + 0.5) * s, (ii + 0.5) * s
    z = np.full(len(ii), np.nan)
    c = UL._Water(e, n, h[ii, jj], h[ii, jj], np.ones(len(ii), bool), z.copy(), h[ii, jj],
                  z.copy(), np.full(len(ii), s))
    return c, UL._Grid(c)


def _level(kind, y, cells):
    return SimpleNamespace(kind=kind, y=y, cells=np.asarray(cells))


def test_a_small_lower_move_stands_on_the_model():
    c, g = _grid(np.zeros((4, 4)))
    dem = np.full(len(c.h), 100.0)
    lv = _level("lower", -2.0, np.arange(4))
    w, ok, why, move = LW.judge(lv, 101.0, c, g, dem, np.zeros(len(c.h), bool), (), 3.0)
    assert (w, ok, why, move) == ("none", True, "model", 1.0)


def test_a_storey_move_needs_a_witness():
    c, g = _grid(np.zeros((10, 10)))
    dem = np.full(len(c.h), 100.0)
    lv = _level("lower", -5.0, np.arange(len(c.h)))
    none = np.zeros(len(c.h), bool)
    assert LW.judge(lv, 101.0, c, g, dem, none, (), 3.0)[:3] == ("none", False, "unwitnessed")
    # terrain: the DEM along the footprint's rim agrees with z0* + y (96)
    rim = (c.e < 1) | (c.e > 9) | (c.n < 1) | (c.n > 9)
    dem2 = np.where(rim, 96.0, dem)
    assert LW.judge(lv, 101.0, c, g, dem2, none, (), 3.0)[:2] == ("terrain", True)


def test_an_airside_face_witnesses_only_at_the_level():
    h = np.zeros((4, 4))
    h[0, :] = 4.0                                       # the level's own bottom
    c, g = _grid(h)
    dem = np.full(len(c.h), 100.0)
    up = _level("upper", 4.0, np.arange(4))
    air = np.zeros(len(c.h), bool)
    air[4] = True                                       # the root's facade, at 0
    assert LW.judge(up, 100.0, c, g, dem, air, (), 3.0)[:2] == ("none", False)
    air[0] = True                                       # a face at the level
    assert LW.judge(up, 100.0, c, g, dem, air, (), 3.0)[:2] == ("airside", True)


def test_a_connector_end_witnesses_a_level():
    c, g = _grid(np.zeros((4, 4)))
    dem = np.full(len(c.h), 100.0)
    up = _level("upper", 4.0, np.arange(4))
    none = np.zeros(len(c.h), bool)
    end = [(float(c.e[1]), float(c.n[1]), 104.2)]
    assert LW.judge(up, 100.0, c, g, dem, none, end, 3.0)[:2] == ("connector", True)
    far = [(float(c.e[1]), float(c.n[1]), 106.0)]
    assert LW.judge(up, 100.0, c, g, dem, none, far, 3.0)[:2] == ("none", False)


# -- the door line (§3.1) ------------------------------------------------------

def test_the_door_line_is_the_modal_bottom_of_the_airside_frontage():
    # a 10 x 10 building: its airside half (south) stands at +2.97 and meets
    # the apron there, its landside half at 0 (the root; more than the
    # frontage away); a fascia row at +7.5 hangs over the landside edge
    h = np.full((10, 10), 0.0)
    h[:5, :] = 2.97
    h[-1, :] = 7.5
    c, g = _grid(h)
    near = lambda e, n: np.asarray(n) < 1.0          # noqa: E731  the apron south
    to_ll = lambda e, n: (np.asarray(n) * 1e-5, np.asarray(e) * 1e-5)  # noqa: E731
    stretches, door, modal, air, _meets = GP.read(c, g, near, UL.LEVEL_DZ, to_ll, 3.0,
                                                           1.0)
    assert door is not None and abs(door.y - 2.97) < 0.05
    assert door.stations == 10 and door.spread_m < 0.05
    faces = {s.face for s in stretches}
    assert faces == {"airside", "ground"}
    # the fascia is no bottom: the stretch behind it reads the floor at 0
    assert all(abs(s.y_bottom - 7.5) > 1.0 for s in stretches)
    assert any(s.face == "airside" and abs(s.y_bottom - 2.97) < 0.05 for s in stretches)


# -- the level rings as building edges (§4.2, the G3a STOP) -------------------

def _cells(mask):
    """A ``_Water`` grid over the True cells of ``mask`` and all its cells."""
    h = np.where(np.asarray(mask, bool), 0.0, np.nan)
    c, g = _grid(h)
    return np.arange(len(c.h)), g


def test_a_cell_staircase_is_one_straight_edge():
    # a 60 x 20 m building turned 30 degrees, rasterised on the 1 m grid:
    # its staircase outline is hundreds of vertices; the ring keeps ~4 sides
    ii, jj = np.mgrid[0:80, 0:80]
    x, y = jj + 0.5 - 40.0, ii + 0.5 - 40.0
    a = np.radians(30.0)
    u, v = x * np.cos(a) + y * np.sin(a), -x * np.sin(a) + y * np.cos(a)
    cells, g = _cells((np.abs(u) <= 30.0) & (np.abs(v) <= 10.0))
    import shapely
    raster = shapely.union_all(shapely.box(g.gj + g.j0, g.gi + g.i0, g.gj + g.j0 + 1.0,
                                           g.gi + g.i0 + 1.0))
    out = GR._outline(cells, g, 50.0)
    n = len(out.exterior.coords) - 1
    assert len(raster.exterior.coords) > 200 and n <= 10, n
    assert out.hausdorff_distance(raster) <= np.sqrt(2.0) + 1e-6   # within a cell diagonal


def test_fragments_merge_or_drop_at_the_minimum_floor_area():
    m = np.zeros((40, 40), bool)
    m[5:25, 5:25] = True            # a 400 m2 floor
    m[12:15, 12:15] = False         # a 9 m2 hole in it: merges into the floor
    m[30:33, 30:33] = True          # a lone 9 m2 fragment: dropped
    m[25, 25] = True                # touches the floor at a corner: joined (12-07a (6))
    cells, g = _cells(m)
    out = GR._outline(cells, g, 50.0)
    assert out.geom_type == "Polygon" and not out.interiors
    assert abs(out.area - 401.0) < 3.0
    kept = GR._outline(cells, g, 5.0)       # under a 5 m2 minimum both stay
    assert kept.geom_type == "MultiPolygon" and len(kept.geoms) == 2
    assert sum(len(p.interiors) for p in kept.geoms) == 1


def test_a_seed_is_isolated_only_self_placed_and_on_the_airside():
    """Riders review §5 (objective C): a terminal standing on its apron
    keeps its door line (KATL terminal F); a parked airliner with a floor
    read is self-placed AND on the apron; a body with no floor of its own
    is isolated by either."""
    from auto_patch_v2.airport.group_record import _isolates
    assert not _isolates(True, False, True) and not _isolates(True, True, False)
    assert _isolates(True, True, True)
    assert _isolates(False, False, True) and _isolates(False, True, False)
    assert not _isolates(False, False, False)


# -- the root's pad footprint (RULINGS 2026-12-08q; spec beta12 §4.1 G3) -----

def _hall(h_in, h_wall=0.0, n=30, door=None):
    """A 30 x 30 m group: walls one cell thick at ``h_wall`` round an
    inside at ``h_in`` (``nan``: no cell), an eave ring two cells wide at
    +6 outside the walls, an optional ``door`` gap of cells in the south
    wall standing at +6 (the lintel)."""
    h = np.full((n + 4, n + 4), 6.0)                 # the eave around it
    h[2:-2, 2:-2] = h_wall
    h[3:-3, 3:-3] = h_in
    if door is not None:
        h[2, 10:10 + door] = 6.0
    c, g = _grid(h)
    meets = GP._lowest_near(c, g, 3.0) + 0.3 >= c.h
    return c, g, np.arange(len(c.h)), meets


def test_the_footprint_fills_inside_the_walls_and_leaves_the_eave_out():
    # a hall: walls down to 0, its roof's underside at +8 inside (raised,
    # ground-meeting away from the walls), an eave at +6 outside
    c, g, cells, meets = _hall(8.0)
    fp = GR._contact_footprint(c, g, cells, meets, 0.0, 0.5, 3.0, 50.0, 3.0)
    assert fp.geom_type == "Polygon" and not fp.interiors
    assert abs(fp.area - 900.0) < 10.0                  # the walls' outline, filled
    assert fp.bounds[0] >= 2.0 - 1e-6                   # never over the eave


def test_a_door_in_the_wall_is_closed():
    c, g, cells, meets = _hall(8.0, door=4)
    fp = GR._contact_footprint(c, g, cells, meets, 0.0, 0.5, 3.0, 50.0, 3.0)
    assert fp.geom_type == "Polygon" and abs(fp.area - 900.0) < 15.0


def test_a_carried_floor_pads_only_at_its_feet():
    # a canopy: four 2 x 2 m feet at 0 under a roof at +6, bays 20 m wide:
    # the feet are under the minimum floor area, so no pad (listed by the mint)
    h = np.full((30, 30), 6.0)
    for i, j in ((3, 3), (3, 25), (25, 3), (25, 25)):
        h[i:i + 2, j:j + 2] = 0.0
    c, g = _grid(h)
    meets = GP._lowest_near(c, g, 3.0) + 0.3 >= c.h
    fp = GR._contact_footprint(c, g, np.arange(len(c.h)), meets, 0.0, 0.5, 3.0, 50.0, 3.0)
    assert fp.is_empty
    small = GR._contact_footprint(c, g, np.arange(len(c.h)), meets, 0.0, 0.5, 3.0, 1.0, 3.0)
    assert small.geom_type == "MultiPolygon" and len(small.geoms) == 4
    assert all(p.area < 10.0 for p in small.geoms)     # each foot, never the bays


def test_a_storey_up_is_no_contact():
    # walls down to 0 on the west half, the east half a floor a storey up
    h = np.zeros((20, 40))
    h[:, 20:] = 4.0
    c, g = _grid(h)
    meets = GP._lowest_near(c, g, 3.0) + 0.3 >= c.h
    fp = GR._contact_footprint(c, g, np.arange(len(c.h)), meets, 0.0, 0.5, 3.0, 50.0, 3.0)
    assert fp.bounds[2] <= 21.0 + 1e-6 and abs(fp.area - 400.0) < 25.0


def test_a_group_all_in_a_floors_frame_is_a_pit_a_mixed_one_stays_a_building():
    # spec pack-pads-beyond-gate-20261215 R4: a group made only of a
    # structure floor's frame rows IS the structure (no pad); a group with
    # a row outside the frame keeps its class and seat
    mem = SimpleNamespace
    ap = mem(free_bridges=(), walled_plates=(), cut_portals=(),
             partition=mem(units=()), floor_frame_ids=frozenset({"dsf:obj1", "dsf:obj2"}))
    seat = mem(adapted=(), routed={}, connectors=())
    got = GR._classes(ap, seat, {1: [(mem(id="dsf:obj1"), [1]), (mem(id="dsf:obj2"), [2])],
                                 2: [(mem(id="dsf:obj1"), [3]), (mem(id="dsf:obj9"), [4])]})
    assert got == {1: "pit", 2: "building"}
