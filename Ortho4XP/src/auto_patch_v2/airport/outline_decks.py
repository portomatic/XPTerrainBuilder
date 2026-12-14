"""AN ELEVATED DECK NEVER JOINS TWO GROUPS (owner RULINGS 2026-12-14c; the
outline groups, 13a (3)).

An elevated deck or track -- a people mover's guideway, a rail viaduct --
is a link the rail system already handles (``deck_profile``: flat inside
each building it enters, the track's grade between), so drawn from above it
must not weld the buildings it runs between into one group.  MEASURED at
OMDB: Concourse D's people-mover deck (one flat face of 16,077 m2, its
underside 8.3 m over the ground) was the ONLY link between Terminal 1 and
Concourse D, and with the metro deck it made one 6.3 km group whose pad the
airport gate dropped (the Concourse D apron rose 1.64 m).

WHICH DECK: the rail system's own recognition, read on the plan -- a member
the object stage names a deck (``placement_family.member_is_deck``, the
test ``deck_profile`` reads as ``body_class == "deck"``) whose drawn plan is
LONG (``deck_profile.long_plan``: the deck warp's own length and
elongation) -- and whose verdict is the author's hard-deck OBJECT
(``deck_kind == "flag"``, the ``ATTR_hard_deck`` surface
``overpass_deck`` reads), never a building the signature pass found a deck
plate in (``"signature"``): a building carrying a deck is a building, and
joins.  MEASURED: with the signature verdict in, KATL's Terminal F models
(380-446 bodies each, a drive deck inside) were cut from their terminal (a
new 15 m seat disagreement, post bottoms -10.5 m at 33.64100,-84.41682);
KPHX shows the split the rule wants (``SkyTrain`` flag, ``Terminal4``
signature).

THE RULE: such decks are drawn on their own; a deck group whose outline
meets no other group or ONE (a road deck at its terminal, 13a's wanted
case) joins it; one meeting two or more is a group of its own, as a cut
long connector is.  Tunnels and pits stay where their outline puts them
(RULINGS 2026-12-14c).  Nothing here names a pack, an object or an
airport."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

import numpy as np

__all__ = ["deck_nodes", "subset", "merged", "join"]


def deck_nodes(nd: _t.Any, units: _t.Sequence[_t.Any]) -> np.ndarray:
    """Per node of ``nd`` (``outline_nodes._Nodes``): is it a body of a
    long elevated deck (module doc)?"""
    from .deck_profile import long_plan
    from .placement_family import member_is_deck
    decks = {str(m.id) for u in units for m in u.members
             if member_is_deck(m) and getattr(m, "deck_kind", "") == "flag"}
    out = np.zeros(len(nd.place), dtype=bool)
    if not decks or not len(out):
        return out
    row_id = np.asarray(nd.rows.ids, dtype=object)[nd.rows.row[nd.place]]
    cand = np.flatnonzero([str(r) in decks for r in row_id.tolist()])
    if not len(cand):
        return out
    tri_of = nd.owner
    for k in np.unique(nd.place[cand]).tolist():
        mine = cand[nd.place[cand] == k]
        t = nd.tri[np.isin(tri_of, mine)]
        if long_plan(np.column_stack((t[:, 0::2].ravel(), t[:, 1::2].ravel()))):
            out[mine] = True
    return out


def subset(nd: _t.Any, keep: np.ndarray) -> _t.Any:
    """``nd`` with only the nodes ``keep`` (their triangles re-owned)."""
    idx = np.flatnonzero(keep)
    new = np.full(len(keep), -1, dtype=np.int64)
    new[idx] = np.arange(len(idx))
    t = keep[nd.owner]
    return _dc.replace(nd, place=nd.place[idx], comp=nd.comp[idx], box=nd.box[idx],
                       pick=nd.pick[idx], bottom=nd.bottom[idx], tri=nd.tri[t],
                       owner=new[nd.owner[t]])


def merged(a: _t.Any, b: _t.Any, keep: np.ndarray, deck: np.ndarray) -> tuple:
    """``(raster, first deck label)``: raster ``a`` of the nodes ``keep``
    and raster ``b`` of the nodes ``deck`` as one, ``b``'s labels after
    ``a``'s; a query point takes ``a``'s group, else ``b``'s."""
    off = len(a.area) - 1
    node = np.zeros(len(keep), dtype=np.int64)
    node[keep] = a.node
    node[deck] = np.where(b.node > 0, b.node + off, 0)
    blab = np.where(b.lab > 0, b.lab + off, 0)
    query = np.where(a.query > 0, a.query, np.where(b.query > 0, b.query + off, 0))
    return _dc.replace(a, node=node, area=np.concatenate((a.area, b.area[1:])),
                       rows=np.concatenate((a.rows, b.rows)),
                       cols=np.concatenate((a.cols, b.cols)),
                       lab=np.concatenate((a.lab, blab)), query=query), off + 1


def join(final: np.ndarray, ras: _t.Any, first: int) -> np.ndarray:
    """``final`` with each deck group (raw label ``>= first``) that meets
    at most ONE other group (its cells or their eight neighbours) mapped to
    it; a deck meeting two or more keeps its own (module doc)."""
    if first >= len(final):
        return final
    out = final.copy()
    own = ras.lab < first
    at: dict[tuple[int, int], set[int]] = {}
    for r, c, lb in zip(ras.rows[own].tolist(), ras.cols[own].tolist(),
                        ras.lab[own].tolist(), strict=True):
        if lb:
            at.setdefault((r, c), set()).add(int(final[lb]))
    meets: dict[int, set[int]] = {}
    deck = ~own
    for r, c, lb in zip(ras.rows[deck].tolist(), ras.cols[deck].tolist(),
                        ras.lab[deck].tolist(), strict=True):
        got = meets.setdefault(int(lb), set())
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                got |= at.get((r + dr, c + dc), set())
    for lb, got in meets.items():
        if len(got) == 1:
            out[lb] = next(iter(got))
    return out
