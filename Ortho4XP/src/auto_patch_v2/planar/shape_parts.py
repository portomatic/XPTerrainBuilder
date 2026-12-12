"""A PACK PIECE IS ONE SHAPE BY KIND (spec §55 (15) rule A+C) — the labels
of the §53 pieces, beside ``planar/shapes`` as the apron law
(``shape_airside``) and the mouth weld (``shape_mouths``) are.

08k labels standing pavement: the pavement UNION is eroded by half the mouth
and a vertex takes the nearest surviving body, because the map must FIND a
standing apron's terraces.  A piece narrower than the mouth at a neck was
split into two bodies that way, a contour cut through its one face and every
row across it withdrawn (MEASURED at HECA: a 4.95 m step over 3.2 m at a
neck); a piece is connected pavement (owner RULINGS 2026-12-12c).

THE RULE.  (1) A piece's faces are left OUT of the pavement union
(``planar.shapes._label_pavement``): the standing faces are labelled as on
the map without the piece.  (2) After the standing labelling every piece
(``model.planar.gap_piece_of``) mints ONE label, taken by every vertex of its
faces that is not network and that no standing face labelled — a WELDED RIM
vertex keeps the standing label.  (3) The shape of a piece's FACE is its own,
by kind, never the vertex majority (a sliver along an apron would take the
apron's shape and the body datum would drop the piece's own vertices).  (4) A
pair inside one piece is one shape whatever labels its rim carries
(``model.planar.shares_gap_part``, read by ``straddles`` and
``declarable_pairs``)."""
from __future__ import annotations

import typing as _t

from ..model.planar import NO_SHAPE, PlanarMap, face_vertex_set, gap_piece_of

__all__ = ["label_gap_parts", "part_shape_of_face"]


def label_gap_parts(pm: PlanarMap, label: dict[int, int],
                    N: _t.AbstractSet[int]) -> dict[int, int]:
    """Rule 2: mint one label per piece INTO ``label`` and return
    ``{piece face id: its label}`` (empty without one).  Pieces in ref
    order, so the labels are deterministic."""
    faces = sorted((key, fid) for fid, f in pm.faces.items()
                   if (key := gap_piece_of(f.ref)) is not None)
    if not faces:
        return {}
    first = max(label.values(), default=NO_SHAPE) + 1
    of_part: dict[str, int] = {}
    out: dict[int, int] = {}
    for key, fid in faces:
        lab = of_part.setdefault(key, first + len(of_part))
        out[fid] = lab
        for v in sorted(face_vertex_set(pm, pm.faces[fid])):
            if v not in N:
                label.setdefault(v, lab)        # a welded rim vertex keeps the standing label
    return out


def part_shape_of_face(part_label: _t.Mapping[int, int], label: _t.Mapping[int, int],
                       find: _t.Callable[[int], int]) -> dict[int, int]:
    """Rule 3: ``{piece face id: its shape}`` through the welds
    (``find``).  A piece none of whose vertices carries its label (every one
    welded or network) has no shape of its own and is left to the vertex
    majority."""
    carried = set(label.values())
    return {fid: s for fid, lab in part_label.items() if (s := find(lab)) in carried}
