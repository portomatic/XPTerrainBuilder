"""Twins for spec §55 (15) rule A+C — A PACK PIECE IS ONE SHAPE BY KIND
(``planar/shape_parts``, ``model.planar.shares_gap_part``).  Each is red on
the 08k body reading the rule replaces: two pieces welded to one apron carried
ONE label, a neck inside one piece minted a contour whose rows were withdrawn,
and a piece welded beside a standing neck changed the standing pavement's own
labels."""
from __future__ import annotations

import dataclasses as _dc
import sys
from pathlib import Path

import pytest
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_v2shapes import (MOUTH_BENCH, RUNWAY, Y0, Y1, _airport, _dumbbell,  # noqa: E402,F401
                           _face, _rect, _vid, law)

from auto_patch_v2.classify.roles import Cell  # noqa: E402
from auto_patch_v2.law import Law  # noqa: E402
from auto_patch_v2.model.planar import (NO_SHAPE, gap_piece_of,  # noqa: E402
                                        shares_gap_part)
from auto_patch_v2.planar import shapes as S  # noqa: E402

#: the gap between the twins' two pieces (m): wider than the pre-snap weld
#: (1.0 m) that would share the two rims' vertices, inside the widened
#: readers' horizon
GAP = 1.2
YW = 160.0          # the welded rim: the apron's far edge, the parts' near edge


def _wide(law):
    emit = _dc.replace(law.tables.emit,
                       instrument=_dc.replace(law.tables.emit.instrument, step_contact_tol_m=2.0))
    return Law(tables=_dc.replace(law.tables, emit=emit), ruleset_key=law.ruleset_key)


def _part(i, ref, ring):
    return Cell(i, "groundside_pavement", ref, tuple(ring), (), None, None,
                "groundside", "gap_piece", {})


def _apron(ring=None):
    return Cell(1, "apron", "apronA", ring or _rect(-100, Y0, 100, YW), (), None, None,
                "airside", "apron", {})


def _two_pieces_on_one_apron():
    h = GAP / 2.0
    return [RUNWAY, _apron(),
            _part(2, "gap:0", _rect(-100, YW, -h, 200)),
            _part(3, "gap:1", _rect(h, YW, 100, 200))]


def test_the_piece_of_a_ref():
    assert gap_piece_of("gap:7") == "gap:7" == gap_piece_of("gap:7#3") != gap_piece_of("gap:17")
    assert gap_piece_of("pav37") is None and gap_piece_of(None) is None


def test_two_pieces_are_two_shapes_with_a_joint_along_the_gap_between_them(law):
    _ap, pm, st, _cl = _airport(_wide(law), _two_pieces_on_one_apron(), [])
    a, b, apron = (pm.shape_of_vertex[_vid(pm, xy)]
                   for xy in ((-100.0, 200.0), (100.0, 200.0), (-100.0, Y0)))
    assert len({a, b, apron}) == 3
    # by kind: each piece's face is its own shape, never the apron's
    assert pm.shape_of_face[_face(pm, "gap:0").id] == a
    assert pm.shape_of_face[_face(pm, "gap:1").id] == b
    assert pm.shape_of_face[_face(pm, "apronA").id] == apron
    # the gap is declared all along its facing rim (a station every ten metres)
    gaps = [j for j in pm.shape_joints if j.gap and set(j.shapes) == {a, b}]
    assert gaps and st.shapes.contours == 0
    line = unary_union([LineString(j.points) for j in gaps])
    for k in range(0, 41):
        for x in (-GAP / 2.0, GAP / 2.0):
            assert line.distance(Point(x, YW + k)) <= 4.0, (x, YW + k)
    assert all(S.straddles(pm, p) for j in gaps for p in j.pairs)


