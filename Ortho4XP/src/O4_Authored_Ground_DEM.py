"""DEM prep's AUTHORED-GROUND substitution: every enabled pack's shipped
terraforming (``auto_patch_v2.airport.authored_ground``) written into the
tile raster.

Called by ``O4_Airport_Utils.smooth_raster_over_airports`` on every build,
right after the flat-site substitution and before the ``.alt`` write, so
the raster the mesher renders IS the array the solve samples, and an
author's plate wins over a synthetic flat site.  Like the flat-site
substitution it persists nothing: the shaped raster lives in memory for
the length of one build.

The packs are read in X-Plane's priority order (``O4_Scenery_Packs.
load_order``), the LOWEST first, so a pack drawn above another shapes the
ground last.  Every feature on the tile is applied, whichever airport it
belongs to (a pack's plate 22 km from its runways is still its ground).

A plate the shortcut repair clipped (``authored_ground.read``: its core
shrunk to what its objects need) falls to the real terrain this raster
holds no steeper than the groundside ramp law (``[terrace]
groundside_ramp_max``): its edge is widened into an embankment here, the
one reader that holds the real terrain under it (``authored_ground.
embanked``).

THE CORE CLASSES (hybrid spec §3, option D): before anything is applied,
each feature is judged ONCE against the real ground this raster holds and
the apt.dat airside of the pack's airports (``authored_ground.classify``);
only classes 1 (JOIN) and 2 (CUT) are baked, class 3 is withdrawn.  The
verdict rides on the provenance entry (``classes``), which the build reads
(``authored_ground.with_classes``) and never re-measures.

Records one ``authored_ground_provenance`` entry per pack on the DEM
object.  Never takes a build down: a failure leaves the surface as it
was and says so at verbosity 0.
"""
from __future__ import annotations

import os
import typing as _t

import numpy as np

import O4_UI_Utils as UI

__all__ = ["overlay_authored_ground"]


def tile_grounds(tile: _t.Any, xplane_root: str | None = None) -> list:
    """The authored grounds of every enabled pack, lowest priority first,
    that reach this tile."""
    from auto_patch_v2.airport import authored_ground as AG
    if xplane_root is None:
        xplane_root = getattr(tile, "auto_patch_xplane_root", None)
    if not xplane_root:
        try:
            from auto_patch.flat_site_mode import _resolve_xplane_root
            xplane_root = _resolve_xplane_root()
        except Exception:                                  # pragma: no cover
            xplane_root = None
    custom = os.path.join(xplane_root, "Custom Scenery") if xplane_root else ""
    if not custom or not os.path.isdir(custom):
        return []
    import O4_Scenery_Packs as PACKS
    out = []
    lat0, lon0 = float(tile.lat), float(tile.lon)
    for name in reversed(PACKS.load_order(custom)):
        root = os.path.join(custom, name)
        if not AG.pack_has_ground(root):
            continue
        ground = AG.read(AG.path_in(root))
        if ground is None:
            UI.vprint(0, "   [authored-ground] %s: %s is unreadable or of another "
                         "schema - not applied." % (name, AG.FILENAME))
            continue
        b = ground.bounds(pad_deg=0.05)
        if b is None or b[2] < lon0 or b[0] > lon0 + 1 or b[3] < lat0 or b[1] > lat0 + 1:
            continue
        out.append((name, root, ground))
    return out


def apply_to_dem(dem: _t.Any, tile_lat: float, tile_lon: float,
                 features: _t.Sequence) -> int:
    """Substitute the authored surface of ``features`` into ``dem.alt_dem``
    in place over the posts they reach; returns how many posts moved.
    ``dem.x0 … y1`` are tile-relative degrees, row 0 the north edge."""
    from auto_patch_v2.airport import authored_ground as AG
    if not features:
        return 0
    nx, ny = int(dem.nxdem), int(dem.nydem)
    xs = dem.x0 + np.arange(nx) * ((dem.x1 - dem.x0) / max(nx - 1, 1))
    ys = dem.y1 - np.arange(ny) * ((dem.y1 - dem.y0) / max(ny - 1, 1))
    lon = tile_lon + xs
    lat = tile_lat + ys
    pad_lat = max(f.reach_m() for f in features) / 111_320.0 + 1e-6
    pad_lon = pad_lat / max(np.cos(np.radians(tile_lat + 0.5)), 1e-3)
    b = np.array([f.bounds() for f in features])
    cols = np.flatnonzero((lon >= b[:, 0].min() - pad_lon) & (lon <= b[:, 2].max() + pad_lon))
    rows = np.flatnonzero((lat >= b[:, 1].min() - pad_lat) & (lat <= b[:, 3].max() + pad_lat))
    if not cols.size or not rows.size:
        return 0
    r0, r1, c0, c1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    glon, glat = np.meshgrid(lon[c0:c1], lat[r0:r1])
    window = np.asarray(dem.alt_dem[r0:r1, c0:c1], dtype=float)
    z, _core = AG.compose(features, glon.ravel(), glat.ravel(), window.ravel())
    z = z.reshape(window.shape)
    moved = int(np.count_nonzero(z != window))
    dem.alt_dem[r0:r1, c0:c1] = z.astype(dem.alt_dem.dtype, copy=False)
    return moved


