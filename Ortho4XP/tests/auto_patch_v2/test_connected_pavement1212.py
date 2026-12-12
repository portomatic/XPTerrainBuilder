"""Spec ``groundside-all-pavement-one-solve-spec-20261212.md`` 3.4 (F4): the
connected pavement between the two stages.  A pad holds a road only where the
road enters it; what it lifts comes down along the pavement's own run; two
holders no grade joins are named, never split; a dead-end stub is the ground's."""
from __future__ import annotations

import dataclasses as _dc

import pytest
from auto_patch_v2.airport.pad_exits import road_touch
from auto_patch_v2.classify.roles import Classification
from auto_patch_v2.constraints import generate
from auto_patch_v2.constraints.gap_follow import MEETS_RULING, RULING, reach_m
from auto_patch_v2.constraints.road_ramp import RULING as RAMP
from auto_patch_v2.law import Law
from auto_patch_v2.model.airport import OsmWay
from auto_patch_v2.model.constraints import ConstraintSet
from auto_patch_v2.pipeline import connected_pavement as CP
from auto_patch_v2.planar.build import build
from shapely.geometry import box
from tests.auto_patch_v2.test_one_solve_closing1212 import GROUND, _cell, _Dem, _ramped
from tests.auto_patch_v2.test_v2roadramp import _airport, _cells

HIGH = GROUND + 10.0


@pytest.fixture(scope="module")
def law():
    return Law.for_airport("ZZZZ")


def _world(law, cells, ways):
    airport, r = _airport(law, _Dem())
    airport = _dc.replace(airport, osm_ways=tuple(
        OsmWay(-k, "airport_small_roads", tuple(pts), False, {"highway": "service"})
        for k, pts in ways.items()))
    pm, _st = build(airport, Classification((_cells(r)[0], *(
        _cell(i, *c) for i, c in enumerate(cells, 1))), (), {}, ()), law)
    pm, _rep = _ramped(law, airport, pm)
    return airport, pm


def _of(pm, ref):
    return {v for f in pm.faces.values() if str(f.ref).split("#")[0] == ref
            for cyc in (f.ring, *f.holes) for v in pm.ring_vertices(cyc)}


def _join(law, airport, pm, levels):
    cs = generate(pm, law, airport)[0]
    got, _lots, rep = CP.join_pavement(pm, law, airport, cs, levels)
    return got, rep, {r.terms[0][0]: r.hi for r in got.linears
                      if r.source.ruling == RAMP and len(r.terms) == 1}


PASSING = {1: ((110.0, 240.0), (110.0, 620.0))}
ENTERING = {1: ((110.0, 620.0), (110.0, 350.0), (90.0, 350.0))}


def _beside(law, ways):
    """Block ``b`` 10 m over its ground, a road 6 m east of it and the pack
    pavement between them, 2 m off the pad's rim."""
    return _world(law, [("building", "b", box(0, 300, 100, 400)),
                        ("groundside_pavement", "gap:0", box(102, 300, 106, 400)),
                        ("service_road", "small_roads:-1", box(106, 260, 114, 600))], ways)


def test_a_road_passing_beside_a_pad_stays_on_its_ground(law):
    airport, pm = _beside(law, PASSING)
    got, rep, target = _join(law, airport, pm, dict.fromkeys(_of(pm, "b"), HIGH))
    assert rep["touches"] == [] and rep["holds"] == [] and rep["lifted"] == {}
    assert {c.v for c in rep["alongside"]} <= _of(pm, "gap:0") and rep["alongside"]
    assert not [r for r in got.rows() if r.source.ruling == RULING]
    road = _of(pm, "small_roads:-1") & set(target)
    assert road and max(target[v] for v in road) < GROUND + 0.1
    # the edge is told: it stands over a storey and has no known entrance
    (line,) = [q for q in CP._lines(pm, rep, lambda x, y: (x, y), 4.0) if "PODIUM" in q]
    assert "b:" in line and "no entrance known" in line


def test_the_road_that_enters_is_lifted_by_its_distance_alone(law):
    airport, pm = _beside(law, ENTERING)
    got, rep, target = _join(law, airport, pm, dict.fromkeys(_of(pm, "b"), HIGH))
    assert rep["alongside"] == [] and {h[1] for h in rep["holds"]} == {HIGH}
    cap = law.tables.common.road_max_grade
    road = sorted((pm.vertices[v].xy[1], target[v]) for v in _of(pm, "small_roads:-1") & set(target))
    assert max(z for y, z in road if 300.0 <= y <= 400.0) > HIGH - 1.0
    for (y0, z0), (y1, z1) in zip(road, road[1:]):
        assert y1 - y0 < 1.0 or abs(z1 - z0) / (y1 - y0) <= cap + 1e-3
    assert road[-1][1] == pytest.approx(GROUND, abs=0.1)        # 200 m on: its own ground
    for v, (z, _at) in rep["lifted"].items():
        w = rep["windows"][v]
        assert w.lo - 0.06 <= z <= w.hi + 1e-6


