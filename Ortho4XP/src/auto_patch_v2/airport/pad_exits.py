"""WHERE A MAPPED ROAD LEAVES A PAD OF RECORD, AND HOW FAR ITS RAMP RUNS
(spec ``groundside-perlevel-pads-spec-20261212.md`` §4 D2/D4; owner RULINGS
2026-12-11c: "1. Yes, they must start at the pad! 2. The solve as to spread
the lift out as far as needed to solve the road network within grade, no
steps").

An EXIT is a point where a mapped ribbon road (``airport/road_ways.
road_ways``, a feed of ``model.planar.OSM_RIBBON_FEEDS``) crosses the rim
of a pad of record (``model/level_pads``) out onto ground no pad covers.
The witness is the crossing itself: the way ENTERS the pad -- a road
passing beside it is no exit.

From each exit the mapped network is walked outward -- along the way and
on through its junctions -- for THE RAMP'S RUN, the pad's offset from the
ground at the exit at the design grade (``[road_contact] ramp_grade``;
``classify/pad_road_exit``'s own run), until it reaches the BASE MAP's
ribbon of the road it is on.  A stretch the base map does not carry (a
gap piece or a pad road, minted only in the last stage) is walked
through, so the ramp starts where the road does on the base map, at the
pad's level less the design grade times the road distance walked.  Per
exit the ribbon vertices reached are listed with that distance ``s0``; the
road ramp seeds there (``airport/deck_ends.deck_end_seeds``) and its
descent carries the lift on over the base map's own road graph.

A road that runs through a landing's BANK (its ``#collar``) leads the bank
(RULINGS 2026-12-12a), but the bank's 1:3 rows still hold its rim near the
pad: :func:`bank_seeds` gives each such ribbon vertex the LEAST level those
rows allow, so the ramp stands where the solve will hold it.  Nothing here
names an airport.
"""
from __future__ import annotations

import heapq
import typing as _t

from ..model.level_pads import LevelPad, level_pads
from ..model.planar import pad_block
from .deck_carry import _node as _key

__all__ = ["PadExit", "pad_exits", "exit_seeds", "bank_seeds", "RoadTouch",
           "road_touch"]


class PadExit(_t.NamedTuple):
    """One crossing: the pad, the way id, the rim point, the ground there
    and ``{base ribbon vertex: road distance s0 from the rim}``."""

    pad: LevelPad
    way: int
    xy: tuple[float, float]
    ground: float
    vertices: dict[int, float]


def _pad_shapes(pm, pads: _t.Sequence[LevelPad]) -> list:
    """Each pad's plan polygon (its flat faces, unioned), ``None`` without one."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    def poly(f):
        ring = [pm.vertices[v].xy for v in pm.ring_vertices(f.ring)]
        if len(ring) < 3:
            return None
        holes = [[pm.vertices[v].xy for v in pm.ring_vertices(h)] for h in f.holes]
        p = Polygon(ring, [h for h in holes if len(h) >= 3])
        return p if p.is_valid else p.buffer(0)
    out = []
    for pad in pads:
        ps = [q for q in (poly(pm.faces[fid]) for fid in pad.faces) if q is not None]
        u = unary_union(ps) if ps else None
        out.append(None if u is None or u.is_empty else u)
    return out


def _ribbon_vertices(pm) -> dict[int, set[int]]:
    """``{way id: the vertices of its ribbon faces}`` on the map."""
    from ..model.deck_ends import way_of_ref
    from ..model.planar import ROAD_ROLES, is_gap_ref
    out: dict[int, set[int]] = {}
    for f in pm.faces.values():
        if f.role in ROAD_ROLES and not is_gap_ref(f.ref) \
                and (w := way_of_ref(f.ref)) is not None:
            out.setdefault(w, set()).update(pm.ring_vertices(f.ring))
    return out


class _Net(_t.NamedTuple):
    """The mapped ribbon network cut at its points and the pad rims:
    ``adj[node] = [(way index, arc a, arc b, other node)]`` over the pieces
    outside every pad; ``starts`` the rim crossings ``(node, pad index,
    way index)``."""

    adj: dict
    starts: list
    lines: list


def _network(lines, shapes, allpads) -> _Net:
    """The walk's graph (:class:`_Net`)."""
    import shapely
    from shapely.strtree import STRtree
    tree = STRtree(shapes)
    adj: dict[tuple, list] = {}
    starts: list[tuple[tuple, int, int]] = []
    for i, (_w, ln) in enumerate(lines):
        arcs = {0.0, float(ln.length)}
        acc = 0.0
        cs = list(ln.coords)
        for a, b in zip(cs, cs[1:]):
            acc += ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
            arcs.add(acc)
        hit: dict[float, int] = {}
        for j in tree.query(ln, predicate="intersects").tolist():
            x = ln.intersection(shapes[j].boundary)
            for g in getattr(x, "geoms", [x]):
                if g.geom_type == "Point":
                    s = float(ln.project(g))
                    arcs.add(s)
                    hit[s] = j
        arcs_s = sorted(arcs)
        inside = []
        for s0, s1 in zip(arcs_s, arcs_s[1:]):
            m = ln.interpolate(0.5 * (s0 + s1))
            inside.append(bool(shapely.contains_xy(allpads, m.x, m.y)))
        for k, (s0, s1) in enumerate(zip(arcs_s, arcs_s[1:])):
            if s1 - s0 <= 1e-6 or inside[k]:
                continue
            a, b = _key(ln.interpolate(s0).coords[0]), _key(ln.interpolate(s1).coords[0])
            adj.setdefault(a, []).append((i, s0, s1, b))
            adj.setdefault(b, []).append((i, s1, s0, a))
        for k, s in enumerate(arcs_s):
            j = hit.get(s)
            if j is None:
                continue
            # THE ENTRY WITNESS: the way runs on INTO the pad on one side
            # of the crossing and onto open ground on the other
            before = inside[k - 1] if k > 0 else False
            after = inside[k] if k < len(inside) else False
            if before != after:
                starts.append((_key(ln.interpolate(s).coords[0]), j, i))
    return _Net(adj, starts, lines)


