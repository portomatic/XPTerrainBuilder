"""THE GROUP STAMP ON EVERY PAD, AT ITS MINT (one-pad architecture review
2026-12-15 §1 rows 21, 38; owner RULINGS 2026-12-15b (1): "a group has ONE
pad").

Each pad the evidence names (``classify/evidence``: roots, outline
additions, level pieces) is stamped with the group it is a piece of, where
it is minted: the VIEW GROUP whose outline holds more than half of it
(``model/outline_pad.group_outlines``), read as the group record that holds
most of that view group's parts (``Airport.group_records``; a connector cut
parts one view group into records, its largest takes the pad); else the
record holding most parts of the cluster piece it overlaps most (the
mint's own pieces, ``evidence.cluster_pad_pieces``: the reading the seat's
vote made through a second mint).  The seat reads the stamp
(``constraints/group_pads``); a pad neither holds is unstamped and its
owner is voted as before -- counted, so the vote's population is visible
(target 0).

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import typing as _t
from collections import Counter

from shapely.geometry import Polygon

__all__ = ["LEVEL_KEY", "STAMP_KEY", "pad_groups"]

#: the pad cell's evidence key carrying its group (a record gid)
STAMP_KEY = "group"
#: a level piece's evidence key carrying its level (the record's ``y``)
LEVEL_KEY = "group_level_y"


def _record_of_view(airport: _t.Any) -> dict[int, int]:
    """``view gid -> record gid``: the record holding most of the view
    group's parts."""
    view = getattr(getattr(airport, "partition", None), "footprint", None)
    if view is None or getattr(view, "outline", None) is None:
        return {}
    gof = view.group_of()
    votes: dict[int, Counter] = {}
    for rec in getattr(airport, "group_records", None) or ():
        for p in rec.pids:
            g = gof.get(int(p))
            if g is not None:
                votes.setdefault(int(g), Counter())[int(rec.gid)] += 1
    return {g: min(v.items(), key=lambda kv: (-kv[1], kv[0]))[0] for g, v in votes.items()}


def _by_piece(airport: _t.Any, pads: _t.Sequence[tuple[str, Polygon]],
              pieces: _t.Sequence[tuple[tuple, Polygon]]) -> dict[str, int]:
    """``pad base ref -> record gid`` through the mint's cluster pieces
    (module doc): the piece overlapping the pad most, its parts' record."""
    from shapely.strtree import STRtree

    from ..model.planar import pad_base_ref
    rec_of: dict[int, int] = {int(p): int(r.gid)
                              for r in getattr(airport, "group_records", None) or ()
                              for p in r.pids}
    if not pieces or not rec_of:
        return {}
    polys = [q for _p, q in pieces]
    tree = STRtree(polys)
    out: dict[str, Counter] = {}
    for ref, q in pads:
        best, area = None, 0.0
        for j in tree.query(q, predicate="intersects"):
            a = polys[int(j)].intersection(q).area
            if a > area:
                best, area = int(j), a
        if best is None:
            continue
        votes = Counter(rec_of[int(p)] for p in pieces[best][0] if int(p) in rec_of)
        if votes:
            g = min(votes.items(), key=lambda kv: (-kv[1], kv[0]))[0]
            out.setdefault(pad_base_ref(ref), Counter())[g] += area
    return {r: min(c.items(), key=lambda kv: (-kv[1], kv[0]))[0] for r, c in out.items()}


def pad_groups(airport: _t.Any, pads: _t.Sequence[tuple[str, Polygon]],
               pieces: _t.Sequence[tuple[tuple, Polygon]] = ()) -> dict[str, int]:
    """``pad base ref -> record gid`` (module doc) for every pad of ``pads``
    a view outline holds more than half of, else a cluster piece of
    ``pieces`` (``(pids, polygon)``) overlaps."""
    return {**_by_piece(airport, pads, pieces), **_by_outline(airport, pads)}


def _by_outline(airport: _t.Any, pads: _t.Sequence[tuple[str, Polygon]]) -> dict[str, int]:
    """``pad base ref -> record gid`` for every pad a view outline holds
    more than half of (module doc)."""
    from shapely.strtree import STRtree

    from ..geom.outline_pads import outline_polygon
    from ..model.outline_pad import group_outlines
    from ..model.planar import pad_base_ref
    rec_of = _record_of_view(airport)
    if not rec_of or not pads:
        return {}
    to_xy = airport.frame.entry()
    outs = [(int(o.gid), outline_polygon(o.rings, to_xy)) for o in group_outlines(airport)
            if int(o.gid) in rec_of]
    outs = [(g, q) for g, q in outs if q is not None and not q.is_empty]
    if not outs:
        return {}
    polys = [q for _g, q in outs]
    tree = STRtree(polys)
    got: dict[str, Counter] = {}
    for ref, q in pads:
        best, area = None, 0.0
        for j in tree.query(q, predicate="intersects"):
            a = polys[int(j)].intersection(q).area
            if a > area:
                best, area = int(j), a
        if best is not None and area > 0.5 * q.area:
            got.setdefault(pad_base_ref(ref), Counter())[rec_of[outs[best][0]]] += q.area
    return {r: min(c.items(), key=lambda kv: (-kv[1], kv[0]))[0] for r, c in got.items()}
