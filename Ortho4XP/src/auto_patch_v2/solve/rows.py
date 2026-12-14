"""THE DESIGN SURFACE's ROWS — the pieces ``solve/design.py`` assembles its
one least-squares problem from (owner RULINGS 2026-09-08t; spec
``docs/specs/auto-patch-v2/design-surface-spec.md`` §1): the REDUCTION (pins
fix a vertex, a rigid ``Flat`` group is one column, the terrain beyond the
zone's outer ring is the DEM), the pavement TRIANGULATION and its cotangent
Laplacian (the bending operator), the weighted ROW accumulator, the law rows
as ONE-SIDED targets, the ZONE RAMP, and the connected-sheet / body / plane
readings the body datums need.

Split from ``design.py`` under the 1,000-line file law (M0 §1); it imports
``law`` and ``model`` only, never a generator.
"""
from __future__ import annotations

import dataclasses as _dc
import math
import typing as _t

import numpy as np
import scipy.sparse as sp

from ..geom import face_triangles
from ..law import Law
from ..law.reference_code import ref_status
from ..law.tables import zone_edge_offset_m
from ..model.constraints import ConstraintSet, Row
from ..model.planar import NO_SHAPE, PlanarMap
from ..geom.union_find import find_root

__all__ = ["_Reduction", "_reduce", "_face_triangles", "_cotangent_laplacian",
           "_Rows", "_Side", "_law_sides", "_violation", "_zone_weights",
           "_one_matrix", "_sheet_components", "_role_bodies", "_plane_targets",
           "_plane_rows", "_level_free_columns", "_level_row_columns",
           "apply_level_belt"]


# ── the reduction: pins fix, flats merge ────────────────────────────────

class _Reduction:
    """Vertex -> column, or a fixed value.  A ``Flat`` group is ONE column
    (the group is one rigid value, 09-01c); a ``Pin`` fixes it.

    ``dem_fixed`` is now always EMPTY: 09-09b (3) deleted the terrain
    beyond the zone's outer ring as a fixed value.  The field and the
    ``fixed_dem`` argument stay so the BANK filter in ``solve/design``
    keeps one code path (a row footed on fixed terrain is still dropped —
    there is simply no such vertex left)."""

    def __init__(self, n: int) -> None:
        self.parent = list(range(n))
        self.fixed: dict[int, float] = {}
        #: the vertices fixed because they lie BEYOND the zone's outer ring —
        #: they ARE the terrain (08t answer 3), not a law's own value
        self.dem_fixed: set[int] = set()
        self.col = np.full(n, -1, dtype=np.int64)
        self.value = np.zeros(n)
        self.n_cols = 0

    def find(self, v: int) -> int:
        p = self.parent
        while p[v] != v:
            p[v] = p[p[v]]
            v = p[v]
        return v

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra

    def finish(self) -> None:
        """Roots first: a root carrying a fixed value fixes its class."""
        n = len(self.parent)
        root_fixed: dict[int, float] = {}
        for v, z in self.fixed.items():
            root_fixed.setdefault(self.find(v), z)
        root_col: dict[int, int] = {}
        for v in range(n):
            r = self.find(v)
            if r in root_fixed:
                self.value[v] = root_fixed[r]
                continue
            c = root_col.get(r)
            if c is None:
                c = root_col[r] = self.n_cols
                self.n_cols += 1
            self.col[v] = c


def _reduce(pm: PlanarMap, cs: ConstraintSet, fixed_dem: _t.Mapping[int, float],
            fixed: _t.Mapping[int, float] | None = None) -> _Reduction:
    """The reduction.  ``fixed`` is §20b's STAGE SUBSTITUTION: a vertex whose
    value another stage has already decided, fixed exactly as a ``Pin`` is —
    its column eliminated — but NOT entered in ``dem_fixed``, because it is
    not the terrain beyond the zone ring and the BANK filter in
    ``solve/design`` must not drop the rows footed on it (those rows are the
    one-way coupling the staged solve exists to make exact).  A ``Pin``
    outranks it: a pin's value is the law's own."""
    red = _Reduction(len(pm.vertices))
    for f in cs.flats:
        g = f.group
        for v in g[1:]:
            red.union(g[0], v)
    for v, z in fixed_dem.items():
        red.fixed[v] = float(z)
        red.dem_fixed.add(v)
    for p in cs.pins:                       # a pin outranks a DEM fixing
        red.fixed[p.v] = float(p.z)
        red.dem_fixed.discard(p.v)
    for v, z in (fixed or {}).items():      # §20b: the other stage's value
        red.fixed.setdefault(int(v), float(z))
    red.finish()
    return red


# ── the geometry: triangulation and the cotangent Laplacian ─────────────

