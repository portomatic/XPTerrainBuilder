"""ONE PIECE TABLE PER GROUP (pads architecture review 2026-12-15 §4 stage 2;
owner RULINGS 2026-12-15b and addenda, 2026-12-14a (1), 2026-12-14d,
2026-12-15f (1), 2026-12-09l).

The record reads a group's levels once (``airport/underside_levels``) and
the planar stage used to read them again per cutter -- the slicer, the
level pieces, the graded sheets -- each with its own keep-off and its own
level read.  This module labels the group's water cells ONCE, at the
record (``airport/group_record._with_levels``), into the PIECES of its one
pad: ``model/group_record.Piece`` (kind root | level | sheet).  Rules, in
order:

1. LEVEL: an accepted lower level (``Level.accepted``) owns its cells.
2. SHEET (15f (1), 12-09l): FLOORED cells strictly between two of the
   group's levels (its root and its accepted lower levels), 4-connected
   where neighbours differ by at most ``SHEET_STEP_M`` and ``grade_max`` x
   the cell (``sheet_level``'s join), from ``level_min_m2``, whose lowest
   and highest cells meet the two levels' cells: ONE sheet piece reaching
   both, ``y`` the upper level, ``y_floor`` the lower -- walled or not.
   Its WALLS are its own: an unlabelled cell beside it (within
   ``SHEET_WALL_M``) read within its height range joins it, so no strip of
   a level runs along the ramp beside it.
3. RIDES (14a (1), 15b addendum 2, 14d): a cell of no level, read within
   one storey of an accepted lower level (and more than ``split_m`` under
   the root) and plan-connected to its cells, joins that level's piece --
   a platform or a slab standing in the level's storey, a skirt hanging
   under it.  An unaccepted level a storey or less over an accepted one is
   no level; the pad runs under it.
4. REMAINDER: the unlabelled cells, 4-connected, join the neighbouring
   piece (the root among them) whose level their read stands nearest --
   the median of their floored cells, else of all of them; a sheet's level
   is the span between its two -- the root on a tie or with no neighbour.
   A garage floor 1.8 m over its group's lower level, cut off from it by
   wall feet hanging past the level's storey, is that level's, never the
   root's 9 m over it (KATL lane llevelkatl: the root won every remainder
   it touched and stood such a floor -- and the descending roadway beside
   it -- on the root pad, roads stepping 10 m at its edges).

A piece's ``y`` is the ground its pad stands at (``classify/level_pieces
.level_ground``: the level's floor less its lift within a storey): the
ONE number the level piece, the pad's ``y_k`` and the sheet's pins read.

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import typing as _t

import numpy as np

__all__ = ["label_pieces"]

ROOT = -1
_NONE = -2


def _adjacent(g: _t.Any) -> "tuple[np.ndarray, np.ndarray]":
    """Every 4-adjacent cell pair ``(a, b)`` of the grid ``g`` (indices into
    the cells), each pair once."""
    a, b = [], []
    at = g.at
    for di, dj in ((1, 0), (0, 1)):
        i, j = g.gi + di, g.gj + dj
        ok = (i < g.shape[0]) & (j < g.shape[1])
        k = np.nonzero(ok)[0]
        q = at[i[k], j[k]]
        hit = q >= 0
        a.append(k[hit])
        b.append(q[hit])
    return np.concatenate(a), np.concatenate(b)


def _components(mask: np.ndarray, a: np.ndarray, b: np.ndarray,
                join: "np.ndarray | None" = None) -> np.ndarray:
    """A component label per cell (``-1`` off ``mask``) over the adjacent
    pairs ``(a, b)`` both under ``mask`` (and ``join`` where given)."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    n = len(mask)
    ok = mask[a] & mask[b]
    if join is not None:
        ok &= join
    m = coo_matrix((np.ones(int(ok.sum())), (a[ok], b[ok])), shape=(n, n))
    out = connected_components(m, directed=False)[1].astype(np.int64)
    out[~mask] = -1
    return out


