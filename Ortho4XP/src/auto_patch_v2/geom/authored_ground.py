"""THE AUTHORED SURFACE: a scenery author's shaping features (flatten
plates and ribbons, in lon/lat with heights in metres MSL) composed over
the ground below them, in draw order.  Pure geometry; the reader is
``airport/authored_ground``.

A feature holds its height in its CORE (inside a plate; within half its
width of a ribbon's line, the height interpolated along it) and blends to
what lies below over ``falloff_m`` past the core, by a smoothstep of the
distance (1 at the core's edge, 0 at the falloff).  Features compose in
the order given, each over the result of those before it.
"""
from __future__ import annotations

import dataclasses as _dc
import math
import typing as _t

import numpy as np

__all__ = ["Feature", "Metric", "compose"]

#: metres per degree of latitude (local metric plane; the blend needs no
#: geodesy finer than this over an airport)
_M_PER_DEG = 111_320.0


@_dc.dataclass(frozen=True)
class Feature:
    """One shaping feature, in lon/lat: ``kind`` ``flatten`` | ``ribbon``;
    ``points`` the ring (flatten, exterior first then holes) or the line
    (ribbon, with z); ``z_m`` the plate height (flatten), ``width_m`` the
    full width (ribbon)."""

    kind: str
    rings: tuple[tuple[tuple[float, ...], ...], ...]
    z_m: float
    width_m: float
    falloff_m: float
    layer: int
    order: int

    def bounds(self) -> tuple[float, float, float, float]:
        xs = [p[0] for r in self.rings for p in r]
        ys = [p[1] for r in self.rings for p in r]
        return (min(xs), min(ys), max(xs), max(ys))

    def reach_m(self) -> float:
        """How far past its own points the feature shapes ground."""
        return self.width_m / 2.0 + self.falloff_m


class Metric:
    """A local metric plane about ``(lon0, lat0)``: ``xy(lon, lat)`` in
    metres (equirectangular; the blend over an airport needs no more)."""

    def __init__(self, lon0: float, lat0: float) -> None:
        self.lon0, self.lat0 = float(lon0), float(lat0)
        self.kx = _M_PER_DEG * math.cos(math.radians(self.lat0))

    def xy(self, lon: _t.Any, lat: _t.Any) -> tuple[np.ndarray, np.ndarray]:
        return ((np.asarray(lon, dtype=float) - self.lon0) * self.kx,
                (np.asarray(lat, dtype=float) - self.lat0) * _M_PER_DEG)


def _smooth(s: np.ndarray) -> np.ndarray:
    s = np.clip(s, 0.0, 1.0)
    return s * s * (3.0 - 2.0 * s)


def _weight(d_past_core: np.ndarray, falloff_m: float) -> np.ndarray:
    """1 inside the core (``d <= 0``), a smoothstep to 0 at the falloff."""
    w = np.zeros_like(d_past_core)
    w[d_past_core <= 0.0] = 1.0
    if falloff_m > 0.0:
        band = (d_past_core > 0.0) & (d_past_core < falloff_m)
        w[band] = _smooth(1.0 - d_past_core[band] / falloff_m)
    return w


def _flatten(f: Feature, m: Metric, x: np.ndarray, y: np.ndarray
             ) -> tuple[np.ndarray, np.ndarray]:
    import shapely
    rings = [np.column_stack(m.xy([p[0] for p in r], [p[1] for p in r])) for r in f.rings]
    poly = shapely.Polygon(rings[0], rings[1:])
    if not poly.is_valid:
        poly = shapely.make_valid(poly)
    inside = shapely.contains_xy(poly, x, y)
    d = np.zeros_like(x)
    out = ~inside
    if out.any() and f.falloff_m > 0.0:
        d[out] = shapely.distance(poly, shapely.points(x[out], y[out]))
    elif out.any():
        d[out] = np.inf
    return np.full_like(x, f.z_m), _weight(d, f.falloff_m)


def _ribbon(f: Feature, m: Metric, x: np.ndarray, y: np.ndarray
            ) -> tuple[np.ndarray, np.ndarray]:
    line = f.rings[0]
    px, py = m.xy([p[0] for p in line], [p[1] for p in line])
    pz = np.array([p[2] for p in line], dtype=float)
    best_d = np.full_like(x, np.inf)
    best_z = np.full_like(x, np.nan)
    for k in range(len(line) - 1):
        ax, ay, bx, by = px[k], py[k], px[k + 1], py[k + 1]
        dx, dy = bx - ax, by - ay
        ll = dx * dx + dy * dy
        t = (np.zeros_like(x) if ll <= 0.0
             else np.clip(((x - ax) * dx + (y - ay) * dy) / ll, 0.0, 1.0))
        d = np.hypot(x - (ax + t * dx), y - (ay + t * dy))
        closer = d < best_d
        best_d[closer] = d[closer]
        best_z[closer] = pz[k] + t[closer] * (pz[k + 1] - pz[k])
    return best_z, _weight(best_d - f.width_m / 2.0, f.falloff_m)


_SHAPES = {"flatten": _flatten, "ribbon": _ribbon}


def compose(features: _t.Iterable[Feature], lon: _t.Any, lat: _t.Any,
            base: _t.Any) -> tuple[np.ndarray, np.ndarray]:
    """THE AUTHORED SURFACE at points ``(lon, lat)`` over the ground
    ``base`` there: each feature, in composition order, blends its height
    over what lies below by its weight.  Returns ``(z, core)``: ``core``
    is True where the top-most shaping feature holds the point at full
    weight (its height is the author's, whatever ``base`` is)."""
    lon = np.atleast_1d(np.asarray(lon, dtype=float))
    lat = np.atleast_1d(np.asarray(lat, dtype=float))
    z = np.array(np.broadcast_to(np.asarray(base, dtype=float), lon.shape))
    core = np.zeros(lon.shape, dtype=bool)
    feats = tuple(features)
    if not feats or not lon.size:
        return z, core
    m = Metric(float(np.mean(lon)), float(np.mean(lat)))
    for f in feats:
        reach_deg = f.reach_m() / (m.kx or _M_PER_DEG) + 1e-9
        x0, y0, x1, y1 = f.bounds()
        near = ((lon >= x0 - reach_deg) & (lon <= x1 + reach_deg)
                & (lat >= y0 - f.reach_m() / _M_PER_DEG - 1e-9)
                & (lat <= y1 + f.reach_m() / _M_PER_DEG + 1e-9))
        if not near.any():
            continue
        x, y = m.xy(lon[near], lat[near])
        fz, w = _SHAPES[f.kind](f, m, x, y)
        sub = z[near]
        ok = w > 0.0
        sub[ok] = sub[ok] + w[ok] * (fz[ok] - sub[ok])
        full = w >= 1.0
        sub[full] = fz[full]                   # the author's, whatever lies below
        z[near] = sub
        c = core[near]
        c[ok] = w[ok] >= 1.0
        core[near] = c
    return z, core