def _face_triangles(pm: PlanarMap, fid: int) -> list[tuple[int, int, int]]:
    """A triangulation of one face, read off the MAP's own rings.

    The shape routine is ``geom/triangulate.face_triangles`` — the ONE
    expression (owner RULINGS 2026-09-11x (4)); ``constraints/foot_rows``
    asks it the same question over the precedence view's rings, and
    ``geom`` is the leaf both layers may import.  This function is the
    map-reading adapter and nothing else."""
    f = pm.faces[fid]
    ring = pm.ring_vertices(f.ring)
    holes = [pm.ring_vertices(h) for h in f.holes]
    xy = {v: pm.vertices[v].xy
          for v in dict.fromkeys([*ring, *(v for h in holes for v in h)])}
    return face_triangles(xy, ring, holes)


def _cotangent_laplacian(pm: PlanarMap, tris: _t.Sequence[tuple[int, int, int]],
                         n: int, cut: _t.AbstractSet[tuple[int, int]] = frozenset()
                         ) -> tuple[sp.csr_matrix, np.ndarray]:
    """The assembled cotangent Laplacian over ``tris`` and the barycentric
    vertex areas.  A row is ``Σ_j w_ij (z_i − z_j)`` — metres of integrated
    curvature; the caller scales it by ``1/√area`` so the energy is the
    thin-plate one and mesh-density independent.  An edge in ``cut``
    (``(min, max)`` pairs — ``solve/wall_cut.wall_cut_edges``, the edges
    across a declared wall) carries no weight: the step is the wall's."""
    rows: list[int] = []
    cols: list[int] = []
    vals: list[float] = []
    area = np.zeros(n)
    for a, b, c in tris:
        pa, pb, pc = (np.asarray(pm.vertices[v].xy, float) for v in (a, b, c))
        ab, bc, ca = pb - pa, pc - pb, pa - pc
        cross = abs(ab[0] * (-ca[1]) - ab[1] * (-ca[0])) * 0.5
        if cross <= 0.0:
            continue
        area[[a, b, c]] += cross / 3.0
        # cot of the angle OPPOSITE each edge = (u·v) / (2 * area), where
        # u, v are the two edge vectors LEAVING the opposite vertex (at c:
        # c->a, c->b; at a: a->b, a->c; at b: b->c, b->a).  The weight is
        # half of it.  Issue #762: the third pair read ``ab`` (a->b) for
        # b->a, so every acute triangle lost its (c, a) weight and which
        # edge was lost followed the triangle's vertex order.
        for (i, j, u, v) in ((a, b, -ca, bc), (b, c, ab, -ca), (c, a, bc, -ab)):
            w = float(u @ v) / (4.0 * cross)
            if w <= 0.0:
                continue                    # obtuse: clamp (keeps the operator PSD)
            if cut and (min(i, j), max(i, j)) in cut:
                continue                    # 15a (2): the wall is the step
            rows += [i, i, j, j]
            cols += [i, j, j, i]
            vals += [w, -w, w, -w]
    L = sp.csr_matrix((vals, (rows, cols)), shape=(n, n))
    return L, area


# ── the objective's rows ────────────────────────────────────────────────

@_dc.dataclass
class _Rows:
    """Accumulates weighted rows ``√w · (Σ c z − b)`` over the REDUCED
    columns; a fixed vertex's contribution moves to the right-hand side."""

    red: _Reduction
    r: list[int] = _dc.field(default_factory=list)
    c: list[int] = _dc.field(default_factory=list)
    v: list[float] = _dc.field(default_factory=list)
    b: list[float] = _dc.field(default_factory=list)
    owner: list[_t.Any] = _dc.field(default_factory=list)
    #: §20b THE STAGE'S FOREIGN VERTICES: a row that touches one is not in
    #: this stage's problem at all and is DROPPED, never folded into the
    #: right-hand side — its value is not decided here (a field at the END
    #: so no positional call shifts; memory ``pack_partition`` precedent).
    drop: frozenset[int] = frozenset()
    #: #1270: the LEVEL forest the belt read (:func:`_level_free_columns`
    #: ``keep``), continued by the stage's own read (``resume``) over the
    #: rows added since instead of re-read over every side
    level_forest: _t.Any = _dc.field(default=None, repr=False, compare=False)

    @property
    def n(self) -> int:
        return len(self.b)

    def add(self, terms: _t.Sequence[tuple[int, float]], rhs: float, w: float,
            owner: _t.Any = None) -> bool:
        """One row; ``False`` when every term is fixed (nothing to solve) or
        when a term is a foreign vertex of this stage (§20b ``drop``)."""
        s = math.sqrt(w)
        k = self.n
        if self.drop and any(vid in self.drop for vid, _c in terms):
            return False
        acc: dict[int, float] = {}
        for vid, coef in terms:
            col = int(self.red.col[vid])
            if col < 0:
                rhs -= coef * float(self.red.value[vid])
            else:
                acc[col] = acc.get(col, 0.0) + coef
        acc = {k2: v2 for k2, v2 in acc.items() if v2 != 0.0}
        if not acc:
            return False
        for col, coef in acc.items():
            self.r.append(k)
            self.c.append(col)
            self.v.append(s * coef)
        self.b.append(s * rhs)
        self.owner.append(owner)
        return True

    def matrix(self, ncol: int) -> tuple[sp.csr_matrix, np.ndarray]:
        A = sp.csr_matrix((self.v, (self.r, self.c)), shape=(self.n, ncol))
        return A, np.asarray(self.b, float)


