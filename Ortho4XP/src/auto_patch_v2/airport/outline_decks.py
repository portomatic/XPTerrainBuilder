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

THE RULE: such decks are drawn on their own.  A STATION piece -- a deck
body whose own drawn plan lies over or bears on (its cells or their eight
neighbours on the link grid) exactly ONE other group -- rides that group
(owner RULINGS 2026-12-14d: "a platform rides its station"; only the deck
or track BETWEEN stations is a link).  Then a deck group whose outline
meets no other group or ONE (a road deck at its terminal, 13a's wanted
case) joins it; one meeting two or more is a group of its own, as a cut
long connector is.  MEASURED at LGAV (14c without stations): the station
platforms went with the track, post bottoms +8.51 m at
37.9368073,23.9457346, 4.72 m at 37.9367006,23.9462949.  Tunnels and pits
stay where their outline puts them (RULINGS 2026-12-14c).  Nothing here
names a pack, an object or an airport."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

import numpy as np

__all__ = ["deck_nodes", "subset", "merged", "stations", "join"]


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


def _cells_of(tri: np.ndarray, grid: _t.Any) -> tuple[np.ndarray, np.ndarray]:
    """``(rows, cols)`` on the link grid of points every ``grid.step`` /2
    over the frame triangles ``tri`` ``(t, 6)`` (corners included)."""
    h = grid.step / 2.0
    pts = [tri[:, 0:2], tri[:, 2:4], tri[:, 4:6]]
    for t in tri:
        a, b, c = t[0:2], t[2:4], t[4:6]
        n = int(np.ceil(max(np.hypot(*(b - a)), np.hypot(*(c - a)), np.hypot(*(c - b))) / h))
        if n < 2:
            continue
        i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1), indexing="ij")
        ok = i + j <= n
        u, v = i[ok] / n, j[ok] / n
        pts.append(a + np.outer(u, b - a) + np.outer(v, c - a))
    p = np.concatenate(pts)
    return grid.cells(p[:, 0], p[:, 1], grid.step)


def stations(nd: _t.Any, deck: np.ndarray, ras: _t.Any, final: np.ndarray,
             first: int, grid: _t.Any) -> np.ndarray:
    """``ras.node`` with each deck body that lies over or bears on exactly
    ONE other final group given that group's raw label (module doc, THE
    RULE: a platform rides its station)."""
    own = (ras.lab > 0) & (ras.lab < first)
    at: dict[tuple[int, int], dict[int, int]] = {}
    for r, c, lb in zip(ras.rows[own].tolist(), ras.cols[own].tolist(),
                        ras.lab[own].tolist(), strict=True):
        at.setdefault((r, c), {})[int(final[lb])] = int(lb)
    node = ras.node.copy()
    for j in np.flatnonzero(deck).tolist():
        rr, cc = _cells_of(nd.tri[nd.owner == j], grid)
        met: dict[int, int] = {}
        for r, c in set(zip(rr.tolist(), cc.tolist(), strict=True)):
            for dr in (-1, 0, 1):
                for dc in (-1, 0, 1):
                    met.update(at.get((r + dr, c + dc), {}))
        if len(met) == 1:
            node[j] = next(iter(met.values()))
    return node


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
