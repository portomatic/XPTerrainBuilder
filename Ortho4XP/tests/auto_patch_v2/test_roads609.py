"""Issue #609, owner RULINGS 2026-10-13a (1)/(3): THE ROAD YIELDS TO THE PAD.

The ribbon pass of the touch witness never holds a road off a pad as a
hillside terrace, and what no cap-grade ramp covers between a pad and the
road's other fixed end is named.  The fixtures are ``test_pad_touch``'s (one
pad, one road along its south edge)."""
from __future__ import annotations

import pytest

from auto_patch_v2.classify import load_rules
from auto_patch_v2.classify.pad_touch import HELD_KEY, WELD_KEY
from auto_patch_v2.classify.roles import Cell, Classification, _cut_back_groundside
from auto_patch_v2.law import Law
from auto_patch_v2.planar import build

from tests.auto_patch_v2.test_pad_touch import _Dem, _airport, _rect


@pytest.fixture(scope="module")
def law():
    return Law.for_airport("ZZZZ")


def _ribbon_cells(y0: float = 92.0, y1: float = 100.0):
    """``test_pad_touch._road_cells`` with the road carrying a MAPPED-ROAD
    ribbon ref (``small_roads:-1``), along the pad's south edge by default
    (``y0, y1`` = 200, 208 puts it along the north edge, on the hillside)."""
    return [Cell(9, "runway", "09/27", _rect(-800.0, -422.5, 800.0, -377.5), (),
                 3, "D", "airside", "runway", {}),
            Cell(0, "building", "padA", _rect(100.0, 100.0, 200.0, 200.0), (),
                 None, None, "airside", "pad", {}),
            Cell(1, "service_road", "small_roads:-1", _rect(0.0, y0, 300.0, y1), (),
                 None, None, "groundside", "service_road",
                 {"osm_ribbon": 1.0, "pad_road": 1.0})]


def test_the_ribbon_pass_never_holds_a_road_off_a_pad(law):
    """13a (3) "Ramp it": across a 5 m hillside step the first pass HOLDS a
    lot (the §28 (6) knife); the ribbon pass (``hold=False``) welds."""
    airport = _airport(law, _Dem(north=5.0))
    held, n_held = _cut_back_groundside(_ribbon_cells(200.0, 208.0), law, load_rules(), airport)
    road = [c for c in held if c.role == "service_road"]
    assert n_held == 1 and any(c.evidence.get(HELD_KEY) for c in road)
    welded, n_cut = _cut_back_groundside(_ribbon_cells(200.0, 208.0), law, load_rules(),
                                         airport, only=[2], hold=False)
    road = [c for c in welded if c.role == "service_road"]
    assert n_cut == 0 and all(not c.evidence.get(HELD_KEY) for c in road)
    assert any(c.evidence.get(WELD_KEY) for c in road)


def test_the_reach_read_names_the_remainder_where_no_cap_ramp_fits(law):
    """13d: between the pad's rim and the road's other standing end the
    least grade is |rise| / run; over the road cap the remainder is
    ``|rise| - cap x run``, signed toward the far end."""
    from auto_patch_v2.constraints.pad_road_reach import pad_road_reach
    from auto_patch_v2.constraints.pads import pad_welded_vertices
    from auto_patch_v2.law.tables import role_cap
    airport = _airport(law, _Dem())
    lot = Cell(2, "parking_lot", "lot1", _rect(100.0, 60.0, 200.0, 80.0), (),
               None, None, "groundside", "pavement", {})
    road = Cell(3, "service_road", "small_roads:-1", _rect(100.0, 80.0, 200.0, 104.0), (),
                None, None, "groundside", "service_road",
                {"osm_ribbon": 1.0, "pad_road": 1.0})
    cells = [c for c in _ribbon_cells() if c.role != "service_road"] + [lot, road]
    cells, _n = _cut_back_groundside(cells, law, load_rules(), airport, only=[3], hold=False)
    pm, _st = build(airport, Classification(tuple(cells), (), {}, ()), law)
    assert pm.pad_roads == frozenset({"small_roads:-1"})
    rim = pad_welded_vertices(pm, law)
    rv = {v for f in pm.faces.values() if f.ref == "small_roads:-1"
          for v in pm.ring_vertices(f.ring)}
    lot_v = {v for f in pm.faces.values() if f.ref == "lot1" for v in pm.ring_vertices(f.ring)}
    assert rv & rim and rv & lot_v
    cap = float(role_cap(law, "service_road").longitudinal)

    def read(drop):
        fixed = {v: 700.0 for f in pm.faces.values() if f.ref != "small_roads:-1"
                 for v in pm.ring_vertices(f.ring)}
        fixed.update({v: 700.0 - drop for v in lot_v})
        return pad_road_reach(pm, law, fixed)
    fits, = read(1.0)                     # 1 m over ~20 m: ~5 %
    assert fits["pad"] == "padA" and fits["remainder_m"] == 0.0
    assert 19.0 <= fits["run_m"] <= 24.0             # the road is 20 m long
    short, = read(5.0)                    # 5 m over 20 m: 25 %
    assert short["rise_m"] == pytest.approx(-5.0)
    assert short["remainder_m"] == pytest.approx(-(5.0 - cap * short["run_m"]), abs=1e-3)
