"""A GRADED ROAD RUNS ON TO THE BASE TERRAIN (owner 2026-12-12T13:41Z: "the
grading is allowed to extend past the airport boundary where needed to bring
roads smoothly to the base terrain with no steps"; KATL way ``-986``): the
last stage walks every mapped road on from where it leaves the solved patch
off its ground (``classify/pad_road_exit.extend_graded_roads``), and the new
road ramps from the standing road it leaves (``constraints/ramp_runout``)."""
from __future__ import annotations

import dataclasses as dc

import pytest

from auto_patch_v2.classify import load_rules
from auto_patch_v2.classify.pad_road_exit import ROAD_RUN, extend_graded_roads
from auto_patch_v2.classify.roles import Cell, Classification
from auto_patch_v2.constraints.ramp_runout import runout_rows
from auto_patch_v2.law import Law
from auto_patch_v2.model.airport import OsmWay
from auto_patch_v2.model.constraints import ConstraintSet
from auto_patch_v2.planar import build

from tests.auto_patch_v2.test_pad_touch import _airport, _Dem, _rect


def _stations(x0, y0, x1, y1, step=10.0):
    n = int(max(abs(x1 - x0), abs(y1 - y0)) // step)
    return [(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n) for k in range(n + 1)]


@pytest.fixture(scope="module")
def law():
    return Law.for_airport("ZZZZ")


def _way(wid, pts):
    return OsmWay(wid, "airport_small_roads", tuple(pts), False, {"highway": "service"})


#: the standing road, y 92-100, and its way running on 400 m past its end
ROAD = _rect(0.0, 92.0, 300.0, 100.0)
THROUGH = _way(-1, _stations(0.0, 96.0, 700.0, 96.0))


def _base(law, ways):
    """The base map: the runway and one mapped road no pad holds."""
    airport = dc.replace(_airport(law, _Dem()), osm_ways=tuple(ways))
    cl = Classification((
        Cell(0, "runway", "09/27", _rect(-800.0, -422.5, 800.0, -377.5), (),
             3, "D", "airside", "runway", {}),
        Cell(1, "service_road", "small_roads:-1", ROAD, (), None, None, "groundside",
             "service_road", {"osm_ribbon": 1.0})), (), {}, ())
    return airport, cl, build(airport, cl, law)[0]


def _extend(law, ways, level):
    """The walk off the base map solved with its road at ``level(x)``."""
    airport, cl, pm = _base(law, ways)
    z = {v: level(q.xy[0]) if q.xy[1] > 0.0 else 700.0 for v, q in pm.vertices.items()}
    out, rep = extend_graded_roads(cl, airport, law, load_rules(), pm, z)
    return airport, cl, out, rep


def _rows_of_the_new_road(law, airport, out, level):
    """``{vertex: level}`` the new cells' ramp rows ask, and their map."""
    pm = build(airport, out, law)[0]
    old = {v for f in pm.faces.values() if f.ref == "small_roads:-1"
           for v in pm.ring_vertices(f.ring)}
    levels = {v: level(pm.vertices[v].xy[0]) for v in old}
    cs, _rep = runout_rows(pm, law, ConstraintSet(), levels, dem=airport.dem)
    return {r.terms[0][0]: r.lo for r in cs.linears}, pm


def test_a_spur_off_a_cut_road_is_graded_to_its_mapped_end(law):
    """KATL ``-986``: the through road cut 4.4 m, the spur 4 m past its edge."""
    spur = _way(-2, [(150.0, 96.0), (150.0, 104.2)])
    airport, _cl, out, rep = _extend(law, [spur], lambda _x: 695.6)
    new = [c for c in out.cells if c.evidence.get(ROAD_RUN)]
    assert rep["exits"] == 1 and rep["ends_short"] == 1 and len(new) == 1
    assert new[0].ref.startswith("small_roads:-2")
    assert max(y for _x, y in new[0].ring) == pytest.approx(104.2, abs=0.02)
    asked, pm = _rows_of_the_new_road(law, airport, out, lambda _x: 695.6)
    assert asked and all(pm.vertices[v].xy[1] > 100.0 for v in asked)
    # off the road at the design grade: no step where it leaves it
    g = float(law.tables.emit.road_contact.ramp_grade)
    assert all(695.6 < z <= 695.6 + g * 12.0 for z in asked.values())


@pytest.mark.parametrize("off", [-3.0, 3.0])
def test_a_road_cut_or_lifted_runs_on_at_the_design_grade_until_it_meets_its_ground(law, off):
    airport, _cl, out, rep = _extend(law, [THROUGH], lambda _x: 700.0 + off)
    new = [c for c in out.cells if c.evidence.get(ROAD_RUN)]
    assert rep["exits"] == rep["run_complete"] == 1 and rep["ends_short"] == 0
    assert 60.0 <= rep["run_m"] <= 68.0                      # 3 m at 5 %, cut where it meets
    assert min(x for c in new for x, _y in c.ring) == pytest.approx(300.0, abs=0.02)
    asked, pm = _rows_of_the_new_road(law, airport, out, lambda _x: 700.0 + off)
    far = [v for v in asked if pm.vertices[v].xy[0] > 359.5]
    assert far and all(asked[v] == pytest.approx(700.0, abs=0.05) for v in far)


def test_a_cut_absorbed_inside_the_patch_asks_no_ground(law):
    """The road is down on its ground by the edge: the patch does not grow."""
    _a, cl, out, rep = _extend(law, [THROUGH], lambda x: 700.0 - 5.0 * max(0.0, 1.0 - x / 100.0))
    assert out is cl and rep["exits"] == 0 and rep["list"] == []


def test_the_run_is_read_against_the_ground_it_crosses_through_a_junction(law):
    """A coarse mapped way (no vertex for 400 m) is cut where its ramp meets
    the ground, and every road of the junction it passes is run on."""
    side = _way(-2, [(320.0, 96.0), (320.0, 496.0)])
    through = _way(-1, [(0.0, 96.0), (320.0, 96.0), (700.0, 96.0)])
    _a, _cl, out, rep = _extend(law, [through, side], lambda _x: 702.0)
    new = [c for c in out.cells if c.evidence.get(ROAD_RUN)]
    assert rep["run_complete"] == 2 and rep["ends_short"] == 0
    assert max(x for c in new for x, _y in c.ring) == pytest.approx(342.0, abs=6.0)
    assert max(y for c in new for _x, y in c.ring) == pytest.approx(118.0, abs=6.0)


def test_a_step_under_the_bar_asks_no_ground(law):
    _a, cl, out, _rep = _extend(law, [THROUGH], lambda _x: 699.6)
    assert out is cl


def test_the_set_back_between_two_faces_is_no_exit(law):
    """A way crossing the 2 m a pad keeps its neighbour off leaves nothing."""
    airport, cl, pm = _base(law, [_way(-1, [(0.0, 96.0), (400.0, 96.0)])])
    pad = Cell(2, "building", "padA", _rect(302.0, 60.0, 400.0, 140.0), (), None, None,
               "airside", "pad", {})
    cl = dc.replace(cl, cells=(*cl.cells, pad))
    out, rep = extend_graded_roads(cl, airport, law, load_rules(), pm,
                                   dict.fromkeys(pm.vertices, 695.0))
    assert out is cl and rep["exits"] == 0


def test_the_run_starts_again_from_a_pad_it_passes(law):
    """HECA ``-18804``: beside a pad the road stands at the pad's level, so
    the run still has its whole ramp to walk where it leaves the pad."""
    airport, cl, _pm = _base(law, [THROUGH])
    pad = Cell(2, "building", "padA", _rect(310.0, 101.0, 350.0, 140.0), (), None, None,
               "airside", "pad", {})
    cl = dc.replace(cl, cells=(*cl.cells, pad))
    pm = build(airport, cl, law)[0]
    z = {v: 700.0 if q.xy[1] < 0.0 else 699.0 for v, q in pm.vertices.items()}
    out, rep = extend_graded_roads(cl, airport, law, load_rules(), pm, z)
    new = [c for c in out.cells if c.evidence.get(ROAD_RUN)]
    assert rep["run_complete"] == 1
    assert 368.0 <= max(x for c in new for x, _y in c.ring) <= 382.0


def test_passing_a_road_on_its_ground_does_not_end_the_run(law):
    """KPHX ``-5150``: 2 m up, the run passes beside a road that stands on its
    ground; it still has to come down to it, so it is walked on."""
    airport, cl, _pm = _base(law, [THROUGH])
    low = Cell(2, "service_road", "small_roads:-3", _rect(308.0, 101.0, 316.0, 140.0), (), None,
               None, "groundside", "service_road", {"osm_ribbon": 1.0})
    cl = dc.replace(cl, cells=(*cl.cells, low))
    pm = build(airport, cl, law)[0]
    up = {v for f in pm.faces.values() if f.ref == "small_roads:-1" for v in pm.ring_vertices(f.ring)}
    z = {v: 702.0 if v in up else 700.0 for v in pm.vertices}
    out, rep = extend_graded_roads(cl, airport, law, load_rules(), pm, z)
    new = [c for c in out.cells if c.evidence.get(ROAD_RUN)]
    assert rep["run_complete"] == 1
    assert max(x for c in new for x, _y in c.ring) >= 338.0


# ── the base solve leaves the run to the walk (owner RULINGS 2026-12-12d) ──

def _shelf(law, way_past_m, mapped=True):
    """``test_v2roadramp``'s shelf: a road off an apron 12 m over the plain,
    164 m of it in the patch, its mapped way ``way_past_m`` longer (or the
    rest of that run another way off the first one's end node)."""
    from tests.auto_patch_v2 import test_v2roadramp as R
    run = 12.0 / 0.073
    airport, r = R._airport(law, R._Shelf())
    cells = R._cells(r, road_len=run)
    xs = [x for x, _y in cells[2].ring]
    x, y1 = 0.5 * (min(xs) + max(xs)), max(y for _x, y in cells[2].ring)
    parts = [_stations(x, -20.0, x, y1 + way_past_m)] if mapped else [
        _stations(x, -20.0, x, y1), _stations(x, y1, x, y1 + way_past_m)]
    airport = dc.replace(airport, osm_ways=tuple(_way(-5 - k, p) for k, p in enumerate(parts)))
    pm, rep = R._map(law, airport, cells)
    return airport, pm, rep, y1, R.PLATEAU_Z


@pytest.mark.parametrize("one_way", [True, False])
def test_a_lifted_road_keeps_the_design_grade_to_the_patch_edge_it_runs_on_past(law, one_way):
    _a, pm, rep, y1, top = _shelf(law, 200.0, one_way)
    assert rep["ramps_steepened"] == rep["ramps_at_cap"] == 0 < rep["ramps"], rep
    z = {round(q.xy[1]): pm.road_ramp_z[v] for v, q in pm.vertices.items() if v in pm.road_ramp_z}
    g = float(law.tables.emit.road_contact.ramp_grade)
    ys = [y for y in sorted(z) if y > 30.0]          # off the shelf's own fall
    assert ys[-1] > y1 - 1.0 and z[ys[-1]] > top - 11.0           # still up at the edge
    assert all((z[a] - z[b]) / (b - a) == pytest.approx(g, abs=1e-3)
               for a, b in zip(ys, ys[1:], strict=False))


def test_a_lifted_road_that_ends_in_the_patch_is_down_at_its_end(law):
    _a, pm, rep, y1, top = _shelf(law, 0.0)
    assert rep["ramps_steepened"] == rep["ramps"] > 0, rep
    end = [v for v in pm.road_ramp_z if pm.vertices[v].xy[1] > y1 - 0.5]
    assert end and all(pm.road_ramp_z[v] == pytest.approx(top - 12.0, abs=0.1) for v in end)


def test_the_core_join_lets_go_of_a_road_still_on_its_ramp_at_the_edge(law):
    """The §37 (9) pin on the ribbon's level would bring the road down at the
    edge at up to the road cap; off its ramp it stays."""
    from auto_patch_v2.constraints import generate
    from auto_patch_v2.constraints.road_ramp import JOIN_RULING, run_on_join_release
    for past, held in ((200.0, False), (0.0, True)):
        airport, pm, _rep, y1, top = _shelf(law, past)
        pm = dc.replace(pm, road_coverage_join={
            v: top - 12.0 for v in pm.road_ramp_z if pm.vertices[v].xy[1] > y1 - 0.5})
        cs = generate(pm, law, airport)[0]
        n = sum(p.source.ruling == JOIN_RULING for p in cs.pins)
        out, recs = run_on_join_release(pm, law, cs)
        left = sum(p.source.ruling == JOIN_RULING for p in out.pins)
        if held:
            assert left == n > 0 and not recs
        else:
            assert n > left == 0 and {r["stage"] for r in recs} == {"2r"}


def test_the_last_stage_grades_the_run_at_an_airport_with_nothing_else_to_do(law):
    """Owner RULINGS 2026-12-12d, EVERY airport: no pad road, no ramp foot and
    no car lot; the run-out rows bring the road to its ground, nothing
    standing moves."""
    from auto_patch_v2.pipeline.late_stage import run_last_stages
    from auto_patch_v2.pipeline.prefix import Deriver
    from auto_patch_v2.solve import Options
    from tests.auto_patch_v2.test_solve_late_records import INPUTS, PACK
    airport, cl, _pm = _base(law, [THROUGH])
    derive = Deriver(airport, law, INPUTS, PACK)
    pm0, cs0, _s, _h = derive(cl)
    road = {v for f in pm0.faces.values() if f.ref == "small_roads:-1"
            for v in pm0.ring_vertices(f.ring)}
    z = [703.0 if v in road else 700.0 for v in sorted(pm0.vertices)]
    pm, sol, rep = run_last_stages(cl, airport, law, derive, {"pm": pm0, "z": z, "cs": cs0},
                                   options=Options(), out=lambda m: None)
    assert rep["one_map"]["stages"] == ["runouts"]
    at = {tuple(q.xy): z[v] for v, q in pm0.vertices.items()}
    assert all(sol.z[v] == pytest.approx(at[tuple(q.xy)], abs=1e-6)
               for v, q in pm.vertices.items() if tuple(q.xy) in at)
    new = {v for f in pm.faces.values() if pm.ramp_runouts.get(str(f.ref)) == ()
           for v in pm.ring_vertices(f.ring)}
    assert new and max(pm.vertices[v].xy[0] for v in new) == pytest.approx(360.0, abs=6.0)
    for v in new:
        x = pm.vertices[v].xy[0]
        assert sol.z[v] == pytest.approx(max(700.0, 703.0 - 0.05 * max(0.0, x - 300.0)), abs=0.1)
