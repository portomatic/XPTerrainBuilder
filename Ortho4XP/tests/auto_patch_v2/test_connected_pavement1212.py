"""Spec ``groundside-all-pavement-one-solve-spec-20261212.md`` 3.4 (F4): the
connected pavement between the two stages.  A pad holds a road only where the
road enters it; what it lifts comes down along the pavement's own run; two
holders no grade joins are named, never split; a dead-end stub is the ground's."""
from __future__ import annotations

import dataclasses as _dc
import statistics

import pytest
from auto_patch_v2.airport.pad_exits import road_touch
from auto_patch_v2.classify.roles import Classification
from auto_patch_v2.constraints import generate
from auto_patch_v2.constraints.gap_follow import MEETS_RULING, RULING, reach_m
from auto_patch_v2.constraints.pad_road_reach import pavement_windows
from auto_patch_v2.constraints.road_ramp import RULING as RAMP, RULING_CEILING
from auto_patch_v2.law import Law
from auto_patch_v2.model.airport import OsmWay
from auto_patch_v2.model.constraints import ConstraintSet
from auto_patch_v2.pipeline import connected_pavement as CP
from auto_patch_v2.planar.build import build
from auto_patch_v2.solve.design import solve_design
from auto_patch_v2.solve.design_roles import airside_stage_vertices, one_way_rulings
from shapely.geometry import box
from tests.auto_patch_v2.test_one_solve_closing1212 import GROUND, _cell, _Dem, _ramped
from tests.auto_patch_v2.test_v2roadramp import _airport, _cells

HIGH = GROUND + 10.0


@pytest.fixture(scope="module")
def law():
    return Law.for_airport("ZZZZ")


