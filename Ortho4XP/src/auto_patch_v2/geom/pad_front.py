"""DOES A PAD FRONT AIRSIDE?  The one geometric test of the platform planner
(``planar/pad_blocks.plan_blocks``) and of the base map's pad roads
(``planar/pad_blocks``): the airside pavement within ``near`` of the pad
and the stations of the pad's own ring that stand as near to it."""
from __future__ import annotations

from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

__all__ = ["FRONT_STEP_M", "MIN_STATIONS", "airside_front", "ring_stations"]

#: the frontage's station step (m): ``planar/platform._STEP_M``'s resolution
FRONT_STEP_M = 2.0
#: a plane is fitted to no fewer stations: under it the pad fronts nothing
MIN_STATIONS = 3


def ring_stations(ring, step: float) -> list[tuple[float, float]]:
    """``ring`` at stations ``step`` apart (four at least)."""
    n = max(4, int(ring.length // step))
    return [ring.interpolate(i * ring.length / n).coords[0] for i in range(n)]


def airside_front(pad: Polygon, airside, near: float):
    """``(the polygons of airside within near, the pad ring's stations, the
    indices of those within near of them)``, or ``None`` where the pad
    fronts no airside pavement (fewer than :data:`MIN_STATIONS` stations)."""
    fronted = [q for q in airside if q.distance(pad) <= near]
    if not fronted:
        return None
    u = unary_union(fronted)
    samp = ring_stations(pad.exterior, FRONT_STEP_M)
    keep = [i for i, xy in enumerate(samp) if u.distance(Point(xy)) <= near]
    return None if len(keep) < MIN_STATIONS else (fronted, samp, keep)
