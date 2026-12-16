"""A MAPPED ROAD LEADS THE GAP PIECE IT CROSSES (owner RULINGS 2026-12-12a;
spec ``groundside-one-solve-architecture-20261212.md`` §3 M1): the §53 gap
piece is replaced by itself less the ribbons minted through it.

Each connected remainder is admitted by the gap mint's own test
(``gap_mint.admitted``: the area floor and the one-lane disc) and is a gap
piece like the one it came from -- its role, kind and evidence, the first
(largest) under the piece's ref, the others numbered on.  A remainder under
the floor is not pavement and is dropped, as at the mint.  Only §53 gap
pieces are cut: a piece classed APRON (§59, ``gapapron``) is stage-1 airside
and a ribbon keeps off it."""
from __future__ import annotations

import dataclasses as _dc

import shapely
from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

from ..law import Law
from ..model.planar import GAP_PREFIX, is_gap_ref
from .evidence import polygon_parts
from .gap_mint import admitted
from .rules import Rules

__all__ = ["carve_gap_pieces", "gap_ground"]


def gap_ground(cells):
    """The ground of every §53 gap piece on ``cells`` (empty without one)."""
    return unary_union([Polygon(c.ring, c.holes) for c in cells if is_gap_ref(c.ref)])


def _mint_ref(c) -> str:
    """The gap mint's serial ref ``c`` carries: its own ``gap:`` ref, a gap
    apron's ``gap_ref``; empty for any other cell."""
    if is_gap_ref(c.ref):
        return c.ref
    return str((getattr(c, "evidence", None) or {}).get("gap_ref", ""))


def carve_gap_pieces(cells: list, ribbons: list, law: Law, rules: Rules
                     ) -> dict[str, float]:
    """Cut every gap piece of ``cells`` by the ``ribbons`` (polygons) laid
    through it, in place (module docstring); the cells are renumbered by
    position, as the mint numbers them.  Returns the counts."""
    stats = {"gap_pieces_carved": 0, "gap_piece_parts": 0, "gap_carve_parts_added": 0,
             "gap_carve_pieces_dropped": 0, "gap_carved_m2": 0.0, "gap_carve_dropped_m2": 0.0}
    if not ribbons:
        return stats
    tree = STRtree(ribbons)
    # a split piece keeps its serial before ``#`` (``gap:0#1``; OTHH capture
    # on lonepad4 e86d2088c: ValueError); a gap-apron part keeps its mint
    # serial as ``gap_ref``, so it is numbered past too (HECA: a carved part
    # took ``gap:58``, the last mint serial, a gap apron's)
    serial = 1 + max((int(r.split(":")[1].split("#")[0]) for r in map(_mint_ref, cells)
                      if r), default=-1)
    out: list = []
    more: list = []
    for c in cells:
        piece = Polygon(c.ring, c.holes) if is_gap_ref(c.ref) else None
        hit = [] if piece is None else tree.query(piece, predicate="intersects").tolist()
        rest = None if not hit else shapely.set_precision(
            piece.difference(unary_union([ribbons[i] for i in hit])),
            rules.cells.snap_grid_m)
        if rest is None or piece.area - rest.area < rules.cells.min_area_m2:
            out.append(c)
            continue
        parts = sorted(polygon_parts(rest), key=lambda q: (
            -round(q.area), round(q.bounds[0], 2), round(q.bounds[1], 2)))
        kept = [q for q in parts if admitted(q, law)]
        stats["gap_pieces_carved"] += 1
        stats["gap_piece_parts"] += len(kept)
        stats["gap_carve_parts_added"] += max(0, len(kept) - 1)
        stats["gap_carve_pieces_dropped"] += not kept
        stats["gap_carved_m2"] += float(piece.area - rest.area)
        stats["gap_carve_dropped_m2"] += float(rest.area - sum(q.area for q in kept))
        for k, q in enumerate(kept):
            ref = c.ref if k == 0 else f"{GAP_PREFIX}:{serial}"
            serial += k > 0
            (out if k == 0 else more).append(_dc.replace(
                c, ref=ref, ring=tuple(q.exterior.coords)[:-1],
                holes=tuple(tuple(h.coords)[:-1] for h in q.interiors),
                evidence={**dict(c.evidence), "area_m2": float(q.area)}))
    cells[:] = [_dc.replace(c, id=k) for k, c in enumerate([*out, *more])]
    return stats
