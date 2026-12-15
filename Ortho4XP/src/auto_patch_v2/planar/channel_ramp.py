"""A ROAD LEAVING A CHANNEL THROUGH ITS WALL CLIMBS ON A RAMP PART OF THE
FLOOR (#2127 round 3, spec ``sim-review/2127-R3.md`` §3 Part A).

THE EXIT (A1): a mapped at-grade road route of a ribbon class
(``planar/cut_runout.road_routes``, the crest ring as the level) whose
crossing way runs on the channel's floor for at least ``[channel]
corridor_min_length_m`` and that leaves the corridor for good
(``cut_runout.exits``, read within the run-out reach) through a LATERAL wall —
an end line is the corridor's own end.  Exits within
``cut_runout.END_M`` of each other are ONE end (``cut_runout.exit_ends``):
parallel carriageways climb side by side, each on its own ramp.

THE PROFILE (A2): the road ramp law from the floor edge outward (a hidden
shell's member feet state no ramp: the shell is dropped before the terrain
is shaped, owner RULINGS 2026-12-12m (1)).

THE CELL (A3): the ramp's plan is the exit route's carriageway from its
first station to its top, ;
``ChannelRamp.outline`` (the ramp ⊕ the channel's wall band, flat at the
top line) is what the main floor stands back from and the corridor's knife
covers (``channel_claims.channel_cells``).  Its floor is read by
``geom/channel_declared``.  Nothing here names an airport or a pack.
"""
from __future__ import annotations

import math
import typing as _t

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import substring, unary_union

from ..airport.dem import dem_z_at
from ..geom.ramp_profile import runout_profile
from ..model.structures import ChannelRamp, profile_z
from .channel_geometry import _poly
from .cut_runout import MAX_RUN_M, exit_ends, exits, road_routes

__all__ = ["exit_ramps", "crest_with_ramps"]

#: the ramp's long section is stated every this many metres
STEP_M = 2.0


class _Exit(_t.NamedTuple):
    point: Point
    out: tuple[float, float]   # the outward direction at the crossing
    route: LineString          # oriented outward: ``t`` grows away from the floor
    half: float
    way: object
    in_floor: float


def exit_ramps(airport, law, cid: str, axis_ln: LineString, ends: tuple[float, float],
               profile, region, crest_ring, band: float
               ) -> tuple[tuple[ChannelRamp, ...], list[str]]:
    """``(ramps, notes)`` of one channel (module doc)."""
    floor, crest = _poly(region), _poly(crest_ring)
    if floor is None or crest is None or getattr(airport, "dem", None) is None:
        return (), []
    notes: list[str] = []
    found = _exits(airport, law, cid, axis_ln, ends, floor, crest, band, notes)
    ramps: list[ChannelRamp] = []
    by_pt = {id(e.point): e for e in found}
    for _lip, _d, pts in exit_ends([(e.point, e.out) for e in found]):
        # one end: each carriageway climbs its own ramp, side by side
        for e in sorted((by_pt[id(p)] for p in pts), key=lambda e: -e.in_floor):
            got = _ramp(airport, law, cid, len(ramps), e, profile, axis_ln, floor, band, notes)
            if got is not None:
                ramps.append(got)
    return tuple(ramps), notes


def crest_with_ramps(crest_ring, ramps) -> tuple:
    """The crest ring taking in every ramp's outline (A3: the knife, the
    keep-out and every reader of the corridor cover the ramp's run past the
    crest), or ``crest_ring`` unchanged without ramps."""
    if not ramps:
        return crest_ring
    got = unary_union([g for g in (_poly(crest_ring), *(_poly(r.outline) for r in ramps))
                       if g is not None])
    if got.geom_type != "Polygon":
        got = max(got.geoms, key=lambda g: g.area)
    return tuple(got.exterior.coords)[:-1]


def _exits(airport, law, cid, axis_ln, ends, floor, crest, band, notes) -> list[_Exit]:
    """Every lateral exit of the corridor (A1), one per crossing way."""
    ch = law.tables.structures.channel
    grid = float(law.tables.emit.identity.min_distinct_spacing_m)
    out: list[_Exit] = []
    for route, half, ways in road_routes(airport, law, [crest], grid, with_ways=True):
        for p, d in exits(crest, Polygon(), [route], reach=MAX_RUN_M):
            w = min(ways, key=lambda w: LineString(w.points).distance(p))
            if LineString(w.points).distance(p) > half:
                continue
            s = axis_ln.project(p)
            if not ends[0] + band < s < ends[1] - band:
                continue                         # through an end line: rejoin's
            inf = LineString(w.points).intersection(floor).length
            if inf < ch.corridor_min_length_m:
                if inf > 0.0:
                        notes.append(f"{cid}: way {w.id} leaves through the wall at "
                                 f"{_ll(airport, p)} with {inf:.0f} m on the floor (< [channel] "
                                 f"corridor_min_length_m {ch.corridor_min_length_m:.0f}) — "
                                 f"no exit ramp (#2127 R3 A1)")
                continue
            t = route.project(p)
            ahead = route.interpolate(min(route.length, t + 1.0))
            if (ahead.x - p.x) * d[0] + (ahead.y - p.y) * d[1] < 0.0:
                route = LineString(list(route.coords)[::-1])
            out.append(_Exit(p, d, route, half, w, inf))
    return out


