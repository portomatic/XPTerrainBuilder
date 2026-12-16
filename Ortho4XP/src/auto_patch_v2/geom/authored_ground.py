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

__all__ = ["Feature", "Metric", "Surface", "compose", "core_polygon", "edge_samples"]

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
        """How far past its own points the feature shapes ground: a square
        end cap's corner stands ``W/2 * sqrt(2)`` from the line's end."""
        return self.width_m / 2.0 * math.sqrt(2.0) + self.falloff_m


class Metric:
    """A local metric plane about ``(lon0, lat0)``: ``xy(lon, lat)`` in
    metres (equirectangular; the blend over an airport needs no more)."""

    def __init__(self, lon0: float, lat0: float) -> None:
        self.lon0, self.lat0 = float(lon0), float(lat0)
        self.kx = _M_PER_DEG * math.cos(math.radians(self.lat0))

    def xy(self, lon: _t.Any, lat: _t.Any) -> tuple[np.ndarray, np.ndarray]:
        return ((np.asarray(lon, dtype=float) - self.lon0) * self.kx,
                (np.asarray(lat, dtype=float) - self.lat0) * _M_PER_DEG)

    def ll(self, x: _t.Any, y: _t.Any) -> tuple[np.ndarray, np.ndarray]:
        """The inverse of :meth:`xy`."""
        return (np.asarray(x, dtype=float) / self.kx + self.lon0,
                np.asarray(y, dtype=float) / _M_PER_DEG + self.lat0)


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