def _sheets(c: _t.Any, g: _t.Any, lab: np.ndarray, a: np.ndarray, b: np.ndarray,
            lvl: _t.Sequence[float], kw: _t.Mapping) -> list[tuple[int, int, np.ndarray]]:
    """Rule 2: ``(upper, lower, cells)`` of each sheet; ``lvl`` the touch of
    each label (``lvl[0]`` the root's, label ``ROOT``; ``lvl[k + 1]`` level
    ``k``'s)."""
    from ..geom.underside_map import SHEET_STEP_M
    from .underside_levels import LEVEL_DZ
    h = c.h
    lo, hi = min(lvl), max(lvl)
    surf = np.asarray(c.surf, bool) & np.isfinite(h)
    cand = (lab == _NONE) & surf & (h > lo - LEVEL_DZ) & (h < hi + LEVEL_DZ)
    if not cand.any():
        return []
    dz = min(float(SHEET_STEP_M), float(kw["grade_max"]) * g.s)
    with np.errstate(invalid="ignore"):
        smooth = np.abs(h[a] - h[b]) <= dz + 1e-9
    comp = _components(cand, a, b, smooth)
    reach = LEVEL_DZ + dz + 1e-9
    # each component's touching labelled neighbours, height-continuous
    with np.errstate(invalid="ignore"):
        near = np.abs(h[a] - h[b]) <= reach
    out = []
    for k in np.unique(comp[comp >= 0]):
        cells = np.nonzero(comp == k)[0]
        if len(cells) * g.s * g.s < float(kw["min_m2"]) - 1e-9:
            continue
        inside = comp == k
        sa = inside[a] & ~inside[b] & near & (lab[b] != _NONE)
        sb = inside[b] & ~inside[a] & near & (lab[a] != _NONE)
        touch = set(lab[b[sa]].tolist()) | set(lab[a[sb]].tolist())
        ys = sorted(((lvl[t + 1], t) for t in touch), key=lambda v: v[0])
        if len(ys) < 2:
            continue
        hh = h[cells]
        (y_lo, t_lo), (y_hi, t_hi) = ys[0], ys[-1]
        if abs(float(hh.min()) - y_lo) > reach or abs(float(hh.max()) - y_hi) > reach:
            continue
        out.append((t_hi, t_lo, cells))
    return out


#: how far a sheet's walls reach beside it (m): a ramp wall's thickness
SHEET_WALL_M = 2.0


def _walls(h: np.ndarray, lab: np.ndarray, a: np.ndarray, b: np.ndarray,
           cells: np.ndarray, k: int, s: float) -> np.ndarray:
    """Sheet ``k``'s ``cells`` with its walls (module doc, rule 2): the
    unlabelled cells within :data:`SHEET_WALL_M` of it read inside its
    height range (``LEVEL_DZ`` either side), labelled ``k`` in ``lab``."""
    from .underside_levels import LEVEL_DZ
    lo, hi = float(np.nanmin(h[cells])) - LEVEL_DZ, float(np.nanmax(h[cells])) + LEVEL_DZ
    with np.errstate(invalid="ignore"):
        ok = (lab == _NONE) & (h >= lo) & (h <= hi)
    out = [cells]
    for _ in range(max(1, int(round(SHEET_WALL_M / s)))):
        mine = lab == k
        nb = np.unique(np.concatenate([b[mine[a]], a[mine[b]]]))
        nb = nb[ok[nb] & (lab[nb] == _NONE)]
        if not len(nb):
            break
        lab[nb] = k
        out.append(nb)
    return np.concatenate(out)


