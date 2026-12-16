"""Constraint ROWS (plan §1 row 5, §2) — the only vocabulary between the
law and the solver.

A generator (M2, ``constraints/``) is a pure function ``(planar, law,
inputs) -> rows``; the solver stacks rows.  Every row carries a
:class:`Source` naming the generator, the ruling id it serves and the
input ids it read, so an infeasibility is diagnosed as ``(constraint,
source)`` by the solver itself (plan §2: "who minted the contradiction").
No row ever holds a value the law did not state or an input did not
carry — a backfilled value is the R1.3 class v2 forbids.

All variables are planar-map vertex ids; ``z`` is metres.
"""
from __future__ import annotations

import dataclasses as _dc
import math
import typing as _t

__all__ = [
    "pinned_vertices", "row_vertices", "Source", "Pin", "Diff", "Flat", "Band", "Offset", "Linear",
    "row_metre_scale", "row_violation_m",
           "Row", "ConstraintSet", "REACH_GENERATOR"]

#: The generator name of the ROUTE-REACH bands (RULINGS 2026-09-04o: the
#: threshold pins' values propagated along the taxi routes at the path
#: caps, v1's reach band as ``Band`` rows).  Named here because the solver
#: must recognise them without reading a generator: a reach band is the
#: envelope the hard rows already imply, and once any tier yields
#: (``solve/tiers.demote``) it is WITHDRAWN, never held against the
#: yielding surface.
REACH_GENERATOR = "reach"


@_dc.dataclass(frozen=True)
class Source:
    """Who minted a row.  ``generator`` is the constraints module function
    (e.g. ``runway_profile``), ``ruling`` the RULINGS id (e.g.
    ``2026-08-27``) or law family key, ``inputs`` the input ids (apt.dat
    row ids, OSM way ids, face ids, breakline ids)."""

    generator: str
    ruling: str
    inputs: tuple[str, ...] = ()


@_dc.dataclass(frozen=True)
class Pin:
    """``z[v] == z`` — a hard value: CIFP threshold (RULINGS :511-516),
    tile-seam DEM pin, declared basin floor, deck top."""

    v: int
    z: float
    source: Source


@_dc.dataclass(frozen=True)
class Diff:
    """``-cap * d <= z[a] - z[b] <= cap * d`` — a grade cap over a
    planar distance ``d`` (metres) between two vertices: longitudinal
    along breaklines, transverse across faces, direct-distance no-step
    pairs (RULINGS 2026-08-27).  ``cap`` is a grade fraction from the
    law tables; a rate law (grade change per metre) is two ``Diff`` rows
    on consecutive chords composed by the generator."""

    a: int
    b: int
    cap: float
    d: float
    source: Source
    #: A PREFERENCE row (owner 2026-07-08 relaxation order: the runway
    #: end-zone cap yields, MINIMALLY and per runway, when hard anchors make
    #: it unsatisfiable): ``soft`` names the escalation group, ``ceiling``
    #: the cap it may escalate to.  The solver adds one slack per group and
    #: charges it heavily; an IIS probe prices the row at the ceiling, so
    #: the IIS names LAW contradictions only.  ``None`` = a hard row.
    soft: str | None = None
    ceiling: float | None = None
    #: THE ROW IS ONE-WAY (see ``Linear.follows``; owner RULINGS
    #: 2026-09-10l for a pad's frontage level): the vertex — or, since
    #: round 2 of that ruling, the VERTEX SET — this row GOVERNS.  Where
    #: the design solve prices such a row one-way (``[design]
    #: one_way_rulings``) only these vertices keep their columns; every
    #: other foot is the LEADER and enters the right-hand side lagged.
    follows: int | tuple[int, ...] | None = None
    #: THE ROW IS PRICED AGAINST A RELIEF TARGET (owner RULINGS
    #: 2026-09-11j; spec §11a (2)): ``rel`` is ``offset[a] - offset[b]``,
    #: so the row reads
    #:
    #:     -cap·d <= (z[a] - offset[a]) - (z[b] - offset[b]) <= cap·d
    #:
    #: A building pad under a body whose feet are AUTHORED at different y
    #: is not flat: X-Plane drapes the whole body at one anchor, so the
    #: terrain under every foot must be ``level + (y_foot - y_zero)``.
    #: The pad is still ONE pad entity with ONE level — flatness is
    #: simply priced on the LEVEL plane, with the offsets subtracted.
    #: ``0.0`` (the default) is every other row in the engine.
    rel: float = 0.0

    @property
    def bound_m(self) -> float:
        """The allowed |Δz|."""
        return self.cap * self.d


