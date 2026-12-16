"""Pads review 2026-12-15 stage 3 (owner RULINGS 2026-12-15e (2)/(4), 12-12m
(2)): the pad stops at a span's abutments, the rail leaves its level at its
own grade, and the ground under the deck stands a clearance under it.
Synthetic, no capture."""
from __future__ import annotations

from types import SimpleNamespace as NS

from shapely.geometry import box

from auto_patch_v2.classify.pad_span_cut import spans
from auto_patch_v2.constraints.ramp_runout import landing_runout_rows
from auto_patch_v2.model.planar import level_vertex
from auto_patch_v2.constraints.road_bridge_ceiling import _span_ceiling_rows as span_ceiling_rows
from auto_patch_v2.law.tables import load_default
from auto_patch_v2.model.constraints import Band, Linear
from auto_patch_v2.planar.overlay import Region
from auto_patch_v2.planar.span_floor import KIND, trim_span_pads
from auto_patch_v2.planar.span_floor import _floor_profile as floor_profile

LAW = load_default()


def _law():
    tn = NS(admitted_values=["yes"], lane_width_m=3.5, default_lanes=2)
    return NS(tables=NS(structures=NS(tunnel=tn)))


def _way(i, pts, tags):
    return NS(id=i, points=pts, tags=tags)


def _airport():
    """A road deck from abutment (0, -30) to (0, 30) over a rail along y = 0."""
    return NS(osm_ways=[
        _way(-1, [(0.0, -30.0), (0.0, 30.0)], {"highway": "tertiary", "bridge": "yes"}),
        _way(-2, [(-100.0, 0.0), (100.0, 0.0)], {"railway": "rail"}),
        _way(-3, [(-100.0, 80.0), (100.0, 80.0)], {"railway": "rail"})])


def test_one_detection_names_the_bridge_and_the_ways_under_it():
    sp = spans(_airport(), _law())
    assert [(s.bridge, s.under) for s in sp] == [(-1, (-2,))]
    assert abs(sp[0].footprint.area - 7.0 * 60.0) < 1e-6


def test_no_pad_region_stands_in_a_span():
    regs = [Region("building", "building1/landing0", box(-50, -50, 50, 50), None, None,
                   "groundside", "cell"),
            Region("building", "building2", box(60, 60, 70, 70), None, None,
                   "groundside", "cell")]
    counts: dict = {}
    out = trim_span_pads(regs, _airport(), _law(), counts)
    fp = spans(_airport(), _law())[0].footprint
    assert sum(r.polygon.intersection(fp).area for r in out) < 1e-6
    assert {r.ref for r in out} == {"building1/landing0", "building2"}
    assert counts["span_pad_trim"] == [1, 420.0]


def _ground(z):
    return lambda s: z


def test_the_floor_climbs_off_the_level_and_stays_under_the_deck():
    # a level at -7, terrain at 0, a deck crossing 40..50 m out with its
    # underside at -1.5: the floor under it stands 5 m lower (-6.5)
    prof, g, met = floor_profile(-7.0, _ground(0.0), [(40.0, 50.0, -6.5)], 0.0125, 0.035,
                                 400.0)
    assert met and prof[0] == (0.0, -7.0)
    assert all(z <= -6.5 + 1e-9 for s, z in prof if 40.0 <= s <= 50.0)
    assert all(z >= -7.0 - 1e-9 for _s, z in prof)
    assert all(abs(b[1] - a[1]) <= g * (b[0] - a[0]) + 1e-9 for a, b in zip(prof, prof[1:]))
    assert abs(prof[-1][1]) <= 0.05 and prof[-1][0] > 50.0
    # within the run's bound at the design grade, the design grade
    prof, g, met = floor_profile(-2.0, _ground(0.0), [], 0.0125, 0.035, 400.0)
    assert met and abs(g - 0.0125) < 1e-12
    # too short a bound steepens the grade, never past its cap
    prof, g, met = floor_profile(-7.0, _ground(0.0), [], 0.0125, 0.035, 100.0)
    assert not met and abs(g - 0.035) < 1e-12