def _walk(net: _Net, start: tuple, need: float, ribbon: _t.Mapping[int, list],
          lane: float) -> dict[int, float]:
    """``{ribbon vertex: road distance}`` the walk from ``start`` reaches
    inside ``need`` metres (module doc): a branch stops at the first piece
    whose way the base map ribbons there."""
    best: dict[tuple, float] = {start: 0.0}
    out: dict[int, float] = {}
    pq: list[tuple[float, tuple]] = [(0.0, start)]
    while pq:
        d, n = heapq.heappop(pq)
        if d > best.get(n, float("inf")) or d > need:
            continue
        for i, sa, sb, m in net.adj.get(n, ()):
            lo, hi = min(sa, sb), max(sa, sb)
            got = [(abs(s - sa), v) for s, v in ribbon.get(i, ()) if lo - 1e-6 <= s <= hi + 1e-6]
            if got:
                # the road's FIRST station on the base map (within a lane of
                # the nearest vertex): the descent carries it on from there
                first = min(ds for ds, _v in got)
                for ds, v in got:
                    if ds <= first + lane and d + ds <= need:
                        out[v] = min(out.get(v, float("inf")), d + ds)
                continue                      # the base map carries the road on
            nd = d + (hi - lo)
            if nd < best.get(m, float("inf")):
                best[m] = nd
                heapq.heappush(pq, (nd, m))
    return out


def pad_exits(pm, law, airport, pads: "_t.Sequence[LevelPad] | None" = None,
              least_m: float = 0.0) -> tuple[PadExit, ...]:
    """Every exit of every pad of record and the base ribbon its ramp
    reaches (module doc).  ``pads``: other pads at a known level (the free
    pads once solved, ``pipeline/free_pad_run``); ``least_m``: the least run
    walked, where the road itself may stand off the ground at the exit."""
    import shapely
    from shapely.geometry import Point
    from shapely.ops import unary_union

    from ..model.planar import OSM_RIBBON_FEEDS
    from ..model.road_clearance import ribbon_half_width_m
    from .road_ways import road_ways
    pads = level_pads(pm) if pads is None else tuple(pads)
    dem = getattr(airport, "dem", None)
    if not pads or dem is None:
        return ()
    shapes = _pad_shapes(pm, pads)
    live = [k for k, s in enumerate(shapes) if s is not None]
    if not live:
        return ()
    allpads = unary_union([shapes[k] for k in live])
    g = float(law.tables.emit.road_contact.ramp_grade)
    lane = float(law.tables.emit.road_profile.lane_width_m)
    # the farthest any ramp may run: the highest offset of a pad over its ground
    near = allpads.buffer(max(least_m, max(
        abs(pads[k].level - float(dem.z(*shapes[k].centroid.coords[0]))) for k in live) / g)
        + 50.0 * lane)
    lines = [(w, ln) for w, ln in road_ways(getattr(airport, "osm_ways", ()))
             if getattr(w, "kind", "") in OSM_RIBBON_FEEDS and ln.intersects(near)]
    net = _network(lines, [shapes[k] if shapes[k] is not None else Point(0, 0).buffer(0)
                           for k in range(len(pads))], allpads)
    by_way = _ribbon_vertices(pm)
    shapely.prepare(allpads)
    ribbon: dict[int, list[tuple[float, int]]] = {}
    for i, (w, ln) in enumerate(lines):
        reach = ribbon_half_width_m(getattr(w, "tags", None), law) + lane
        for v in by_way.get(int(getattr(w, "id", 0)), ()):
            p = Point(pm.vertices[v].xy)
            # inside a pad, or on its rim (a road welded to it): the pad's own
            if shapely.dwithin(allpads, p, 0.05):
                continue
            if ln.distance(p) <= reach:
                ribbon.setdefault(i, []).append((float(ln.project(p)), v))
    out: list[PadExit] = []
    for node, j, i in sorted(net.starts):
        pad = pads[j]
        ground = float(dem.z(*node))
        need = max(least_m, abs(pad.level - ground) / g) + lane
        vs = _walk(net, node, need, ribbon, lane)
        if vs:
            out.append(PadExit(pad, int(getattr(lines[i][0], "id", 0)), node, ground, vs))
    return tuple(out)