#: One law row's one-sided target: ``Σ c z ≤ hi`` (a violation is positive).
_Side = tuple[tuple[tuple[int, float], ...], float, Row]


def _law_sides(cs: ConstraintSet) -> tuple[list[_Side], list[_Side]]:
    """Every law row as ONE-SIDED targets ``Σ c z ≤ hi``, plus the rows the
    law states as equalities (``lo == hi``), which are two-sided targets."""
    one: list[_Side] = []
    eq: list[_Side] = []
    for d in cs.diffs:
        bound = d.cap * d.d
        # THE RELIEF TARGET (owner RULINGS 2026-09-11j; spec §11a (2)):
        # ``rel`` shifts the two sides of the row, so a pad under a body
        # with authored relief is priced FLAT ON ITS LEVEL PLANE.
        rel = float(getattr(d, "rel", 0.0))
        one.append((((d.a, 1.0), (d.b, -1.0)), bound + rel, d))
        one.append((((d.b, 1.0), (d.a, -1.0)), bound - rel, d))
    for o in cs.offsets:
        one.append((((o.b, 1.0), (o.a, -1.0)), -o.min_delta, o))
    for ln in cs.linears:
        if ln.lo is not None and ln.hi is not None and ln.lo == ln.hi:
            eq.append((tuple(ln.terms), float(ln.hi), ln))
            continue
        if ln.hi is not None:
            one.append((tuple(ln.terms), float(ln.hi), ln))
        if ln.lo is not None:
            one.append((tuple((v, -c) for v, c in ln.terms), -float(ln.lo), ln))
    for bd in cs.bands:
        if bd.hi is not None:
            one.append((((bd.v, 1.0),), float(bd.hi), bd))
        if bd.lo is not None:
            one.append((((bd.v, -1.0),), -float(bd.lo), bd))
    return one, eq


def _violation(side: _Side, z: np.ndarray) -> float:
    terms, hi, _row = side
    return sum(c * float(z[v]) for v, c in terms) - hi


# ── the zone ramp ───────────────────────────────────────────────────────

def _zone_weights(pm: PlanarMap, law: Law, pav: _t.AbstractSet[int]
                  ) -> dict[int, float]:
    """For every vertex OUTSIDE the pavement, how deep into its zone it
    lies — 0 at the pavement edge, 1 at the zone's outer ring — by graph
    distance (metres) along the planar map from the pavement, normalised
    by the zone's reach from the edge THAT pavement's own class states
    (``law.tables.zone_edge_offset_m``: a runway's strip is wide, a
    taxiway's narrow — a centreline figure past the letter's pavement,
    RULINGS 2026-10-15l (1)).

    THE DEM HAS LEFT THE PATCH (owner RULINGS 2026-09-09b (3)): this was
    the DEM-fit ramp and it also FIXED every vertex past the outer ring at
    its DEM sample.  Both are deleted — the adjacent ground is a LAW
    surface (the lip, the graded strip, the end corridors) and the outer
    ring's elevation is whatever those laws give; the mesh engine blends
    from the patch boundary to the DEM outside it.  What is left is used
    for ONE thing: deciding whether a connected sheet is ANCHORED (a sheet
    the zone corridor reaches takes no detached-body datum)."""
    import heapq
    width_of: dict[int, float] = {}
    status_of = getattr(pm, "runway_status_of_ref", None)      # #811
    for f in pm.faces.values():
        w = zone_edge_offset_m(law, f.role, f.code_number, f.code_letter,
                               status=ref_status(status_of, f.ref))
        if not w:
            continue
        for ring in (f.ring, *f.holes):
            for v in pm.ring_vertices(ring):
                if v in pav:
                    width_of[v] = max(width_of.get(v, 0.0), float(w))
    if not width_of:
        return {}
    widest = max(width_of.values())
    adj: dict[int, list[tuple[int, float]]] = {}
    for e in pm.edges.values():
        (ax, ay), (bx, by) = pm.vertices[e.a].xy, pm.vertices[e.b].xy
        d = math.hypot(bx - ax, by - ay)
        adj.setdefault(e.a, []).append((e.b, d))
        adj.setdefault(e.b, []).append((e.a, d))
    # the state a vertex reaches is (distance, the source's own zone width):
    # the SMALLEST fraction wins — a vertex 20 m from a taxiway and 20 m from
    # a runway blends over the runway's wider zone (the pocket rule's spirit)
    best: dict[int, tuple[float, float]] = {}
    heap: list[tuple[float, int, float]] = []
    for v, w in width_of.items():
        best[v] = (0.0, w)
        heap.append((0.0, v, w))
    heapq.heapify(heap)
    while heap:
        frac, v, w = heapq.heappop(heap)
        cur = best.get(v)
        if cur is None or frac > cur[0] / cur[1] + 1e-12:
            continue
        d0 = frac * w
        for nb, step in adj.get(v, ()):
            nd = d0 + step
            if nd > w:
                continue
            nf = nd / w
            prev = best.get(nb)
            if prev is None or nf < prev[0] / prev[1] - 1e-12:
                best[nb] = (nd, w)
                heapq.heappush(heap, (nf, nb, w))
    ramp: dict[int, float] = {}
    for vid in pm.vertices:
        if vid in pav:
            continue
        rec = best.get(vid)
        if rec is not None:
            ramp[vid] = min(1.0, rec[0] / rec[1])
    del widest
    return ramp



