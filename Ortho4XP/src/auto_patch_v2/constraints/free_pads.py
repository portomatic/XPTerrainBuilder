"""A FREE PAD FOLLOWS ITS ROADS (owner RULINGS 2026-12-12k: "only free
buildings/pads not connected to airside may move based on what the roads can
serve"; spec ``groundside-all-pavement-one-solve-spec-20261212.md`` 2.6).

A pad of record, a pad that fronts airside and a pad welded to a vertex stage
1 solved are none.  Every other pad is an unknown of stage 2, flat, and rigid
with the pads of its object group (``constraints/group_seat.pin_pads``: each
vertex at its ``y`` over the group's datum vertex).  Where pavement touches it
(``constraints/gap_follow``: a shared rim, or a two-way weld row across the
stand-off) it carries NO LEVEL OF ITS OWN -- its vertices leave the body datum
(``solve/design_assemble`` 9a / 9b) -- so the flat pad brings the roads that
enter it to one level and they meet the difference within their grade.

A road's ramp ceiling stands at the road's own ground, so it would hold the pad
at its lowest road.  THE SERVED LEVEL (:func:`served_levels`) is what the
ceilings are opened for: the median over the entering roads of the level each
one's own target gives the pad, inside what the fixed levels leave it.  It
binds nothing: the pad stands where the roads' rows put it."""
from __future__ import annotations

import statistics
import typing as _t

from ..geom.exact import dist
from ..law import Law
from ..law.tables import is_rigid_role
from ..model.constraints import Band, Diff, Linear
from ..model.deck_ends import way_of_ref
from ..model.planar import (PlanarMap, face_vertex_set, is_bank_ref, is_group_pad_ref,
                            pad_block)
from .group_seat import FREE
from .pads import pad_fronts_airside

__all__ = ["FreeGroup", "free_groups", "touched_groups", "served_levels",
           "unserved_pads"]


class FreeGroup(_t.NamedTuple):
    """One rigid group of free pads: its pad blocks and ``{vertex: metres over
    the group's datum}``."""

    blocks: tuple[str, ...]
    at: dict[int, float]


def free_groups(planar: PlanarMap, law: Law, fixed: _t.Container[int],
                seats: _t.Iterable[_t.Mapping]) -> dict[str, FreeGroup]:
    """``{pad block: its free group}`` (module doc).  ``fixed``: the levels
    stage 2 takes as constants; ``seats``: the group-seat records."""
    held = getattr(planar.registries, "held", None) or {}
    fronts = pad_fronts_airside(planar, law)
    of: dict[str, list] = {}
    for f in planar.faces.values():
        if is_rigid_role(law, f.role) and not (is_bank_ref(f.ref) or is_group_pad_ref(f.ref)):
            of.setdefault(pad_block(f.ref), []).append(f)
    free = {b for b, fs in of.items() if not any(
        f.id in fronts or str(f.ref) in held or any(v in fixed for v in face_vertex_set(planar, f))
        for f in fs)}
    out: dict[str, FreeGroup] = {}

    def add(blocks: _t.Iterable[str], y: _t.Mapping[int, float]) -> None:
        g = FreeGroup(tuple(sorted(blocks)), {})
        for b in g.blocks:
            out[b] = g
            for f in of[b]:
                for v in face_vertex_set(planar, f):
                    g.at.setdefault(v, float(y.get(f.id, 0.0)))
    for s in seats or ():
        y = {int(fid): float(yk) for fid, _ref, yk in s.get("faces") or ()}
        mine = {pad_block(planar.faces[q].ref) for q in y if q in planar.faces} & of.keys()
        if s.get("source") in FREE and s.get("datum") and mine and mine <= free \
                and mine.isdisjoint(out):
            add(mine, y)
    for b in sorted(free - out.keys()):
        add((b,), {})
    return out


def touched_groups(planar: PlanarMap, groups: _t.Mapping[str, FreeGroup], pavement,
                   welds: _t.Iterable) -> dict[str, list[tuple[int, int, int]]]:
    """``{the group's first block: [(pad vertex, pavement vertex, pavement
    face)]}`` of every group a ``pavement`` face shares a rim with or a
    ``welds`` contact (``gap_follow.Contact``) meets across the stand-off."""
    at = {v: g.blocks[0] for g in groups.values() for v in g.at}
    out: dict[str, list[tuple[int, int, int]]] = {}
    for f in pavement:
        for v in sorted(face_vertex_set(planar, f)):
            if v in at:
                out.setdefault(at[v], []).append((v, v, f.id))
    for c in welds:
        out.setdefault(at[c.a], []).append((c.a if c.t <= 0.5 else c.b, c.v, c.face))
    return out


