"""The drawn gate's AUTHORED-GROUND layer (owner 2026-12-16, the MSFS
port): does the drawn ground stand where the pack's author shaped it, under
the objects the engine kept as authored?

A pack that ships its terraforming (``auto_patch_v2.airport.
authored_ground``) has every object kept as written, so the only thing
that can float or bury one is the ground.  For each row of the pack's
``msfs2xp_placements.csv`` the ground the author meant is:

* inside a feature's CORE, the authored height there (``compose``): the
  object is written ``OBJECT_MSL`` on it;
* elsewhere, for a row MSFS placed by MSL (``msfs_alt_is_agl`` = no), its
  MSFS altitude less its height above ground;
* elsewhere, for an AGL row: nothing to measure, X-Plane drapes it on
  whatever ground is drawn.

The drawn mesh under the row is read against that (bar :data:`BAR_M`, the
port plan's 0.3 m).  The median signed offset is reported on its own: a
constant offset of about a metre is a datum difference (MSFS against our
elevation data), not a seating defect, and shows only at the seam with
our runway profile.

THE SKIRT-AWARE SEAT (:func:`seat_layer`, spec msfs-authored-ground §5,
owner yes 2026-12-16T20:15Z).  A pack object is SEATED where, at every
vertex of its BASE RING (its OBJ's vertices within :data:`RING_BAND_M` of
its lowest), the drawn ground lies between the object's lowest vertex less
:data:`BAR_M` and its origin plus :data:`BAR_M`: nothing floats, and a
foundation modelled below the origin may stand in the ground.  Measured on
the pack's own DSF rows -- ``OBJECT_MSL`` at their altitude, plain
``OBJECT`` on the ground under their origin -- whose ground under the
authored model is within :data:`ELEVATED_M` of the base (the rows elevated
by design, a roof or a deck, are not ground contact), per named region,
against the authored model itself (the bar's reference).
"""
from __future__ import annotations

import csv
import math
import os
import typing as _t

import numpy as np

__all__ = ["BAR_M", "CSV_NAME", "RING_BAND_M", "ELEVATED_M", "expected_ground",
           "authored_layer", "base_ring", "round_cores", "pack_placements", "seat_layer"]

#: the port plan's bar: drawn ground within this of the author's
BAR_M = 0.3
#: the converter's per-placement record, at the pack root
CSV_NAME = "msfs2xp_placements.csv"
#: the base ring: an object's vertices this close to its lowest one
RING_BAND_M = 0.3
#: a row whose authored ground lies (median) more than this under its base
#: is elevated by design -- not a ground contact (the spec §0.3 correction)
ELEVATED_M = 2.0
_M_PER_DEG = 111_320.0


def _num(row: _t.Mapping[str, str], key: str) -> float:
    try:
        return float(str(row.get(key, "")).replace("+", ""))
    except ValueError:
        return math.nan


