"""A pad piece straddling the airport keeps its part in the airport
(``classify/pad_gate_clip``; OMDB's terminal + tunnel group, lane lgroups)."""
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from auto_patch_v2.classify import evidence as ev
from auto_patch_v2.classify.pad_gate_clip import airport_part
from auto_patch_v2.geom.parts import polygon_parts_with_area

GATE = box(0, 0, 100, 100)


def test_a_group_reaching_out_keeps_its_airport_part():
    # a terminal inside and a 2 km tunnel out of it: 8 % inside the gate
    piece = box(50, 40, 2100, 60).union(box(40, 30, 100, 100))
    assert not ev._inside_gate(piece, GATE)
    got = airport_part(piece, GATE, None, 1000.0)
    assert len(got) == 1 and abs(got[0].area - 60 * 70) < 1e-6


def test_only_the_largest_part_in_the_airport_is_kept():
    # two parts inside: the terminal (60 x 70) and, at the end of a loop of
    # tunnel outside the gate, a forecourt corner (20 x 20)
    piece = unary_union([box(40, 30, 100, 100), box(100, 40, 300, 60),
                         box(280, -50, 300, 60), box(-50, -50, 300, -30),
                         box(-50, -50, -30, 20), box(-50, 0, 20, 20)])
    assert len(polygon_parts_with_area(piece.intersection(GATE))) == 2
    got = airport_part(piece, GATE, None, 100.0)
    assert len(got) == 1 and abs(got[0].area - 60 * 70) < 1.0


def test_the_pavement_is_the_airports_too():
    piece = box(150, 0, 250, 50)
    got = airport_part(piece, GATE, box(140, 0, 200, 60), 1000.0)
    assert [round(g.area) for g in got] == [2500]


def test_a_sliver_crossing_the_line_is_not_a_pad():
    assert airport_part(box(95, 0, 400, 100), GATE, None, 1000.0) == []


def test_disarmed_and_outside():
    assert airport_part(box(10, 10, 20, 20), GATE, None, 0.0) == []
    assert airport_part(box(200, 200, 300, 300), GATE, None, 10.0) == []
    assert airport_part(box(200, 200, 300, 300), Polygon(), None, 10.0) == []