def _one_matrix(one: _t.Sequence[_Side], red: _Reduction
                ) -> tuple[sp.csr_matrix, np.ndarray]:
    """Every one-sided law target as ONE sparse matrix over the REDUCED
    columns, with the fixed vertices' contribution folded into the
    right-hand side: a row's violation is ``(A1 x − b1)_k``.  Stacked once
    so the active set costs a row slice, not a re-assembly."""
    r: list[int] = []
    c: list[int] = []
    v: list[float] = []
    b = np.zeros(len(one))
    col_of, value_of = red.col.tolist(), red.value.tolist()   # #1951: list reads
    for k, (terms, hi, _row) in enumerate(one):
        rhs = float(hi)
        acc: dict[int, float] = {}
        for vid, coef in terms:
            col = col_of[vid]
            if col < 0:
                rhs -= coef * value_of[vid]
            else:
                acc[col] = acc.get(col, 0.0) + coef
        for col, coef in acc.items():
            if coef == 0.0:
                continue
            r.append(k)
            c.append(col)
            v.append(coef)
        b[k] = rhs
    return sp.csr_matrix((v, (r, c)), shape=(len(one), red.n_cols)), b



def _sheet_components(tris: _t.Sequence[tuple[int, int, int]],
                      red: _Reduction) -> dict[int, int]:
    """Column -> its CONNECTED SHEET (triangles sharing a vertex, over the
    reduced columns).  A column no triangle reaches is its own sheet: a
    structure's ring, a lone road station.

    THIS IS THE TRIANGULATION'S GRAPH, AND IT OVERSTATES THE OBJECTIVE'S
    (RULINGS 2026-09-13, lane ``v2zerocrater``): :func:`_cotangent_laplacian`
    CLAMPS an obtuse weight to zero, so a region joined to its sheet only
    through sliver triangles carries NO ROW across the join — §9 of
    ``solve/design`` reads it as anchored by the sheet's anchors while the
    matrix holds an isolated block.  The LEVEL that costs is closed
    unconditionally by :func:`_level_free_columns` (the belt, §9c); whether
    §9's per-piece DEM PLANE should follow the true coupling instead is a
    law question, reported, not decided by the lane.
    """
    parent: dict[int, int] = {c: c for c in range(red.n_cols)}


    for a, b, c in tris:
        cols = [int(red.col[v]) for v in (a, b, c) if red.col[v] >= 0]
        if len(cols) < 2:
            continue
        ra = find_root(parent, cols[0])
        for other in cols[1:]:
            parent[find_root(parent, other)] = ra
    return {c: find_root(parent, c) for c in range(red.n_cols)}