@_dc.dataclass(frozen=True)
class Flat:
    """``z[v_i] == z[v_j]`` for all ``v`` in ``group`` — a rigid flat
    surface (building pad, deck plate, wall top: RULINGS 2026-09-01c "one
    corridor-top value")."""

    group: tuple[int, ...]
    source: Source


@_dc.dataclass(frozen=True)
class Band:
    """``lo <= z[v] <= hi`` — adjacent-ground zones 1-2 toward the DEM
    (RULINGS 2026-08-01), tunnel datum floors, materiality windows.
    ``None`` = unbounded on that side."""

    v: int
    lo: float | None
    hi: float | None
    source: Source


@_dc.dataclass(frozen=True)
class Offset:
    """``z[a] - z[b] >= min_delta`` — deck clearance above a ramp
    (``structures.bridge.clearance_m``), the mouth wall above the mouth
    node (``structures.tunnel.mouth_depth_m``, RULINGS 2026-09-03b)."""

    a: int
    b: int
    min_delta: float
    source: Source


@_dc.dataclass(frozen=True)
class Linear:
    """``lo <= Σ c_i · z[v_i] <= hi`` — the general linear row (M2
    extension of the M0 vocabulary, additive).  Two laws need more than
    two vertices: a RATE law (second difference along a chain, RULINGS
    2026-08-27 clause 2 / strip_arc / raoa) is a three-term row, and a
    TRANSECT (the transverse law's cross-section, owner 2026-08-21) reads
    two ring-edge INTERPOLATIONS, four terms.  ``terms`` is
    ``((vertex, coefficient), ...)``; ``None`` = unbounded on that side.
    A generator states the row in the law's own units (metres of Δz);
    the assembler stacks it unchanged."""

    terms: tuple[tuple[int, float], ...]
    lo: float | None
    hi: float | None
    source: Source
    #: A PREFERENCE row (see ``Diff.soft``): ``soft`` names the slack
    #: group, ``ceiling`` how far (metres) ``hi`` may rise / ``lo`` fall.
    soft: str | None = None
    ceiling: float | None = None
    #: THE ROW IS ONE-WAY (owner RULINGS 2026-09-09b (2)/(3)): the vertex
    #: — or VERTEX SET — this row GOVERNS: the adjacent ground that must
    #: follow the pavement its other feet lie on, or (owner 2026-09-10y)
    #: the PAD PLANE, whose three degrees of freedom live on three of its
    #: own vertices and so cannot be one column.  Where the design solve
    #: prices such a row one-way (``[design] one_way_rulings``) only these
    #: vertices keep their columns; the other feet enter the right-hand
    #: side at their previous outer-round value, so the follower follows
    #: and never pulls.  ``None`` (the default) is the ordinary two-way
    #: row.  A vertex named here that the row does not mention is still
    #: GOVERNED for the purposes of ``[design] pad_level_rulings`` (the
    #: per-body datum withdrawal, ``solve/design`` §9b) — the plane the
    #: row levels is the whole pad's, not the three basis vertices'.
    follows: int | tuple[int, ...] | None = None


Row = _t.Union[Pin, Diff, Flat, Band, Offset, Linear]