def exit_seeds(exits: _t.Iterable[PadExit], law) -> dict[int, tuple[float, str]]:
    """``{ribbon vertex: (seed level, pad seed id)}``: the pad's level
    carried down (or, for a pad under its ground, up) the walked road at
    the design grade -- the highest where several exits reach a vertex
    (the lowest for a pad under its ground).  A seed another one's ramp
    passes over is withdrawn by the road ramp itself
    (``airport/road_ramp._dominated_pad_seeds``)."""
    from ..model.level_pads import pad_seed_id
    g = float(law.tables.emit.road_contact.ramp_grade)
    best: dict[int, tuple[float, str]] = {}
    for e in exits:
        sgn = 1.0 if e.pad.level >= e.ground else -1.0
        for v, s0 in e.vertices.items():
            z = e.pad.level - sgn * g * s0
            # the HIGHER envelope of the exits over a pad (``road_descent``'s
            # own), the lower one under it
            if v not in best or (sgn * z > sgn * best[v][0]):
                best[v] = (z, pad_seed_id(e.pad.block))
    return best


def bank_seeds(pm, law, pads: "_t.Sequence[LevelPad] | None" = None
               ) -> dict[int, tuple[float, str]]:
    """``{ribbon vertex: (least level, pad seed id)}`` over the vertices a
    mapped road shares with a pad of record's bank (a landing's collar, the
    strip between two blocks), where the bank stands on fill there: the pad's
    level less the bank's slope (``[design] bank_slope``) times the way to
    the pad's flat faces.  The highest where two banks meet."""
    from shapely.geometry import Point

    from ..model.level_pads import pad_seed_id
    from ..model.planar import is_bank_ref, is_osm_ribbon_ref, platform_ref_of
    from .road_descent import STAND_M
    pads = {p.ref: p for p in (level_pads(pm) if pads is None else pads)}
    if not pads:
        return {}
    slope = float(law.tables.emit.design.bank_slope)
    shapes: dict[str, _t.Any] = {}
    out: dict[int, tuple[float, str]] = {}
    for f in pm.faces.values():
        pad = pads.get(platform_ref_of(f.ref)) if is_bank_ref(f.ref) else None
        if pad is None:
            continue
        if pad.ref not in shapes:
            shapes[pad.ref] = _pad_shapes(pm, [pad])[0]
        for v in {v for ring in (f.ring, *f.holes) for v in pm.ring_vertices(ring)}:
            vx = pm.vertices[v]
            if vx.dem_z is None or shapes[pad.ref] is None or not any(
                    is_osm_ribbon_ref(pm.faces[q].ref)
                    for q in vx.incident_faces if q in pm.faces):
                continue
            z = pad.level - slope * float(shapes[pad.ref].distance(Point(vx.xy)))
            if z > float(vx.dem_z) + STAND_M and (v not in out or z > out[v][0]):
                out[v] = (z, pad_seed_id(pad.block))
    return out


class RoadTouch(_t.NamedTuple):
    """WHICH MAPPED ROAD ENTERS WHICH PAD, AND WHICH IS A DEAD-END STUB
    (RULINGS 2026-12-12h / 12n; spec ``groundside-all-pavement-one-solve-
    spec-20261212.md`` 2.3, 2.7): ``enters`` is ``{way id: the pad blocks}``,
    ``mapped`` every way with a ribbon here, ``stubs`` the ribbon vertices on
    a way's stub part."""

    enters: dict[int, frozenset[str]]
    mapped: frozenset[int]
    stubs: frozenset[int]