def test_a_welded_rim_vertex_keeps_the_standing_label_and_the_pair_inside_the_part_is_one_shape(law):
    _ap, pm, st, _cl = _airport(_wide(law), _two_pieces_on_one_apron(), [])
    rim, inner = _vid(pm, (-100.0, YW)), _vid(pm, (-100.0, 200.0))
    across = _vid(pm, (100.0, 200.0))
    assert pm.shape_of_vertex[rim] == pm.shape_of_vertex[_vid(pm, (-100.0, Y0))]
    assert pm.shape_of_vertex[rim] != pm.shape_of_vertex[inner]
    assert shares_gap_part(pm, (rim, inner)) and not S.straddles(pm, (rim, inner))
    assert not shares_gap_part(pm, (inner, across)) and S.straddles(pm, (inner, across))
    assert not shares_gap_part(pm, (rim, _vid(pm, (-100.0, Y0))))      # the apron's own pair
    # the two-label part faces declare no contour and count as the part's
    assert st.shapes.part_contours_undeclared >= 2 and st.shapes.apron_contours_undeclared == 0
    assert not any(not j.gap for j in pm.shape_joints)


def test_a_neck_inside_one_part_earns_no_contour(law):
    """A dumbbell PART with a 6 m neck over a 4 m bench: 08k's body reading
    split it at the neck (two bodies, an earned contour, every row across
    withdrawn).  One part is one shape: one label, no joint."""
    ring = _dumbbell(6.0)[1].ring
    _ap, pm, st, _cl = _airport(law, [RUNWAY, _part(1, "gap:2", ring)], [], dem=MOUTH_BENCH)
    f = _face(pm, "gap:2")
    labs = {pm.shape_of_vertex.get(v, NO_SHAPE) for v in pm.ring_vertices(f.ring)}
    assert len(labs) == 1 and NO_SHAPE not in labs
    assert not pm.shape_joints and st.shapes.contours == 0 and st.shapes.orphans_earned == 0
    assert not S.straddles(pm, (_vid(pm, (-150.0, Y0)), _vid(pm, (150.0, Y0))))


def test_a_part_welded_beside_a_standing_neck_leaves_the_standing_labels_alone(law):
    """Rule 1: the part is OUT of the pavement union.  A standing dumbbell
    (two bodies across its 10 m neck, an earned joint) keeps its two shapes
    when a gap part fills the notch under the neck — in the union the part
    made the neck 55 m wide and the standing pavement ONE body."""
    cells = _dumbbell(10.0, "stub")
    _ap, base, _st, _cl = _airport(law, cells, [], dem=MOUTH_BENCH)
    _ap, pm, st, _cl = _airport(law, cells + [_part(2, "gap:1", _rect(-15, Y0, 15, 165))], [],
                                dem=MOUTH_BENCH)
    corners = [(-150.0, Y0), (-150.0, Y1), (150.0, Y0), (150.0, Y1), (-15.0, Y1), (15.0, Y1)]

    def partition(m):
        labs = [m.shape_of_vertex[_vid(m, xy)] for xy in corners]
        return [[i == j for j in labs] for i in labs]
    assert partition(pm) == partition(base)
    left, right = (pm.shape_of_vertex[_vid(pm, xy)] for xy in ((-150.0, Y0), (150.0, Y0)))
    assert left != right and st.shapes.bodies == 2
    # the standing neck's own joint still stands between the two standing shapes
    assert len(base.shape_joints) == 1
    assert any(not j.gap and set(j.shapes) == {left, right} for j in pm.shape_joints)


def test_a_map_with_no_gap_part_is_labelled_exactly_as_before(law, monkeypatch):
    """Sheet-free: no branch taken — the labels with the part rule equal the
    labels with the rule's two entry points stubbed out."""
    cells = _dumbbell(10.0, "stub")
    _ap, pm, _st, _cl = _airport(law, cells, [], dem=MOUTH_BENCH)
    monkeypatch.setattr(S, "label_gap_parts", lambda *a, **k: {})
    monkeypatch.setattr(S, "shares_gap_part", lambda *a, **k: False)
    _ap, ref, _st, _cl = _airport(law, cells, [], dem=MOUTH_BENCH)
    assert dict(pm.shape_of_vertex) == dict(ref.shape_of_vertex)
    assert dict(pm.shape_of_face) == dict(ref.shape_of_face)
    assert pm.shape_joints == ref.shape_joints