@_dc.dataclass(frozen=True)
class ConstraintSet:
    """All rows for one solve, by kind, immutable once built.

    ``to_sparse()`` CONTRACT (implemented in M2 by ``solve/assemble``;
    documented here so generators and the solver agree):

    * variables are the planar-map vertex ids ``0..n-1`` in id order;
    * returns ``(A_eq, b_eq, A_ub, b_ub, lo, hi)`` where
      ``A_eq z = b_eq`` holds every ``Pin`` (one row, coefficient 1) and
      every ``Flat`` (``len(group) - 1`` rows ``z[g0] - z[gi] = 0``);
      ``A_ub z <= b_ub`` holds every ``Diff`` as TWO rows
      (``z[a] - z[b] <= cap*d`` and ``z[b] - z[a] <= cap*d``) and every
      ``Offset`` as ONE row (``z[b] - z[a] <= -min_delta``);
      ``lo`` / ``hi`` are the per-variable bounds from ``Band`` rows
      (``-inf`` / ``+inf`` where none; the tightest wins when several);
      every ``Linear`` row lands in ``A_ub`` as one row per finite side
      (``Σ c z <= hi`` and ``-Σ c z <= -lo``);
    * rows keep their order within kind, so row index -> ``Row`` is a
      stable map the solver's IIS uses to name sources;
    * scipy CSR, float64; no dense matrix is ever formed.
    """

    pins: tuple[Pin, ...] = ()
    diffs: tuple[Diff, ...] = ()
    flats: tuple[Flat, ...] = ()
    bands: tuple[Band, ...] = ()
    offsets: tuple[Offset, ...] = ()
    linears: tuple[Linear, ...] = ()

    @classmethod
    def from_rows(cls, rows: _t.Iterable[Row]) -> "ConstraintSet":
        """Rows by kind, order preserved within kind."""
        kinds: dict[type, list] = {Pin: [], Diff: [], Flat: [], Band: [],
                                   Offset: [], Linear: []}
        for r in rows:
            try:
                kinds[type(r)].append(r)
            except KeyError:
                raise TypeError(f"not a constraint row: {r!r}") from None
        return cls(tuple(kinds[Pin]), tuple(kinds[Diff]), tuple(kinds[Flat]),
                   tuple(kinds[Band]), tuple(kinds[Offset]), tuple(kinds[Linear]))

    def counts(self) -> dict[str, int]:
        """Row counts per kind (the build log's one-line summary)."""
        return {"pins": len(self.pins), "diffs": len(self.diffs),
                "flats": len(self.flats), "bands": len(self.bands),
                "offsets": len(self.offsets), "linears": len(self.linears)}

    def rows(self) -> tuple[Row, ...]:
        """Every row, pins first, in the ``to_sparse`` order."""
        return (*self.pins, *self.flats, *self.diffs, *self.offsets,
                *self.linears, *self.bands)

    def vertices(self) -> frozenset[int]:
        """Every vertex any row touches."""
        out: set[int] = set()
        for p in self.pins:
            out.add(p.v)
        for d in self.diffs:
            out.update((d.a, d.b))
        for f in self.flats:
            out.update(f.group)
        for b in self.bands:
            out.add(b.v)
        for o in self.offsets:
            out.update((o.a, o.b))
        for ln in self.linears:
            out.update(v for v, _c in ln.terms)
        return frozenset(out)

    def by_generator(self) -> dict[str, int]:
        """Row counts per generator (the attribution summary)."""
        acc: dict[str, int] = {}
        for r in self.rows():
            acc[r.source.generator] = acc.get(r.source.generator, 0) + 1
        return acc

    def merged(self, other: "ConstraintSet") -> "ConstraintSet":
        """Concatenate two sets (generators compose by union)."""
        return ConstraintSet(
            pins=self.pins + other.pins, diffs=self.diffs + other.diffs,
            flats=self.flats + other.flats, bands=self.bands + other.bands,
            offsets=self.offsets + other.offsets,
            linears=self.linears + other.linears)

    def nonfinite_rows(self) -> list[Row]:
        """Every row no solve can hold (#1577): a NaN anywhere, a pin or a
        coefficient off the reals, a lower side at ``+inf`` or an upper at
        ``-inf``.  ``-inf`` / ``+inf`` on their own side read as unbounded."""
        def bad(x: float | None, side: int = 0) -> bool:
            if x is None:
                return False
            x = float(x)
            return x != x or (side == 0 and not math.isfinite(x)) or x == side * math.inf
        out: list[Row] = []
        for r in self.rows():
            if isinstance(r, Pin):
                b = bad(r.z)
            elif isinstance(r, Diff):
                b = r.cap != r.cap or r.d != r.d or bad(r.rel)
            elif isinstance(r, Offset):
                b = bad(r.min_delta, 1)
            elif isinstance(r, (Band, Linear)):
                b = bad(r.lo, 1) or bad(r.hi, -1) or (isinstance(r, Linear) and any(
                    bad(c) for _v, c in r.terms))
            else:
                b = False
            if b:
                out.append(r)
        return out

    def to_sparse(self) -> _t.Any:
        """See the class docstring.  The implementation is
        ``solve.assemble.to_sparse(cs, n)`` (it needs scipy, which the
        model never imports); this method only names it."""
        raise NotImplementedError(
            "use auto_patch_v2.solve.assemble.to_sparse(constraints, n)")