def road_touch(pm, law, airport, pad_reach_m: float) -> RoadTouch:
    """A mapped way ENTERS a pad block where its centreline crosses the
    block's rim, or where a free end of it stops within ``pad_reach_m`` of
    the rim: a way passing beside the pad does not.  Its STUB PART runs from
    a free end (a node no other way shares, at no pad, no airside pavement
    and no join to the road outside the patch) inward to the first junction,
    unless that run enters a pad: it is the pad's road and ramps to it.
    A tunnel or bridge way enters nothing and has no stub part."""
    import shapely
    import shapely.ops
    from shapely.geometry import Point
    from shapely.strtree import STRtree

    from ..law.tables import airside_stage_roles, is_rigid_role
    from ..model.planar import OSM_RIBBON_FEEDS, is_bank_ref, is_group_pad_ref
    from .road_ways import road_ways
    ways = getattr(airport, "osm_ways", ()) or ()
    degree: dict[tuple, int] = {}
    once: set[tuple] = set()
    for w in ways:
        pts = tuple(_key(p) for p in getattr(w, "points", ()))
        if not (getattr(w, "tags", None) or {}).get("highway") or pts in once:
            continue
        once.add(pts)
        for k, p in enumerate(pts):
            degree[p] = degree.get(p, 0) + (1 if k in (0, len(pts) - 1) else 2)
    faces: dict[str, list[int]] = {}
    stage1, airside = airside_stage_roles(law), []
    for f in pm.faces.values():
        if f.role in stage1:
            airside.append(LevelPad(str(f.ref), str(f.ref), None, 0.0, (f.id,), 0.0))
        elif is_rigid_role(law, f.role) and not (is_bank_ref(f.ref) or is_group_pad_ref(f.ref)):
            faces.setdefault(pad_block(f.ref), []).append(f.id)
    blocks = sorted(faces)
    shapes = _pad_shapes(pm, [LevelPad(b, b, None, 0.0, tuple(faces[b]), 0.0) for b in blocks])
    tree = STRtree([s for s in shapes if s is not None])
    named = [b for b, s in zip(blocks, shapes) if s is not None]
    paved = STRtree([s for s in _pad_shapes(pm, airside) if s is not None])
    joins = [Point(pm.vertices[v].xy) for v in (getattr(pm, "road_coverage_join", None) or {})]
    join_tree = STRtree(joins)
    lane = float(law.tables.emit.road_profile.lane_width_m)
    ribbon = _ribbon_vertices(pm)
    enters: dict[int, set[str]] = {}
    on_stub: dict[int, set[int]] = {}
    for w, ln in road_ways(ways):
        wid = int(getattr(w, "id", 0))
        if getattr(w, "kind", "") not in OSM_RIBBON_FEEDS or wid not in ribbon:
            continue
        pts = [_key(p) for p in w.points]
        got = {named[k] for k in tree.query(ln, predicate="intersects").tolist()}
        arcs = [float(ln.project(Point(p))) for p in pts]
        for end, inward in ((0, range(len(pts))), (len(pts) - 1, range(len(pts) - 1, -1, -1))):
            if degree.get(pts[end], 0) != 1:
                continue
            at = Point(pts[end])
            near = {named[k] for k in tree.query(
                at, predicate="dwithin", distance=pad_reach_m).tolist()}
            got |= near
            if near or len(paved.query(at, predicate="dwithin", distance=lane)) \
                    or len(join_tree.query(at, predicate="dwithin", distance=2.0 * lane)):
                continue
            node = next((k for k in inward if degree.get(pts[k], 0) >= 3), None)
            lo, hi = sorted((arcs[end], arcs[node if node is not None else len(pts) - 1 - end]))
            run = shapely.ops.substring(ln, lo, hi)
            if len(tree.query(run, predicate="intersects")) or (node is None and len(tree.query(
                    Point(pts[len(pts) - 1 - end]), predicate="dwithin", distance=pad_reach_m))):
                continue                    # its other end enters a pad: a pad road
            vs = sorted(ribbon[wid])
            s = shapely.line_locate_point(ln, shapely.points([pm.vertices[v].xy for v in vs]))
            for v, q in zip(vs, s.tolist()):
                if lo <= q <= hi and (node is None or q != arcs[node]):
                    on_stub.setdefault(v, set()).add(wid)
        if got:
            enters.setdefault(wid, set()).update(got)
    ways_at: dict[int, set[int]] = {}
    for wid, vs in ribbon.items():
        for v in vs & on_stub.keys():
            ways_at.setdefault(v, set()).add(wid)
    # a vertex of another road too is that road's, not the stub's
    return RoadTouch({k: frozenset(v) for k, v in enters.items()}, frozenset(ribbon),
                     frozenset(v for v, on in on_stub.items() if ways_at[v] == on))
