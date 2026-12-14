"""A road's ground lift reads the ground on the routes' own frame (spec
lallpave4rev S9; HECA way -1219).

``airport/road_joint.junction_joints`` moves a side street's mouth vertices
onto the main road's frame; ``floor_of`` keeps the side street's floor there.
Read on the returned frame, the street's floor beside the main road's floor is
two roads' ground read as one road's run (HECA: 0.27 m over 1.04 m, 25.8 %),
and a road on gentle ground was released to the steep-ground cap.  The lifts
read the frame ``floor_of`` was read on (``road_ramp.with_road_ramp``).
"""
from __future__ import annotations

import dataclasses as _dc

import pytest
from auto_patch_v2.classify.roles import Classification
from auto_patch_v2.law import Law
from auto_patch_v2.model.airport import OsmWay
from auto_patch_v2.planar.build import build
from shapely.geometry import Polygon, box
from tests.auto_patch_v2.test_one_solve_closing1212 import _cell, _ramped
from tests.auto_patch_v2.test_v2roadramp import _airport, _cells

MAIN_Y = 350.0


class _Dem:
    """Level along the main road; the side street climbs at ``grade``."""
    provenance = {"synthetic": "level along x, one grade along y past the main road"}

    def __init__(self, grade: float):
        self.grade = grade

    def z(self, x, y):
        return 100.0 + self.grade * max(0.0, y - MAIN_Y)

    def bounds(self):
        return (-9000.0, -9000.0, 9000.0, 9000.0)


@pytest.fixture(scope="module")
def law():
    return Law.for_airport("ZZZZ")


def _junction(law, grade: float):
    """Two public roads at a T: the main road along x off an apron, the side
    street up y from its kerb, flared so its mouth vertices stand a metre
    along the main road from the kerb's own."""
    airport, r = _airport(law, _Dem(grade))
    airport = _dc.replace(airport, osm_ways=(
        OsmWay(-1, "airport_small_roads", ((50.0, MAIN_Y), (450.0, MAIN_Y)), False,
               {"highway": "residential"}),
        OsmWay(-2, "airport_small_roads", ((250.0, MAIN_Y), (250.0, 560.0)), False,
               {"highway": "residential"})))
    street = Polygon([(244, 354), (256, 354), (254, 357), (254, 560), (246, 560), (246, 357)])
    cells = (_cells(r)[0],
             _cell(3, "apron", "apronA", box(-100, 300, 50, 400), side="airside"),
             _cell(1, "service_road", "small_roads:-1", box(50, 346, 450, 354)),
             _cell(2, "service_road", "small_roads:-2", street))
    pm, _st = build(airport, Classification(cells, (), {}, ()), law)
    pm, rep = _ramped(law, airport, pm)
    face = {f.ref: f.id for f in pm.faces.values()}
    return pm, rep, face


def test_a_side_street_on_gentle_ground_is_not_lifted_across_its_joint(law):
    pm, rep, _face = _junction(law, 0.08)
    assert rep["junction_joints"]["joints"] == 1
    assert rep["junction_joints"]["mouth_vertices"] >= 2      # the mouth was re-framed
    assert pm.public_road_lifted == {} and rep["public_road_lifted"] == 0
    assert pm.steep_road_lifted == {}


def test_a_side_street_on_steep_ground_is_still_lifted(law):
    pm, rep, face = _junction(law, 0.15)
    assert rep["junction_joints"]["joints"] == 1
    assert pm.public_road_lifted == {face["small_roads:-2"]: pytest.approx(0.15, abs=1e-3)}
    assert face["small_roads:-1"] not in pm.public_road_lifted