class _Shape:
    """One feature in a fixed metric plane: its plate (prepared) or its
    line, ready to be asked at many points."""

    def __init__(self, f: Feature, m: Metric) -> None:
        import shapely
        self.f = f
        if f.kind == "flatten":
            self.poly = core_polygon(f, m)
            shapely.prepare(self.poly)
        else:
            line = f.rings[0]
            self.px, self.py = m.xy([p[0] for p in line], [p[1] for p in line])
            self.pz = np.array([p[2] for p in line], dtype=float)

    def at(self, x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """``(height, weight)`` at metric points."""
        return (self._flatten(x, y) if self.f.kind == "flatten" else self._ribbon(x, y))

    def _flatten(self, x, y):
        import shapely
        f = self.f
        inside = shapely.contains_xy(self.poly, x, y)
        d = np.zeros_like(x)
        out = ~inside
        if out.any() and f.falloff_m > 0.0:
            d[out] = shapely.distance(self.poly, shapely.points(x[out], y[out]))
        elif out.any():
            d[out] = np.inf
        return np.full_like(x, f.z_m), _weight(d, f.falloff_m)

    def _ribbon(self, x, y):
        """SQUARE END CAPS (coordinator 2026-12-16, msfs2xp's terraform
        line, measured best on the KPHX v11 prototype): the core runs W/2
        past the line's first and last points, its ends square; interior
        joints stay round.  Distance past the core is rectangular there."""
        px, py, pz = self.px, self.py, self.pz
        half = self.f.width_m / 2.0
        n = len(px) - 1
        best_d = np.full_like(x, np.inf)
        best_z = np.full_like(x, np.nan)
        for k in range(n):
            ax, ay = px[k], py[k]
            dx, dy = px[k + 1] - ax, py[k + 1] - ay
            seg = math.hypot(dx, dy)
            if seg <= 0.0:
                continue
            ux, uy = dx / seg, dy / seg
            s = (x - ax) * ux + (y - ay) * uy
            perp = np.abs((y - ay) * ux - (x - ax) * uy)
            lo = -half if k == 0 else 0.0
            hi = seg + half if k == n - 1 else seg
            before, after = lo - s, s - hi
            along = np.maximum(np.maximum(before, after), 0.0)
            # past a cap: the rectangular excess past the core; past an
            # interior joint: the distance to the joint (round); else the
            # perpendicular
            cap = ((before > 0.0) & (k == 0)) | ((after > 0.0) & (k == n - 1))
            d = np.where(cap, np.hypot(np.maximum(perp - half, 0.0), along) + half,
                         np.hypot(perp, along))
            closer = d < best_d
            best_d[closer] = d[closer]
            t = np.clip(s / seg, 0.0, 1.0)
            best_z[closer] = (pz[k] + t * (pz[k + 1] - pz[k]))[closer]
        return best_z, _weight(best_d - half, self.f.falloff_m)


def core_polygon(f: Feature, m: Metric) -> _t.Any:
    """The feature's CORE in the metric plane ``m`` (shapely): the plate
    (holes included), or the ribbon's line buffered by half its width with
    SQUARE end caps and round interior joints (:meth:`_Shape._ribbon`)."""
    import shapely
    if f.kind == "flatten":
        rings = [np.column_stack(m.xy([p[0] for p in r], [p[1] for p in r])) for r in f.rings]
        poly = shapely.Polygon(rings[0], rings[1:])
        return poly if poly.is_valid else shapely.make_valid(poly)
    x, y = m.xy([p[0] for p in f.rings[0]], [p[1] for p in f.rings[0]])
    return shapely.LineString(np.column_stack([x, y])).buffer(
        f.width_m / 2.0, cap_style="square", join_style="round")


def edge_samples(f: Feature, m: Metric, out_m: float, spacing_m: float,
                 in_m: float = 0.5) -> tuple[np.ndarray, np.ndarray]:
    """THE EDGE OF A FEATURE AS OUR GROUND MEETS IT (hybrid spec §3.1):
    ``(outside, inside)``, two ``(n, 2)`` metric arrays -- points on the
    core's outline grown by ``falloff_m + out_m`` (every ``spacing_m``),
    each paired with the point ``in_m`` inside the core on the line through
    its nearest core-edge point: where real ground is read beside the
    feature, and where the author's height is read at its edge."""
    import shapely
    core = core_polygon(f, m)
    if core.is_empty:
        return np.empty((0, 2)), np.empty((0, 2))
    grown = core.buffer(f.falloff_m + out_m)
    rings = [g.exterior for g in getattr(grown, "geoms", (grown,))]
    outs: list[tuple[float, float]] = []
    for ring in rings:
        n = max(16, int(ring.length / max(spacing_m, 1e-3)))
        outs.extend((p.x, p.y) for p in (ring.interpolate(k / n, normalized=True)
                                         for k in range(n)))
    out = np.asarray(outs, dtype=float).reshape(-1, 2)
    edge = core.boundary
    near = np.array([[q.x, q.y] for q in (edge.interpolate(edge.project(shapely.Point(p)))
                                          for p in out)], dtype=float).reshape(-1, 2)
    d = near - out
    norm = np.hypot(d[:, 0], d[:, 1])
    norm[norm <= 0.0] = 1.0
    return out, near + d / norm[:, None] * in_m


class Surface:
    """THE AUTHORED SURFACE, prepared once about ``(lon0, lat0)`` and asked
    at many points (:meth:`at`); :func:`compose` is one ask of a surface
    prepared about the points themselves."""

    def __init__(self, features: _t.Iterable[Feature], lon0: float, lat0: float) -> None:
        self.features = tuple(features)
        self.metric = Metric(lon0, lat0)
        self._shapes: dict[int, _Shape] = {}
        self._boxes = np.array([self._box(f) for f in self.features]).reshape(-1, 4)

    def _box(self, f: Feature) -> tuple[float, float, float, float]:
        x0, y0, x1, y1 = f.bounds()
        rx = f.reach_m() / (self.metric.kx or _M_PER_DEG) + 1e-9
        ry = f.reach_m() / _M_PER_DEG + 1e-9
        return (x0 - rx, y0 - ry, x1 + rx, y1 + ry)

    def _shape(self, k: int) -> _Shape:
        got = self._shapes.get(k)
        if got is None:
            got = self._shapes[k] = _Shape(self.features[k], self.metric)
        return got

    def at(self, lon: _t.Any, lat: _t.Any, base: _t.Any, which: bool = False
           ) -> tuple[np.ndarray, ...]:
        """``(z, core)`` at ``(lon, lat)`` over the ground ``base``
        (:func:`compose`'s contract); ``which``: ``(z, core, order)``, the
        file ``order`` of the feature holding each core point (-1 none)."""
        lon = np.atleast_1d(np.asarray(lon, dtype=float))
        lat = np.atleast_1d(np.asarray(lat, dtype=float))
        z = np.array(np.broadcast_to(np.asarray(base, dtype=float), lon.shape))
        core = np.zeros(lon.shape, dtype=bool)
        top = np.full(lon.shape, -1, dtype=int)
        if not self.features or not lon.size:
            return (z, core, top) if which else (z, core)
        b = self._boxes
        hit = ((b[:, 0] <= lon.max()) & (b[:, 2] >= lon.min())
               & (b[:, 1] <= lat.max()) & (b[:, 3] >= lat.min()))
        for k in np.flatnonzero(hit):
            x0, y0, x1, y1 = b[k]
            near = (lon >= x0) & (lon <= x1) & (lat >= y0) & (lat <= y1)
            if not near.any():
                continue
            x, y = self.metric.xy(lon[near], lat[near])
            fz, w = self._shape(int(k)).at(x, y)
            sub = z[near]
            ok = w > 0.0
            sub[ok] = sub[ok] + w[ok] * (fz[ok] - sub[ok])
            full = w >= 1.0
            sub[full] = fz[full]                   # the author's, whatever lies below
            z[near] = sub
            c = core[near]
            c[ok] = w[ok] >= 1.0
            core[near] = c
            t = top[near]
            t[ok] = np.where(full[ok], self.features[k].order, -1)
            top[near] = t
        return (z, core, top) if which else (z, core)


def compose(features: _t.Iterable[Feature], lon: _t.Any, lat: _t.Any,
            base: _t.Any) -> tuple[np.ndarray, np.ndarray]:
    """THE AUTHORED SURFACE at points ``(lon, lat)`` over the ground
    ``base`` there: each feature, in composition order, blends its height
    over what lies below by its weight.  Returns ``(z, core)``: ``core``
    is True where the top-most shaping feature holds the point at full
    weight (its height is the author's, whatever ``base`` is)."""
    lon = np.atleast_1d(np.asarray(lon, dtype=float))
    lat = np.atleast_1d(np.asarray(lat, dtype=float))
    if not lon.size:
        return np.array(np.broadcast_to(np.asarray(base, dtype=float), lon.shape)), \
            np.zeros(lon.shape, dtype=bool)
    return Surface(features, float(np.mean(lon)), float(np.mean(lat))).at(lon, lat, base)
