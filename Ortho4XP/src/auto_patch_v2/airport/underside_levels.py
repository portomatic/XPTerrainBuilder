"""THE FLAT LEVELS OF A GROUP'S UNDERSIDE (owner RULINGS 2026-12-03e,
2026-12-04a (2)/(3), 12-04f, 12-04i, 12-04k; spec ``one-seat-b2b-20261204``
C1/C2).

Owner 2026-12-04T15:29Z: "if we have the outline of the pad, we're simply
slicing it into several pads based on the underside we already read, and each
one is set at the flat elevation read from the underside map".  This module is
the READING; ``planar/low_slices`` cuts the pad and ``constraints/group_pads``
pins each slice at its block's level + ``y``.

THE MAPS' GROUPS (:func:`map_groups`): every underside map
(``Airport.undersides``, ``airport/unit_underside``) belongs to the seat's
group (``airport/group_routing.seat_groups``) most of its cluster's parts are
in.  A map whose parts are mostly ADAPTED (``group_routing._adapted_pids``,
12-04k (1): they adapt per part) is no group's, and a group that takes no
seat (``skip``) owns no map.

THE CONTACTS (:func:`group_contacts`): a group's ground-contact cells (the
plan ``P`` with a ``tread``, else a ``foot``; one per plan cell, the lowest
where two of its maps stack, :func:`_lowest`), each with its contact height
``h`` (authored ``y``, the group's one frame: a group is rigid, 12-04b (1)),
whether it is FLOORED (a ``tread``: a near-horizontal surface the ground
meets; a wall's foot has none) and its cell side.

THE LEVELS (:func:`flat_levels`, C2), over the floored cells of one pad, on
the map grid with no dilation: the fullest 0.5 m bin seeds a height ``y0``
(the median within :data:`LEVEL_DZ` of it); the cells within
:data:`LEVEL_DZ` of ``y0`` split into 4-connected PIECES.  A piece is a
level when it holds ``min_m2`` (~50 m2, 12-04a (3)), its fitted plane
slopes at most ``pad_slope_max`` and its p5..p95 spread is at most
:data:`LEVEL_DZ`; its ``y`` is the median.  Levels closer than
``floor_split_m`` (0.5 m, 12-03e) merge into the larger.  A small or sloped
piece joins the adjacent LOWER level it touches, else the ground pad.  More
than :data:`MANY_LEVELS` levels on one pad read again at
:data:`MANY_MIN_M2` (logged ``underside_levels: many``).  Walls alone never
make a level (12-04a (3)).

THE GROUND LINE (:func:`ground_line`, C1, 12-04i): an at-grade floor
raised ``0 < y < one storey`` keeps the object's ``y = 0`` on the ground, so
its pad level is ``0``; ``y <= 0`` keeps ``y``.

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t
from collections import Counter

import numpy as np

# C1's ground line and the seat's root read live in ``geom/underside_map``
# (the constraint layer reads them too); named here for this module's readers
from ..geom.underside_map import ground_line, root_level  # noqa: F401

__all__ = ["SOURCE", "LEVEL_DZ", "LEVEL_MIN_M2", "MANY_LEVELS", "MANY_MIN_M2",
           "flat_levels", "ground_line", "group_contacts", "group_read",
           "map_groups", "record_map_groups", "root_level", "water_law"]

#: the ``source`` of a low level the slicer registers (``planar/low_slices``)
SOURCE = "underside"
#: a contact height this close to a level's seed stands on it (m), and the
#: most a level's p5..p95 spread may be
LEVEL_DZ = 0.25
#: a floored level under this joins its neighbour's pad (12-04a (3), ~50 m2)
LEVEL_MIN_M2 = 50.0
#: more levels than this on one pad read again at :data:`MANY_MIN_M2`
MANY_LEVELS = 4
#: the backstop's least level area (``[building_pad] min_area_m2``'s 250 m2)
MANY_MIN_M2 = 250.0


@_dc.dataclass(frozen=True, eq=False)
class _Contacts:
    """One group's ground-contact cells: centres ``e``/``n`` (frame metres),
    contact height ``h`` (authored ``y``), ``floored`` and cell side
    ``step`` (m)."""

    e: np.ndarray
    n: np.ndarray
    h: np.ndarray
    floored: np.ndarray
    step: np.ndarray

    def take(self, mask: np.ndarray) -> "_Contacts":
        """The cells under ``mask``."""
        return _Contacts(self.e[mask], self.n[mask], self.h[mask], self.floored[mask],
                        self.step[mask])


@_dc.dataclass(frozen=True, eq=False)
class _Level:
    """One flat level: its ``y`` (median), area (m2) and the indices of its
    cells into the cells it was read from (its pieces and the small or
    sloped pieces that joined it)."""

    y: float
    area_m2: float
    cells: np.ndarray



def map_groups(airport: _t.Any, groups: _t.Mapping[int, int], skip: _t.Container[int],
               adapted: _t.Collection[int] = frozenset(),
               maps: "_t.Mapping | None" = None) -> dict[tuple, int]:
    """``map key -> gid`` (module doc, THE MAPS' GROUPS) over the underside
    maps, or over ``maps`` (``Airport.water``: every cluster's)."""
    pids_of = {str(c.id): frozenset(getattr(c, "pids", ()) or ())
               for c in getattr(airport, "clusters", None) or ()}
    out: dict[tuple, int] = {}
    if maps is None:
        maps = getattr(airport, "undersides", None) or {}
    for key, m in maps.items():
        pids = frozenset().union(*(pids_of.get(u, frozenset())
                                   for u in str(m.unit).split("+")))
        if adapted and 2 * len(pids & frozenset(adapted)) >= len(pids) > 0:
            continue
        votes = Counter(groups[p] for p in pids if p in groups and groups[p] not in skip
                        and p not in adapted)
        if votes:
            out[key] = votes.most_common(1)[0][0]
    return out


def _map_cells(m: _t.Any) -> "tuple[np.ndarray, ...] | None":
    g = m.layers
    tread = np.isfinite(g.tread)
    h = np.where(tread, g.tread, g.foot)
    ii, jj = np.nonzero(np.asarray(m.plan, dtype=bool) & np.isfinite(h))
    if not len(ii):
        return None
    e, n = g.centres(ii, jj)
    return (np.asarray(e, float), np.asarray(n, float), np.asarray(h[ii, jj], float),
            tread[ii, jj], np.full(len(ii), float(g.step)))


def _shift(airport: _t.Any, key: tuple, gid: int,
           ref: "_t.Mapping[int, float] | None") -> float:
    """The move of map ``key``'s heights into group ``gid``'s frame
    (``airport/group_frame``, architecture review I1): its water layers'
    frame ``zero`` less the group's ``P_ref``; 0 with either unread."""
    w = (getattr(airport, "water", None) or {}).get(key)
    if ref is None or gid not in ref or w is None or getattr(w, "zero", None) is None:
        return 0.0
    return float(w.zero) - float(ref[gid])


def group_contacts(airport: _t.Any, by_map: _t.Mapping[tuple, int],
                   ref: "_t.Mapping[int, float] | None" = None) -> dict[int, _Contacts]:
    """``gid -> its contact cells`` over the maps ``by_map`` assigns
    (:func:`map_groups`); ``ref`` (gid -> ``P_ref``): every height in its
    group's ONE frame (``airport/group_frame``), a several-family cluster
    read off its own framed map (``WaterLayers.seat``)."""
    maps = getattr(airport, "undersides", None) or {}
    water = getattr(airport, "water", None) or {}
    got: dict[int, list] = {}
    for key, gid in sorted(by_map.items(), key=lambda kv: str(kv[0])):
        framed = getattr(water.get(key), "seat", None) if ref is not None else None
        cells = _map_cells(framed if framed is not None else maps[key])
        if cells is not None:
            dz = _shift(airport, key, gid, ref)
            if dz:
                cells = (cells[0], cells[1], cells[2] + dz, *cells[3:])
            got.setdefault(gid, []).append(cells)
    return {g: _lowest(_Contacts(*(np.concatenate(a) for a in zip(*cs, strict=True))))
            for g, cs in got.items()}


def _lowest(c: _Contacts) -> _Contacts:
    """ONE GROUND PER PLAN CELL: where two of a group's maps read a contact
    in one cell (a deck its own cluster stands on, stacked over another --
    MEASURED KATL Terminal F: the road loop's upper deck at -8 over its
    lower road at -11 on one plan), the ground meets the LOWEST; the
    group is rigid, so the upper one stands on the lower."""
    s = float(np.max(c.step)) if len(c.step) else 1.0
    key = np.floor(c.e / s).astype(np.int64) * (1 << 32) + np.floor(c.n / s).astype(np.int64)
    order = np.lexsort((c.h, key))
    first = np.ones(len(order), dtype=bool)
    first[1:] = key[order][1:] != key[order][:-1]
    keep = np.zeros(len(key), dtype=bool)
    keep[order[first]] = True
    return c if keep.all() else c.take(keep)


def _pieces(e: np.ndarray, n: np.ndarray, step: float, eight: bool = False) -> np.ndarray:
    """A 4-connected (``eight``: 8-connected) piece label per cell on the
    grid of side ``step``."""
    from scipy import ndimage
    j = np.floor(e / step).astype(np.int64)
    i = np.floor(n / step).astype(np.int64)
    j -= j.min()
    i -= i.min()
    grid = np.zeros((int(i.max()) + 1, int(j.max()) + 1), dtype=bool)
    grid[i, j] = True
    lab, _n = ndimage.label(grid, structure=np.ones((3, 3), bool) if eight else None)
    return lab[i, j]


def _flat(e: np.ndarray, n: np.ndarray, h: np.ndarray, slope_max: float) -> bool:
    """A piece is FLAT: p5..p95 within :data:`LEVEL_DZ` and its fitted plane
    sloping at most ``slope_max`` (a single row of cells is not: its slope
    across is unread)."""
    p5, p95 = np.percentile(h, [5.0, 95.0])
    if p95 - p5 > LEVEL_DZ + 1e-9:
        return False
    A = np.column_stack([e - e.mean(), n - n.mean(), np.ones(len(h))])
    if len(h) < 3 or np.linalg.matrix_rank(A) < 3:
        return False            # one row of cells: its slope across is unread
    (a, b, _c), *_ = np.linalg.lstsq(A, h, rcond=None)
    return float(np.hypot(a, b)) <= slope_max + 1e-9


def _keys(ix: np.ndarray, e: np.ndarray, n: np.ndarray, step: float) -> set[tuple[int, int]]:
    """The grid keys of the cells ``ix``."""
    return set(zip(np.floor(e[ix] / step).astype(int).tolist(),
                   np.floor(n[ix] / step).astype(int).tolist(), strict=True))


def _touch(ka: set, b: np.ndarray, e: np.ndarray, n: np.ndarray, step: float) -> bool:
    """A cell of ``b`` (indices) is a 4-neighbour of a key in ``ka``."""
    for x, y in _keys(b, e, n, step):
        if {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} & ka:
            return True
    return False


def _read(c: _Contacts, slope_max: float, step: float, eight: bool = False
          ) -> list[tuple[float, float, np.ndarray, bool]]:
    """``(y, area, cells, flat)`` of every piece (module doc, THE LEVELS);
    ``eight``: pieces 8-connected."""
    h, a = c.h, c.step ** 2
    rest = np.ones(len(h), dtype=bool)
    out = []
    while rest.any():
        bins = np.round(h[rest] * 2.0) / 2.0
        vals, inv = np.unique(bins, return_inverse=True)
        mode = float(vals[int(np.argmax(np.bincount(inv, weights=a[rest])))])
        near = rest & (np.abs(h - mode) <= LEVEL_DZ)
        y0 = float(np.median(h[near])) if near.any() else mode
        cand = rest & (np.abs(h - y0) <= LEVEL_DZ)
        if not cand.any():
            cand = rest & (np.round(h * 2.0) / 2.0 == mode)
        idx = np.nonzero(cand)[0]
        lab = _pieces(c.e[idx], c.n[idx], step, eight)
        for k in np.unique(lab):
            ix = idx[lab == k]
            out.append((float(np.median(h[ix])), float(a[ix].sum()), ix,
                        _flat(c.e[ix], c.n[ix], h[ix], slope_max)))
        rest &= ~cand
    return out


def _merge(levels: list[tuple[float, float, np.ndarray]], split_m: float
           ) -> list[tuple[float, float, np.ndarray]]:
    """Levels closer than ``split_m`` are one, at the larger's ``y``."""
    out: list[list] = []
    for y, ar, ix in sorted(levels, key=lambda t: (-t[1], t[0])):
        for o in out:
            if abs(o[0] - y) < split_m:
                o[1] += ar
                o[2] = np.concatenate([o[2], ix])
                break
        else:
            out.append([y, ar, ix])
    return [(y, ar, ix) for y, ar, ix in out]


def flat_levels(c: _Contacts, *, slope_max: float, split_m: float,
                min_m2: float = LEVEL_MIN_M2, log: "list | None" = None) -> list[_Level]:
    """The flat levels of the FLOORED cells ``c`` (module doc, THE LEVELS),
    lowest first; every cell index is into ``c``."""
    fl = np.asarray(c.floored, dtype=bool)
    keep = np.nonzero(fl)[0]
    c = c.take(fl)
    if not len(c.h):
        return []
    step = float(np.max(c.step))
    pieces = _read(c, slope_max, step)
    for floor in (min_m2, max(min_m2, MANY_MIN_M2)):
        lv = _merge([(y, ar, ix) for y, ar, ix, ok in pieces if ok and ar >= floor], split_m)
        if len(lv) <= MANY_LEVELS:
            break
        if log is not None:
            log.append(f"underside_levels: many ({len(lv)} levels at {floor:g} m2)")
    taken = {i for _y, _a, ix in lv for i in ix.tolist()}
    joined: dict[int, list[np.ndarray]] = {}
    keys: dict[int, set] = {}

    def key_of(k: int) -> set:
        if k not in keys:
            keys[k] = _keys(lv[k][2], c.e, c.n, step)
        return keys[k]
    for y, _ar, ix, _ok in pieces:
        if ix[0] in taken:
            continue
        below = [k for k, (ly, _la, _lix) in enumerate(lv)
                 if ly < y and _touch(key_of(k), ix, c.e, c.n, step)]
        if below:
            joined.setdefault(max(below, key=lambda k: lv[k][0]), []).append(ix)
    out = []
    for k, (y, _ar, ix) in enumerate(lv):
        extra = joined.get(k, [])
        cells = np.concatenate([ix, *extra]) if extra else ix
        out.append(_Level(round(float(y), 3), round(float((c.step[cells] ** 2).sum()), 1),
                         keep[np.sort(cells)]))
    return sorted(out, key=lambda lv_: lv_.y)


# ---------------------------------------------------------------------------
# THE WATER-LINE LEVELS (owner RULINGS 2026-12-05b/d/e/f, 2026-12-07a (2)(3)
# (5)(6); spec one-seat-s2d §4, beta12-seating-core §2.3)
# ---------------------------------------------------------------------------


@_dc.dataclass(frozen=True, eq=False)
class _Water:
    """One group's water cells, ONE per plan cell (the lowest touch where
    its clusters stack, :func:`_lowest`): centres ``e``/``n`` (frame
    metres), touch ``h`` (authored ``y``), ``u`` the lowest surface
    (``nan`` none), ``surf`` (that surface is the first touch within
    :data:`LEVEL_DZ`, RULINGS 2026-12-05f (3)), ``wt`` the highest surface
    within the contact band over the touch, ``ubase`` the base of the
    part whose surface gave ``u``, ``stand`` the highest top of an upright
    over the cell (every stacked cluster's), cell side ``step`` and
    ``wall``: the cell's first touch is the BOTTOM EDGE of an upright face
    (``edge`` within :data:`LEVEL_DZ` of the touch; review
    beta12-r2-review §2: a door cell is a wall bottom, never an underside
    -- a belly, soffit, wing or slab; ``None``: every cell, a map read
    before the flag)."""

    e: np.ndarray
    n: np.ndarray
    h: np.ndarray
    u: np.ndarray
    surf: np.ndarray
    wt: np.ndarray
    ubase: np.ndarray
    stand: np.ndarray
    step: np.ndarray
    wall: "np.ndarray | None" = None
    #: per cell the partition unit (anchor family) of its touch
    #: (``airport/group_frame``; ``-1`` unknown, ``None`` unread)
    fam: "np.ndarray | None" = None

    def take(self, mask: np.ndarray) -> "_Water":
        """The cells under ``mask``."""
        return _Water(*(None if (v := getattr(self, f.name)) is None else v[mask]
                        for f in _dc.fields(self)))

    def walls(self) -> np.ndarray:
        """Per cell whether its first touch is a wall bottom (``wall``)."""
        return np.ones(len(self.h), bool) if self.wall is None else self.wall


def _water_cells(airport: _t.Any, by_map: _t.Mapping[tuple, int],
                 ref: "_t.Mapping[int, float] | None" = None) -> dict[int, _Water]:
    """``gid -> its water cells`` over the water maps ``by_map`` assigns
    (:func:`map_groups` with ``maps=airport.water``); ``ref`` (gid ->
    ``P_ref``): every height moved into its group's ONE frame
    (``airport/group_frame``, architecture review I1) BEFORE the stack."""
    maps = getattr(airport, "water", None) or {}
    got: dict[int, list] = {}
    for key, gid in sorted(by_map.items(), key=lambda kv: str(kv[0])):
        w = maps[key]
        ii, jj = np.nonzero(np.isfinite(w.wl))
        if not len(ii):
            continue
        e, n = w.centres(ii, jj)
        dz = _shift(airport, key, gid, ref)
        u, ed = w.under[ii, jj].astype(float) + dz, w.edge[ii, jj].astype(float) + dz
        h = np.fmin(u, ed)
        with np.errstate(invalid="ignore"):
            surf = np.isfinite(u) & ~(ed < u - LEVEL_DZ)
            wall = np.isfinite(ed) & (ed <= h + LEVEL_DZ)
        fam = getattr(w, "fam", None)
        fam = (np.asarray(fam[ii, jj], np.int64) if fam is not None else
               np.full(len(ii), int(getattr(w, "family", -1)), np.int64))
        got.setdefault(gid, []).append((
            np.asarray(e, float), np.asarray(n, float), h, u, surf,
            w.wtread[ii, jj].astype(float) + dz, w.ubase[ii, jj].astype(float) + dz,
            w.stand[ii, jj].astype(float) + dz,
            np.full(len(ii), float(w.step)), wall, fam))
    return {g: _stacked(_Water(*(np.concatenate(a) for a in zip(*cs, strict=True))))
            for g, cs in got.items()}


def _stacked(c: _Water) -> _Water:
    """The LOWEST touch per plan cell (:func:`_lowest`), each keeping the
    HIGHEST ``stand`` of every cell stacked there (what stands on a floor
    may be another cluster)."""
    s = float(np.max(c.step)) if len(c.step) else 1.0
    key = np.floor(c.e / s).astype(np.int64) * (1 << 32) + np.floor(c.n / s).astype(np.int64)
    uk, inv = np.unique(key, return_inverse=True)
    hi = np.full(len(uk), -np.inf)
    np.fmax.at(hi, inv, c.stand)
    return _lowest(_dc.replace(c, stand=hi[inv]))


class _Grid:
    """The group's cells on the coarsest step: ``at[i, j]`` the cell index
    (-1 none); window helpers."""

    def __init__(self, c: _Water) -> None:
        self.s = float(np.max(c.step))
        j = np.floor(c.e / self.s).astype(np.int64)
        i = np.floor(c.n / self.s).astype(np.int64)
        self.j0, self.i0 = int(j.min()), int(i.min())
        self.gi, self.gj = i - self.i0, j - self.j0
        self.shape = (int(self.gi.max()) + 1, int(self.gj.max()) + 1)
        self.at = np.full(self.shape, -1, dtype=np.int64)
        self.at[self.gi, self.gj] = np.arange(len(i))

    def window(self, ix: np.ndarray, pad: int) -> tuple[slice, slice]:
        i, j = self.gi[ix], self.gj[ix]
        return (slice(max(int(i.min()) - pad, 0), min(int(i.max()) + pad + 1, self.shape[0])),
                slice(max(int(j.min()) - pad, 0), min(int(j.max()) + pad + 1, self.shape[1])))

    def mask(self, ix: np.ndarray, win: tuple[slice, slice]) -> np.ndarray:
        m = np.zeros((win[0].stop - win[0].start, win[1].stop - win[1].start), dtype=bool)
        m[self.gi[ix] - win[0].start, self.gj[ix] - win[1].start] = True
        return m

    def covers(self, cells: np.ndarray, e: np.ndarray, n: np.ndarray) -> np.ndarray:
        """Per point ``(e, n)`` whether it lies in one of the ``cells``."""
        m = np.zeros(self.shape, dtype=bool)
        m[self.gi[cells], self.gj[cells]] = True
        i = np.floor(np.asarray(n) / self.s).astype(np.int64) - self.i0
        j = np.floor(np.asarray(e) / self.s).astype(np.int64) - self.j0
        ok = (i >= 0) & (i < self.shape[0]) & (j >= 0) & (j < self.shape[1])
        out = np.zeros(len(i), dtype=bool)
        out[ok] = m[i[ok], j[ok]]
        return out

    def full(self, v: np.ndarray, fill: float) -> np.ndarray:
        """``v`` per cell on the whole grid, ``fill`` where no cell is."""
        out = np.full(self.shape, fill, dtype=float)
        out[self.gi, self.gj] = np.where(np.isfinite(v), v, fill)
        return out


def _disk(r: int) -> np.ndarray:
    """A disk of ``2 r + 1`` cells across."""
    y, x = np.mgrid[-r:r + 1, -r:r + 1]
    return (x * x + y * y) <= r * r + r


def _outline(m: np.ndarray, r: int) -> np.ndarray:
    """``m`` closed by a disk of ``r`` cells (two distance transforms),
    holes filled (12-04a (2))."""
    from scipy import ndimage
    if r > 0 and m.any():
        p = np.pad(m, r + 1)
        dil = ndimage.distance_transform_edt(~p) <= r + 0.5
        m = (ndimage.distance_transform_edt(dil) > r + 0.5)[r + 1:-r - 1, r + 1:-r - 1] | m
    return ndimage.binary_fill_holes(m)


@_dc.dataclass(frozen=True, eq=False)
class _Piece:
    """A FLOOR piece (spec §4 A/B): its height ``y`` (median ``u``), its
    ``top`` (median ``wt``: the slab top, s2c D1), ``m2``, ``cells`` (into
    the group's), ``lift`` (median ``u - ubase``,
    ``nan`` unread), ``resting`` (``lift`` within the contact band: the
    floor rests on its own part's base) and the ``raw`` piece's cells
    (before the narrow opening: what a held floor takes off the seat)."""

    y: float
    top: float
    m2: float
    cells: np.ndarray
    lift: float
    resting: bool
    raw: np.ndarray


def _raw_pieces(c: _Water, g: _Grid, ix: np.ndarray, slope_max: float) -> list:
    """``(y, cells, m2)`` of the SURFACE cells of ``ix`` binned on ``u`` as
    :func:`_read` (0.5 m bins merged within :data:`LEVEL_DZ`, 4-connected),
    every piece (§4 A, before shaping; the area floor is the caller's)."""
    sel = ix[c.surf[ix]]
    if not len(sel):
        return []
    sub = _Contacts(c.e[sel], c.n[sel], c.u[sel], np.ones(len(sel), bool),
                    np.full(len(sel), g.s))
    return [(y, sel[pix], a) for y, a, pix, _ok in _read(sub, slope_max, g.s)]


def _shaped(c: _Water, g: _Grid, cells: np.ndarray, kw: _t.Mapping) -> "_Piece | str":
    """§4 A/B on one raw piece: less its parts narrower than ``narrow_m``
    (RULINGS 2026-12-05e (1)), from ``level_min_m2``, flat by :func:`_flat`;
    its lift and whether it rests.  Its area is the RAW piece's (the S2d
    prototype's, §9: the opening gates, it does not shrink the floor).  A
    piece that fails is its reason (``narrow`` | ``sloped``)."""
    from scipy import ndimage
    raw, m2 = cells, len(cells) * g.s * g.s
    rn = max(int(round(0.5 * (float(kw["narrow_m"]) / g.s - 1.0))), 0)
    if rn > 0:
        win = g.window(cells, rn + 1)
        cells = g.at[win][ndimage.binary_opening(g.mask(cells, win), structure=_disk(rn))]
    if len(cells) * g.s * g.s < float(kw["level_min_m2"]) - 1e-9:
        return "narrow"
    if not _flat(c.e[cells], c.n[cells], c.u[cells], kw["slope_max"]):
        return "sloped"
    lf = (c.u - c.ubase)[cells]
    lf = lf[np.isfinite(lf)]
    lift = float(np.median(lf)) if len(lf) else float("nan")
    y = float(np.median(c.u[cells]))
    return _Piece(round(y, 3), round(_top(c, cells, y), 3), round(m2, 1),
                  cells, round(lift, 3), bool(lift <= kw["band_m"] + 1e-9), raw)


def _top(c: _Water, cells: np.ndarray, y: float) -> float:
    """The median ``wt`` of the ``cells`` where read (a slab's top behind
    its skirt, s2c D1), else ``y``."""
    wt = c.wt[cells]
    wt = wt[np.isfinite(wt)]
    return float(np.median(wt)) if len(wt) else float(y)


@_dc.dataclass(frozen=True, eq=False)
class _WaterLevel:
    """One level of a pad (spec §4 D/E, §7): ``kind`` (``lower`` |
    ``upper``), height ``y`` (authored: its pieces' slab top, s2c D1) and
    ``touch`` (their surface, what the rules read), its pieces' area
    ``area_m2`` and count, their
    median ``lift``, its FOOTPRINT ``cells`` (into the group's); an upper
    level's ``beneath`` cells, ``standing`` and ``inside`` shares."""

    kind: str
    y: float
    touch: float
    area_m2: float
    pieces: int
    lift: float
    cells: np.ndarray
    beneath: int = 0
    standing: float = 0.0
    inside: float = 0.0


@_dc.dataclass(frozen=True)
class _Upper:
    """One UPPER candidate (§4 E1 met), E2 read per PIECE (RULINGS
    2026-12-07a (3)): its ``y`` and ``top``, ``m2``, the cells ``beneath``,
    the ``standing`` / ``inside`` shares, whether it is a level
    (``piece``), the first rule it fails (``why``, '' none) and its centre
    ``e`` / ``n``."""

    y: float
    top: float
    m2: float
    beneath: int
    standing: float
    inside: float
    piece: bool
    why: str
    e: float
    n: float


class _Ground:
    """A group's touch grid and its GROUND OUTLINES (§4 E2/E5): ``below(y)``
    the cells touched lower than ``y`` less the contact band;
    ``outline(y)`` those closed by ``pad_frontage_m``, holes filled, over
    the WHOLE group, read once per height."""

    def __init__(self, c: _Water, g: _Grid, band_m: float, frontage_m: float) -> None:
        self.c, self.g, self.band = c, g, float(band_m)
        self.rf = max(int(round(frontage_m / g.s)), 0)
        self.t = g.full(c.h, np.inf)
        self.st = g.full(c.stand, -np.inf)
        self._out: dict[float, np.ndarray] = {}

    def below(self, y: float) -> np.ndarray:
        return self.t < y - self.band

    def outline(self, y: float) -> np.ndarray:
        k = round(float(y), 2)
        if k not in self._out:
            self._out[k] = _outline(self.below(y), self.rf)
        return self._out[k]

    def footprint(self, cells: np.ndarray, y: float, inpad: np.ndarray, upper: bool,
                  split_m: float) -> np.ndarray:
        """§7 / §4 F: the level's pieces ``cells`` closed by
        ``pad_frontage_m``, holes filled; an upper one less what lies under
        it, a lower one with the EDGE cells within ``split_m`` of ``y`` and
        ``pad_frontage_m`` of its pieces; clipped to the pad (``inpad``)."""
        from scipy import ndimage
        g, c = self.g, self.c
        win = g.window(cells, self.rf + 1)
        m0 = g.mask(cells, win)
        m = _outline(m0, self.rf)
        at = g.at[win]
        if upper:
            m &= ~self.below(y)[win]
        else:
            sel = (ndimage.distance_transform_edt(~m0) <= self.rf + 0.5) & (at >= 0)
            a = at[sel]
            m[sel] |= ~c.surf[a] & (np.abs(c.h[a] - y) <= split_m)
        out = at[m & (at >= 0)]
        return out[inpad[out]]


def _upper(gr: _Ground, p: _Piece, kw: _t.Mapping) -> _Upper:
    """An upper candidate (§4 E2-E5), E2 per PIECE (RULINGS 2026-12-07a
    (3)): no cell of its filled outline grown one cell is touched lower than
    ``y`` less the band; E3 from ``many_min_m2``; E4 ``standing_min`` of its
    cells under an upright rising more than a storey; E5 under
    ``inside_max`` inside the ground outline."""
    from scipy import ndimage
    g, y, storey = gr.g, p.y, float(kw["storey"])
    win = g.window(p.cells, 2)
    M = g.mask(p.cells, win)
    ring = np.ones((3, 3), dtype=bool)
    B = ndimage.binary_dilation(ndimage.binary_fill_holes(M), structure=ring) & gr.below(y)[win]
    stn = float((gr.st[win] - y > storey)[M].mean())
    ins = float(gr.outline(y)[win][M].mean())
    why = ("beneath" if B.any() else
           "small" if M.sum() * g.s * g.s < float(kw["many_min_m2"]) - 1e-9 else
           "standing" if stn < float(kw["standing_min"]) else
           "inside" if ins >= float(kw["inside_max"]) else "")
    return _Upper(y, p.top, p.m2, int(B.sum()), round(stn, 3), round(ins, 3), not why, why,
                  float(np.mean(gr.c.e[p.cells])), float(np.mean(gr.c.n[p.cells])))


def _pad_levels(c: _Water, gr: _Ground, pieces: _t.Sequence[_Piece], ix: np.ndarray,
               root: float, kw: _t.Mapping, verdicts: "dict | None" = None
               ) -> tuple[list[_WaterLevel], list[_Upper]]:
    """THE LEVELS OF ONE PAD OR GROUP (spec one-seat-s2d §4 D-F, §7) over
    the shaped ``pieces`` of its water cells ``ix``, counted from its
    ``root`` (rule 1, the seat's own read; never moved here).  D: a RESTING
    piece more than ``split_m`` under the root is a LOWER level (more than
    :data:`MANY_LEVELS` heights: those from ``many_min_m2``).  E: a piece a
    storey or more above the root is an UPPER level by :func:`_upper`.
    Levels whose slab tops lie within ``split_m`` are one (:func:`_merge`).
    ``verdicts`` (``id(piece) -> why``) is filled for every piece.  Returns
    ``(levels, upper candidates)``, lower levels first (lowest first; a
    lower footprint wins an overlap)."""
    split, storey = float(kw["split_m"]), float(kw["storey"])
    say = verdicts if verdicts is not None else {}
    low = [p for p in pieces if p.resting and p.y < root - split]
    for p in pieces:
        say[id(p)] = ("lower" if p in low else "lifted" if p.y < root - split
                      else "ground_line" if p.y - root < storey - 1e-9 else "")
    lv = _merge([(p.top, p.m2, np.array([k])) for k, p in enumerate(low)], split)
    if len(lv) > MANY_LEVELS:
        for p in low:
            if p.m2 < float(kw["many_min_m2"]):
                say[id(p)] = "many"
        low = [p for p in low if p.m2 >= float(kw["many_min_m2"])]
        lv = _merge([(p.top, p.m2, np.array([k])) for k, p in enumerate(low)], split)
    rows, ups = [], []
    for p in pieces:
        if p.y - root >= storey - 1e-9:
            row = _upper(gr, p, kw)
            rows.append(row)
            say[id(p)] = "upper" if row.piece else f"upper:{row.why}"
            if row.piece:
                ups.append((p, row))
    uv = _merge([(p.top, p.m2, np.array([k])) for k, (p, _r) in enumerate(ups)], split)
    inpad = np.zeros(len(c.h), dtype=bool)
    inpad[ix] = True
    out = []
    for kind, levels, src in (("lower", lv, low), ("upper", uv, [p for p, _r in ups])):
        for _y, m2, ks in sorted(levels, key=lambda t: t[0]):
            ps = [src[int(k)] for k in ks]
            pc = np.concatenate([p.cells for p in ps])
            touch = float(np.median(c.u[pc]))
            cells = gr.footprint(pc, touch, inpad, kind == "upper", split)
            inpad[cells] = False
            rs = [ups[int(k)][1] for k in ks] if kind == "upper" else []
            lifts = [p.lift for p in ps if p.lift == p.lift]
            out.append(_WaterLevel(kind, round(_top(c, pc, touch), 3), round(touch, 3),
                                   round(float(m2), 1), len(ps),
                                   float(np.median(lifts)) if lifts else float("nan"), cells,
                                   sum(r.beneath for r in rs),
                                   max((r.standing for r in rs), default=0.0),
                                   max((r.inside for r in rs), default=0.0)))
    return out, rows


def water_law(law: _t.Any) -> dict:
    """The water-line reader's law keys (:func:`_pad_read`'s ``kw``; spec
    beta12-seating-core §2.3: the shares PROVISIONAL, the minimum floor area
    to be measured)."""
    from ..law.tables import design as design_law
    from .airside_group_seat import storey_m
    b = law.tables.structures.basin
    bp = law.tables.structures.building_pad
    return {"slope_max": float(law.tables.emit.within_shape.pad_slope_max),
            "split_m": float(law.tables.structures.placement.floor_split_m),
            "band_m": float(b.contact_band_m), "storey": storey_m(law),
            "frontage_m": float(design_law(law).pad_frontage_m),
            "standing_min": float(b.level_standing_min),
            "inside_max": float(b.level_inside_max),
            "level_min_m2": float(bp.level_min_m2),
            "many_min_m2": float(bp.level_many_min_m2),
            "narrow_m": float(bp.level_narrow_m),
            "close_m": float(bp.contact_close_m)}


@_dc.dataclass(frozen=True, eq=False)
class _Read:
    """One pad's or group's water-line read (:func:`_pad_read`): its
    ``root``, ``levels`` (lower, then upper), the upper ``candidates`` and
    every raw piece off the root as ``(y, m2, verdict)`` -- the verdict
    ``lower`` / ``upper`` (a level), else why not (``small``, ``narrow``,
    ``sloped``, ``lifted``, ``ground_line``, ``many``, ``upper:<rule>``)."""

    root: float
    levels: tuple
    candidates: tuple
    pieces: tuple


def _pad_read(c: _Water, gr: _Ground, ix: np.ndarray,
             root_of: _t.Callable[[list], float], kw: _t.Mapping) -> _Read:
    """The water-line read of one pad's or group's cells ``ix`` (spec
    one-seat-s2d §4).  ``root_of(held)`` is the caller's ROOT (rule 1: the
    seat's own read on its cells off the lower levels; ``held`` the RESTING
    floor pieces authored at or under ``-split_m``).  Only the pieces more
    than ``split_m`` off the root are shaped (§8)."""
    split, slope = float(kw["split_m"]), kw["slope_max"]
    small = float(kw["level_min_m2"]) - 1e-9
    raw = _raw_pieces(c, gr.g, ix, slope)
    said: list[tuple[float, float, str]] = []

    def shape(y: float, cells: np.ndarray, m2: float) -> "_Piece | None":
        if m2 < small:
            said.append((round(y, 3), round(m2, 1), "small"))
            return None
        p = _shaped(c, gr.g, cells, kw)
        if isinstance(p, str):
            said.append((round(y, 3), round(m2, 1), p))
            return None
        return p
    first = [p for y, cells, m2 in raw if y <= -split
             for p in [shape(y, cells, m2)] if p is not None]
    root = float(root_of([p for p in first if p.resting]))
    said = [s for s in said if abs(s[0] - root) > split]
    more = [p for y, cells, m2 in raw if y > -split and abs(y - root) > split
            for p in [shape(y, cells, m2)] if p is not None]
    pieces = [p for p in first + more if abs(p.y - root) > split]
    verdicts: dict = {}
    levels, rows = _pad_levels(c, gr, pieces, ix, root, kw, verdicts)
    said += [(p.y, p.m2, verdicts.get(id(p), "")) for p in pieces]
    return _Read(root, tuple(levels), tuple(rows), tuple(said))


def group_read(c: _Water, seat: "_Contacts | None", kw: _t.Mapping,
               cells_min: int) -> tuple[_Read, str, int]:
    """THE GROUP'S LEVELS (spec beta12-seating-core §2.3): :func:`_pad_read`
    over every water cell of the group, its root the seat's own read
    (:func:`root_level`) on its seat cells ``seat`` off the FOOTPRINTS of
    the held lower pieces (§4 F: the walls closing round a floor are that
    floor's, not the root's).  Returns ``(read, how, evidence)``: ``how`` ``own`` from
    ``cells_min`` evidence cells, ``thin`` under it, ``none`` with no seat
    cell (root 0, the authored ground)."""
    gr = _Ground(c, _Grid(c), kw["band_m"], kw["frontage_m"])
    got: list = [0.0, 0]
    split = float(kw["split_m"])

    def root_of(held: list) -> float:
        if seat is None or not len(seat.h):
            return 0.0
        every = np.ones(len(c.h), dtype=bool)
        hit = (gr.g.covers(np.concatenate([gr.footprint(p.raw, p.y, every, False, split)
                                           for p in held]), seat.e, seat.n)
               if held else np.zeros(len(seat.h), bool))
        hs = seat.h[~hit] if (~hit).any() else seat.h
        got[:] = root_level(hs, float(kw["storey"]))
        return got[0]
    rd = _pad_read(c, gr, np.arange(len(c.h)), root_of, kw)
    how = ("none" if seat is None or not len(seat.h) else
           "own" if got[1] >= cells_min else "thin")
    return rd, how, int(got[1])


def record_map_groups(airport: _t.Any) -> dict[tuple, int]:
    """``map key -> gid`` over the airport's group records' parts
    (:func:`map_groups`, nothing skipped): the group a pack span's
    underside map seats with (``constraints/span_carve``, RULINGS
    2026-12-16a); ``{}`` with no maps or clusters."""
    if not getattr(airport, "undersides", None) or not getattr(airport, "clusters", None):
        return {}
    groups = {int(p): int(r.gid) for r in getattr(airport, "group_records", None) or ()
              for p in getattr(r, "pids", ()) or ()}
    return map_groups(airport, groups, frozenset())
