"""Owner RULINGS 2026-12-12a, spec ``groundside-one-solve-architecture`` §3
M1: a mapped road is ribboned THROUGH a late gap piece and the piece is cut
back to what is not road; a piece classed apron (§59, stage-1 airside) is
never cut; every other cell keeps its ground."""
from __future__ import annotations

import dataclasses as _dc

import pytest
from auto_patch_v2.classify import classify
from auto_patch_v2.classify.gap_carve import carve_gap_pieces
from auto_patch_v2.classify.ribbon_mint import _way_intervals
from auto_patch_v2.classify.roles import Cell, is_late_cell, is_osm_ribbon
from auto_patch_v2.classify.rules import load_rules
from auto_patch_v2.law import Law
from auto_patch_v2.model.airport import Boundary, OsmWay, Pavement, Surface
from auto_patch_v2.model.planar import is_gap_ref
from auto_patch_v2.pipeline.stage_one_map import ribbon_free
from auto_patch_v2.planar.overlay import Region, _claiming_region
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union
from test_classify import _rect, _synthetic

BOUNDARY = Boundary("b", tuple(_rect(-200.0, -500.0, 1300.0, 700.0)), ())
#: a pack page well clear of every airside band, and a road across it
PAGE = (400.0, -400.0, 600.0, -300.0)
ROAD = OsmWay(-3, "airport_small_roads", ((200.0, -350.0), (800.0, -350.0)), False,
              {"highway": "service"})


@pytest.fixture(scope="module")
def law():
    return Law.for_airport("SYNT")


def _airport(*ways):
    sheet = Pavement("dsf:gapsheet0", Surface.ASPHALT, _rect(*PAGE), (), "Airport/ground/a.obj")
    return _dc.replace(_synthetic(gate=True, island=False), osm_ways=tuple(ways),
                       boundaries=(BOUNDARY,), gap_sheets=(sheet,))


def _poly(c):
    return Polygon(c.ring, c.holes)


def test_a_road_across_a_gap_piece_is_ribboned_and_the_piece_is_cut(law):
    cl = classify(_airport(ROAD), law)
    road = [c for c in cl.cells if is_osm_ribbon(c)]
    gaps = [c for c in cl.cells if is_gap_ref(c.ref)]
    assert not any(c.evidence.get("pad_road") for c in road)
    # one unbroken road from end to end of the reach, across the page
    whole = unary_union([_poly(c).buffer(0.02) for c in road])
    assert whole.geom_type == "Polygon" and whole.bounds[2] - whole.bounds[0] >= 590.0
    assert sorted(c.ref for c in gaps) == ["gap:0", "gap:1"]
    assert unary_union([_poly(c) for c in gaps]).intersection(
        unary_union([_poly(c) for c in road])).area == pytest.approx(0.0, abs=1e-6)
    got = unary_union([_poly(c) for c in (*gaps, *road)])
    assert box(*PAGE).difference(got.buffer(0.02)).area == pytest.approx(0.0, abs=1e-3)
    assert [c.id for c in cl.cells] == list(range(len(cl.cells)))


def test_the_stage_one_classification_is_the_same_with_and_without_the_carve(law):
    def stage1(cl):
        return [_dc.replace(c, id=0) for c in (ribbon_free(cl) or cl).cells]
    assert stage1(classify(_airport(ROAD), law)) == stage1(classify(_airport(), law))


def test_only_a_gap_piece_is_cut_and_a_remainder_under_the_floor_is_dropped(law):
    rules = load_rules()

    def cell(i, role, ref, b, **ev):
        return Cell(i, role, ref, tuple(b.exterior.coords)[:-1], (), None, None,
                    "airside" if role == "apron" else "groundside", "x", dict(ev))
    cells = [cell(0, "apron", "gapapron:0", box(0, 0, 100, 40)),
             cell(1, "groundside_pavement", "gap:3", box(0, 100, 100, 140), gap_piece=1.0),
             cell(2, "groundside_pavement", "gap:5", box(0, 200, 100, 206), gap_piece=1.0)]
    apron = cells[0]
    road = box(40, -10, 48, 300)                     # over all three
    strip = box(0, 200, 100, 203)                    # leaves gap:5 under the floor
    stats = carve_gap_pieces(cells, [road, strip], law, rules)
    assert cells[0] == apron                         # stage-1 airside: untouched
    assert [c.ref for c in cells] == ["gapapron:0", "gap:3", "gap:6"]
    assert all(is_late_cell(c) for c in cells[1:])
    assert {c.evidence["gap_piece"] for c in cells[1:]} == {1.0}
    assert stats["gap_pieces_carved"] == 2 and stats["gap_piece_parts"] == 2
    assert stats["gap_carve_dropped_m2"] == pytest.approx(92.0 * 3.0)


def test_a_mapped_loop_is_ribboned_along_its_whole_run():
    """A LOOP's two ends are one point: projecting a part's ends gave a loop
    inside the reach no run at all (HECA: 5.5 km of the terminal's roads),
    and a part ending at the seam the loop's OTHER side."""
    loop = LineString([(0, 0), (100, 0), (100, 100), (0, 100), (0, 0)])
    assert _way_intervals(loop, box(-10, -10, 110, 110)) == [(0.0, 400.0)]
    # the parts either side of the seam, each its own run
    assert _way_intervals(loop, box(-10, -10, 50, 50)) == [(0.0, 50.0), (350.0, 400.0)]
    open_way = LineString([(0, 0), (100, 0), (100, 100)])
    assert _way_intervals(open_way, box(50, -10, 110, 50)) == [(50.0, 150.0)]


def test_a_mapped_road_takes_its_ground_from_a_landings_bank(law):
    """The bank of a landing is ground beside the road (HECA T3: cut at the
    bank, eleven roads fell up to 4.6 m to its foot); a pad keeps its own."""
    def region(role, ref, b):
        return Region(role, ref, b, None, None, "groundside", "cell")
    face = box(0, 0, 10, 10)
    bank = region("building", "building1/landing2#collar", box(-50, -50, 50, 50))
    road = region("service_road", "small_roads:-7", box(0.2, 0, 10, 10))
    pad = region("building", "building1", box(-50, -50, 50, 50))
    assert _claiming_region(face, [bank, road], [0, 1], law)[0] is road
    assert _claiming_region(face, [pad, road], [0, 1], law)[0] is pad
