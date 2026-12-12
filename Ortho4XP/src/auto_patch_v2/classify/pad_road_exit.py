"""THE PAD ROAD'S RAMP IS INSIDE THE PATCH (issue #609; owner RULINGS
2026-10-13a (1)/(3), 13d: "a road welded to a building pad takes the pad's
level at the weld and climbs to it at the least grade that fits").

A pad road is minted over the pad and the paths between pads
(``ribbon_mint.mint_pad_roads``); where its way then LEAVES the patch the
pad's level stands a few metres from the terrain and the road would step
down the patch edge (MEASURED KCLT, the three garages at 223 m over ground
at 218 m: 47-55 % over 10 m at seven exits).  The road-exit law (29y,
``ribbon_mint.exit_reach``) already says what to do — the ribbon runs on
until a profile from the patch's level meets the terrain — but it reads the
patch's level off the DEM, and a pad's level is not known before the solve.

It IS known in the last stage, where the pad roads are solved: this module
rewrites the classification there.  From every point where a mapped road
leaves the patch off a pad road — or straight off a pad's own edge (a
garage entry) — the road network is walked outward for THE RAMP'S RUN: the
pad's height over the ground at that exit, at the design grade
(``[road_contact] ramp_grade``), or until the road re-enters the patch.
What is walked is minted as more pad road and read by the one touch
witness (``roles._cut_back_groundside``), so an exit that reaches another
pad is welded to it.  Nothing standing is overlapped.

THE RUN IS THE PAD'S OFFSET, NOT A SEARCH OF THE TERRAIN (round 5).  The
walk used to run on "until a profile from the pad's level at the design
grade meets the terrain" (the road-exit law's own test, 29y).  MEASURED
KASE, 3 exits: where the valley falls away along the road faster than the
design grade that profile never meets the ground — 2,295 m of ribbon, four
branches stopped by the 1,000 m bound alone.  A ramp closes the pad's
OFFSET from its ground; the ground's own slope is the road's
(``constraints/pad_ramp.pad_ramp_rewrite`` lays the same profile).

THE RUN STARTS AGAIN AT EVERY PAD THE WALK PASSES.  A walked stretch whose
ribbon touches a pad is welded to it, and the solve ramps from the nearest
rim along the road — so a branch leaving that stretch starts its run at
THAT pad, however far the walk has come.  MEASURED KCLT (way ``-13743``
off the exit ``-6064#1``, which runs back along the terminal's pad): sized
from the first exit 100 m behind, the branch was "complete" after 19 m and
stood 2.3 m over its ground at its end.

TWO THINGS ARE NOT WALKED.  An exit whose pad already stands within one
lane width of design grade of the terrain there (the join law's own
allowance, ``constraints/road_ramp._run_grade``: "an end inside one lane
width asks nothing").  And A BRANCH THAT LEADS NOWHERE: a walked stretch
ending at a dead end of the mapped network before its run is complete
is no ramp — MEASURED KCLT, way ``-24651``: a 17 m stub through a
garage's lip ending 1 m beyond it was minted as an 8 x 1 m cell 5 m under
the pad, 38-51 % over 10 m.  It stays what it is on the map: a road that
ends at the pad.

EVERY GRADED ROAD RUNS ON TO THE BASE TERRAIN (:func:`extend_graded_roads`;
owner 2026-12-12T13:41Z: "the grading is allowed to extend past the airport
boundary where needed to bring roads smoothly to the base terrain with no
steps"; RULINGS 2026-12-11c (2)).  The same walk, from every place a mapped
road leaves the SOLVED patch more than ``[cockpit] visual_m`` off its ground,
whatever lifted or cut the surface it leaves: a road leaves the patch at its
solved level, which no mint before the solve knows.  A road that meets its
ground at the edge asks nothing, so the patch grows only along a road with
an unclosed run.  MEASURED KATL, way ``-986``: a residential spur whose last
8.2 m the mint dropped as a stray stub (``osm_roads.min_len_m``, read on what
the pad road beside it left) ended on the flank of ``-8254``, harmless while
that road stood on its ground and a 4.4 m step once it was cut.  A branch
that ends before its run is complete IS minted here: the road is graded to
its mapped end, where no road goes on (counted ``ends_short``).
"""
from __future__ import annotations

import dataclasses as _dc
import heapq
import math
import typing as _t

import shapely
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

