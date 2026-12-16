"""A LONG THIN LINK SPLITS ITS GROUP (owner RULINGS 2026-12-13a (3), first
pass ruled 02:38Z; spec ``outline-groups-spec-20261213.md`` §2.2): a
people mover joins two buildings only where they can share one height.

On one group's mask on the ``[outline_groups] link_grid_m`` grid:

* the parts narrower than twice ``link_half_width_m`` are its THIN regions;
  what is left, in pieces of at least ``link_core_min_m2`` with an inner
  radius of at least ``link_core_min_radius_m``, are its BUILDINGS;
* a thin region within ``link_touch_m`` of two buildings is a LINK; its
  GAP is the shortest distance between the two;
* a building's NEED is the median, over a ``link_ring_m`` ring inside its
  edge, of our ground less the pack's own level there (the lowest bottom
  of the pieces under ``link_level_piece_max_m2`` on a
  ``link_level_grid_m`` grid: ``outline_groups``);
* two buildings stay one group when the gap is at most ``link_min_gap_m``,
  a need is unreadable, or the needs differ by at most one storey
  (``law.tables.storey_m``); joining is transitive.  Otherwise the group
  SPLITS AT THE LINK: each building set is a group, the cut link a group of
  its own, every other thin region goes with its nearest building;
* a SUNK link -- its own need, read the same way over its cells, more than
  a storey over the lower need of the buildings it touches: the pack's
  level there hangs a storey under theirs -- is a trench, not a people
  mover.  (A need is our ground, MSL, less a level in the pack's own frame,
  so it carries the airport's elevation; only a difference of needs is a
  height, as in the storey rule above.  Read absolute, every link of an
  airport over a storey above sea level read sunk: KATL, lonepad6.)  The
  shell standing in for it is dropped before the
  terrain is shaped (owner RULINGS 2026-12-12m (1)), so it cuts nothing: the
  buildings it touches stay one group (a station with the terminal it is
  linked to, 12-12m (2); owner 2026-12-15T13:15Z "a single outline that
  includes the station and the terminal it's linked to") and its cells
  leave the outline.  An ELEVATED link is never sunk (pads architecture
  review 2026-12-15 §4 stage 1 (1)): more than half of its BODY cells
  (``outline_support``) belong to bodies RAISED (authored bottom over a
  storey) or CARRIED OVER THEIR ZERO (a deck on piers, its plate over a
  storey) -- a viaduct's piers hang under our ground as a trench does; it
  stands over our ground and cuts by the storey rule (13a (3), 14d).

The prototype the owner reviewed (``frames/planoutline/links.py``) gave
two cut links of one group ONE label; here each is its own group (13a:
"the group splits at the link").  Nothing here names an airport."""
from __future__ import annotations

import dataclasses as _dc
import math
import typing as _t

import numpy as np

__all__ = ["link_rules", "split"]


@_dc.dataclass(frozen=True)
class _LinkRules:
    """The link test's numbers in GRID CELLS (module doc)."""

    grid_m: float
    half_w: float
    min_gap: float
    group_min: float
    core_min: float
    core_radius: float
    touch: int
    ring: int
    level_step: int
    piece_max_m2: float
    storey_m: float


def link_rules(law: _t.Any) -> _LinkRules:
    """The bound law's :class:`_LinkRules`."""
    from ..law.tables import storey_m
    og = law.tables.structures.outline_groups
    g = float(og.link_grid_m)
    return _LinkRules(g, float(og.link_half_width_m) / g, float(og.link_min_gap_m) / g,
                     float(og.link_group_min_m2) / (g * g),
                     float(og.link_core_min_m2) / (g * g),
                     float(og.link_core_min_radius_m) / g,
                     int(round(float(og.link_touch_m) / g)),
                     int(round(float(og.link_ring_m) / g)),
                     max(1, int(round(float(og.link_level_grid_m) / g))),
                     float(og.link_level_piece_max_m2), float(storey_m(law)))