def _raster_z(dem: _t.Any, tile_lat: float, tile_lon: float,
             lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """``dem.alt_dem`` read bilinear at WGS84 points (NaN off the tile)."""
    nx, ny = int(dem.nxdem), int(dem.nydem)
    c = (np.asarray(lon, float) - tile_lon - dem.x0) / ((dem.x1 - dem.x0) / max(nx - 1, 1))
    r = (dem.y1 - (np.asarray(lat, float) - tile_lat)) / ((dem.y1 - dem.y0) / max(ny - 1, 1))
    out = np.full(c.shape, np.nan)
    ok = (c >= 0) & (r >= 0) & (c <= nx - 1) & (r <= ny - 1)
    c0 = np.clip(np.floor(c[ok]).astype(int), 0, nx - 2)
    r0 = np.clip(np.floor(r[ok]).astype(int), 0, ny - 2)
    fc, fr = c[ok] - c0, r[ok] - r0
    a = np.asarray(dem.alt_dem, dtype=float)
    out[ok] = ((1 - fr) * ((1 - fc) * a[r0, c0] + fc * a[r0, c0 + 1])
               + fr * ((1 - fc) * a[r0 + 1, c0] + fc * a[r0 + 1, c0 + 1]))
    return out


def _airside(root: str, xplane_root: str | None, law: _t.Any) -> tuple[_t.Any, _t.Any]:
    """``(airside, runways)`` (``authored_ground.airside_ll``) of every
    airport the pack's own apt.dat carries, as the build reads each."""
    import shapely
    from auto_patch_v2.airport.load import read_apt
    from O4_Scenery_Packs import earth_nav_data
    from auto_patch_v2.airport import authored_ground as AG
    from auto_patch_v2.airport.apt_dat import airports_in
    path = os.path.join(earth_nav_data(root), "apt.dat")
    air, rwy = [], []
    for icao in (airports_in(path) if os.path.isfile(path) and xplane_root else ()):
        try:
            a, r = AG.airside_ll(read_apt(icao, xplane_root, law)[2])
        except (OSError, ValueError) as error:
            UI.vprint(0, "   [authored-ground] %s: no airside read (%s)" % (icao, error))
            continue
        air.append(a)
        rwy.append(r)
    return ((shapely.union_all(air) if air else shapely.Polygon()),
            (shapely.union_all(rwy) if rwy else shapely.Polygon()))


def overlay_authored_ground(tile: _t.Any) -> None:
    """THE DEM-ASSEMBLY STEP (module docstring)."""
    dem = getattr(tile, "dem", None)
    if dem is None or getattr(dem, "alt_dem", None) is None:
        return
    try:
        grounds = tile_grounds(tile)
    except Exception as error:
        UI.vprint(0, "   ERROR: authored ground skipped (", type(error).__name__, ":",
                  str(error), ") - DEM prep left as it was.")
        return
    stamped = list(getattr(dem, "authored_ground_provenance", None) or [])
    if grounds:
        from auto_patch_v2.airport import authored_ground as AG
        from auto_patch_v2.law.tables import load_default
        law = load_default()
        grade = float(law.tables.emit.terrace.groundside_ramp_max)
    for name, root, ground in grounds:
        try:
            def real(lo, la):
                return _raster_z(dem, float(tile.lat), float(tile.lon), lo, la)
            ground = AG.embanked(ground, real, grade)
            air, rwy = _airside(root, getattr(tile, "auto_patch_xplane_root", None), law)
            classes = AG.classify(ground, real, air, law, rwy)
            lat0, lon0 = float(tile.lat), float(tile.lon)
            pad = max(f.reach_m() for f in ground.features) / 111_320.0
            here = {f.order for f in ground.features
                    if (lambda b: b[2] + pad >= lon0 and b[0] - pad <= lon0 + 1
                        and b[3] + pad >= lat0 and b[1] - pad <= lat0 + 1)(f.bounds())}
            classes = {k: c for k, c in classes.items() if k in here}
            kept = AG.with_classes(ground, classes)
            for c in classes.values():
                UI.vprint(1, "   [authored-ground] %s feature %d: class %d (%s), step %s, "
                             "capacity %.2f m, %d airside edge points"
                          % (name, c.order, c.cls, c.why,
                             "-" if c.step_m is None else "%+.2f m" % c.step_m,
                             c.capacity_m, c.edge_n))
            moved = apply_to_dem(dem, float(tile.lat), float(tile.lon), kept.features)
        except Exception as error:
            UI.vprint(0, "   ERROR: authored ground of", name, "not applied (",
                      type(error).__name__, ":", str(error), ").")
            continue
        stamped.append({"pack": name, "sha256": ground.sha256,
                        "features": len(kept.features), "posts": moved,
                        "skipped": dict(ground.skipped),
                        "clipped": [c.order for c in ground.clipped],
                        "classes": {str(k): c.stamp() for k, c in classes.items()}})
        UI.vprint(1, "   [authored-ground] %s: %d features kept, %d withdrawn (class 3), "
                     "%d DEM posts shaped%s"
                  % (name, len(kept.features), len(kept.withdrawn), moved,
                     "; skipped " + ", ".join("%d %s" % (n, k) for k, n in
                                              sorted(ground.skipped.items()))
                     if ground.skipped else ""))
    dem.authored_ground_provenance = stamped