from ..law import Law
from .ribbon_mint import (_interval_minus, _Occupied, _arc_cuts, _mint_spans, _ribbon_ways,
                          _way_intervals, bridge_gaps)
from .rules import Rules

__all__ = ["extend_graded_roads", "extend_pad_roads", "MAX_REACH_M"]

#: the walk's bound — ``ribbon_mint.exit_reach``'s own ``max_reach_m``
MAX_REACH_M = 1000.0


def _key(x: float, y: float) -> tuple[float, float]:
    return (round(float(x), 3), round(float(y), 3))


def _cell_levels(roads: list, polys: list[Polygon], pad_levels: _t.Mapping[str, float],
                 law: Law) -> list[tuple[float, float] | None]:
    """Each pad-road cell's pad levels, ``(lowest, highest)``, over THE
    NETWORK it belongs to (the cells reached through touching cells): the
    level a road leaves the patch at is its nearest pad's along the road,
    which is known only once the roads are solved — any pad of the network
    may be that one, so the run is sized for the farthest from the ground
    (MEASURED KCLT way ``-13743``: sized for a small pad at 220.7 m, the
    exit stood at the terminal's 222.6 m and left the patch 2.6 m up)."""
    from .pad_touch import EVIDENCE_KEY, is_touching
    own = [[pad_levels[r] for r, d in (c.evidence.get(EVIDENCE_KEY) or {}).items()
            if r in pad_levels and is_touching(law, d)] for c in roads]
    tree = STRtree(polys)
    out: list[tuple[float, float] | None] = [None] * len(roads)
    seen: set[int] = set()
    for i in range(len(roads)):
        if i in seen:
            continue
        seen.add(i)
        comp, queue, zs = [], [i], []
        while queue:
            k = queue.pop()
            comp.append(k)
            zs.extend(own[k])
            for j in tree.query(polys[k].buffer(0.05), predicate="intersects").tolist():
                if j not in seen:
                    seen.add(j)
                    queue.append(j)
        if zs:
            for k in comp:
                out[k] = (min(zs), max(zs))
    return out


def _prune_dead_ends(pieces: set[tuple[int, float, float, tuple, tuple]],
                     ends_ok: set[tuple]) -> set:
    """``pieces`` (``way index, s0, s1, node a, node b``) less every branch
    that ends at a node no other piece continues from and that is not in
    ``ends_ok`` (an exit, a completed run, a re-entry, the reach bound)."""
    live = set(pieces)
    while True:
        deg: dict[tuple, int] = {}
        for _i, _s0, _s1, a, b in live:
            deg[a] = deg.get(a, 0) + 1
            deg[b] = deg.get(b, 0) + 1
        dead = {p for p in live
                if any(deg[n] == 1 and n not in ends_ok for n in (p[3], p[4]))}
        if not dead:
            return live
        live -= dead


def extend_pad_roads(cl, airport, law: Law, rules: Rules,
                     pad_levels: _t.Mapping[str, float]) -> tuple[_t.Any, dict]:
    """``cl`` with every pad road run on from its patch exits (module doc);
    ``pad_levels`` is ``{pad ref: its solved level}``.  ``(cl, report)`` —
    the report counts the exits walked, the cells added and their run."""
    rep = _report()
    roads = [c for c in cl.cells if c.evidence.get("pad_road")]
    if not roads or not pad_levels:
        return cl, rep
    g = float(law.tables.emit.road_contact.ramp_grade)
    hw = float(law.tables.emit.road_profile.lane_width_m)
    snap = float(rules.cells.snap_grid_m)
    polys = [Polygon(c.ring, c.holes) for c in roads]
    levels = _cell_levels(roads, polys, pad_levels, law)
    pads = [(Polygon(c.ring, c.holes), float(pad_levels[c.ref])) for c in cl.cells
            if c.role == "building" and c.ref in pad_levels]
    rtree = STRtree(polys)
    ptree = STRtree([q for q, _z in pads]) if pads else None

    def road_levels(p: Point) -> list[float]:
        """The pad levels a road leaving the patch at ``p`` may carry: its
        pad road's network's there, else that of the pad whose own edge it
        leaves.  ``p`` must stand ON that cell's edge (the way's own
        crossing of the patch edge): a way that only passes beside a pad
        road leaves nothing (MEASURED KCLT way ``-13743``, a road 1 m
        beside a pad road and 2.3 m under it: its vertices within a lane
        of the pad road were read as exits and 28 m of it minted at the
        pad road's level, a cliff at both ends)."""
        js = rtree.query(p, predicate="dwithin", distance=2.0 * snap).tolist()
        zs = [z for j in js if levels[j] is not None for z in levels[j]]
        if not zs and ptree is not None:
            zs = [pads[j][1] for j in
                  ptree.query(p, predicate="dwithin", distance=2.0 * snap).tolist()]
        return zs
    return _run_on(cl, airport, law, rules, rep, road_levels,
                   unary_union([Polygon(c.ring, c.holes) for c in cl.cells]),
                   asks_m=g * hw, pads=pads)


