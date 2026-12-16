"""THE GRADED LEVEL: A GROUP'S OWN SLOPED GROUND SHEET (owner RULINGS
2026-12-09l Q1; spec ``docs/specs/ldsp-wall-foot-review-20261209.md`` §3-4).

Owner 2026-12-09T15:14Z, on the author's shelf and bank at a wall's foot:
"LDSP 1. Yes" -- where a pack draws sloped floored ground, our ground
follows it.  A pad is one flat level (``airport/underside_levels``): a
sloped sheet the group draws as its own ground has no level, so today it
is pinned at the root pad's level and the sheet (and every wall foot
standing on it) floats over or sinks under the pad.  This module is the
READING; ``planar/sheet_cut`` cuts the piece from its root pad and
``constraints/sheet_pins`` pins the ground under it to the sheet.

THE CELLS (:func:`plan_cells`): the group's whole ground-contact PLAN
(``UndersideMap.plan``: the feet and the SKIN cells -- a paved sheet --
the map joined to them through :data:`~geom.underside_map.SHEET_STEP_M`),
each at its contact height (``tread``, else ``foot``, else the skin's
``top``), ONE per plan cell (the lowest, ``underside_levels._lowest``).
The contact reader (``group_contacts``) keeps only the feet and the
treads within their part's contact band: a sheet authored metres over its
own lowest vertex is no contact there, so the levels never see it.

THE PIECES (:func:`sheet_pieces`), over the cells of one root pad standing
more than :data:`~underside_levels.LEVEL_DZ` over the level ``y_join`` the
piece would otherwise join (the root's): 4-connected where two
neighbours' heights differ by at most ``SHEET_STEP_M`` and by at most
``grade_max`` (``[emit.design] bank_slope``) x the cell -- a steeper step is
a wall or a riser and ends the piece.  A piece is a GRADED LEVEL when it
holds ``min_m2`` (``[building_pad] level_min_m2``), stands somewhere more
than ``split_m`` (``floor_split_m``, 12-03e) over ``y_join`` and is NOT
one flat level (``underside_levels._flat``; a flat floor is the levels'
business, today's rules stand).  No new number.

THE HEIGHTS (:class:`SheetGrid`): the piece's contact heights on the map
grid, a cell off the piece its nearest piece cell's, held under the
group's SHADE (:func:`shade_cells`: a wall's own footprint is off the
plan, so the sheet runs on under it to the wall's other side) and falling
at ``grade_max`` beyond it (the cut's closing, roads and airside band bank
down off the sheet).  MEASURED LDSP: without the hold the sheet banked
down 0.7-1.2 m in the 2-5 m the S/E walls' thickness leaves, and the
wall foot stood that much over the ground; read
bilinearly at a vertex; the ground stands at ``max(y, y_join) -
terrain_deck.UNDER_M`` (the pack ground's stand-off), so the piece meets
the level it borders with no riser and its dipping edge stays buried.

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

import numpy as np

from ..geom.underside_map import SHEET_STEP_M
from ..model.planar import SHEET_KIND
from .underside_levels import LEVEL_DZ, _Contacts, _flat, _lowest, _shift

__all__ = ["SHEET_KIND", "SOURCE", "SheetGrid", "SheetPiece", "plan_cells",
           "shade_cells", "sheet_pieces", "ramp_piece", "sheet_law"]

#: its ``source``
SOURCE = "sheet"


@_dc.dataclass(frozen=True, eq=False)
class SheetGrid:
    """A piece's contact heights (authored ``y``) on the map grid: cell
    ``(i, j)``'s centre ``(e0 + (j + .5) step, n0 + (i + .5) step)``; every
    cell holds a height (off the piece: its nearest piece cell's)."""

    e0: float
    n0: float
    step: float
    h: np.ndarray

    def at(self, e: "np.ndarray | float", n: "np.ndarray | float") -> np.ndarray:
        """The bilinear height at frame points ``(e, n)``, clamped to the
        grid."""
        e, n = np.atleast_1d(np.asarray(e, float)), np.atleast_1d(np.asarray(n, float))
        nr, nc = self.h.shape
        x = np.clip((e - self.e0) / self.step - 0.5, 0.0, nc - 1.0)
        y = np.clip((n - self.n0) / self.step - 0.5, 0.0, nr - 1.0)
        j0 = np.minimum(np.floor(x).astype(np.int64), max(nc - 2, 0))
        i0 = np.minimum(np.floor(y).astype(np.int64), max(nr - 2, 0))
        j1, i1 = np.minimum(j0 + 1, nc - 1), np.minimum(i0 + 1, nr - 1)
        fx, fy = x - j0, y - i0
        h = self.h
        return ((1 - fy) * ((1 - fx) * h[i0, j0] + fx * h[i0, j1])
                + fy * ((1 - fx) * h[i1, j0] + fx * h[i1, j1]))


@_dc.dataclass(frozen=True, eq=False)
class SheetPiece:
    """One graded level: its cells (indices into the cells it was read
    from), area, lowest / highest / median height, the level it joins and
    its height grid.  ``y`` and ``area_m2`` are the names the slicer's
    cutter reads of a level."""

    cells: np.ndarray
    area_m2: float
    y: float
    y_lo: float
    y_hi: float
    y_join: float
    grid: SheetGrid
    #: a RAMP's lower level (RULINGS 2026-12-15f (1), the piece table's
    #: sheet): it runs from ``y_join`` (the upper) down to it; ``None``: a
    #: sheet over its root
    y_floor: "float | None" = None


def _map_plan(m: _t.Any) -> "tuple[np.ndarray, ...] | None":
    """The plan cells of map ``m`` (module doc, THE CELLS)."""
    g = m.layers
    h = np.where(np.isfinite(g.tread), g.tread, np.where(np.isfinite(g.foot), g.foot, g.top))
    ii, jj = np.nonzero(np.asarray(m.plan, dtype=bool) & np.isfinite(h))
    if not len(ii):
        return None
    e, n = g.centres(ii, jj)
    floored = ~np.isfinite(g.foot[ii, jj]) | np.isfinite(g.tread[ii, jj])
    return (np.asarray(e, float), np.asarray(n, float), np.asarray(h[ii, jj], float),
            floored, np.full(len(ii), float(g.step)))


def plan_cells(airport: _t.Any, by_map: _t.Mapping[tuple, int]) -> dict[int, _Contacts]:
    """``gid -> its plan cells`` (module doc) over the maps ``by_map``
    assigns (``underside_levels.map_groups``), in the frame
    ``group_contacts`` reads them (no group frame shift)."""
    maps = getattr(airport, "undersides", None) or {}
    got: dict[int, list] = {}
    for key, gid in sorted(by_map.items(), key=lambda kv: str(kv[0])):
        cells = _map_plan(maps[key])
        if cells is not None:
            dz = _shift(airport, key, gid, None)
            if dz:
                cells = (cells[0], cells[1], cells[2] + dz, *cells[3:])
            got.setdefault(gid, []).append(cells)
    return {g: _lowest(_Contacts(*(np.concatenate(a) for a in zip(*cs, strict=True))))
            for g, cs in got.items()}


def shade_cells(airport: _t.Any, by_map: _t.Mapping[tuple, int]
                ) -> dict[int, tuple[np.ndarray, np.ndarray]]:
    """``gid -> (e, n)`` of its maps' SHADE: the cells a member stands on
    off the plan (a wall's own footprint, a structure's) -- the sheet runs
    on under them at its level (:func:`_grid`), never banked down in a gap
    the wall's own thickness leaves between two of its cells."""
    maps = getattr(airport, "undersides", None) or {}
    got: dict[int, list] = {}
    for key, gid in sorted(by_map.items(), key=lambda kv: str(kv[0])):
        g = maps[key].layers
        ii, jj = np.nonzero(~np.asarray(maps[key].plan, dtype=bool) & np.isfinite(g.top))
        if len(ii):
            e, n = g.centres(ii, jj)
            got.setdefault(gid, []).append((np.asarray(e, float), np.asarray(n, float)))
    return {g: (np.concatenate([a for a, _b in v]), np.concatenate([b for _a, b in v]))
            for g, v in got.items()}


def sheet_law(law: _t.Any) -> dict:
    """The reader's law keys (module doc; all existing)."""
    return {"split_m": float(law.tables.structures.placement.floor_split_m),
            "grade_max": float(law.tables.emit.design.bank_slope),
            "min_m2": float(law.tables.structures.building_pad.level_min_m2),
            "slope_max": float(law.tables.emit.within_shape.pad_slope_max)}


def _components(e: np.ndarray, n: np.ndarray, h: np.ndarray, step: float, dz_max: float
                ) -> np.ndarray:
    """A piece label per cell: 4-neighbours joined where their heights
    differ by at most ``dz_max``."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    j = np.floor(e / step).astype(np.int64)
    i = np.floor(n / step).astype(np.int64)
    i, j = i - i.min(), j - j.min()
    at = np.full((int(i.max()) + 2, int(j.max()) + 2), -1, dtype=np.int64)
    at[i, j] = np.arange(len(h))
    rows, cols = [], []
    for q in (at[i + 1, j], at[i, j + 1]):
        ok = q >= 0
        k = np.nonzero(ok)[0]
        ok = np.abs(h[k] - h[q[k]]) <= dz_max + 1e-9
        rows.append(k[ok])
        cols.append(q[k][ok])
    rows, cols = np.concatenate(rows), np.concatenate(cols)
    g = coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(len(h), len(h)))
    return connected_components(g, directed=False)[1]


def _grid(e: np.ndarray, n: np.ndarray, h: np.ndarray, step: float, grade: float,
          margin: int, shade: "tuple[np.ndarray, np.ndarray] | None" = None) -> SheetGrid:
    """The piece's :class:`SheetGrid`, ``margin`` cells round it: a cell
    off the piece takes its nearest piece cell's height, FALLING at
    ``grade`` with its distance from the piece and the ``shade``
    (:func:`shade_cells`) -- the level runs on under its walls, and its
    ground beyond them (its closing, its roads, its band to the airside)
    banks down off it, never a plateau ending in a cliff."""
    from scipy import ndimage
    j = np.floor(e / step).astype(np.int64)
    i = np.floor(n / step).astype(np.int64)
    j0, i0 = int(j.min()) - margin, int(i.min()) - margin
    out = np.full((int(i.max()) - i0 + margin + 1, int(j.max()) - j0 + margin + 1), np.nan)
    out[i - i0, j - j0] = h
    miss = ~np.isfinite(out)
    if miss.any():
        held = ~miss
        if shade is not None and len(shade[0]):
            si = np.floor(shade[1] / step).astype(np.int64) - i0
            sj = np.floor(shade[0] / step).astype(np.int64) - j0
            ok = (si >= 0) & (si < out.shape[0]) & (sj >= 0) & (sj < out.shape[1])
            held[si[ok], sj[ok]] = True
        _d, (ii, jj) = ndimage.distance_transform_edt(miss, return_indices=True)
        d = ndimage.distance_transform_edt(~held)
        out = out[ii, jj] - grade * step * d
    return SheetGrid(j0 * step, i0 * step, float(step), out.astype(np.float32))


def sheet_pieces(c: _Contacts, ix: np.ndarray, y_join: float, kw: _t.Mapping,
                 shade: "tuple[np.ndarray, np.ndarray] | None" = None) -> list[SheetPiece]:
    """The graded levels (module doc, THE PIECES) of the plan cells ``ix``
    of ``c`` over a root at ``y_join``; largest first, every cell index
    into ``c``; ``shade`` the owner's :func:`shade_cells`."""
    ix = np.asarray(ix, dtype=np.int64)
    ix = ix[c.h[ix] > y_join + LEVEL_DZ]
    if not len(ix):
        return []
    step = float(np.max(c.step[ix]))
    dz = min(float(SHEET_STEP_M), float(kw["grade_max"]) * step)
    lab = _components(c.e[ix], c.n[ix], c.h[ix], step, dz)
    out = []
    for k in np.unique(lab):
        cells = ix[lab == k]
        area = float((c.step[cells] ** 2).sum())
        h = c.h[cells]
        if (area < float(kw["min_m2"]) - 1e-9 or float(h.max()) - y_join <= float(kw["split_m"])
                or _flat(c.e[cells], c.n[cells], h, float(kw["slope_max"]))):
            continue
        out.append(SheetPiece(np.sort(cells), round(area, 1), round(float(np.median(h)), 3),
                              round(float(h.min()), 3), round(float(h.max()), 3),
                              round(float(y_join), 3),
                              _grid(c.e[cells], c.n[cells], h, step, float(kw["grade_max"]),
                                    int(np.ceil((float(h.max()) - y_join)
                                                / (float(kw["grade_max"]) * step))) + 1,
                                    shade)))
    return sorted(out, key=lambda p: -p.area_m2)


def ramp_piece(c: _Contacts, ix: np.ndarray, y_join: float, y_floor: float, kw: _t.Mapping,
               shade: "tuple[np.ndarray, np.ndarray] | None" = None) -> "SheetPiece | None":
    """A FLOORED RAMP of the piece table (``airport/group_pieces`` rule 2;
    RULINGS 2026-12-15f (1)) as a graded level: the plan cells ``ix`` of
    ``c`` under its sheet piece, from its upper level ``y_join`` down to
    ``y_floor``, its grid held as :func:`_grid` holds a sheet's; ``None``
    with no cell.  The grid reads the ramp's FLOOR only -- the largest
    run of cells joined as a sheet joins (:func:`_components`); the cells
    off it are the ramp's walls (``group_pieces`` takes them into the
    piece's plan), held at the floor beside them as a shade is (MEASURED
    KMSO: wall cells read at the upper level along the ramp's side tilted
    its contour bands 1.2 m across half a metre)."""
    ix = np.asarray(ix, dtype=np.int64)
    if not len(ix):
        return None
    step = float(np.max(c.step[ix]))
    grade = float(kw["grade_max"])
    dz = min(float(SHEET_STEP_M), grade * step)
    lab = _components(c.e[ix], c.n[ix], c.h[ix], step, dz)
    on = lab == np.bincount(lab).argmax()
    floor, walls = ix[on], ix[~on]
    if len(walls):
        we, wn = c.e[walls], c.n[walls]
        shade = (we, wn) if shade is None else (np.concatenate([shade[0], we]),
                                                 np.concatenate([shade[1], wn]))
    h = c.h[floor]
    margin = int(np.ceil(max(y_join - y_floor, 0.0) / (grade * step))) + 1
    g = _grid(c.e[floor], c.n[floor], h, step, grade, margin, shade)
    g = _ramp_blend(g, c.e[floor], c.n[floor], h, y_join, y_floor, LEVEL_DZ + dz)
    return SheetPiece(np.sort(ix), round(float((c.step[ix] ** 2).sum()), 1),
                      round(float(np.median(h)), 3), round(float(h.min()), 3),
                      round(float(h.max()), 3), round(float(y_join), 3), g,
                      round(float(y_floor), 3))


def _ramp_blend(g: SheetGrid, e: np.ndarray, n: np.ndarray, h: np.ndarray, y_join: float,
                y_floor: float, reach: float) -> SheetGrid:
    """THE RAMP RUNS FROM LEVEL TO LEVEL (RULINGS 2026-12-15f (1): it welds
    to both with no riser, one grade between): the grid ``g`` of a ramp's
    cells ``(e, n, h)`` read along the ramp's long axis (the cells'
    principal axis, run uphill): each cell-wide station's MEDIAN read (a
    wall row along the side is a minority of the station); the stations
    between the foot (within ``reach`` of the lowest median) and the lip
    (within ``reach`` of the highest) give the run's grade (their
    least-squares line), carried down to the lowest median and up to the
    highest; the grid is ``y_floor`` to the foot, ``y_join`` from the lip
    and that grade between.  The cell
    reads themselves step by a contact's noise from cell to cell (MEASURED
    KMSO: 0.1-0.45 m across the ramp within 5 m, the lip 0.57 m under its
    level, the seat pins on them over the pavement grade cap); ``g`` as
    read where the cells hold no run between two ends."""
    s = float(g.step)
    xy = np.column_stack([e, n])
    c0 = xy.mean(axis=0)
    u = np.linalg.svd(xy - c0, full_matrices=False)[2][0]
    t = (xy - c0) @ u
    if np.corrcoef(t, h)[0, 1] < 0.0:
        u, t = -u, -t
    k = np.floor((t - t.min()) / s).astype(np.int64)
    ks = np.unique(k)
    med = np.array([float(np.median(h[k == b])) for b in ks])
    foot = ks[med <= med.min() + reach]
    lip = ks[med >= med.max() - reach]
    if not len(foot) or not len(lip) or foot.max() >= lip.min():
        return g
    run = (ks > foot.max()) & (ks < lip.min())
    tc = t.min() + (ks + 0.5) * s
    t_lo, t_hi = tc[ks == foot.max()][0], tc[ks == lip.min()][0]
    if run.sum() >= 2:
        # the run's own grade (its stations' least-squares line) carried
        # to where it meets the two levels' reads
        b, a = np.polyfit(tc[run], med[run], 1)
        if b > 0.0:
            t_lo, t_hi = (med.min() - a) / b, (med.max() - a) / b
    nr, nc = g.h.shape
    jj, ii = np.meshgrid(np.arange(nc), np.arange(nr))
    gx, gy = g.e0 + (jj + 0.5) * s, g.n0 + (ii + 0.5) * s
    tg = (gx - c0[0]) * u[0] + (gy - c0[1]) * u[1]
    f = np.clip((tg - t_lo) / (t_hi - t_lo), 0.0, 1.0)
    out = float(y_floor) + (float(y_join) - float(y_floor)) * f
    return SheetGrid(g.e0, g.n0, s, out.astype(np.float32))
