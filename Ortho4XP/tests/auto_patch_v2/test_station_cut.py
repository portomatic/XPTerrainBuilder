"""RULINGS 2026-12-16b: the station cut -- one cut along the ways running
together through a buried station (``planar/station_cut``,
``constraints/station_cut``, ``geom/carve_profile`` per-station caps)."""
from __future__ import annotations

import types

import numpy as np
from shapely.geometry import LineString

from auto_patch_v2.geom.carve_profile import PathFrame, floor_profile
from auto_patch_v2.law.tables import load_default
from auto_patch_v2.model.station_cut import BRIDGE, DECK, STATION, CutStretch, StationCut
from auto_patch_v2.planar import station_cut as P
from auto_patch_v2.constraints import station_cut as C

LAW = load_default()


def test_profile_takes_the_strictest_cap_per_station():
    """A floor ramping out of a stretch climbs at the rail's cap where the
    rail runs and the road's past its end (16b (4))."""
    s = np.arange(0.0, 401.0, 2.0)
    ground = np.full(len(s), 100.0)
    caps = np.where(s < 200.0, 0.0125, 0.10)
    z = floor_profile(s, ground, [(0.0, 10.0, 90.0)], caps, 1e9)
    g = np.diff(z) / np.diff(s)
    assert g[(s[:-1] > 20.0) & (s[:-1] < 190.0)].max() <= 0.0125 + 1e-6
    assert g[s[:-1] > 210.0].max() > 0.05          # the road's law past the rail
    one = floor_profile(s, ground, [(0.0, 10.0, 90.0)], 0.0125, 1e9)
    assert np.all(z >= one - 1e-6)                 # never deeper than the rail alone


def test_profile_rises_and_sinks_between_two_stretches():
    """Owner 05:48Z: "the terrain rises and then falls to go under it"."""
    s = np.arange(0.0, 1001.0, 2.0)
    z = floor_profile(s, np.full(len(s), 72.5), [(0.0, 20.0, 70.0), (980.0, 1000.0, 72.0)],
                      0.0125, 1e9)
    mid = z[(s > 400) & (s < 600)]
    assert mid.max() > 72.0 and z[s >= 980.0].max() <= 72.0 + 1e-6


def _frame():
    return PathFrame([(0.0, 0.0), (400.0, 0.0)])


def test_band_is_the_ways_running_together_and_no_wider():
    """The rail, two carriageways 15 m off it; a road 50 m off it (27 m
    past the corridor's edge) and a crossing road stay out."""
    lines = [LineString([(0, 0), (400, 0)]), LineString([(0, 15), (400, 15)]),
             LineString([(0, -15), (400, -15)]), LineString([(0, 50), (400, 50)]),
             LineString([(200, -40), (200, 40)])]
    meta = [(True, 3.5), (False, 5.0), (False, 5.0), (False, 3.0), (False, 5.0)]
    from shapely.strtree import STRtree
    lo, hi, rail = P._band_at(_frame(), 100.0, lines, meta, STRtree(lines), 3.5)
    assert rail and abs(lo + 20.0) < 1e-6 and abs(hi - 20.0) < 1e-6
    lines[3] = LineString([(0, 36), (400, 36)])
    lo, hi, _r = P._band_at(_frame(), 100.0, lines, meta, STRtree(lines), 3.5)
    assert abs(hi - 39.0) < 1e-6                   # within the gap: it runs with them


def test_chain_keeps_stretches_within_two_ramps_reach_to_the_first_bridge():
    """Owner 05:48Z: rise, sink under the taxiway bridge, then back to grade:
    a deck past the first taxiway bridge each way is not the station's."""
    st = [CutStretch(STATION, (1000.0, 1100.0), "st", 1, -7.0, 0.0, 70.0),
          CutStretch(BRIDGE, (1500.0, 1530.0), "-1", -1, 0.0, 5.0, 71.0),
          CutStretch(DECK, (2000.0, 2010.0), "past", 1, -2.0, 5.0, 70.0),
          CutStretch(DECK, (800.0, 810.0), "k", 1, -2.0, 5.0, 70.0),
          CutStretch(DECK, (-1000.0, -990.0), "far", 1, -2.0, 5.0, 70.0)]
    got = {q.key for q in P._chain(st, LAW)}
    assert got == {"st", "-1", "k"}


def test_stage_two_levels_the_band_from_the_seat_and_leaves_pads_and_airside(monkeypatch):
    """The station's floor is its group's zero + y; a pad vertex, an airside
    vertex and a vertex outside the cut never move, and the bank stands off
    the pad (a kerb) at the bank's slope."""
    V = types.SimpleNamespace
    verts = {1: V(xy=(100.0, 0.0), dem_z=78.0, incident_faces=(10,)),
             2: V(xy=(100.0, 20.0), dem_z=78.0, incident_faces=(11,)),
             3: V(xy=(100.0, -30.0), dem_z=78.0, incident_faces=(12,)),
             5: V(xy=(100.0, 14.0), dem_z=78.0, incident_faces=(10,)),
             4: V(xy=(100.0, 200.0), dem_z=78.0, incident_faces=(10,))}
    faces = {10: V(role="grass", ref="g", ring=()), 11: V(role="building", ref="b/p1", ring=()),
             12: V(role="primary_parallel", ref="t", ring=())}
    s = np.arange(0.0, 401.0, 2.0)
    cut = StationCut("g1/lower0", ((0.0, 0.0), (400.0, 0.0)),
                     tuple((float(x), 78.0) for x in s), tuple(0.0125 for _ in s), 1e9,
                     ((0.0, -10.0, 10.0), (400.0, -10.0, 10.0)),
                     (CutStretch(STATION, (80.0, 120.0), "st", 7, -7.5, 0.0, 70.0),))
    pm = V(vertices=verts, faces=faces, station_cuts=(cut,))
    monkeypatch.setattr(C, "_face_vs", lambda pm_, f: {v for v, x in pm_.vertices.items()
                                           if any(pm_.faces[i] is f for i in x.incident_faces)})
    out, rep = C.station_cut_levels(pm, LAW, V(linears=()), {}, [{"gid": 7, "z0": 77.5}])
    assert abs(out[1] - 70.0) < 1e-6
    assert 2 not in out and 3 not in out and 4 not in out
    # the bank rises from the floor's own edge (its nearest floor vertex at
    # the cut's bank slope), and never nearer the pad than that slope
    b = C.cut_bank_slope(LAW)
    assert abs(out[5] - max(70.0 + b * 14.0, 78.0 - b * 6.0)) < 1e-3
    assert rep["cuts"][0]["stretches"][0]["floor"] == 70.0