def row_vertices(row) -> tuple[int, ...]:
    """The vertex ids a constraint row touches (duck-typed on the record)."""
    if hasattr(row, "terms"):
        return tuple(v for v, _c in row.terms)
    if hasattr(row, "group"):
        return tuple(row.group)
    if hasattr(row, "a"):
        return (row.a, row.b)
    return (row.v,)


def pinned_vertices(rows, generator: str) -> set[int]:
    """The vertices ``generator`` pinned among ``rows`` — what a pair
    exemption or a post-pass reads to know which vertices that generator
    already holds."""
    return {r.v for r in rows
            if isinstance(r, Pin) and r.source.generator == generator}


def row_metre_scale(terms: _t.Iterable[tuple[int, float]]) -> float:
    """THE METRE SCALE OF ONE LAW ROW: ``2 / Σ|c|`` over the row's OWN
    terms — every vertex it names, pinned or free (1 for a two-vertex Δz
    row, ``≈ d/2`` for a vertical-curve row).  The ONE derivation the
    design report, its infeasibility certificate and ``v2_solve_replay
    --why-hard`` read a hard row's violation in (lane ``surfacesettle``,
    issues #21/#22): scaled by the REDUCED sum instead, a row with a pinned
    side read double and one whose free term was a 0.097 interpolation
    weight read 20x (GEML 3.5369 m reported, 0.1719 m on the surface)."""
    s = sum(abs(float(c)) for _v, c in terms)
    return 2.0 / s if s > 0.0 else 1.0


def row_violation_m(r: "Row", z: _t.Any) -> float:
    """The row's violation at ``z`` (any vertex-indexed heights) in METRES
    of surface (``<= 0`` held); ``-inf`` for a ``Pin`` or ``Flat``."""
    if isinstance(r, Diff):
        return (abs(float(z[r.a]) - float(z[r.b]) - float(r.rel))
                - r.cap * r.d)
    if isinstance(r, Band):
        v = float(z[r.v])
        out = -math.inf
        if r.lo is not None:
            out = max(out, r.lo - v)
        if r.hi is not None:
            out = max(out, v - r.hi)
        return float(out)
    if isinstance(r, Offset):
        return r.min_delta - (float(z[r.a]) - float(z[r.b]))
    if isinstance(r, Linear):
        s = sum(c * float(z[v]) for v, c in r.terms)
        out = -math.inf
        if r.hi is not None:
            out = max(out, s - r.hi)
        if r.lo is not None:
            out = max(out, r.lo - s)
        return float(out) * row_metre_scale(r.terms)
    return -math.inf