class _PM:
    """A planar map of rings given as vertex lists."""

    def __init__(self, faces, xy, runouts):
        self.faces = faces
        self.vertices = {v: NS(xy=p, incident_faces=[f for f, q in faces.items()
                                                      if v in q.ring]) for v, p in xy.items()}
        self.registries = NS(landing_runouts=runouts, landings={}, held={})

    def ring_vertices(self, cycle):
        return tuple(cycle)


def _map():
    level = NS(id=1, ref="building9", role="building", ring=[1, 2, 3, 4], holes=())
    strip = NS(id=2, ref="runout:building9", role="service_road", ring=[2, 5, 6, 3], holes=())
    bank = NS(id=3, ref="building9#strip", role="building", ring=[1, 7, 4], holes=())
    xy = {1: (-10.0, -5.0), 2: (0.0, -5.0), 3: (0.0, 5.0), 4: (-10.0, 5.0),
          5: (60.0, -5.0), 6: (60.0, 5.0), 7: (-12.0, 0.0)}
    rec = {"kind": KIND, "landing": "runout:building9", "level": "building9", "block": "building9",
           "from_level": True, "y": 0.0, "sign": -1.0, "lip": (0.0, 0.0), "dir": (1.0, 0.0),
           "g": 0.0125, "cap": 0.035, "width_m": 10.0, "z0_pred": -7.0, "reach_m": 0.0,
           "dem0": 0.0, "ground": [(0.0, 0.0), (60.0, 0.0)],
           "design": [(0.0, 0.0), (40.0, 0.5), (60.0, 0.5)],
           "ceil": [(box(55.0, -6.0, 65.0, 6.0), 0.5)]}
    return _PM({1: level, 2: strip, 3: bank}, xy, {"runout:building9": rec})


def test_the_level_vertex_is_the_level_piece_never_its_bank():
    pm = _map()
    assert level_vertex(pm, "building9") == 1
    assert level_vertex(pm, "building9", {"building9": [4, 3]}) == 3
    assert level_vertex(pm, "nothing") is None


def test_the_ground_under_the_deck_takes_one_ceiling_over_the_level():
    rows = span_ceiling_rows(_map())
    assert {r.terms for r in rows} == {((5, 1.0), (1, -1.0)), ((6, 1.0), (1, -1.0))}
    assert all(isinstance(r, Linear) and r.lo is None and r.hi == 0.5 for r in rows)


def test_the_strip_rides_its_design_profile_off_the_level():
    rows = [r for r in landing_runout_rows(_map(), LAW) if isinstance(r, (Linear, Band))]
    lin = {r.terms[0][0]: r for r in rows if isinstance(r, Linear) and r.terms[1] == (1, -1.0)}
    # the strip's far vertices: between the level and the design's +0.5;
    # its lip vertices are the level's own (rigid) and take no row
    assert set(lin) == {5, 6}
    assert all(abs(r.lo) < 1e-9 and abs(r.hi - 0.5) < 1e-9 for r in lin.values())
    assert not any(isinstance(r, Band) for r in rows)


def test_a_rim_vertex_the_strip_shares_with_a_road_is_the_road_s():
    pm = _map()
    road = NS(id=4, ref="small_roads:-9", role="service_road", ring=[5, 8, 9, 6], holes=())
    pm.faces[4] = road
    pm.vertices[8] = NS(xy=(70.0, -5.0), incident_faces=[4])
    pm.vertices[9] = NS(xy=(70.0, 5.0), incident_faces=[4])
    for v in (5, 6):
        pm.vertices[v].incident_faces.append(4)
    # the road crossing the cut's far end holds its own vertices: neither
    # the design profile nor the deck's ceiling pulls them into the cut
    assert not [r for r in landing_runout_rows(pm, LAW)
                if isinstance(r, (Linear, Band)) and r.terms[0][0] in (5, 6)]
    assert span_ceiling_rows(pm) == []
