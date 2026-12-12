"""Twins of ``constraints/road_kerb`` (owner RULINGS 2026-12-12a "roads lead"):
along a rim a lot shares with a road the road's cap governs; the lot's 5 %
binds inside the lot and from the kerb into it."""
from __future__ import annotations

from auto_patch_v2.constraints.road_kerb import kerb_pairs, road_edges


def _ring(*refs):
    """A lot ring ``0..n-1`` whose edge ``k -> k+1`` is road ``refs[k]``'s."""
    n = len(refs)
    return list(range(n)), {frozenset((k, (k + 1) % n)): r for k, r in enumerate(refs) if r}


def test_the_pairs_along_one_roads_kerb_are_the_roads():
    ids, edges = _ring("a", "a", "a", None, None, None)
    assert kerb_pairs(ids, edges) == {(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)}


def test_a_chord_from_one_road_to_the_next_stays_the_lots():
    ids, edges = _ring("a", "a", "b", "b", None)
    led = kerb_pairs(ids, edges)
    assert {(0, 1), (0, 2), (1, 2), (2, 3), (2, 4), (3, 4)} == led and (1, 3) not in led


def test_a_run_through_the_rings_start_is_one_run():
    ids, edges = _ring("a", None, None, None, "a")
    assert kerb_pairs(ids, edges) == {(0, 1), (0, 4), (1, 4)}


def test_a_lot_one_road_encloses_keeps_its_chords():
    ids, edges = _ring("a", "a", "a", "a")
    assert kerb_pairs(ids, edges) == {(0, 1), (1, 2), (2, 3), (0, 3)}


def test_a_roads_faces_are_one_road_and_a_free_lot_keeps_every_pair():
    edges = road_edges([("big_roads:-1#3", (0, 1, 8, 9)), ("big_roads:-1#4", (1, 2, 7, 8))])
    assert kerb_pairs([0, 1, 2, 3, 4], edges) == {(0, 1), (0, 2), (1, 2)}
    assert kerb_pairs([10, 11, 12], edges) == set()


def test_the_generator_prices_a_shared_kerb_at_the_roads_cap_and_the_lot_inside():
    from auto_patch_v2.classify.roles import Cell, Classification
    from auto_patch_v2.constraints.roads import road_within_shape
    from auto_patch_v2.law import Law
    from auto_patch_v2.law.tables import role_cap
    from auto_patch_v2.model.constraints import Diff
    from auto_patch_v2.planar.build import build
    from test_roadrows143 import HALF_W, RUN_LEN, _airport, _rect
    law = Law.for_airport("ZZZZ")
    cells = [Cell(0, "runway", "09/27", _rect(-RUN_LEN / 2, -HALF_W, RUN_LEN / 2, HALF_W),
                  (), 3, "C", "airside", "runway", {}),
             Cell(1, "parking_lot", "lotA", _rect(300.0, 100.0, 400.0, 200.0), (),
                  None, None, "groundside", "lot", {}),
             Cell(2, "service_road", "roadA", _rect(250.0, 92.0, 450.0, 100.0), (),
                  None, None, "groundside", "road", {})]
    airport = _airport(law)
    pm, _st = build(airport, Classification(tuple(cells), (), {}, ()), law)
    of = {f.role: {v for v in pm.ring_vertices(f.ring)} for f in pm.faces.values()}
    kerb = of["parking_lot"] & of["service_road"]
    assert len(kerb) >= 2
    road, lot = (role_cap(law, r).longitudinal for r in ("service_road", "parking_lot"))
    rows = [r for r in road_within_shape(pm, law, airport) if isinstance(r, Diff)]
    along = {r.cap for r in rows if {r.a, r.b} <= kerb}
    assert along and all(c >= road - 1e-9 for c in along) and road > lot
    inward = [r for r in rows if len({r.a, r.b} & kerb) == 1
              and {r.a, r.b} <= of["parking_lot"]]
    assert inward and all(r.cap <= lot + 1e-9 for r in inward)