def _level_free_columns(rows: "_Rows", body: "_Rows | None", red: _Reduction,
                        one: _t.Sequence[tuple[_t.Sequence[tuple[int, float]],
                                               float, _t.Any]] = (),
                        tol: float = 1e-9, keep: bool = False,
                        resume: bool = False) -> dict[int, int]:
    """The columns that reach the solve with NO LEVEL -> their component
    root (RULINGS 2026-09-13, lane ``v2zerocrater``).

    #1270: ``keep`` leaves the forest on ``rows.level_forest`` (the belt's
    read); ``resume`` continues that forest — when it was read over these
    same ``body`` and ``one`` — over only the rows added to ``rows`` since
    (the belt's own, the membrane's), and drops it.  Which columns share a
    piece and which pieces carry a level does not depend on the order rows
    are read in, so the KEYS are a fresh read's; the roots are the
    continued forest's.

    A row carries LEVEL when its coefficients OVER THE REMAINING COLUMNS
    do not sum to zero: an absolute row (a datum, a chord, a trend, a
    band), or a relative row one of whose feet the reduction FIXED — the
    dropped term leaves the sum non-zero, which is the level it inherits
    from the fixed vertex.  The right-hand side says nothing: a ``Diff``
    bounding a difference at 0.3 m carries a non-zero rhs and no level at
    all.  A row whose coefficients sum to zero is pure SHAPE — bending, a
    second difference along a chain, a relative equality — and a piece built
    only of those is a homogeneous least-squares block whose minimiser is
    exactly ``0.0``: the sentinel that shipped as KCLT's 90 x 65 m crater
    to sea level.  A column no row touches at all is level-free by the
    same reading and is returned too.

    ``one`` is the ONE-SIDED stack: a one-sided row couples its columns
    and, when it is an absolute bound, levels them.  Passing it keeps the
    belt from claiming a vertex that a band already holds.
    """
    if resume:
        got = _resumed(rows, body, red, one)
        if got is not None:
            return got
    # a LIST forest over the columns and the reduction's columns as a list
    # (#1951: this runs over every one-sided side — 18 M at KMCI — up to
    # twice per stage solve; numpy scalar reads and a dict forest were most
    # of its cost).  The roots, and so the answer, are the dict forest's.
    parent: list[int] = list(range(red.n_cols))
    col_of: list[int] = red.col.tolist()
    has_level: set[int] = set()
    take = _taker(parent, has_level, tol)
    for src in (rows, body):
        if src is not None and src.n:
            _take_rows(src, 0, take)
    for terms, _hi, _row in one:
        cols: list[int] = []
        coefs: list[float] = []
        for vid, coef in terms:
            col = col_of[vid]
            if col >= 0:
                cols.append(col)
                coefs.append(float(coef))
        take(cols, coefs)
    if keep:
        rows.level_forest = (parent, has_level, tol, len(rows.r),
                             None if body is None else len(body.r), one, len(one))
    return _level_free_of(parent, has_level, red.n_cols)


def _taker(parent: list[int], has_level: set[int], tol: float) -> _t.Callable:
    """One row into the forest: union its columns, mark a LEVEL root."""
    def take(cols: _t.Sequence[int], coefs: _t.Sequence[float]) -> None:
        if not cols:
            return
        r0 = find_root(parent, int(cols[0]))
        for c in cols[1:]:
            parent[find_root(parent, int(c))] = r0
            r0 = find_root(parent, r0)
        if abs(sum(coefs)) > tol:
            has_level.add(find_root(parent, int(cols[0])))
    return take


def _take_rows(src: "_Rows", i0: int, take: _t.Callable) -> None:
    """Every row of ``src`` whose terms start at triple ``i0``, by row."""
    per: dict[int, list[tuple[int, float]]] = {}
    for k, c, v in zip(src.r[i0:], src.c[i0:], src.v[i0:]):
        per.setdefault(k, []).append((int(c), float(v)))
    for _k, terms in per.items():
        take([c for c, _ in terms], [v for _, v in terms])


def _level_free_of(parent: list[int], has_level: set[int], n_cols: int) -> dict[int, int]:
    """The level-free columns -> root of a finished forest."""
    # a root's level marker must survive later unions: re-reduce
    level_roots = {find_root(parent, r) for r in has_level}
    return {c: find_root(parent, c) for c in range(n_cols) if find_root(parent, c) not in level_roots}


def _resumed(rows: "_Rows", body: "_Rows | None", red: _Reduction,
             one: _t.Sequence) -> dict[int, int] | None:
    """:func:`_level_free_columns` ``resume``: the kept forest continued
    over the rows added since, or ``None`` when there is none to continue."""
    got = rows.level_forest
    rows.level_forest = None
    if got is None:
        return None
    parent, has_level, tol, i0, b0, one0, n_one = got
    if not (one0 is one and len(one) == n_one and i0 <= len(rows.r)
            and (None if body is None else len(body.r)) == b0):
        return None
    _take_rows(rows, i0, _taker(parent, has_level, tol))
    return _level_free_of(parent, has_level, red.n_cols)


