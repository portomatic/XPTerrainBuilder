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
(RULINGS 2026-12-14c).

A DECK MEETING TWO OR MORE GROUPS RIDES ITS STATION (owner RULINGS
2026-12-14d: "a platform rides its station"; only the deck between stations
is a link; spec ``station-rule-spec-20261214.md``), on the link grid,
"meets" being a cell or one of its eight neighbours (:func:`ride`):

* a STATION is a raw non-deck group passing the link law's building test
  (``[outline_groups] link_core_min_m2``, ``link_core_min_radius_m``);
* a SPAN is a deck body meeting two or more stations with, along its
  principal axis, a free interval of at least ``link_min_gap_m`` between
  the stretches of two stations that is also longer than its longest
  stretch at one; each span is a group of its own;
* the component's other bodies, joined where they meet, are its PIECES;
  each rides the one station or span it meets most (ties: the station,
  the larger, the lower label); a piece riding a station (a PLATFORM) is in
  that station's group;
* ABSORB (13a, 13f): a raw non-deck group that is no station and meets a
  platform is in that platform's station's group, whatever the loose-piece
  rule said.

The body is the atom: a deck mesh reaching two stations is a span whole.
MEASURED at LGAV (round 4, a body test against ANY group): lamp groups of
13-90 cells counted as stations and tore bodies off their structures.
Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

import numpy as np

__all__ = ["deck_nodes", "subset", "merged", "join", "ride"]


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


def _met(final: np.ndarray, ras: _t.Any, first: int) -> dict[int, set[int]]:
    """Per deck group (raw label ``>= first``) the final groups it meets
    (its cells or their eight neighbours)."""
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
    return meets


def join(final: np.ndarray, ras: _t.Any, first: int) -> np.ndarray:
    """``final`` with each deck group (raw label ``>= first``) that meets
    at most ONE other group (its cells or their eight neighbours) mapped to
    it; a deck meeting two or more keeps its own (module doc)."""
    if first >= len(final):
        return final
    out = final.copy()
    for lb, got in _met(final, ras, first).items():
        if len(got) == 1:
            out[lb] = next(iter(got))
    return out


# -- a deck meeting two or more groups rides its station (RULINGS 2026-12-14d)

_M = 1 << 32
_OFFS = tuple(dr * _M + dc for dr in (-1, 0, 1) for dc in (-1, 0, 1))


def _key(r: np.ndarray, c: np.ndarray) -> np.ndarray:
    """One int64 per link-grid cell."""
    return (np.asarray(r, np.int64) + 2) * _M + (np.asarray(c, np.int64) + 2)


