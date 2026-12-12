"""GROUNDSIDE PACK PAVEMENT IS ROAD OR PARKING LOT, AND IS GRADED AS ONE
(owner RULINGS 2026-12-12b): each gap piece takes its class from the one
classifier."""
import types

from shapely.geometry import LineString, box

from auto_patch_v2.classify import gap_mint as gm
from auto_patch_v2.classify.lot_evidence import class_gap_pieces
from auto_patch_v2.classify.open_default import DEFAULT_ROAD_KEY, LOT_ROLE
from auto_patch_v2.classify.roles import Cell
from auto_patch_v2.law.tables import role_cap, role_side
from test_gap_mint import LAW, RULES


def _piece(i, poly):
    return Cell(i, gm.ROLE, f"gap:{i}", tuple(poly.exterior.coords)[:-1], (), None, None,
                role_side(LAW, gm.ROLE), gm.KIND, {})


def test_a_gap_piece_is_a_lot_on_a_witness_and_a_road_without_one():
    on_parking, aisled, bare = box(0, 0, 60, 40), box(100, 0, 160, 40), box(200, 0, 260, 40)
    standing = Cell(9, "parking_lot", "pav9", tuple(box(300, 0, 320, 20).exterior.coords)[:-1], (),
                    None, None, "groundside", "lot", {})
    cells = [_piece(0, on_parking), _piece(1, aisled), _piece(2, bare), standing]
    ev = types.SimpleNamespace(
        parking_polys=[(1, on_parking)],
        road_chains=[types.SimpleNamespace(line=LineString([(100, y), (160, y)]), aisle=True)
                     for y in (10, 20, 30)])
    airport = types.SimpleNamespace(partition=None, placements=(), objects=())
    got = class_gap_pieces(cells, airport, ev, RULES)
    assert [c.role for c in cells] == [LOT_ROLE, LOT_ROLE, gm.ROLE, "parking_lot"]
    assert got == {"gap_pieces_lot": 2, "gap_pieces_default_road": 1}
    assert cells[3] is standing                      # only a gap piece is classed here
    assert all(c.ref.startswith("gap:") and c.kind == gm.KIND for c in cells[:3])
    assert not any(DEFAULT_ROAD_KEY in c.evidence for c in cells)


def test_a_lot_grades_at_the_lots_cap():
    assert role_cap(LAW, LOT_ROLE).longitudinal < role_cap(LAW, gm.ROLE).longitudinal