def _level_row_columns(rows: "_Rows", body: "_Rows | None", n_cols: int,
                       tol: float = 1e-9) -> np.ndarray:
    """PER COLUMN: does a row that carries LEVEL touch it?  The per-column
    half of :func:`_level_free_columns` (same reading of "level": a row's
    coefficients over the remaining columns do not sum to zero, here
    relative to the row's own largest; every column of a ``body`` datum row
    is levelled), WITHOUT the union-find — so a column reached only through
    relative rows from a levelled one reads ``False``.  That is the
    question spec §61 asks: bending carries a level across a sheet eight
    orders too softly to NAME it."""
    lev = np.zeros(n_cols, dtype=bool)
    if rows.n and rows.r:
        R = np.asarray(rows.r, dtype=np.int64)
        C = np.asarray(rows.c, dtype=np.int64)
        V = np.asarray(rows.v, dtype=float)
        ssum = np.zeros(rows.n)
        np.add.at(ssum, R, V)
        scale = np.zeros(rows.n)
        np.maximum.at(scale, R, np.abs(V))
        lev_row = np.abs(ssum) > tol * np.maximum(scale, 1e-300)
        lev[C[lev_row[R]]] = True
    if body is not None and body.n:
        lev[np.asarray(body.c, dtype=np.int64)] = True
    return lev


def apply_level_belt(pm: PlanarMap, rows: "_Rows", body: "_Rows | None",
                     red: _Reduction,
                     one: _t.Sequence[tuple[_t.Sequence[tuple[int, float]],
                                            float, _t.Any]],
                     weight: float) -> int:
    """THE LEVEL BELT (RULINGS 2026-09-13, lane ``v2zerocrater``; spec
    ``design-surface-spec`` §23.4) — ``solve/design`` §9c's body.

    Give every LEVEL-FREE piece (:func:`_level_free_columns`) its own
    terrain plane at ``weight``, and REFUSE BY NAME a piece with no DEM
    under it rather than emit it at the sentinel 0.0 m.  Returns how many
    rows the belt added; a non-zero count names geometry no law levels.
    """
    free = _level_free_columns(rows, body, red, one, keep=True)
    if not free:
        return 0
    by_free: dict[int, list[int]] = {}
    no_dem: list[int] = []
    for vid in range(len(pm.vertices)):
        col = int(red.col[vid])
        if col < 0 or col not in free:
            continue
        (no_dem if pm.vertices[vid].dem_z is None
         else by_free.setdefault(free[col], [])).append(vid)
    if no_dem:
        raise ValueError(
            f"{pm.icao}: {len(no_dem)} vertex/vertices reach the design solve "
            f"with NO LEVEL and NO DEM sample "
            f"(e.g. {[pm.vertices[v].key for v in no_dem[:4]]}) — their "
            "least-squares value would be the sentinel 0.0 m, a crater in the "
            "design surface (RULINGS 2026-09-13, lane v2zerocrater).  Refused "
            "rather than emitted.")
    added = 0
    for root, vs in by_free.items():
        for vid, target in _plane_targets(pm, vs):
            if rows.add(((vid, 1.0),), target, weight, ("level_belt", root)):
                added += 1
    return added


def _role_bodies(pm: PlanarMap, roles: _t.AbstractSet[str], red: _Reduction,
                 skip: _t.AbstractSet[int] = frozenset()) -> list[list[int]]:
    """The connected BODIES of the faces of ``roles`` (faces sharing a
    vertex), each as its unknown vertices carrying a DEM sample; the face
    ids in ``skip`` take no part."""
    return [vs for vs, _fs in _role_bodies_faced(pm, roles, red, skip)]


def _role_bodies_faced(pm: PlanarMap, roles: _t.AbstractSet[str],
                       red: _Reduction, skip: _t.AbstractSet[int] = frozenset()
                       ) -> list[tuple[list[int], list[int]]]:
    """:func:`_role_bodies`, each body paired with the FACES it is made of
    (the per-body datum reads their shape ids — a body's own shape is the
    shape of its FACES, never a vote among its vertices, which a road
    along a boundary can tie)."""
    parent: dict[int, int] = {}

    def find(v: int) -> int:
        parent.setdefault(v, v)
        while parent[v] != v:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v

    members: dict[int, list[int]] = {}
    for f in pm.faces.values():
        if f.role not in roles or f.id in skip:
            continue
        vs = [v for ring in (f.ring, *f.holes) for v in pm.ring_vertices(ring)]
        if not vs:
            continue
        r0 = find(vs[0])
        for v in vs[1:]:
            parent[find(v)] = r0
        members.setdefault(f.id, []).extend(vs)
    acc: dict[int, set[int]] = {}
    for vs in members.values():
        for v in vs:
            acc.setdefault(find(v), set()).add(v)
    faces_of: dict[int, list[int]] = {}
    for fid, vs in members.items():
        faces_of.setdefault(find(vs[0]), []).append(fid)
    out: list[tuple[list[int], list[int]]] = []
    for root, group in acc.items():
        keep = sorted(v for v in group
                      if red.col[v] >= 0 and pm.vertices[v].dem_z is not None)
        if keep:
            out.append((keep, faces_of.get(root, [])))
    return out