def label_pieces(c: _t.Any, g: _t.Any, root: float,
                 lows: _t.Sequence[tuple[float, np.ndarray]], kw: _t.Mapping
                 ) -> tuple[np.ndarray, list[tuple[str, int, int, np.ndarray]]]:
    """The piece labels (module doc) of the water cells ``c`` on grid ``g``:
    ``(label per cell, pieces)``; ``root`` the root's touch, ``lows`` each
    accepted lower level's ``(touch, cells)``; ``kw``: ``split_m``,
    ``storey``, ``grade_max``, ``min_m2``.  A label is ``ROOT`` (-1) or an
    index into ``pieces``: ``(kind, upper, lower, cells)`` with ``upper`` /
    ``lower`` the level indices (``-1`` the root; a level's own index
    twice)."""
    n = len(c.h)
    h = np.asarray(c.h, float)
    lab = np.full(n, _NONE, dtype=np.int64)
    pieces: list[tuple[str, int, int, np.ndarray]] = []
    lvl = [float(root)]
    for k, (t, cells) in enumerate(lows):                      # 1. LEVEL
        free = cells[lab[cells] == _NONE]
        lab[free] = k
        pieces.append(("level", k, k, free))
        lvl.append(float(t))
    from .underside_levels import LEVEL_DZ
    split, storey = float(kw["split_m"]), float(kw["storey"])
    with np.errstate(invalid="ignore"):
        lab[(lab == _NONE) & (np.abs(h - root) <= LEVEL_DZ)] = ROOT
    a, b = _adjacent(g)
    nlev = len(pieces)
    for up, lo, cells in _sheets(c, g, lab, a, b, lvl, kw):   # 2. SHEET
        lab[cells] = len(pieces)
        pieces.append(("sheet", up, lo, _walls(h, lab, a, b, cells, len(pieces), g.s)))
    with np.errstate(invalid="ignore"):
        lab[(lab == _NONE) & (np.abs(h - root) <= split)] = ROOT
    for k in sorted(range(nlev), key=lambda k: lvl[k + 1]):   # 3. RIDES
        t = lvl[k + 1]
        with np.errstate(invalid="ignore"):
            band = ((lab == _NONE) & (h >= t - storey) & (h <= min(t + storey, root - split)))
        mask = band | (lab == k)
        comp = _components(mask, a, b)
        mine = np.unique(comp[lab == k])
        take = np.nonzero(band & np.isin(comp, mine[mine >= 0]))[0]
        if len(take):
            lab[take] = k
            pieces[k] = ("level", k, k, np.concatenate([pieces[k][3], take]))
    rest = lab == _NONE                                        # 4. REMAINDER
    if rest.any():
        comp = _components(rest, a, b)
        surf = np.asarray(c.surf, bool)
        for q in np.unique(comp[comp >= 0]):
            inside = comp == q
            nb = np.concatenate([lab[b[inside[a] & ~inside[b]]], lab[a[inside[b] & ~inside[a]]]])
            cells = np.nonzero(inside)[0]
            to = _nearest(h, surf, cells, np.unique(nb[nb != _NONE]), lvl, pieces)
            lab[cells] = to
            if to != ROOT:
                kind, up, lo, had = pieces[to]
                pieces[to] = (kind, up, lo, np.concatenate([had, cells]))
    return lab, pieces


def _nearest(h: np.ndarray, surf: np.ndarray, cells: np.ndarray, nb: np.ndarray,
             lvl: _t.Sequence[float], pieces: _t.Sequence[tuple]) -> int:
    """Rule 4 (module doc): of the labels ``nb`` beside the remainder
    ``cells``, the one whose level (``lvl[0]`` the root's, ``lvl[k + 1]``
    level ``k``'s; a sheet's the span between its two) stands nearest their
    read; ``ROOT`` on a tie or with none."""
    if not len(nb):
        return ROOT
    own = h[cells][surf[cells]]
    own = own[np.isfinite(own)]
    if not len(own):
        own = h[cells][np.isfinite(h[cells])]
    if not len(own):
        return ROOT if (nb == ROOT).any() else int(nb[0])
    y = float(np.median(own))

    def gap(k: int) -> float:
        if k == ROOT:
            return abs(y - lvl[0])
        _kind, up, lo, _c = pieces[k]
        a, b = sorted((lvl[up + 1], lvl[lo + 1]))
        return max(a - y, 0.0, y - b)
    return int(min(nb.tolist(), key=lambda k: (gap(k), k != ROOT, k)))


def level_ground(y: float, lift: float, storey: float) -> float:
    """The ground a level stands on (module doc): its floor ``y`` less its
    ``lift`` when that lies in ``(0, storey)``, else ``y``."""
    return float(y) - float(lift) if 0.0 < float(lift) < float(storey) else float(y)


def record_pieces(c: _t.Any, g: _t.Any, root: float, lows: _t.Sequence[tuple[_t.Any, _t.Any]],
                  kw: _t.Mapping, rings: _t.Callable, centre: _t.Callable) -> tuple:
    """The record's :class:`~model.group_record.Piece` table (module doc):
    ``lows`` each accepted lower level as ``(water level, Level)``;
    ``rings(cells)`` / ``centre(cells)`` the record's plan writers."""
    from ..model.group_record import Piece
    storey = float(kw["storey"])
    lab, raw = label_pieces(c, g, root, [(w.touch, w.cells) for w, _lv in lows], kw)
    ys = [round(level_ground(lv.y, lv.lift, storey), 3) for _w, lv in lows]

    def y_of(k: int) -> float:
        return round(float(root), 3) if k < 0 else ys[k]
    a2 = g.s * g.s
    out = []
    rc = np.nonzero(lab == ROOT)[0]
    if len(rc):
        out.append(Piece("root", y_of(-1), y_of(-1), round(len(rc) * a2, 1), rings(rc),
                         centre(rc)))
    for kind, up, lo, cells in raw:
        if len(cells):
            out.append(Piece(kind, y_of(up), y_of(lo), round(len(cells) * a2, 1),
                             rings(cells), centre(cells)))
    return tuple(out)