def _ramp(airport, law, cid, n, lead: _Exit, profile, axis_ln, floor, band, notes):
    """One exit's ``ChannelRamp`` or ``None``."""
    tn = law.tables.structures.tunnel
    visual = float(law.tables.emit.cockpit.visual_m)
    route = lead.route
    t_x = route.project(lead.point)

    def ground(u: float) -> float:
        return _ground(airport, route, u)
    lips = [route.project(q) for q in shapely.get_parts(route.intersection(floor.boundary))
            if q.geom_type == "Point"]
    lips = [t for t in lips if t <= t_x]
    if not lips:
        return None
    t0 = max(lips)
    z0 = profile_z(profile, axis_ln.project(route.interpolate(t0)))
    if ground(t0) <= z0 + visual:
        notes.append(f"{cid}: way {lead.way.id} leaves through the wall at "
                     f"{_ll(airport, lead.point)} onto ground within {visual} m of the "
                     f"floor — no exit ramp (#2127 R3 A2)")
        return None
    rise = _fitted_run(z0, lambda u: ground(t0 + u), tn.ramp_grade, tn, route.length - t0)
    prof, source = [(t0 + u, z) for u, z in rise], "law"
    t0, t_top = prof[0][0], min(prof[-1][0], route.length)
    if t_top - t0 < 2.0 * STEP_M:
        return None
    ts = sorted({*np.arange(t0, t_top, STEP_M).tolist(), t_top})
    zs = np.interp(ts, [t for t, _z in prof], [z for _t, z in prof])
    stations = tuple((float(route.interpolate(t).x), float(route.interpolate(t).y), float(z))
                     for t, z in zip(ts, zs, strict=True))
    ring = _plan(lead, t0, t_top)
    if ring is None:
        return None
    outline = _outline(ring, route, t_top, band)
    ref = f"channel_floor:{cid.split(':')[-1]}#r{n}"
    from .channel import way_key
    notes.append(f"{cid}: exit ramp {ref} ({source}) for way {lead.way.id} leaving the wall at "
                 f"{_ll(airport, lead.point)}: {zs[0]:.2f} -> {zs[-1]:.2f} m over "
                 f"{t_top - t0:.0f} m, steepest {_steepest(ts, zs):.1%} (#2127 R3 A1-A3)")
    rec = ChannelRamp(ref, tuple(ring.exterior.coords)[:-1], tuple(outline.exterior.coords)[:-1],
                      stations, source, (way_key(lead.way),))
    return rec


def _fitted_run(z0: float, ground, g: float, tn, avail: float) -> list[tuple[float, float]]:
    """The run-out off ``z0`` at grade ``g`` (``geom/ramp_profile.
    runout_profile``), steepened a point at a time to ``ramp_max_grade``
    while it would not meet its ground within the ``avail`` metres of road
    left (a road that ends: the ramp meets its ground before it)."""
    cap = float(tn.ramp_max_grade)
    while True:
        rise = runout_profile(z0, ground, g, cap, MAX_RUN_M)
        if rise[-1][0] <= avail or g >= cap:
            return rise
        g = min(cap, g + 0.01)


def _plan(lead: _Exit, t0: float, t_top: float) -> "Polygon | None":
    """The ramp's plan: the exit route's carriageway over the ramp's span
    (A3); one polygon."""
    plan = substring(lead.route, t0, t_top).buffer(lead.half, cap_style="flat",
                                                   join_style="mitre")
    if plan.is_empty:
        return None
    if plan.geom_type != "Polygon":
        plan = max(plan.geoms, key=lambda g: g.area)
    return Polygon(plan.exterior)


def _outline(ring: Polygon, route: LineString, t_top: float, band: float) -> Polygon:
    """``ring`` ⊕ ``band``, cut off flat at the top line (A3: the road the
    ramp hands over to is never knifed back from it)."""
    p = route.interpolate(t_top)
    q = route.interpolate(max(0.0, t_top - 1.0))
    ux, uy = p.x - q.x, p.y - q.y
    n = math.hypot(ux, uy) or 1.0
    ux, uy = ux / n, uy / n
    big = 10.0 * (band + math.sqrt(ring.area) + 1.0)
    beyond = Polygon([(p.x - uy * big, p.y + ux * big), (p.x - uy * big + ux * big,
                                                         p.y + ux * big + uy * big),
                      (p.x + uy * big + ux * big, p.y - ux * big + uy * big),
                      (p.x + uy * big, p.y - ux * big)])
    out = ring.buffer(band, join_style="mitre").difference(beyond)
    if out.geom_type != "Polygon":
        out = max(out.geoms, key=lambda g: g.area)
    return out


def _ground(airport, route: LineString, u: float) -> float:
    """The DEM on the route ``u`` metres along it (its end tangent beyond)."""
    if u <= route.length:
        p = route.interpolate(u)
        return dem_z_at(airport, (p.x, p.y))
    a, b = route.coords[-2], route.coords[-1]
    n = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
    k = u - route.length
    return dem_z_at(airport, (b[0] + (b[0] - a[0]) / n * k, b[1] + (b[1] - a[1]) / n * k))


def _steepest(ts, zs) -> float:
    return max((abs(zs[k + 1] - zs[k]) / max(ts[k + 1] - ts[k], 1e-6)
                for k in range(len(ts) - 1)), default=0.0)


def _ll(airport, p) -> str:
    la, lo = airport.frame.transformers()[1](p.x, p.y)
    return f"{la:.6f},{lo:.6f}"