class OrphanShapeError(ValueError):
    """A shape id labels vertices but owns no face (RULINGS 2026-09-29j)."""

    def __init__(self, orphans: dict[int, int]):
        self.orphans = dict(orphans)
        super().__init__(
            "orphan_shape: shape(s) owning no face would float outside every "
            "body datum (RULINGS 2026-09-29j, issue #81): "
            + ", ".join(f"shape {s} ({n} vertices)" for s, n in sorted(orphans.items())))


def orphan_shapes(pm: PlanarMap) -> dict[int, int]:
    """``{shape id: vertex count}`` for every shape that labels a vertex and
    owns no face (``shape_of_face``) — empty on a lawful map."""
    owned = set(pm.shape_of_face.values())
    out: dict[int, int] = {}
    for sh in pm.shape_of_vertex.values():
        if sh != NO_SHAPE and sh not in owned:
            out[sh] = out.get(sh, 0) + 1
    return out


def _shape_bodies(pm: PlanarMap, red: "_Reduction",
                  bodies: list[tuple[list[int], list[int]]]) -> list[list[int]]:
    """The PER-BODY DATUM's vertex sets (owner RULINGS 2026-09-09v): a
    body's mean is taken over the vertices the SHAPE PARTITION gives it,
    never over the ring vertices of its faces.

    The defect the ruling names is a road along a boundary: 08r-2 welds
    the road to ONE shape (A), yet its far-edge vertices are ring vertices
    of the NEIGHBOUR's faces, so the face-ring reading counted them in B's
    mean too and B's datum pulled the road off A's level (the red twin's
    ``service_road|service_road`` rows, 0.24-0.29 m).  Here a vertex
    LABELLED for another shape is dropped from this body: it is A's, and
    B's mean never sees it.  Every vertex is then in at most one mean.
    A body's OWN shape is the shape of its FACES (``shape_of_face``): a
    vote among its vertices ties exactly where the road puts half of them
    in the neighbour's shape.

    An UNLABELLED vertex (the network's, an unwelded strip's, and every
    vertex of a body the shape partition never labelled) stays with the
    body whose faces it rings.  MEASURED (CYXY, lane ``v2datumfix``):
    taking the BODIES THEMSELVES from the shape partition — one row per
    SHAPE — collapses CYXY's 18 datum rows to 6, because the shapes are
    coarser than the bodies (the route weld joins bodies across the
    network) and because a body the partition never labelled loses its
    datum altogether; that patch censused 520 adjudicated rows against
    round 2's 275 (law-true 2,073 against 1,180).  The bodies therefore
    stay as the datum has always taken them and only the MEMBERSHIP is
    enforced — which at CYXY is byte-identical to the round-2 patch."""
    # A FACE-LESS SHAPE (08k's earned in-face terrace, owner RULINGS
    # 2026-09-29k) has no faces of its own, so the membership rule drops its
    # vertices from the ringing face's body: it gets ITS OWN body here, made
    # of exactly those dropped vertices.  One that could land in NO body —
    # its vertices ring no face at all — is a defect upstream, REFUSED by
    # name (29j), never a silently free vertex (KCLT dsf:pol54, 21 vertices
    # 4.5 m under the DEM on bending alone).
    orphans = orphan_shapes(pm)
    if orphans:
        ringed = {v for f in pm.faces.values()
                  for r in (f.ring, *f.holes) for v in pm.ring_vertices(r)}
        lost: dict[int, int] = {}
        for v, sh in pm.shape_of_vertex.items():
            if sh in orphans and v not in ringed:
                lost[sh] = lost.get(sh, 0) + 1
        if lost:
            raise OrphanShapeError(lost)
    out: list[list[int]] = []
    minted: dict[int, set[int]] = {}
    for vs, fs in bodies:
        labs: dict[int, int] = {}
        for fid in fs:
            sh = pm.shape_of_face.get(fid, NO_SHAPE)
            if sh != NO_SHAPE:
                labs[sh] = labs.get(sh, 0) + 1
        own = max(labs, key=lambda sh: (labs[sh], -sh)) if labs else NO_SHAPE
        keep = []
        for v in vs:
            if red.col[v] < 0 or pm.vertices[v].dem_z is None:
                continue
            sh = pm.shape_of_vertex.get(v, NO_SHAPE)
            if sh in (own, NO_SHAPE):
                keep.append(v)
            elif sh in orphans:
                minted.setdefault(sh, set()).add(v)
        if keep:
            out.append(keep)
    for sh in sorted(minted):
        out.append(sorted(minted[sh]))
    return out