def served_levels(planar: PlanarMap, groups: _t.Mapping[str, FreeGroup],
                  touched: _t.Mapping[str, _t.Sequence[tuple[int, int, int]]],
                  target: _t.Mapping[int, float], windows: _t.Mapping[int, _t.Any]
                  ) -> dict[str, float]:
    """``{the group's first block: the level its roads can serve it at}``
    (module doc), one vote per road: the median of its ``target`` at the pad
    (its nearest vertex that has one: a kerb welded to a pad has none) less
    the pad vertex's own height.  ``windows``
    (``pad_road_reach.pavement_windows``): the levels the fixed holders leave
    each vertex.  A group no road with a target touches has none."""
    out: dict[str, float] = {}
    for b, pairs in touched.items():
        y = groups[b].at
        votes: dict[_t.Any, list[float]] = {}
        lo, hi = float("-inf"), float("inf")
        for p, v, fid in pairs:
            t = _own_target(planar, fid, v, target)
            if t is not None:
                ref = planar.faces[fid].ref
                votes.setdefault(way_of_ref(ref) or str(ref), []).append(t - y[p])
            w = windows.get(v)
            if w is not None:
                lo, hi = max(lo, w.lo - y[p]), min(hi, w.hi - y[p])
        if votes:
            mid = statistics.median(statistics.median(q) for q in votes.values())
            out[b] = min(max(mid, lo), hi)
    return out


def _own_target(planar: PlanarMap, fid: int, v: int, target: _t.Mapping[int, float]
                ) -> float | None:
    """The target of face ``fid`` at its vertex ``v`` or at its nearest
    vertex that has one; ``None`` where the face has none (no road)."""
    if v in target:
        return target[v]
    xy = planar.vertices[v].xy
    near = min(((dist(xy, planar.vertices[q].xy), q)
                for q in face_vertex_set(planar, planar.faces[fid]) if q in target), default=None)
    return target[near[1]] if near else None


def unserved_pads(groups: _t.Mapping[str, FreeGroup], followers: _t.Container[int],
                  welds: _t.Iterable, rows: _t.Iterable, tol_m: float) -> list[tuple]:
    """``[(the group's first block, lo, hi, lo row, hi row)]`` of every free
    pad NO LEVEL serves: the one-vertex bounds of ``rows`` (the hard rows) on
    its rim, at its ``welds`` (each within ``cap x d``) and one grade cap
    beyond either, read at the group's datum, leave it no interval.  Two rows
    derived on both sides of one pad are a defect of one of them, never the
    pad's."""
    #: vertex -> (block, its metres over the datum, the allowance to it)
    at: dict[int, set[tuple[str, float, float]]] = {}
    for g in groups.values():
        for v, y in g.at.items():
            if v in followers:
                at.setdefault(v, set()).add((g.blocks[0], y, 0.0))
    rim = {v: next(iter(q)) for v, q in at.items()}
    for c in welds:
        if c.a in rim:
            b, y, _a = rim[c.a]
            at.setdefault(c.v, set()).add((b, y, c.cap * c.d))
    rows, touch = list(rows), {v: tuple(q) for v, q in at.items()}
    for r in [q for q in rows if isinstance(q, Diff)]:
        for v, n, rel in ((r.a, r.b, float(r.rel)), (r.b, r.a, -float(r.rel))):
            if n not in rim:
                at.setdefault(n, set()).update(
                    (b, y - rel, allow + r.cap * r.d) for b, y, allow in touch.get(v, ()))
    lo: dict[str, tuple] = {}
    hi: dict[str, tuple] = {}
    for r in rows:
        one = isinstance(r, Linear) and len(r.terms) == 1 and not r.follows
        if not (one or isinstance(r, Band)):
            continue
        v, k = r.terms[0] if one else (r.v, 1.0)
        for b, y, allow in at.get(v, ()):
            if r.lo is not None and r.lo / k - allow - y > lo.get(b, (float("-inf"),))[0]:
                lo[b] = (r.lo / k - allow - y, r)
            if r.hi is not None and r.hi / k + allow - y < hi.get(b, (float("inf"),))[0]:
                hi[b] = (r.hi / k + allow - y, r)
    return [(b, lo[b][0], hi[b][0], lo[b][1], hi[b][1])
            for b in sorted(lo.keys() & hi.keys()) if lo[b][0] > hi[b][0] + tol_m]
