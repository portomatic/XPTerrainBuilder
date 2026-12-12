"""A GRADED ROAD RUNS ON TO THE BASE TERRAIN (owner 2026-12-12T13:41Z: "the
grading is allowed to extend past the airport boundary where needed to bring
roads smoothly to the base terrain with no steps"; KATL way ``-986``): the
last stage walks every mapped road on from where it leaves the solved patch
off its ground (``classify/pad_road_exit.extend_graded_roads``), and the new
road ramps from the standing road it leaves (``constraints/pad_ramp``)."""
from __future__ import annotations

import dataclasses as dc

import pytest

from auto_patch_v2.classify import load_rules
from auto_patch_v2.classify.pad_road_exit import extend_graded_roads
from auto_patch_v2.classify.roles import Cell, Classification
from auto_patch_v2.law import Law
from auto_patch_v2.model.airport import OsmWay
from auto_patch_v2.planar import build

from tests.auto_patch_v2.test_pad_touch import _airport, _Dem, _rect
from tests.auto_patch_v2.test_roads609e import _ramp_rows, _stations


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
    return {v: levels[r] + lo for v, (r, lo) in _ramp_rows(pm, law, levels).items()}, pm


def test_a_spur_off_a_cut_road_is_graded_to_its_mapped_end(law):
    """KATL ``-986``: the through road cut 4.4 m, the spur 4 m past its edge."""
    spur = _way(-2, [(150.0, 96.0), (150.0, 104.2)])
    airport, _cl, out, rep = _extend(law, [spur], lambda _x: 695.6)
    new = [c for c in out.cells if c.evidence.get("pad_exit")]
    assert rep["exits"] == 1 and rep["ends_short"] == 1 and len(new) == 1
    assert new[0].ref.startswith("small_roads:-2") and new[0].evidence["pad_road"]
    assert max(y for _x, y in new[0].ring) == pytest.approx(104.2, abs=0.02)
    asked, pm = _rows_of_the_new_road(law, airport, out, lambda _x: 695.6)
    assert asked and all(pm.vertices[v].xy[1] > 100.0 for v in asked)
    # off the road at the design grade: no step where it leaves it
    g = float(law.tables.emit.road_contact.ramp_grade)
    assert all(695.6 < z <= 695.6 + g * 12.0 for z in asked.values())


@pytest.mark.parametrize("off", [-3.0, 3.0])
def test_a_road_cut_or_lifted_runs_on_at_the_design_grade_until_it_meets_its_ground(law, off):
    airport, _cl, out, rep = _extend(law, [THROUGH], lambda _x: 700.0 + off)
    new = [c for c in out.cells if c.evidence.get("pad_exit")]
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
    new = [c for c in out.cells if c.evidence.get("pad_exit")]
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
    new = [c for c in out.cells if c.evidence.get("pad_exit")]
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
    new = [c for c in out.cells if c.evidence.get("pad_exit")]
    assert rep["run_complete"] == 1
    assert max(x for c in new for x, _y in c.ring) >= 338.0
