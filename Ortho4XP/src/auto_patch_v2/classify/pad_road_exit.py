"""EVERY GRADED ROAD RUNS ON TO THE BASE TERRAIN (owner 2026-12-12T13:41Z:
"the grading is allowed to extend past the airport boundary where needed to
bring roads smoothly to the base terrain with no steps"; RULINGS
2026-12-11c (2), 2026-12-12d).

From every place a mapped road leaves the SOLVED patch more than ``[cockpit]
visual_m`` off its ground -- whatever lifted or cut the surface it leaves --
the road network is walked outward at the design grade (``[road_contact]
ramp_grade``) until the ramp meets the ground it crosses, or the road
re-enters the patch, and what is walked is minted as more road.  It is read
in the LAST STAGE (``pipeline/late_stage.late_cut``), because a road leaves
the patch at its solved level, which no mint before the solve knows.  A road
that meets its ground at the edge asks nothing, so the patch grows only along
a road with an unclosed run.  Nothing standing is overlapped, and the one
touch witness (``roles._cut_back_groundside``) reads the new cells.

THE RUN STARTS AGAIN AT EVERY SOLVED SURFACE THE WALK PASSES: a walked
stretch whose ribbon touches a pad or another road is welded to it and ramps
from the nearest standing vertex along the road (``constraints/ramp_runout``,
whose run-out rows lay the profile).  MEASURED KCLT (way ``-13743`` off the
exit ``-6064#1``, which runs back along the terminal's pad): sized from the
first exit 100 m behind, the branch stood 2.3 m over its ground at its end.

A BRANCH THAT ENDS BEFORE ITS RUN IS COMPLETE is graded to its mapped end,
where no road goes on (counted ``ends_short``).  MEASURED KATL, way ``-986``:
a residential spur whose last 8.2 m the mint dropped as a stray stub
(``osm_roads.min_len_m``, read on what the pad road beside it left) ended on
the flank of ``-8254``, harmless while that road stood on its ground and a
4.4 m step once it was cut.
"""
from __future__ import annotations

import dataclasses as _dc
import heapq
import math
import typing as _t
from collections import Counter

import shapely
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

from ..law import Law
from .ribbon_mint import (_interval_minus, _Occupied, _arc_cuts, _mint_spans, _ribbon_ways,
                          _way_intervals, bridge_gaps)
from .rules import Rules

__all__ = ["extend_graded_roads", "ROAD_RUN", "MAX_REACH_M"]

#: the evidence key of a road cell this module minted
ROAD_RUN = "road_run"

#: the walk's bound — ``ribbon_mint.exit_reach``'s own ``max_reach_m``
MAX_REACH_M = 1000.0


def _key(x: float, y: float) -> tuple[float, float]:
    return (round(float(x), 3), round(float(y), 3))


def extend_graded_roads(cl, airport, law: Law, rules: Rules, pm, z) -> tuple[_t.Any, dict]:
    """``cl`` with every mapped road that leaves the SOLVED map ``pm`` / ``z``
    off its ground run on until it meets it (module doc).  Read off the map's
    faces: the ground a road leaves is any surface that is no pad (a pad's
    roads stand in the base map) and no structure (a bore's mouth and
    a trench's floor end at their portal).  ``(cl, report)``; the report's
    ``list`` names every exit ``(x, y, level, ground)``."""
    from ..geom.coverage import coverage_polygon
    from ..law.tables import is_rigid_role, is_structure_role
    rep = {"exits": 0, "cells": 0, "run_m": 0.0, "run_complete": 0, "re_entered": 0,
           "out_of_reach": 0, "at_grade": 0, "ends_short": 0, "welded": 0, "list": []}
    cover = coverage_polygon(pm) if _ribbon_ways(airport, rules) else None
    if cover is None:
        return cl, rep
    # every edge of a solved surface that is no structure, the pads' last
    edges = [(rigid, a, b) for f in pm.faces.values() if not is_structure_role(law, f.role)
             for rigid in [is_rigid_role(law, f.role)]
             for cyc in (f.ring, *f.holes) for ring in [list(pm.ring_vertices(cyc))]
             for a, b in zip(ring, ring[1:] + ring[:1], strict=True)]
    edges.sort(key=lambda e: e[0])
    n_roads = sum(1 for e in edges if not e[0])
    if not n_roads:
        return cl, rep
    lines = shapely.linestrings([[pm.vertices[a].xy, pm.vertices[b].xy] for _r, a, b in edges])
    hw = float(law.tables.emit.road_profile.lane_width_m)
    weld_m = float(law.tables.emit.identity.weld_spacing_m)
    off_pads, to_all = STRtree(lines[:n_roads]), STRtree(lines)

    def nearest(tree: STRtree, p: Point, reach_m: float) -> tuple[float, float] | None:
        """``(metres, solved level)`` of the nearest edge of ``tree``."""
        i = tree.query_nearest(p, max_distance=reach_m, all_matches=False).tolist()
        if not i:
            return None
        (_r, a, b), ln = edges[i[0]], lines[i[0]]
        t = float(shapely.line_locate_point(ln, p, normalized=True))
        return float(shapely.distance(ln, p)), float(z[a]) + t * (float(z[b]) - float(z[a]))

    def road_levels(p: Point) -> list[float]:
        """The solved level of the patch edge the road crosses at ``p``."""
        got = nearest(off_pads, p, weld_m)
        if got is None:
            return []
        rep["list"].append((*p.coords[0], got[1], float(airport.dem.z(p.x, p.y))))
        return [got[1]]

    def beside(p: Point) -> tuple[float, float] | None:
        """The solved surface whose edge the road's ribbon at ``p`` touches,
        the metres off the ribbon's own edge.  Read out to the ribbon's
        CORNER, where the road turns (MEASURED LGAV ``-987``: its bend
        welded to a road 2 m lower, 5.3 m off the axis)."""
        got = nearest(to_all, p, math.sqrt(2.0) * hw + weld_m)
        return None if got is None else (max(0.0, got[0] - hw), got[1])
    out = _run_on(cl, airport, law, rules, rep, road_levels,
                  unary_union([cover, *(Polygon(c.ring, c.holes) for c in cl.cells)]),
                  asks_m=float(law.tables.emit.cockpit.visual_m), passes=beside,
                  gap_m=hw)
    rep["list"] = [q for q in rep["list"]
                   if abs(q[2] - q[3]) > float(law.tables.emit.cockpit.visual_m)]
    return out