def extend_graded_roads(cl, airport, law: Law, rules: Rules, pm, z) -> tuple[_t.Any, dict]:
    """``cl`` with every mapped road that leaves the SOLVED map ``pm`` / ``z``
    off its ground run on until it meets it (module doc).  Read off the map's
    faces: the ground a road leaves is any surface that is no pad (a pad's
    roads are :func:`extend_pad_roads`') and no structure (a bore's mouth and
    a trench's floor end at their portal).  ``(cl, report)``; the report's
    ``list`` names every exit ``(x, y, level, ground)``."""
    from ..geom.coverage import coverage_polygon
    from ..law.tables import is_rigid_role, is_structure_role
    rep = {**_report(), "ends_short": 0, "list": []}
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
    another road): the road ramps from it too (``constraints/pad_ramp``: the
    nearest standing vertex leads).  It never ENDS the exit's own run (MEASURED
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


def _report() -> dict:
    return {"exits": 0, "cells": 0, "run_m": 0.0, "run_complete": 0, "re_entered": 0,
            "out_of_reach": 0, "at_grade": 0, "dead_end_pieces": 0, "welded": 0}


def _run_on(cl, airport, law: Law, rules: Rules, rep: dict,
            road_levels: _t.Callable[[Point], list[float]], occupied, *, asks_m: float,
            pads: _t.Sequence[tuple[Polygon, float]] = (), gap_m: float = 0.0,
            passes: _t.Callable[[Point], tuple[float, float] | None] | None = None
            ) -> tuple[_t.Any, dict]:
    """THE WALK (module doc): ``cl`` with the mapped roads run on over the
    ground outside ``occupied`` from every exit whose ``road_levels`` stand
    more than ``asks_m`` off the ground.  ``gap_m``: an out-of-patch stretch
    of one way no longer than this between two in-patch ones is the set-back
    between two faces, no exit.  ``passes`` (the solved surface a point
    stands beside, :func:`_run_over`): the run is read against the ground it
    crosses, cut where its ramp meets it (:func:`_run_over`), and a branch
    that ends before that is minted to its end."""
    from shapely.ops import substring
    from .pad_touch import touch_limit_m
    from .roles import Cell, _cut_back_groundside
    from ..law.tables import role_side
    dem = getattr(airport, "dem", None)
    ways = _ribbon_ways(airport, rules)
    if not ways or dem is None:
        return cl, rep
    g = float(law.tables.emit.road_contact.ramp_grade)
    hw = float(law.tables.emit.road_profile.lane_width_m)
    snap = float(rules.cells.snap_grid_m)
    inside = occupied.buffer(snap)
    ptree = STRtree([q for q, _z in pads]) if pads else None

    # the network outside the patch: each way cut at its own vertices and
    # where it crosses the patch edge (``ribbon_mint``'s own cuts), one edge
    # per piece off every cell
    adj: dict[tuple, list[tuple[int, float, float, tuple]]] = {}
    for i, (_w, ln) in enumerate(ways):
        ivs = _way_intervals(ln, inside)
        cuts = _arc_cuts(ln, ivs)
        back = _interval_minus(bridge_gaps(ivs, gap_m), ivs) if gap_m > 0.0 else ()
        for s0, s1 in zip(cuts, cuts[1:]):
            mid = 0.5 * (s0 + s1)
            if s1 - s0 <= 1e-6 or inside.covers(ln.interpolate(mid)) \
                    or any(a <= mid <= b for a, b in back):
                continue
            p0, p1 = ln.interpolate(s0), ln.interpolate(s1)
            a, b = _key(p0.x, p0.y), _key(p1.x, p1.y)
            adj.setdefault(a, []).append((i, s0, s1, b))
            adj.setdefault(b, []).append((i, s0, s1, a))
    # the exits: a node of an outside edge the patch carries a road to, its
    # level more than ``asks_m`` off the ground
    heap: list[tuple[float, tuple, float]] = []
    best: dict[tuple, float] = {}
    best_key: dict[tuple, tuple[float, float]] = {}
    ends_ok: set[tuple] = set()
    stands: dict[tuple, Runs] = {}           # what the road at a node ramps from
    for n in sorted(adj):
        zs = road_levels(Point(n))
        if not zs:
            continue
        ground = float(dem.z(*n))
        off = max(abs(ground - z) for z in zs)
        if off <= asks_m:
            rep["at_grade"] += 1
            continue
        best[n] = 0.0
        best_key[n] = (0.0, -off / g)
        heap.append((0.0, n, off / g))       # the run this exit's ramp needs
        ends_ok.add(n)
        stands[n] = ((0.0, max(zs, key=lambda z: abs(ground - z))),)
    rep["exits"] = len(heap)
    seeds = {n for _d, n, _need in heap}
    heapq.heapify(heap)
    reach_pad = hw + touch_limit_m(law)
    beside: dict[tuple[int, float, float], list[float]] = {}

    def pads_beside(i: int, s0: float, s1: float) -> list[float]:
        """The levels of the pads the ribbon of this piece touches."""
        key = (i, s0, s1)
        if key not in beside:
            beside[key] = [] if ptree is None else [
                pads[j][1] for j in ptree.query(
                    substring(ways[i][1], s0, s1), predicate="dwithin",
                    distance=reach_pad).tolist()]
        return beside[key]

    pieces: set[tuple[int, float, float, tuple, tuple]] = set()
    while heap:
        d, n, need = heapq.heappop(heap)
        if d > best.get(n, float("inf")):
            continue
        if n not in seeds and inside.distance(Point(n)) <= 2e-3:
            rep["re_entered"] += 1
            ends_ok.add(n)
            continue
        if d >= need:
            rep["run_complete"] += 1
            ends_ok.add(n)
            continue
        for i, s0, s1, m in adj[n]:
            if passes is not None and (i, s0, s1, *sorted((n, m))) in pieces:
                continue                     # the way it came
            if passes is not None:
                met, runs = _run_over(
                    ways[i][1], s0, s1, _key(*ways[i][1].interpolate(s0).coords[0]) == n,
                    stands[n], dem, g, hw, passes)
                if met is not None:
                    rep["run_complete"] += 1
                    far = (i, *met)
                    ends_ok.add(far)
                    pieces.add((i, *met, n, far))
                    continue
                nd, need_m, zs = runs[0][0], float("inf"), []
            else:
                nd, need_m, runs = d + (s1 - s0), need, stands[n]
                zs = pads_beside(i, s0, s1)
            if zs:       # welded to that pad: the run starts again from it
                ground = float(dem.z(*m))
                nd, need_m = 0.0, max(abs(ground - z) for z in zs) / g
            if nd > MAX_REACH_M:
                rep["out_of_reach"] += 1
                ends_ok.add(n)
                continue
            # the piece is the road's whether or not its far node was
            # reached sooner from another exit (a stretch between two exits)
            pieces.add((i, s0, s1, *sorted((n, m))))
            if (nd, -need_m) < best_key.get(m, (float("inf"), 0.0)):
                best_key[m] = (nd, -need_m)
                best[m] = nd
                stands[m] = runs
                heapq.heappush(heap, (nd, m, need_m))
    kept = _prune_dead_ends(pieces, ends_ok)
    rep["dead_end_pieces"] = len(pieces) - len(kept)
    if passes is not None:
        rep["ends_short"], rep["dead_end_pieces"], kept = rep["dead_end_pieces"], 0, pieces
    walked: dict[int, list[tuple[float, float]]] = {}
    for i, s0, s1, _a, _b in sorted(kept):
        walked.setdefault(i, []).append((s0, s1))
    if not walked:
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
    occupied = _Occupied(occupied)
    for i in sorted(walked):
        w, line = ways[i]
        spans = bridge_gaps(sorted(walked[i]), 1e-6)
        k, m2, rib = _mint_spans(w, line, spans, occupied, serial, Polygon(), law, rules,
                                 add, {"pad_road": 1.0, "pad_exit": 1.0}, min_len=0.0)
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
