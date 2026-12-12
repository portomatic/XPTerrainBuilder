"""Twins: A PACK PIECE MINTS NO SHAPE (owner RULINGS 2026-12-12c/e; spec
``groundside-one-solve-closing2-spec-20261212.md`` S1).  Connected groundside
pavement is one network solved within grade, so no joint parts it.  Each is red
on one label per piece: every gap between two pieces was a joint, and the rows
across it were withdrawn."""
from __future__ import annotations

import dataclasses as _dc
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_v2shapes import (MOUTH_BENCH, RUNWAY, Y0, Y1, _airport, _dumbbell,  # noqa: E402,F401
                           _face, _rect, _vid, law)

from auto_patch_v2.classify.roles import Cell  # noqa: E402
from auto_patch_v2.law import Law  # noqa: E402
from auto_patch_v2.model.planar import NO_SHAPE  # noqa: E402
from auto_patch_v2.planar import shapes as S  # noqa: E402

#: the gap between the two pieces (m), inside the widened readers' horizon
GAP = 1.2
YW = 160.0          # the welded rim: the apron's far edge, the pieces' near edge


def _piece(i, ref, ring):
    return Cell(i, "groundside_pavement", ref, tuple(ring), (), None, None,
                "groundside", "gap_piece", {})


def test_two_pieces_across_a_gap_have_no_joint_and_no_shape_of_their_own(law):
    tb = law.tables
    wide = Law(tables=_dc.replace(tb, emit=_dc.replace(tb.emit, instrument=_dc.replace(
        tb.emit.instrument, step_contact_tol_m=2.0))), ruleset_key=law.ruleset_key)
    h = GAP / 2.0
    apron = Cell(1, "apron", "apronA", _rect(-100, Y0, 100, YW), (), None, None,
                 "airside", "apron", {})
    _ap, pm, st, _cl = _airport(wide, [RUNWAY, apron, _piece(2, "gap:0", _rect(-100, YW, -h, 200)),
                                       _piece(3, "gap:1", _rect(h, YW, 100, 200))], [])
    assert not pm.shape_joints and st.shapes.gap_joints == 0 and st.shapes.contours == 0
    far = [_vid(pm, xy) for xy in ((-100.0, 200.0), (100.0, 200.0))]
    assert all(pm.shape_of_vertex.get(v, NO_SHAPE) == NO_SHAPE for v in far)
    # a welded rim vertex is the apron's, and no pair inside the piece parts it
    rim = _vid(pm, (-100.0, YW))
    assert pm.shape_of_vertex[rim] == pm.shape_of_vertex[_vid(pm, (-100.0, Y0))]
    assert not S.straddles(pm, (rim, far[0])) and not S.straddles(pm, far)


def test_a_neck_inside_a_piece_earns_no_contour(law):
    """A dumbbell PIECE with a 6 m neck over a 4 m bench."""
    ring = _dumbbell(6.0)[1].ring
    _ap, pm, st, _cl = _airport(law, [RUNWAY, _piece(1, "gap:2", ring)], [], dem=MOUTH_BENCH)
    assert not pm.shape_joints and st.shapes.contours == 0
    assert not S.straddles(pm, (_vid(pm, (-150.0, Y0)), _vid(pm, (150.0, Y0))))


def test_a_piece_beside_a_standing_neck_leaves_the_standing_labels_alone(law):
    """The piece is out of the pavement union: a standing dumbbell keeps its
    two shapes and its earned joint when a piece fills the notch under the
    neck (in the union it made the neck 55 m wide and the dumbbell one body)."""
    cells = _dumbbell(10.0, "stub")
    _ap, base, _st, _cl = _airport(law, cells, [], dem=MOUTH_BENCH)
    _ap, pm, st, _cl = _airport(law, cells + [_piece(2, "gap:1", _rect(-15, Y0, 15, 165))], [],
                                dem=MOUTH_BENCH)
    corners = [(-150.0, Y0), (-150.0, Y1), (150.0, Y0), (150.0, Y1), (-15.0, Y1), (15.0, Y1)]

    def partition(m):
        labs = [m.shape_of_vertex[_vid(m, xy)] for xy in corners]
        return [[i == j for j in labs] for i in labs]
    assert partition(pm) == partition(base) and st.shapes.bodies == 2
    assert len(base.shape_joints) == 1 and len(pm.shape_joints) >= 1