def _rc(k: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return k // _M - 2, k % _M - 2


def _table(keys: np.ndarray, labs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """A cell -> label lookup (the LAST label given a cell wins)."""
    u, i = np.unique(np.asarray(keys, np.int64)[::-1], return_index=True)
    return u, np.asarray(labs, np.int64)[::-1][i]


def _look(tab: tuple, keys: np.ndarray) -> np.ndarray:
    """The labels of ``tab`` at ``keys`` (0: none)."""
    u, v = tab
    if not len(u):
        return np.zeros(len(keys), np.int64)
    i = np.clip(np.searchsorted(u, keys), 0, len(u) - 1)
    return np.where(u[i] == keys, v[i], 0)


def _around(tab: tuple, keys: np.ndarray) -> np.ndarray:
    """``(n, 9)``: the labels of ``tab`` in each cell's 3 x 3."""
    return np.stack([_look(tab, keys + o) for o in _OFFS], axis=1).reshape(len(keys), 9)


def _cells_of(tri: np.ndarray, grid: _t.Any) -> np.ndarray:
    """The link-grid cells (keys) of points every ``grid.step`` / 2 over
    the frame triangles ``tri`` ``(t, 6)``, corners included."""
    if not len(tri):
        return np.zeros(0, np.int64)
    h = grid.step / 2.0
    a, b, c = tri[:, 0:2], tri[:, 2:4], tri[:, 4:6]
    edge = np.max([np.hypot(*(b - a).T), np.hypot(*(c - a).T), np.hypot(*(c - b).T)], axis=0)
    n = np.maximum(1, np.ceil(edge / h).astype(np.int64))
    pts = [a, b, c]
    for k in np.unique(n[n >= 2]).tolist():
        i, j = np.meshgrid(np.arange(k + 1), np.arange(k + 1), indexing="ij")
        ok = i + j <= k
        u, v = i[ok] / k, j[ok] / k
        at = n == k
        aa, ba, ca = a[at], (b - a)[at], (c - a)[at]
        pts.append((aa[:, None, :] + u[None, :, None] * ba[:, None, :]
                    + v[None, :, None] * ca[:, None, :]).reshape(-1, 2))
    p = np.concatenate(pts)
    r, cc = grid.cells(p[:, 0], p[:, 1], grid.step)
    return np.unique(_key(r, cc))


def _station(ras: _t.Any, lb: int, first: int, rules: _t.Any, seen: dict) -> bool:
    """Raw group ``lb`` is a non-deck group passing the link law's building
    test (module doc)."""
    if lb in seen:
        return seen[lb]
    from scipy import ndimage as ndi
    ok = 0 < lb < first and float(ras.area[lb]) >= rules.core_min * rules.grid_m ** 2
    if ok:
        m = ras.lab == lb
        r, c = ras.rows[m], ras.cols[m]
        img = np.zeros((int(r.max() - r.min()) + 3, int(c.max() - c.min()) + 3), bool)
        img[r - r.min() + 1, c - c.min() + 1] = True
        ok = float(ndi.distance_transform_edt(img).max()) >= rules.core_radius
    seen[lb] = bool(ok)
    return seen[lb]


def _is_span(keys: np.ndarray, near: np.ndarray, stations: _t.Iterable[int],
             grid: _t.Any, gap_m: float) -> bool:
    """A body's cells ``keys`` (their 3 x 3 raw labels ``near``) make a
    SPAN (module doc): its stretches at the stations along its principal
    axis leave a free interval of ``gap_m`` or more, longer than any one."""
    r, c = _rc(keys)
    e, n = grid.centre(r, c, grid.step)
    xy = np.column_stack((e, n))
    xy = xy - xy.mean(axis=0)
    if len(xy) < 2:
        return False
    along = xy @ np.linalg.svd(xy, full_matrices=False)[2][0]
    iv = sorted((float(along[h].min()), float(along[h].max()))
                for h in ((near == s).any(axis=1) for s in stations) if h.any())
    if len(iv) < 2:
        return False
    longest = max(b - a for a, b in iv)
    end = iv[0][1]
    for a, b in iv[1:]:
        if a - end >= gap_m and a - end > longest:
            return True
        end = max(end, b)
    return False


def _pieces(cells: dict[int, np.ndarray]) -> list[list[int]]:
    """The bodies ``cells`` (node -> keys) joined where they meet."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    js = list(cells)
    if not js:
        return []
    keys = np.concatenate([cells[j] for j in js])
    who = np.concatenate([np.full(len(cells[j]), i + 1) for i, j in enumerate(js)])
    tab = _table(keys, who)
    near = _around(tab, keys)
    a = np.repeat(who, 9)
    b = near.ravel()
    k = b > 0
    m = coo_matrix((np.ones(int(k.sum())), (a[k] - 1, b[k] - 1)), shape=(len(js), len(js)))
    o = np.argsort(keys, kind="stable")
    same = np.flatnonzero(keys[o][1:] == keys[o][:-1])
    m = m + coo_matrix((np.ones(len(same)), (who[o][same] - 1, who[o][same + 1] - 1)),
                       shape=(len(js), len(js)))
    _n, lab = connected_components(m, directed=False)
    out: dict[int, list[int]] = {}
    for i, g in enumerate(lab.tolist()):
        out.setdefault(g, []).append(js[i])
    return list(out.values())


def _body_cells(nd: _t.Any, js: _t.Sequence[int], grid: _t.Any) -> dict[int, np.ndarray]:
    """Node -> its link-grid cells (keys), for the nodes ``js``."""
    o = np.argsort(nd.owner, kind="stable")
    own = nd.owner[o]
    out = {}
    for j in js:
        a, b = np.searchsorted(own, (j, j + 1))
        out[int(j)] = _cells_of(nd.tri[o[a:b]], grid)
    return out


def _fill(cov: tuple, keys: np.ndarray) -> np.ndarray:
    """The labels of ``cov`` at ``keys``, a cell it does not cover taking
    its nearest covered cell's (as ``split_links`` does)."""
    got = _look(cov, keys)
    miss = got == 0
    if miss.any() and len(cov[0]):
        from scipy.spatial import cKDTree
        tree = cKDTree(np.column_stack(_rc(cov[0])))
        got[miss] = cov[1][tree.query(np.column_stack(_rc(keys[miss])))[1]]
    return got


def ride(nd: _t.Any, deck: np.ndarray, ras: _t.Any, final: np.ndarray, first: int,
         grid: _t.Any, rules: _t.Any, q: "np.ndarray | None" = None
         ) -> tuple[_t.Any, np.ndarray]:
    """``(raster, final)`` after :func:`join`: each deck component meeting
    two or more groups split into its spans and its pieces, each piece
    riding the station or span it meets most, and the non-station groups a
    platform meets absorbed into its station (module doc).  New raw labels
    are appended; ``node``, ``lab`` and ``query`` (``q``: the frame query
    points) are rewritten.  A component meeting one group or none, or no
    station, is left as it is."""
    if first >= len(final):
        return ras, final
    branch = sorted(lb for lb, got in _met(final, ras, first).items() if len(got) >= 2)
    if not branch:
        return ras, final
    own = (ras.lab > 0) & (ras.lab < first)
    otab = _table(_key(ras.rows[own], ras.cols[own]), ras.lab[own])
    seen: dict[int, bool] = {}
    gap_m = float(rules.min_gap) * float(rules.grid_m)
    node, lab, query = ras.node.copy(), ras.lab.copy(), ras.query.copy()
    area, fin = [float(a) for a in ras.area], [int(f) for f in final]
    absorb: dict[int, dict[int, int]] = {}
    for lb in branch:
        js = np.flatnonzero(deck & (ras.node == lb)).tolist()
        cells = {j: k for j, k in _body_cells(nd, js, grid).items() if len(k)}
        near = {j: _around(otab, k) for j, k in cells.items()}
        st = sorted({int(v) for j in cells for v in np.unique(near[j]).tolist()
                     if _station(ras, int(v), first, rules, seen)})
        if not st:
            continue
        to: dict[int, int] = {}
        spans = [j for j in cells if _is_span(cells[j], near[j], st, grid, gap_m)]
        for j in spans:
            to[j] = len(area)
            area.append(0.0)
            fin.append(to[j])
        stab = _table(np.concatenate([cells[j] for j in spans] or [np.zeros(0, np.int64)]),
                      np.concatenate([np.full(len(cells[j]), to[j]) for j in spans]
                                     or [np.zeros(0, np.int64)]))
        per_station: dict[int, int] = {}
        for piece in _pieces({j: k for j, k in cells.items() if j not in to}):
            pk = np.unique(np.concatenate([cells[j] for j in piece]))
            pn = _around(otab, pk)
            best = [(-int((pn == s).any(axis=1).sum()), 0, -float(ras.area[s]), s) for s in st]
            if spans:
                sn = _around(stab, pk)
                best += [(-int((sn == to[j]).any(axis=1).sum()), 1, -float(len(cells[j])),
                          to[j]) for j in spans]
            cnt, kind, _a, tgt = min(best)
            if not cnt:
                label = lb
            elif kind:
                label = tgt
            else:
                if tgt not in per_station:
                    per_station[tgt] = len(area)
                    area.append(0.0)
                    fin.append(int(final[tgt]))
                label = per_station[tgt]
                for v in np.unique(pn).tolist():
                    if v and v < first and not _station(ras, int(v), first, rules, seen):
                        by = absorb.setdefault(int(v), {})
                        by[tgt] = by.get(tgt, 0) + int((pn == v).any(axis=1).sum())
            for j in piece:
                to[j] = label
        order = spans + [j for j in cells if j not in spans]
        cov = _table(np.concatenate([cells[j] for j in order]),
                     np.concatenate([np.full(len(cells[j]), to[j]) for j in order]))
        idx = np.flatnonzero(ras.lab == lb)
        lab[idx] = _fill(cov, _key(ras.rows[idx], ras.cols[idx]))
        for j in js:
            if j in to:
                node[j] = to[j]
            else:
                r, c = grid.cells(nd.pick[j:j + 1, 0], nd.pick[j:j + 1, 1], grid.step)
                node[j] = _fill(cov, _key(r, c))[0]
        qi = np.flatnonzero(ras.query == lb) if q is not None else np.zeros(0, np.int64)
        if len(qi):
            r, c = grid.cells(q[qi, 0], q[qi, 1], grid.step)
            query[qi] = _fill(cov, _key(r, c))
        whole = area[lb]
        area[lb] = 0.0
        got, cnt = np.unique(lab[idx], return_counts=True)
        for g, k in zip(got.tolist(), cnt.tolist(), strict=True):
            area[g] = whole * k / max(1, len(idx))
    out = np.asarray(fin, dtype=np.int64)
    for v, by in sorted(absorb.items()):
        tgt = int(final[max(by, key=lambda s: (by[s], -s))])
        if out[v] == v:
            out[out == v] = tgt
        else:
            out[v] = tgt
    return _dc.replace(ras, node=node, area=np.asarray(area, dtype=float), lab=lab,
                       query=query), out