def _world(law, cells, ways, dem=None):
    airport, r = _airport(law, dem or _Dem())
    (rw,) = airport.runways
    airport = _dc.replace(airport, runways=(_dc.replace(rw, ends=tuple(
        _dc.replace(e, threshold_elev_m=GROUND) for e in rw.ends)),), osm_ways=tuple(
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
    levels = {**{v: pm.vertices[v].dem_z for v in airside_stage_vertices(pm, law)}, **levels}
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
    road = sorted((pm.vertices[v].xy[1], target[v])
                  for v in _of(pm, "small_roads:-1") & set(target))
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


def _tied_one_way(law, cs, fixed):
    """The lagged one-way rows whose leader a chain of two-way hard rows ties
    back to their follower: the lag of such a row never settles."""
    from auto_patch_v2.pipeline.stage_one_map import row_vertices
    from auto_patch_v2.solve.design_roles import hard_rulings, one_way_rulings, ruling_head
    heads, lagged, up = hard_rulings(law), one_way_rulings(law), {}

    def root(v):
        while up.setdefault(v, v) != v:
            v = up[v]
        return v
    one = []
    for r in (*cs.diffs, *cs.linears):
        head, vs = ruling_head(r), [v for v in row_vertices(r) if v not in fixed]
        if r.follows is not None and head in lagged:
            one.append((r, vs))
        elif head in heads and r.follows is None:
            for a, b in zip(vs, vs[1:]):
                up[root(a)] = root(b)
    out = []
    for r, vs in one:
        led = {r.follows} if isinstance(r.follows, int) else set(r.follows)
        if {root(v) for v in vs if v not in led} & {root(v) for v in vs if v in led}:
            out.append(r)
    return out


STUB_WAYS = {1: ((110.0, 240.0), (110.0, 500.0), (110.0, 620.0)),
             3: ((110.0, 500.0), (200.0, 500.0))}


def _stub(law, dem=None):
    """Way 3 leaves the through road and ends free; a piece shares its far
    rim, so the two hang on one network."""
    return _world(law, [("service_road", "small_roads:-1", box(106, 240, 114, 620)),
                        ("service_road", "small_roads:-3", box(114, 496, 200, 504)),
                        ("groundside_pavement", "gap:0", box(114, 505.5, 180, 540))],
                       STUB_WAYS, dem)


def test_a_dead_end_stub_stands_at_its_terrain_and_no_row_lags_on_it(law):
    """12h: the stub's vertices, not the through road's, take their ceiling as
    a floor too, 0.5 m either side of the terrain target; the contact is the
    two-way one and no lagged row is tied back to its own leader."""
    airport, pm = _stub(law)
    touch = road_touch(pm, law, airport, reach_m(law, pad=True))
    assert touch.enters == {} and touch.mapped == {-1, -3}
    beside = {v for v in _of(pm, "small_roads:-3") if 130.0 < pm.vertices[v].xy[0] < 190.0}
    assert beside and beside <= touch.stubs
    got, rep, target = _join(law, airport, pm, {})
    side = [r for r in got.linears if r.source.generator == "gap_follow"]
    assert side and all(r.source.ruling == MEETS_RULING and r.follows is None for r in side)
    bands = {r.v: r for r in got.bands if r.source.ruling == RULING_CEILING}
    assert beside <= set(bands)
    for v, r in bands.items():
        assert r.hi == pytest.approx(target[v] + 0.5)
        assert r.lo == (pytest.approx(target[v] - 0.5) if v in touch.stubs else None)
    assert rep["lifted"] == {} and _tied_one_way(law, got, rep["fixed"]) == []


def test_the_lag_twin_fails_on_a_leader_that_depends_on_its_follower(law):
    """The row the stubs had: follower the piece, leader the stub, and the
    road and the piece's other contacts tie the two (HECA: 139 of 139)."""
    airport, pm = _stub(law)
    got, rep, _target = _join(law, airport, pm, {})
    stubs = road_touch(pm, law, airport, reach_m(law, pad=True)).stubs
    (head, *_rest) = sorted(one_way_rulings(law))
    lag = [_dc.replace(r, source=_dc.replace(r.source, ruling=head),
                       follows=tuple(v for v, _w in r.terms if v not in stubs))
           for r in got.linears if r.source.ruling == MEETS_RULING
           and 0 < sum(v in stubs for v, _w in r.terms) < len(r.terms)]
    assert lag
    assert _tied_one_way(law, ConstraintSet.from_rows([*got.rows(), *lag]), rep["fixed"]) == lag


def test_a_level_reaches_a_stub_by_its_road_alone(law):
    """The piece beside the stub held 4 m up: without the stubs named its level
    reaches every vertex beside the piece, with them none."""
    airport, pm = _stub(law)
    _got, rep, _target = _join(law, airport, pm, {})
    v = max(_of(pm, "gap:0"), key=lambda q: pm.vertices[q].xy)
    held = {"meets": rep["meets"], "holds": [(v, GROUND + 4.0, 0.1, "x")]}
    beside = {u for u in rep["stubs"]
              if 130.0 < pm.vertices[u].xy[0] < 180.0 and pm.vertices[u].xy[1] > 500.0}
    through, alone = (pavement_windows(pm, law, {}, held, stubs=q)
                      for q in (frozenset(), rep["stubs"]))
    assert beside and beside <= set(through) and not beside & set(alone)


def test_roads_and_pieces_on_sloping_ground_stay_on_it(law):
    """No pad: the through road, the stub and the piece, on a 4 % slope across
    them, solved as one network stand on their terrain."""
    airport, pm = _stub(law, dem=_Dem(grade=0.04))
    cs = generate(pm, law, airport)[0]
    sol, _rep = solve_design(pm, cs, law, stage2_rewrite=lambda lv: (
        CP.join_pavement(pm, law, airport, cs, lv)[0], {}))
    off = {v: float(sol.z[v]) - pm.vertices[v].dem_z
           for ref in ("small_roads:-1", "small_roads:-3", "gap:0") for v in _of(pm, ref)}
    assert off and max(map(abs, off.values())) <= 0.2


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


class _Shelf(_Dem):
    """Flat, ``up`` metres higher past y = 400."""

    def __init__(self, up):
        super().__init__()
        self.up = up

    def z(self, x, y):
        return GROUND + (self.up if y > 400.0 else 0.0)


def _joined(law, airport, pm, held=None):
    """Both stages with the rewrite the build runs: ``(solution, design
    report, the rewrite's report)``; ``held``: pads of record's levels."""
    cs = generate(pm, law, airport)[0]
    got: dict = {}

    def rewrite(lv):
        cs2, _lots, rep = CP.join_pavement(pm, law, airport, cs, {**lv, **(held or {})})
        got.update(rep)
        return cs2, {"stage2_follow": rep["followers"], "stage2_fixed": dict(held or {})}
    sol, design = solve_design(pm, cs, law, stage2_rewrite=rewrite)
    return sol, design, got


def _free_pad(law, up):
    """Free pad ``b``; way 1 enters it over a shared rim from the east, way 2
    across a 2 m stand-off from the north, on ground ``up`` metres higher; a
    piece way 1 serves lies 2 m off the pad's rim."""
    return _world(law, [("building", "b", box(200, 300, 300, 400)),
                        ("service_road", "small_roads:-1", box(300, 346, 500, 354)),
                        ("service_road", "small_roads:-2", box(246, 402, 254, 600)),
                        ("groundside_pavement", "gap:0", box(302, 310, 340, 344))],
                  {1: ((500.0, 350.0), (250.0, 350.0)), 2: ((250.0, 600.0), (250.0, 360.0))},
                  _Shelf(up))


def test_a_free_pad_moves_to_the_level_both_its_roads_serve(law):
    """12k: flat, between the two roads, each of them at it and inside its cap."""
    airport, pm = _free_pad(law, 2.0)
    sol, design, rep = _joined(law, airport, pm)
    pad = {float(sol.z[v]) for v in _of(pm, "b")}
    assert max(pad) - min(pad) < 0.05 and rep["followers"] == _of(pm, "b")
    z = statistics.fmean(pad)
    assert rep["served"] == {"b": pytest.approx(GROUND + 1.0, abs=0.35)}
    assert GROUND + 0.3 < z < GROUND + 1.7
    cap = law.tables.common.road_max_grade
    north = sorted((pm.vertices[v].xy[1], float(sol.z[v])) for v in _of(pm, "small_roads:-2"))
    assert abs(north[0][1] - z) <= 2.0 * cap + 0.05
    for (y0, z0), (y1, z1) in zip(north, north[1:], strict=False):
        assert y1 - y0 < 1.0 or abs(z1 - z0) / (y1 - y0) <= cap + 5e-3
    assert {c.other for c in rep["welds"]} == {f.id for f in pm.faces.values() if f.ref == "b"}
    assert {pm.faces[c.face].ref for c in rep["welds"]} == {"small_roads:-2", "gap:0"}
    beside = [float(sol.z[v]) for v in _of(pm, "gap:0") if pm.vertices[v].xy[0] < 303.0]
    assert beside and max(abs(q - z) for q in beside) < 0.2


def test_a_pad_of_record_is_no_free_pad(law):
    airport, pm = _free_pad(law, 2.0)
    held = dict.fromkeys(_of(pm, "b"), GROUND)
    sol, _design, rep = _joined(law, airport, pm, held)
    assert rep["followers"] == frozenset() and rep["served"] == {} and rep["welds"] == []
    assert max(abs(float(sol.z[v]) - GROUND) for v in held) < 0.02


def test_a_free_pad_two_roads_cannot_join_gives_at_the_weld_and_is_named(law):
    """Pads of record ``a`` and ``c`` 8 m apart, 12 m of road either side of
    the free pad: the weld across the stand-off yields, never a road."""
    airport, pm = _world(law, [
        ("building", "a", box(140, 300, 186, 400)), ("building", "b", box(200, 300, 300, 400)),
        ("building", "c", box(314, 300, 360, 400)),
        ("service_road", "small_roads:-1", box(186, 346, 198, 354)),
        ("service_road", "small_roads:-2", box(302, 346, 314, 354))],
        {1: ((170.0, 350.0), (250.0, 350.0)), 2: ((250.0, 350.0), (330.0, 350.0))})
    held = {**dict.fromkeys(_of(pm, "a"), GROUND), **dict.fromkeys(_of(pm, "c"), GROUND + 8.0)}
    _sol, design, rep = _joined(law, airport, pm, held)
    assert rep["followers"] == _of(pm, "b")
    met = [r for r in design.hard_conflict if r["row"] == MEETS_RULING.split("(")[0].strip()]
    assert met and all("b" in r["inputs"] for r in met)
    assert not [r for r in design.hard_conflict if "longitudinal" in r["row"]]


def test_a_road_contact_follows_one_way_only_a_level_this_stage_holds(law):
    """Closing spec S2: the leader of a lagged contact row is stage 1's
    constant; against a vertex of the same stage, or a free pad's, the row is
    two-way (HECA: 117 loops of contact rows alone, a 1.35 m lag)."""
    from auto_patch_v2.constraints.road_ramp import CONTACT_RULING, GEN
    from auto_patch_v2.model.constraints import Linear, Source

    def row(v, a, b):
        return Linear(((v, 1.0), (a, -0.5), (b, -0.5)), None, 0.2,
                      Source(GEN, CONTACT_RULING, (f"vertex:{v}", "r")), follows=(v,))
    other = _dc.replace(row(1, 5, 6), source=Source(GEN, "roads.another head", ()))
    cs, n = CP._contacts_two_way(ConstraintSet.from_rows(
        [row(1, 10, 11), row(2, 10, 5), row(3, 5, 6), other]), {10, 11})
    assert n == 2
    assert [r.follows for r in cs.linears] == [(1,), None, None, (1,)]


def test_a_dead_end_whose_ribbon_stands_on_a_pads_rim_is_the_pads_road(law):
    """Closing spec S3: way 3 leaves the through road and ends free 4 m beside
    the pad, its ribbon on the pad's rim, its centreline never on the pad: a
    stub's floor at its terrain would hold the flat pad (HECA building131)."""
    airport, pm = _world(law, [("building", "b", box(150, 504, 190, 560)),
                               ("service_road", "small_roads:-1", box(106, 240, 114, 620)),
                               ("service_road", "small_roads:-3", box(114, 496, 200, 504))],
                         STUB_WAYS)
    got = road_touch(pm, law, airport, reach_m(law, pad=True))
    way3 = _of(pm, "small_roads:-3") - _of(pm, "small_roads:-1")
    assert _of(pm, "b") & way3 and got.enters == {} and not got.stubs & way3


def test_a_free_pad_no_level_serves_is_named_with_its_two_rows(law):
    """A floor and a ceiling one grade cap off one flat pad, 1 m apart."""
    from auto_patch_v2.constraints.free_pads import FreeGroup, unserved_pads
    from auto_patch_v2.model.constraints import Band, Diff, Source
    s = Source("g", "r", ())
    floor, roof = Band(1, 11.0, None, s), Band(2, None, 10.0, s)
    groups = {"b": FreeGroup(("b",), {7: 0.0, 8: 0.5})}
    near = [Diff(7, 1, 0.1, 2.0, s), Diff(2, 8, 0.1, 1.0, s)]
    ((b, lo, hi, *both),) = unserved_pads(groups, {7, 8}, [], [floor, roof, *near], 0.01)
    assert (b, both) == ("b", [floor, roof])
    assert (lo, hi) == (pytest.approx(10.8), pytest.approx(9.6))
    assert unserved_pads(groups, {7, 8}, [], [_dc.replace(floor, lo=9.7), roof, *near], 0.01) == []