@pytest.mark.parametrize("dz, joins", [(1.0, True), (3.0, False)])
def test_two_levels_the_run_cannot_join_are_named_and_none_is_split(law, dz, joins):
    """Two pads 20 m apart with pavement between that no road touches."""
    airport, pm = _world(law, [("building", "a", box(0, 300, 100, 400)),
                               ("building", "b", box(120, 300, 220, 400)),
                               ("groundside_pavement", "gap:0", box(102, 300, 118, 400))], {})
    levels = {**dict.fromkeys(_of(pm, "a"), GROUND), **dict.fromkeys(_of(pm, "b"), GROUND + dz)}
    _got, rep, _target = _join(law, airport, pm, levels)
    assert {h[3] for h in rep["holds"]} == {"building:a", "building:b"}
    empty = CP.empty_windows(pm, rep)
    assert (empty == []) is joins
    if not joins:
        (r,) = empty
        assert (r["upper"], r["lower"]) == ("building:b", "building:a")
        assert (r["upper_m"], r["lower_m"]) == (GROUND + dz, GROUND)
        assert r["grade"] > law.tables.common.road_max_grade and 0.0 < r["short_m"] < dz


def test_a_dead_end_stub_is_read_off_its_free_end_and_leads_the_piece_beside_it(law):
    """12h: way 3 leaves the through road and ends free; the piece beside it
    stands off it.  Its ribbon is the stub's, the through road's is not, and
    every row of their contact is the piece's alone."""
    ways = {1: ((110.0, 240.0), (110.0, 500.0), (110.0, 620.0)), 3: ((110.0, 500.0), (200.0, 500.0))}
    airport, pm = _world(law, [("service_road", "small_roads:-1", box(106, 240, 114, 620)),
                               ("service_road", "small_roads:-3", box(114, 496, 200, 504)),
                               ("groundside_pavement", "gap:0", box(140, 505.5, 180, 540))], ways)
    touch = road_touch(pm, law, airport, reach_m(law, pad=True))
    assert touch.enters == {} and touch.mapped == {-1, -3}
    beside = {v for v in _of(pm, "small_roads:-3") if 130.0 < pm.vertices[v].xy[0] < 190.0}
    assert beside and beside <= touch.stubs
    got, rep, _target = _join(law, airport, pm, {})
    side = [r for r in got.linears if r.source.generator == "gap_follow"]
    assert side and not [r for r in side if r.source.ruling == MEETS_RULING]
    assert all(set(r.follows) <= _of(pm, "gap:0") for r in side)
    assert rep["lifted"] == {}


def test_the_road_that_enters_a_pad_is_no_stub_whatever_its_other_end(law):
    """2.7 (2): its far end is free, its near end enters the pad."""
    airport, pm = _beside(law, ENTERING)
    touch = road_touch(pm, law, airport, reach_m(law, pad=True))
    assert touch.enters == {-1: frozenset({"b"})} and touch.stubs == frozenset()


def test_the_pavements_own_caps_rank_under_the_roads(law):
    """A cut that must be falls in the sheet, never in a road."""
    from auto_patch_v2.model.constraints import Diff, Source
    from auto_patch_v2.constraints.pavement_cap import RULING as FALLBACK
    from auto_patch_v2.solve.design_roles import ruling_head
    from auto_patch_v2.solve.feasibility import tier_of
    _airport_, pm = _beside(law, PASSING)
    sheet = sorted(_of(pm, "gap:0") - _of(pm, "small_roads:-1"))[:2]
    road = sorted(_of(pm, "small_roads:-1") - _of(pm, "gap:0"))[:2]
    src = Source("pavement_road_cap", FALLBACK, ())
    cs, n = CP._ranked_under_roads(pm, ConstraintSet.from_rows(
        [Diff(*sheet, 0.1, 10.0, src), Diff(*road, 0.1, 10.0, src)]))
    assert n == 1
    tier = {frozenset((r.a, r.b)): tier_of(law)[ruling_head(r)] for r in cs.rows()}
    assert tier[frozenset(sheet)] > tier[frozenset(road)]
