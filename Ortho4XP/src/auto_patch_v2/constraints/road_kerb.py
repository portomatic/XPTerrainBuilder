"""A ROAD LEADS ITS OWN KERB (owner RULINGS 2026-12-12a "roads lead"; spec
``groundside-all-pavement-one-solve-spec-20261212.md``, master decision of
16:10Z): the rim a lot or a pack piece shares with a road is the ROAD's, and
along it the road's own caps govern.  The lot's cap binds inside the lot and
from the kerb into it.  Measured HECA: Airport Road -1219 (10 %) was held to
the 5 % of the lot sharing its south kerb, so a lift ran down it half as steep
and twice as far.

ONE predicate, read by the generator (``constraints/roads``), the windows
(``constraints/pad_road_reach``), the verify stage and the census."""
from __future__ import annotations

import typing as _t

__all__ = ["road_edges", "kerb_pairs"]

_Ids = _t.Sequence[_t.Hashable]


def road_edges(rings: _t.Iterable[tuple[str, _Ids]]) -> dict[frozenset, str]:
    """``{a ring edge's two vertices: the road it belongs to}`` over the open
    rings ``(ref, vertex ids)`` of the road faces; a road's faces (``<ref>#k``)
    are one road."""
    return {frozenset((ids[k - 1], ids[k])): str(ref).split("#", 1)[0]
            for ref, ids in rings for k in range(len(ids))}


def kerb_pairs(ids: _Ids, edges: _t.Mapping[frozenset, str]) -> set[tuple[int, int]]:
    """The index pairs ``(i, j)``, ``i < j``, of one open lot ring that run
    ALONG one road's kerb: every ring edge between them is that road's.  A
    ring one road encloses keeps its chords, which cross the lot."""
    n = len(ids)
    lead = [edges.get(frozenset((ids[k], ids[(k + 1) % n]))) for k in range(n)]
    whole = len(set(lead)) == 1
    out: set[tuple[int, int]] = set()
    for i, road in enumerate(lead):
        k = i
        while road is not None and lead[k % n] == road and k - i < (1 if whole else n):
            k += 1
            j = k % n
            out.add((min(i, j), max(i, j)))
    return out