@_dc.dataclass(frozen=True)
class _Link:
    """One link found: the two buildings (labels of :func:`split`'s map, or
    the building set they joined), each one's need, the gap (m), whether
    it split the group, and where it is (global grid row, column)."""

    a: int
    b: int
    need_a: "float | None"
    need_b: "float | None"
    gap_m: float
    split: bool
    at: tuple[float, float]
    #: the label of the cut link in :func:`split`'s map (0: not cut)
    label: int = 0
    #: the link's own need (module doc), its BODY area and the parts of it
    #: raised / carried over their zero (m², ``outline_support``) and
    #: whether it read SUNK (a trench: joined, its cells gone)
    need: "float | None" = None
    body_m2: tuple[float, float, float] = (0.0, 0.0, 0.0)
    sunk: bool = False

    @property
    def dz(self) -> "float | None":
        return (None if self.need_a is None or self.need_b is None
                else float(self.need_a - self.need_b))


def _needs(ol: np.ndarray, ids: _t.Sequence[int], r: _LinkRules, oy: int, ox: int,
           level: np.ndarray, ground: _t.Callable) -> dict[int, "float | None"]:
    """Each building's need (module doc)."""
    from scipy import ndimage as ndi
    out: dict[int, float | None] = {}
    for i in ids:
        m = ol == i
        e = m & ~ndi.binary_erosion(m, iterations=r.ring)
        ys, xs = np.nonzero(e)
        gy, gx = ys + oy, xs + ox
        li = np.clip(gy // r.level_step, 0, level.shape[0] - 1)
        lj = np.clip(gx // r.level_step, 0, level.shape[1] - 1)
        z = level[li, lj]
        ok = np.isfinite(z)
        if not ok.any():
            out[i] = None
            continue
        g = np.asarray(ground(gy[ok], gx[ok]), dtype=float)
        d = g - z[ok]
        d = d[np.isfinite(d)]
        out[i] = float(np.median(d)) if len(d) else None
    return out


def _body(cells: np.ndarray, oy: int, ox: int, support: "_t.Callable | None",
          storey: float) -> tuple[int, int, int]:
    """``(BODY cells, raised, carried)`` of one link's ``cells`` (its box's
    mask): a cell raised over a storey is not counted carried."""
    if support is None:
        return 0, 0, 0
    ys, xs = np.nonzero(cells)
    body, raised, carried = support(ys + oy, xs + ox)
    up = body & (raised > storey)
    on = body & ~up & (carried > storey)
    return int(body.sum()), int(up.sum()), int(on.sum())


def _sunk(rl: np.ndarray, regs: _t.Mapping[int, "float | None"], r: _LinkRules, oy: int,
          ox: int, level: np.ndarray, ground: _t.Callable,
          support: "_t.Callable | None" = None) -> dict[int, tuple]:
    """Per link of ``regs`` (link -> the lower readable need of the buildings
    it touches) ``(own need, (BODY, raised, carried) cells, sunk)`` (module
    doc): sunk when its own need is over that need by a storey and it is
    not elevated (more than half its BODY cells raised or carried)."""
    need = _needs(rl, list(regs), r, oy, ox, level, ground)
    out: dict[int, tuple] = {}
    for reg, base in regs.items():
        b = _body(rl == reg, oy, ox, support, r.storey_m)
        deep = need[reg] is not None and base is not None and need[reg] - base > r.storey_m
        out[reg] = (need[reg], b, deep and not 2 * (b[1] + b[2]) > b[0])
    return out


def split(mask: np.ndarray, oy: int, ox: int, level: np.ndarray,
          ground: _t.Callable[[np.ndarray, np.ndarray], np.ndarray],
          r: _LinkRules, support: "_t.Callable | None" = None
          ) -> "tuple[np.ndarray | None, list[_Link]]":
    """``(map, links)`` of one group's ``mask`` (its box on the global
    grid, top-left cell ``(oy, ox)``): ``map`` the box's cells labelled
    1.. by the new groups (0 outside the mask) or ``None`` when the group
    does not split; ``level`` the pack's own level on the global
    ``level_step`` grid; ``ground(rows, cols)`` our ground at global cells;
    ``support(rows, cols)`` the bodies' ``(body, raised, carried)`` there
    (``outline_support.reader``; ``None``: no link reads elevated)
    (module doc)."""
    from scipy import ndimage as ndi
    pad = int(math.ceil(max(r.half_w, r.ring, r.touch))) + 2
    mk = np.pad(mask, pad)
    oy, ox = oy - pad, ox - pad
    d = ndi.distance_transform_edt(mk)
    core = d > r.half_w
    op = (ndi.distance_transform_edt(~core) <= r.half_w) & mk
    ol, k = ndi.label(op, np.ones((3, 3)))
    if k < 2:
        return None, []
    idx = np.arange(1, k + 1)
    sz = np.bincount(ol.ravel(), minlength=k + 1)[1:]
    deep = np.asarray(ndi.maximum(d, ol, idx), dtype=float)
    ids = [int(i) for i, s, q in zip(idx, sz, deep, strict=True) if s >= r.core_min and q >= r.core_radius]
    if len(ids) < 2:
        return None, []
    keep = np.isin(ol, ids)
    rest = mk & ~keep
    rl, _rk = ndi.label(rest, np.ones((3, 3)))
    grown = ndi.grey_dilation(np.where(keep, ol, 0), size=(2 * r.touch + 1,) * 2)
    q = (grown > 0) & (rl > 0)
    touch: dict[int, set[int]] = {}
    for a, b in set(zip(rl[q].tolist(), grown[q].tolist(), strict=True)):
        touch.setdefault(a, set()).add(b)
    need = _needs(ol, ids, r, oy, ox, level, ground)
    low = {reg: min((need[i] for i in t if need[i] is not None), default=None)
           for reg, t in touch.items() if len(t) >= 2}
    read = _sunk(rl, low, r, oy, ox, level, ground, support)
    sunk = {reg for reg, v in read.items() if v[2]}
    par = {i: i for i in ids}

    def f(i: int) -> int:
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    thin: list[tuple[float, int, int, int]] = []
    far: dict[int, np.ndarray] = {}
    for reg, t in sorted(touch.items()):
        t = sorted(t)
        if len(t) < 2:
            continue
        for i in t:
            if i not in far:
                far[i] = ndi.distance_transform_edt(ol != i)
        for x in range(len(t)):
            for y in range(x + 1, len(t)):
                gap = float(far[t[x]][ol == t[y]].min())
                thin.append((gap, reg, t[x], t[y]))
    for gap, reg, i, j in thin:
        dz = None if need[i] is None or need[j] is None else need[i] - need[j]
        if gap <= r.min_gap or dz is None or abs(dz) <= r.storey_m or reg in sunk:
            par[f(i)] = f(j)
    roots = sorted({f(i) for i in ids})
    cut = sorted({reg for gap, reg, i, j in thin if gap > r.min_gap and f(i) != f(j)})
    cut_label = {reg: len(roots) + 1 + n for n, reg in enumerate(cut)}
    links = []
    for gap, reg, i, j in thin:
        if gap <= r.min_gap:
            continue
        ys, xs = np.nonzero(rl == reg)
        own, b, deep = read[reg]
        a = r.grid_m * r.grid_m
        links.append(_Link(1 + roots.index(f(i)), 1 + roots.index(f(j)), need[i], need[j],
                          gap * r.grid_m, f(i) != f(j),
                          (float(ys.mean() + oy), float(xs.mean() + ox)),
                          cut_label.get(reg, 0) if f(i) != f(j) else 0,
                          own, (b[0] * a, b[1] * a, b[2] * a), deep))
    if len(roots) < 2 and not sunk:
        return None, links
    lm = np.zeros(mk.shape, np.int32)
    for i in ids:
        lm[ol == i] = 1 + roots.index(f(i))
    cutm = np.isin(rl, cut) if cut else np.zeros(mk.shape, bool)
    gone = np.isin(rl, sorted(sunk)) if sunk else np.zeros(mk.shape, bool)
    free = mk & ~keep & ~cutm & ~gone
    near_i = ndi.distance_transform_edt(lm == 0, return_distances=False, return_indices=True)
    near = lm[near_i[0], near_i[1]]
    lm[free] = near[free]
    for reg, lab in cut_label.items():
        lm[rl == reg] = lab
    lm[~mk | gone] = 0
    return lm[pad:pad + mask.shape[0], pad:pad + mask.shape[1]], links