#: A road ramps from each of these: ``(metres come, the level it left)``.
Runs = tuple[tuple[float, float], ...]


def _run_over(line, s0: float, s1: float, forward: bool, runs: Runs, dem,
              grade: float, step: float, beside: _t.Callable[[Point], tuple[float, float] | None]
              ) -> tuple[tuple[float, float] | None, Runs]:
    """A road walked over the piece ``[s0, s1]`` of ``line`` (from ``s0`` if
    ``forward``) with its ``runs`` -- the exit it left, then the last solved
    surface it passed -- read every ``step``: ``(the part it needs until a ramp
    at ``grade`` from EACH meets the ground, the runs there)``; ``None`` for
    the part when it crosses the whole piece unmet.  ``beside(point)`` is
    ``(metres, level)`` of the solved surface the road passes there (a pad,
    another road): the road ramps from it too (``constraints/ramp_runout``:
    the nearest standing vertex leads).  It never ENDS the exit's own run (MEASURED
    KPHX ``-5150``: 2 m up, passing a road on its ground 6 m short of it)."""
    n = max(1, math.ceil((s1 - s0) / step))
    at = 0.0
    for k in range(1, n + 1):
        t = min(s1 - s0, k * step)
        s = s0 + t if forward else s1 - t
        runs, at = tuple((d + (t - at), z) for d, z in runs), t
        p = line.interpolate(s)
        near = beside(p)
        if near is not None and near[0] < runs[-1][0]:
            runs = (runs[0], near)
        ground = float(dem.z(p.x, p.y))
        if all(abs(ground - z) <= grade * d for d, z in runs):
            return ((s0, s) if forward else (s, s1)), runs
    return None, runs


