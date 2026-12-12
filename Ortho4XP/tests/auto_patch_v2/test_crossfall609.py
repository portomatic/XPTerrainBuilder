"""Issue #609 follow-up (lane crossfall609): a standing cell's node the last
stage's arrangement NOTCHED off its edge is still that cell's and takes its
edge's level (``late_rim_levels`` ``notch_m``), a pad's at any distance
(``rigid``).  MEASURED HECA round 5: 301 such nodes stood as unknowns."""
from __future__ import annotations

import types

import pytest

from auto_patch_v2.pipeline import stage_one_map as som

from tests.auto_patch_v2.test_late_stage import _pm


def test_a_notched_node_of_a_standing_cell_takes_its_edge_level():
    base = _pm([(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)], [("parking_lot", "dsf:pol10", (0, 1, 2))])
    base.edges = {k: types.SimpleNamespace(a=a, b=b)
                  for k, (a, b) in enumerate([(0, 1), (1, 2), (2, 0)])}
    # node 3 stands 0.8 m off the lot's south edge (pass C's notch), node 4
    # as far off but on ANOTHER ref, node 5 2 m off
    full = _pm([(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (2.5, -0.8), (5.0, -0.8), (7.5, -2.0)], [])
    full.faces = {0: types.SimpleNamespace(ref="dsf:pol10"), 1: types.SimpleNamespace(ref="dsf:pol99")}
    for i, v in full.vertices.items():
        v.incident_faces = (1,) if i == 4 else (0,)
    z = {0: 100.0, 1: 104.0, 2: 90.0}
    fixed = dict(z)
    rep = som.late_rim_levels(base, z, full, fixed, set(), 0.01, notch_m=1.5)
    assert fixed[3] == pytest.approx(101.0) and 4 not in fixed and 5 not in fixed
    assert rep == {"rim_nodes": 3, "on_a_base_edge": 0, "off_edge": 2, "notched": 1}
    # without the notch the node stays an unknown (the gap stage's reading)
    fixed = dict(z)
    assert som.late_rim_levels(base, z, full, fixed, set(), 0.01)["off_edge"] == 3


def test_a_pad_node_beyond_the_notch_stands_on_its_pad():
    """A pad stands where it stands: a node the pad roads' arrangement left
    on a pad farther than the notch from its edges takes its pad's nearest
    base edge — never an unknown of the road's solve (MEASURED OTHH round 5:
    ``building9``'s sliver floated 5 cm over its rim)."""
    base = _pm([(0.0, 0.0), (20.0, 0.0), (20.0, 20.0), (0.0, 20.0)],
               [("building", "padA", (0, 1, 2, 3))])
    base.edges = {k: types.SimpleNamespace(a=a, b=b)
                  for k, (a, b) in enumerate([(0, 1), (1, 2), (2, 3), (3, 0)])}
    full = _pm([(0.0, 0.0), (20.0, 0.0), (20.0, 20.0), (0.0, 20.0), (10.0, 5.0)], [])
    full.faces = {0: types.SimpleNamespace(ref="padA", role="building")}
    for v in full.vertices.values():
        v.incident_faces = (0,)
    z = {0: 100.0, 1: 100.2, 2: 100.2, 3: 100.0}        # 1 % along x
    fixed = dict(z)
    rep = som.late_rim_levels(base, z, full, fixed, set(), 0.01, notch_m=1.5,
                              rigid=frozenset({"building"}))
    assert fixed[4] == pytest.approx(100.1)
    assert rep["notched"] == 1 and rep["off_edge"] == 0
    # a cell of no rigid role keeps the notch's reach
    full.faces[0].role = "parking_lot"
    fixed = dict(z)
    assert som.late_rim_levels(base, z, full, fixed, set(), 0.01, notch_m=1.5,
                               rigid=frozenset({"building"}))["off_edge"] == 1