def _rim_stretches(pm: PlanarMap, fids: _t.Iterable[int], vs: _t.Sequence[int]
                   ) -> list[list[int]]:
    """``vs`` (a body's vertices that carry a column) in the CONTIGUOUS
    stretches its faces' rings carry them in: two of them are one stretch
    when they follow each other along a ring, and two stretches that share
    a vertex are one.  Each stretch sorted, the list by its first vertex."""
    keep = set(vs)
    parent = {v: v for v in keep}

    def find(v: int) -> int:
        while parent[v] != v:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v
    for fid in fids:
        f = pm.faces[fid]
        for ring in (f.ring, *f.holes):
            rv = list(pm.ring_vertices(ring))
            for a, b in zip(rv, rv[1:] + rv[:1], strict=True):
                if a in keep and b in keep:
                    parent[find(a)] = find(b)
    out: dict[int, list[int]] = {}
    for v in sorted(keep):
        out.setdefault(find(v), []).append(v)
    return sorted(out.values())


def _plane_targets(pm: PlanarMap, vs: _t.Sequence[int]
                   ) -> list[tuple[int, float]]:
    """``(vertex, target)`` for a detached sheet's OWN TERRAIN PLANE: the
    least-squares plane through its DEM samples, evaluated at each vertex.
    Mean and tilt, no undulation — a plane's bending energy is zero, so this
    datum never fights the design (owner 08t answer 6)."""
    if not vs:
        return []
    P = np.array([[*pm.vertices[v].xy, 1.0] for v in vs], float)
    y = np.array([float(pm.vertices[v].dem_z) for v in vs], float)
    if len(vs) < 3:
        return [(v, float(y.mean())) for v in vs]
    try:
        coef, *_ = np.linalg.lstsq(P, y, rcond=None)
    except np.linalg.LinAlgError:
        return [(v, float(y.mean())) for v in vs]
    fit = P @ coef
    return [(v, float(fit[k])) for k, v in enumerate(vs)]


def _plane_rows(pm: PlanarMap, vs: _t.Sequence[int], zs: _t.Sequence[float]
                ) -> list[tuple[str, list[tuple[int, float]], float]]:
    """THE BODY'S PLANE AGAINST THE GROUND'S (owner RULINGS 2026-09-10t (1)
    / 10v (2)) — the three weak rows of the per-body datum, as
    ``(name, [(vertex, coefficient)], rhs)``.

    ``mean`` is the body's average z against the average DEM under it (the
    09p row, unchanged).  ``tilt_u`` / ``tilt_v`` are its two FIRST MOMENTS
    in the body's own centred plan frame, ORTHOGONALISED (Gram-Schmidt:
    ``v`` is the y direction with its ``x`` component removed), so the
    three functionals are independent and satisfying all three IS
    reproducing the least-squares plane of the DEM exactly — level and
    tilt, and nothing about the shape within the plane (a plane has zero
    bending energy, so the datum never fights the design, 08t (1)).

    EACH ROW READS IN METRES.  A moment row is scaled by the body's own RMS
    half-extent along that direction, so its residual is the plane's RISE
    over that radius rather than a coordinate-weighted sum: the three rows
    are then commensurate with each other and with ``[design] body_datum``,
    and a 2 km apron and a 60 m one are priced the same way.

    A direction whose extent is degenerate (a collinear body, or fewer
    than three vertices) yields no row for that direction — never an
    invented value (plan §2)."""
    n = len(vs)
    out: list[tuple[str, list[tuple[int, float]], float]] = []
    if n == 0:
        return out
    out.append(("mean", [(v, 1.0 / n) for v in vs], sum(zs) / n))
    if n < 3:
        return out
    xs = [pm.vertices[v].xy[0] for v in vs]
    ys = [pm.vertices[v].xy[1] for v in vs]
    mx, my = sum(xs) / n, sum(ys) / n
    du = [x - mx for x in xs]
    dv = [y - my for y in ys]
    suu = sum(a * a for a in du)
    if suu > 1e-9:
        b = sum(a * c for a, c in zip(du, dv)) / suu
        dv = [c - b * a for a, c in zip(du, dv)]
    for name, dd in (("tilt_u", du), ("tilt_v", dv)):
        ss = sum(a * a for a in dd)
        if ss <= 1e-9:
            continue
        r = math.sqrt(ss / n)                      # the RMS half-extent, metres
        c = [a / (n * r) for a in dd]              # slope x r  ==  metres of rise
        out.append((name, [(v, w) for v, w in zip(vs, c)],
                    sum(w * z for w, z in zip(c, zs))))
    return out
