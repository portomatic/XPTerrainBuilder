"""WHAT CARRIES A LINK (pads architecture review 2026-12-15 §4 stage 1 (1),
``frames/padarch/REVIEW.md``): the facts the link test reads to tell a
trench from a deck, on the ``[outline_groups] link_grid_m`` grid.

A link whose level hangs a storey under our ground reads SUNK
(``outline_links``); a viaduct's piers reach as far under its zero as a
trench's floor does, so the link test also asks what its BODY cells
(``outline_nodes.BODY``; fences, railings, hanging lines and sheets are no
body) stand for:

* RAISED: the body's authored bottom (``min_y``, its own frame, no lift)
  is over a storey -- a walkway on its own;
* CARRIED OVER ITS ZERO: its file reads as a deck on piers
  (``deck_signature.elevated_deck``, the reading the partition already
  holds) with its plate over a storey -- a viaduct's.  A trench shell's
  floor slab can read as a deck too; its plate is within a storey of its
  zero, so it is not carried.

:func:`lift` keeps, per link-grid cell a body over its zero covers, the
highest raised bottom and the highest carried plate of the bodies there
(``-inf``: none); :func:`reader` reads them, and the hanging lines' own
cells, back at grid cells.  The storey is applied by the reader's caller.
Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import typing as _t

import numpy as np

__all__ = ["lift", "reader"]


def _node_heights(nd: _t.Any, cache: _t.Any, law: _t.Any) -> tuple[np.ndarray, np.ndarray]:
    """``(raised, carried)`` per node of ``nd`` (module doc): its authored
    bottom, and its file's plate height where the file is a deck on piers
    (``-inf`` otherwise)."""
    from .deck_signature import elevated_deck
    n = len(nd.place)
    raised = np.fromiter((float(nd.shapes[k].min_y[c]) for k, c in
                          zip(nd.place.tolist(), nd.comp.tolist(), strict=True)),
                         dtype=float, count=n)
    carried = np.full(n, -np.inf)
    path = np.asarray(nd.rows.path, dtype=object)[nd.place] if n else np.zeros(0, object)
    for p in sorted(set(path.tolist())):
        got = elevated_deck(cache, p, law)
        if got.deck:
            carried[path == p] = float(got.plane_y)
    return raised, carried


def lift(nd: _t.Any, cache: _t.Any, law: _t.Any, grid: _t.Any
         ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """``(cell keys, raised y, carried y)``: every link-grid cell (an
    ``outline_decks`` key, sorted) of a body whose bottom or carried plate
    stands over its zero, with the highest of each there (module doc)."""
    from .outline_decks import _cells_of
    raised, carried = _node_heights(nd, cache, law)
    up = np.flatnonzero((raised > 0.0) | (carried > 0.0))
    if not len(up):
        z = np.zeros(0)
        return z.astype(np.int64), z, z
    pairs, inv = np.unique(np.column_stack((raised[up], carried[up])), axis=0,
                           return_inverse=True)
    inv = inv.ravel()
    o = np.argsort(nd.owner, kind="stable")
    own = nd.owner[o]
    keys, ry, cy = [], [], []
    for j, (a, b) in enumerate(pairs.tolist()):
        js = up[inv == j]
        lo, hi = np.searchsorted(own, js), np.searchsorted(own, js + 1)
        t = np.concatenate([o[x:y] for x, y in zip(lo.tolist(), hi.tolist(), strict=True)])
        k = _cells_of(nd.tri[t], grid)
        keys.append(k)
        ry.append(np.full(len(k), a))
        cy.append(np.full(len(k), b))
    k, ry, cy = np.concatenate(keys), np.concatenate(ry), np.concatenate(cy)
    o = np.argsort(k, kind="stable")
    k, ry, cy = k[o], ry[o], cy[o]
    u, at = np.unique(k, return_index=True)
    return u, np.maximum.reduceat(ry, at), np.maximum.reduceat(cy, at)


def reader(support: tuple) -> "_t.Callable | None":
    """``f(rows, cols) -> (body, raised y, carried y)`` at global link-grid
    cells, from an ``Outline.support`` ``(keys, raised, carried, hanging
    keys)``; ``None`` for an outline drawn without it."""
    if not support:
        return None
    from .outline_decks import _key
    keys, ry, cy, hang = support

    def read(rows: np.ndarray, cols: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        k = _key(rows, cols)
        body = ~np.isin(k, hang)
        if not len(keys):
            none = np.full(len(k), -np.inf)
            return body, none, none.copy()
        i = np.clip(np.searchsorted(keys, k), 0, len(keys) - 1)
        hit = keys[i] == k
        return body, np.where(hit, ry[i], -np.inf), np.where(hit, cy[i], -np.inf)
    return read