def expected_ground(rows: _t.Sequence[_t.Mapping[str, str]], features: _t.Sequence
                    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """``(lat, lon, ground_m, in_core)`` per row; ``ground_m`` NaN where
    nothing is measured (an AGL row outside every core)."""
    from auto_patch_v2.airport.authored_ground import compose
    lat = np.array([_num(r, "lat") for r in rows])
    lon = np.array([_num(r, "lon") for r in rows])
    alt = np.array([_num(r, "msfs_alt_m") for r in rows])
    hag = np.nan_to_num(np.array([_num(r, "height_above_ground_m") for r in rows]))
    msl = np.array([str(r.get("msfs_alt_is_agl", "")).strip().lower() == "no" for r in rows])
    z, core = compose(features, lon, lat, np.nan)
    ground = np.where(core, z, np.where(msl, alt - hag, np.nan))
    return lat, lon, ground, core


def authored_layer(pack_root: str, mesh_z: _t.Callable[[float, float], float],
                   bar_m: float = BAR_M, top: int = 25) -> dict | None:
    """The layer for the pack at ``pack_root`` (``None``: the pack ships no
    authored ground, no layer).  ``mesh_z(lon, lat)`` the drawn ground."""
    from auto_patch_v2.airport import authored_ground as AG
    if not AG.pack_has_ground(pack_root):
        return None
    ground = AG.read(AG.path_in(pack_root))
    path = os.path.join(pack_root, CSV_NAME)
    if ground is None or not os.path.isfile(path):
        return {"verdict": "NOT MEASURED",
                "why": f"no readable {AG.FILENAME}" if ground is None else f"no {CSV_NAME}"}
    with open(path, encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    lat, lon, want, core = expected_ground(rows, ground.features)
    drawn = np.array([mesh_z(float(x), float(y)) if math.isfinite(w) else math.nan
                      for x, y, w in zip(lon, lat, want, strict=True)])
    off = drawn - want
    measured = np.isfinite(off)
    bad = np.flatnonzero(measured & (np.abs(off) > bar_m))
    worst = sorted(bad, key=lambda k: -abs(off[k]))[:top]
    sites = [{"model": rows[k].get("model", ""), "lat": round(float(lat[k]), 7),
              "lon": round(float(lon[k]), 7), "drawn_m": round(float(drawn[k]), 2),
              "authored_m": round(float(want[k]), 2), "off_m": round(float(off[k]), 2),
              "in_core": bool(core[k])} for k in worst]
    return {"verdict": "FAIL" if len(bad) else ("PASS" if measured.any() else "NOT MEASURED"),
            "bar_m": bar_m, "rows": len(rows), "measured": int(measured.sum()),
            "in_core": int((measured & core).sum()), "failed": int(len(bad)),
            "median_off_m": (round(float(np.median(off[measured])), 2)
                             if measured.any() else None),
            "sites": sites}


def base_ring(path: str, max_points: int = 64) -> "tuple[float, np.ndarray] | None":
    """``(y0, ring)`` of the OBJ at ``path`` (the engine's
    ``authored_ground.base_ring``, one reading of the base ring for the
    take-out and this instrument); ``None`` for an unreadable or draped
    object (it lies on whatever ground is drawn)."""
    from auto_patch_v2.airport import authored_ground as AG
    from auto_patch_v2.airport.obj8 import parse_obj8
    try:
        g = parse_obj8(path)
    except (OSError, ValueError):
        return None
    got = AG.base_ring(g)
    if got is None or len(got[1]) <= max_points:
        return got
    return got[0], got[1][np.linspace(0, len(got[1]) - 1, max_points).astype(int)]


def round_cores(features: _t.Sequence) -> "tuple[_t.Any, list, list]":
    """THE BAR'S POPULATION RULE (hybrid spec §6.3, promoted from lmsfsA
    ``seat12.py``): each feature's core with ROUND end caps -- the KPHX v11
    prototype's reading the bar's 1,775 rows were counted on -- as
    ``(metric, [prepared core], [order])``."""
    import shapely
    from auto_patch_v2.geom.authored_ground import Metric, core_polygon
    if not features:
        return None, [], []
    b = np.array([f.bounds() for f in features])
    m = Metric(float(b[:, 0].mean()), float(b[:, 1].mean()))
    polys = []
    for f in features:
        if f.kind == "flatten":
            q = core_polygon(f, m)
        else:
            x, y = m.xy([p[0] for p in f.rings[0]], [p[1] for p in f.rings[0]])
            q = shapely.LineString(np.column_stack([x, y])).buffer(f.width_m / 2.0)
        shapely.prepare(q)
        polys.append(q)
    return m, polys, [f.order for f in features]


def _round_order(rc: tuple, lon: float, lat: float) -> int:
    """The top-most feature whose round core holds ``(lon, lat)``, -1 none."""
    import shapely
    m, polys, orders = rc
    if m is None:
        return -1
    x, y = m.xy(lon, lat)
    hit = [o for q, o in zip(polys, orders, strict=True) if shapely.contains_xy(q, x, y)]
    return hit[-1] if hit else -1


def pack_placements(pack_root: str, cache_dir: str) -> list:
    """Every ``OBJECT*`` row of the pack's tile DSFs
    (``auto_patch_v2.airport.dsf.DsfPlacement``), dumped into
    ``cache_dir``."""
    import glob
    from auto_patch.dsf_reader import ensure_dsf_text_path
    from auto_patch_v2.airport.dsf import read_dump
    out: list = []
    for dsf in sorted(glob.glob(os.path.join(pack_root, "Earth nav data", "*", "*.dsf"))):
        dump = ensure_dsf_text_path(dsf, cache_dir, raise_on_failure=True)
        out.extend(read_dump(dump, accept_polygon=lambda _p: False).placements)
    return out


def _skirt_ok(d: np.ndarray, y0: float, bar_m: float) -> bool:
    """Ground ``d`` (over the object's foot) at its base ring lies between
    the lowest vertex less ``bar_m`` and the origin plus ``bar_m``."""
    return bool(np.isfinite(d).all() and d.min() >= -bar_m
                and d.max() <= bar_m - min(y0, 0.0))


def seat_layer(pack_root: str, placements: _t.Sequence, drawn_z: _t.Callable,
               base_z: _t.Callable, regions: _t.Mapping[str, _t.Callable[[float, float], bool]],
               bar_m: float = BAR_M, top: int = 25,
               kinds: _t.Collection[str] = ("OBJECT_MSL", "OBJECT"),
               core_only: bool = False,
               classes: "_t.Mapping[int, int] | None" = None) -> dict | None:
    """THE SKIRT-AWARE SEAT (module docstring) of the pack's ``placements``:
    per region (``"in-core"`` -- the anchor in an authored core -- and each
    of ``regions``, ``name -> pred(lat, lon)``), the seated share on the
    drawn ground ``drawn_z(lon[], lat[])`` and on the authored model over
    ``base_z(lon[], lat[])``, and the drawn misses; ``kinds`` the DSF
    rows measured (``OBJECT_MSL`` alone is the spec prototype's population);
    ``core_only`` counts a region's rows only where the anchor is in a core
    (the bar's "in core" populations; off-core rows stand on the pack's
    missing base terrain and are reported apart).  ``classes`` (DEM prep's
    verdict, ``{order: 1|2|3}``, sidecar ``authored_classes``): the anchor
    population is split into ``"kept"`` (class 1-2), ``"withdrawn"``
    (class 3: our seating's, judged by 12-07d) and ``"off-core"``, and
    ``core_only`` regions count kept rows only; the anchor is read with
    the bar's round cores (:func:`round_cores`)."""
    from auto_patch_v2.airport import authored_ground as AG
    from auto_patch_v2.airport.obj8 import resolve_resource
    ground = AG.read(AG.path_in(pack_root)) if AG.pack_has_ground(pack_root) else None
    if ground is None:
        return None
    rings: dict[str, _t.Any] = {}
    split = classes is not None
    rc = round_cores(ground.features) if split else None
    pops = ("kept", "withdrawn", "off-core") if split else ("in-core",)
    names = (*pops, *regions)
    seated = {n: {"drawn": [], "authored": []} for n in names}
    misses: list[dict] = []
    for p in placements:
        msl = p.kind == "OBJECT_MSL" and p.elevation is not None
        if p.kind not in kinds or (not msl and p.kind != "OBJECT"):
            continue
        if p.def_path not in rings:
            phys = resolve_resource(p.def_path, pack_root, None)
            rings[p.def_path] = base_ring(phys) if phys else None
        br = rings[p.def_path]
        if br is None:
            continue
        y0, xz = br
        h = math.radians(p.heading_deg)
        kx = _M_PER_DEG * math.cos(math.radians(p.lat))
        east = xz[:, 0] * math.cos(h) - xz[:, 1] * math.sin(h)
        north = -xz[:, 1] * math.cos(h) - xz[:, 0] * math.sin(h)
        lon = np.r_[p.lon, p.lon + east / kx]
        lat = np.r_[p.lat, p.lat + north / _M_PER_DEG]
        base = np.asarray(base_z(lon, lat), dtype=float)
        if not np.isfinite(base).all():
            continue
        za, core = AG.compose(ground.features, lon, lat, base)
        # an MSL row stands at its altitude; a plain OBJECT row on the
        # ground drawn under its origin
        foot_a = (float(p.elevation) if msl else float(za[0])) + y0
        if float(np.median(za[1:] - foot_a)) < -ELEVATED_M:
            continue                                  # elevated by design
        zd = np.asarray(drawn_z(lon, lat), dtype=float)
        foot = (float(p.elevation) if msl else float(zd[0])) + y0
        sd, sa = _skirt_ok(zd[1:] - foot, y0, bar_m), _skirt_ok(za[1:] - foot_a, y0, bar_m)
        if split:
            o = _round_order(rc, p.lon, p.lat)
            pop = ("off-core" if o < 0 else
                   "withdrawn" if int(classes.get(o, 1)) == 3 else "kept")
            inside = pop == "kept"
        else:
            pop = "in-core" if bool(core[0]) else None
            inside = bool(core[0])
        hit = [n for n in names
               if (n == pop if n in pops
                   else regions[n](p.lat, p.lon) and (inside or not core_only))]
        for n in hit:
            seated[n]["drawn"].append(sd)
            seated[n]["authored"].append(sa)
        if hit and not sd:
            d = zd[1:] - foot
            misses.append({"obj": os.path.basename(p.def_path), "lat": round(p.lat, 7),
                           "lon": round(p.lon, 7), "regions": hit,
                           "min_m": round(float(np.nanmin(d)), 2),
                           "max_m": round(float(np.nanmax(d)), 2),
                           "authored_seated": sa})
    misses.sort(key=lambda m: -max(-m["min_m"], m["max_m"]))
    share = {n: {"n": len(v["drawn"]),
                 "drawn_pct": round(100.0 * float(np.mean(v["drawn"])), 1) if v["drawn"] else None,
                 "authored_pct": (round(100.0 * float(np.mean(v["authored"])), 1)
                                  if v["authored"] else None)}
             for n, v in seated.items()}
    return {"bar_m": bar_m, "regions": share, "misses": len(misses), "worst": misses[:top]}