def _run_on(cl, airport, law: Law, rules: Rules, rep: dict,
            road_levels: _t.Callable[[Point], list[float]], occupied, *, asks_m: float,
            gap_m: float, passes: _t.Callable[[Point], tuple[float, float] | None]
            ) -> tuple[_t.Any, dict]:
    """THE WALK (module doc): ``cl`` with the mapped roads run on over the
    ground outside ``occupied`` from every exit whose ``road_levels`` stand
    more than ``asks_m`` off the ground, read against the ground it crosses and
    cut where its ramp meets it (:func:`_run_over`; ``passes``: the solved
    surface a point stands beside).  ``gap_m``: an out-of-patch stretch of one
    way no longer than this between two in-patch ones is the set-back between
    two faces, no exit."""
    from .roles import Cell, _cut_back_groundside
    from ..law.tables import role_side
    dem = getattr(airport, "dem", None)
    ways = _ribbon_ways(airport, rules)
    if not ways or dem is None:
        return cl, rep
    g = float(law.tables.emit.road_contact.ramp_grade)
    hw = float(law.tables.emit.road_profile.lane_width_m)
    inside = occupied.buffer(float(rules.cells.snap_grid_m))
    adj = _outside_network(ways, inside, gap_m)
    # the exits: a node of an outside edge the patch carries a road to, its
    # level more than ``asks_m`` off the ground
    best: dict[tuple, float] = {}
    stands: dict[tuple, Runs] = {}           # what the road at a node ramps from
    for n in sorted(adj):
        zs = road_levels(Point(n))
        if not zs:
            continue
        ground = float(dem.z(*n))
        if max(abs(ground - z) for z in zs) <= asks_m:
            rep["at_grade"] += 1
            continue
        best[n] = 0.0
        stands[n] = ((0.0, max(zs, key=lambda z: abs(ground - z))),)
    rep["exits"] = len(best)
    ends_ok: set[tuple] = set(best)
    seeds = frozenset(best)
    heap = [(0.0, n) for n in sorted(seeds)]
    pieces: set[tuple[int, float, float, tuple, tuple]] = set()
    while heap:
        d, n = heapq.heappop(heap)
        if d > best[n]:
            continue
        if n not in seeds and inside.distance(Point(n)) <= 2e-3:
            rep["re_entered"] += 1
            ends_ok.add(n)
            continue
        for i, s0, s1, m in adj[n]:
            if (i, s0, s1, *sorted((n, m))) in pieces:
                continue                     # the way it came
            met, runs = _run_over(
                ways[i][1], s0, s1, _key(*ways[i][1].interpolate(s0).coords[0]) == n,
                stands[n], dem, g, hw, passes)
            if met is not None:
                rep["run_complete"] += 1
                far = (i, *met)
                ends_ok.add(far)
                pieces.add((i, *met, n, far))
                continue
            nd = runs[0][0]
            if nd > MAX_REACH_M:
                rep["out_of_reach"] += 1
                ends_ok.add(n)
                continue
            # the piece is the road's whether or not its far node was
            # reached sooner from another exit (a stretch between two exits)
            pieces.add((i, s0, s1, *sorted((n, m))))
            if nd < best.get(m, math.inf):
                best[m] = nd
                stands[m] = runs
                heapq.heappush(heap, (nd, m))
    ends = Counter(n for p in pieces for n in p[3:])
    rep["ends_short"] = sum(1 for n, k in ends.items() if k == 1 and n not in ends_ok)
    if not pieces:
        return cl, rep
    serial: dict[str, int] = {}
    for c in cl.cells:
        base, _h, k = str(c.ref).partition("#")
        serial[base] = max(serial.get(base, 0), (int(k) if k.isdigit() else 0) + 1)
    cells = list(cl.cells)
    n_before = len(cells)

    def add(role, ref, part, kind, cn, cl_, ev):
        cells.append(Cell(len(cells), role, ref, tuple(part.exterior.coords)[:-1],
                          tuple(tuple(h.coords)[:-1] for h in part.interiors), cn, cl_,
                          role_side(law, role), kind, dict(ev)))
    walked: dict[int, list[tuple[float, float]]] = {}
    for i, s0, s1, _a, _b in sorted(pieces, key=lambda p: p[:3]):
        walked.setdefault(i, []).append((s0, s1))
    occupied = _Occupied(occupied)
    for i in sorted(walked):
        w, line = ways[i]
        spans = bridge_gaps(sorted(walked[i]), 1e-6)
        k, _m2, rib = _mint_spans(w, line, spans, occupied, serial, Polygon(), law, rules,
                                  add, {"pad_road": 1.0, ROAD_RUN: 1.0}, min_len=0.0)
        rep["cells"] += k
        rep["run_m"] += sum(b - a for a, b in spans) if k else 0.0
        if rib is not None:
            occupied.add(rib)
    rep["run_m"] = round(rep["run_m"], 1)
    # THE ONE TOUCH WITNESS (09j (2)), read on the new cells only and never
    # holding a hillside terrace (13a (3)), as ``roles`` reads the pad roads
    cells, _n = _cut_back_groundside(cells, law, rules, airport, hold=False,
                                     only=range(n_before, len(cells)))
    from .pad_touch import WELD_KEY
    rep["welded"] = sum(1 for c in cells[n_before:] if c.evidence.get(WELD_KEY))
    return _dc.replace(cl, cells=tuple(cells)), rep


def _outside_network(ways, inside, gap_m: float
                     ) -> dict[tuple, list[tuple[int, float, float, tuple]]]:
    """The mapped network outside the patch: each way cut at its own vertices
    and where it crosses the patch edge (``ribbon_mint``'s own cuts), one edge
    ``(way index, s0, s1, the other node)`` per piece off every cell."""
    adj: dict[tuple, list[tuple[int, float, float, tuple]]] = {}
    for i, (_w, ln) in enumerate(ways):
        ivs = _way_intervals(ln, inside)
        cuts = _arc_cuts(ln, ivs)
        back = _interval_minus(bridge_gaps(ivs, gap_m), ivs)
        for s0, s1 in zip(cuts, cuts[1:]):
            mid = 0.5 * (s0 + s1)
            if s1 - s0 <= 1e-6 or inside.covers(ln.interpolate(mid)) \
                    or any(a <= mid <= b for a, b in back):
                continue
            p0, p1 = ln.interpolate(s0), ln.interpolate(s1)
            a, b = _key(p0.x, p0.y), _key(p1.x, p1.y)
            adj.setdefault(a, []).append((i, s0, s1, b))
            adj.setdefault(b, []).append((i, s0, s1, a))
    return adj
