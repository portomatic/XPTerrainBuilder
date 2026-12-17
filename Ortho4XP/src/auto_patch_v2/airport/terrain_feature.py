"""TERRAIN-FEATURE OBJECTS keep the author's placement (owner RULINGS
2026-10-20aq, issue #1169): "a large object to represent detailed terrain
features like a whole mountain or rocky point ... should be seated as the
author intended not reseated on top of new terrain, since it's meant to
cover terrain."

The rule reads GEOMETRY only (RULINGS 05e — no names).  A resource is a
terrain feature when its static solid geometry, binned on a ``CELL_M``
grid in its own plan frame, shows all three:

* a footprint far beyond a building's — at least ``MIN_AREA_M2`` of
  occupied cells;
* an underside that follows a slope — the lowest point per cell spans
  at least ``MIN_UNDERSIDE_SPAN_M`` (5th to 95th percentile);
* no floor plane — at most ``MAX_FLOOR_SHARE`` of the cells have their
  lowest point within ``FLOOR_BAND_M`` of the underside's 5th percentile.

The dry census (#1169) over six big packs: LXGB's rock, its detail mesh
and its tree cover (0.87–3.8 km2, underside 319–396 m, floor 0.05–0.06)
pass; the largest buildings of HECA / KATL / EDDF / OTHH / LFLL top out
at 0.44 km2 with an underside of 28 m, and none passes.

A terrain feature's ORIGIN SET — every row sharing its origin (the
author's one frame) — is kept as authored: never converted, never
re-seated, never split, and never read as ground the patch grades to.

THE SAME PATH carries a pack's AUTHORED CORES (hybrid spec
msfs-authored-ground-hybrid-spec-20261216 §2.2, owner 2026-12-16 22:16Z):
a row ``authored_ground.taken_out`` takes -- anchored in a kept core, or
straddling one (Rule S) -- is held like a terrain feature's, its origin set
with it, at the read (:func:`feature_ids`'s ``authored``) and at the write
(:func:`feature_rows`'s ``authored_kept``, the build's verdict in the
rebake plan).
"""
from __future__ import annotations

import functools
import os
import typing as _t

import numpy as np

__all__ = ["CELL_M", "MIN_AREA_M2", "MIN_UNDERSIDE_SPAN_M", "MAX_FLOOR_SHARE",
           "FLOOR_BAND_M", "underside", "is_terrain_feature",
           "file_is_terrain_feature", "feature_rows", "feature_ids"]

CELL_M = 10.0
MIN_AREA_M2 = 250_000.0
MIN_UNDERSIDE_SPAN_M = 50.0
MAX_FLOOR_SHARE = 0.25
FLOOR_BAND_M = 1.0


def underside(g: _t.Any) -> "tuple[float, float, float] | None":
    """``(occupied area m2, underside span m, floor share)`` of an
    ``obj8.ObjGeometry``'s static solid, or ``None`` when it has none."""
    from .msl_feet import static_vertices
    v = static_vertices(g) if g is not None else None
    if v is None or len(v) < 3:
        return None
    ix = np.floor(v[:, 0] / CELL_M).astype(np.int64)
    iz = np.floor(v[:, 2] / CELL_M).astype(np.int64)
    key = (ix - ix.min()) * (int(iz.max() - iz.min()) + 1) + (iz - iz.min())
    order = np.argsort(key, kind="stable")
    k, y = key[order], v[order, 1]
    starts = np.r_[0, np.flatnonzero(np.diff(k)) + 1]
    cell_min = np.minimum.reduceat(y, starts)
    lo, hi = np.percentile(cell_min, [5.0, 95.0])
    return (len(starts) * CELL_M * CELL_M, float(hi - lo),
            float(np.mean(cell_min <= lo + FLOOR_BAND_M)))


def is_terrain_feature(g: _t.Any) -> bool:
    """The module rule on one parsed geometry."""
    u = underside(g)
    return u is not None and (u[0] >= MIN_AREA_M2 and u[1] >= MIN_UNDERSIDE_SPAN_M
                              and u[2] <= MAX_FLOOR_SHARE)


@functools.lru_cache(maxsize=4096)
def _file_verdict(path: str, mtime_ns: int, size: int) -> bool:
    from .obj8_memo import parse
    try:
        return is_terrain_feature(parse(path))
    except (OSError, ValueError):
        return False


def file_is_terrain_feature(path: str) -> bool:
    """The rule on an OBJ8 file (one verdict per file version)."""
    try:
        st = os.stat(path)
    except OSError:
        return False
    return _file_verdict(path, st.st_mtime_ns, st.st_size)


def feature_rows(dump: _t.Any, pack_root: str,
                 authored_kept: "_t.Collection[int] | None" = None) -> frozenset[int]:
    """The dump rows (ordinals) a terrain feature holds: every row of a
    pack resource that is one, and every row sharing its origin (lat,
    lon, heading, elevation); with ``authored_kept`` (the rebake plan's
    kept feature orders, module docstring) every row the pack's authored
    ground takes out, and its origin set."""
    from .msl_feet import origin_of_row
    from .obj8 import is_stock_library_resource
    rows = list(getattr(dump, "placements", ()) or ())
    if not pack_root or not rows:
        return frozenset()
    seeds = {origin_of_row(p) for p in rows
             if getattr(p, "def_path", "")
             and not is_stock_library_resource(p.def_path)
             and file_is_terrain_feature(os.path.join(pack_root, p.def_path))}
    seeds |= {origin_of_row(rows[i]) for i in _authored_rows(rows, pack_root, authored_kept)}
    return frozenset(i for i, p in enumerate(rows) if seeds and origin_of_row(p) in seeds)


def _authored_rows(rows: _t.Sequence, pack_root: str,
                   kept: "_t.Collection[int] | None") -> list[int]:
    """The ordinals of ``rows`` the pack's kept authored cores take out."""
    from . import authored_ground as _ag
    if kept is None or not _ag.pack_has_ground(pack_root):
        return []
    ground = _ag.read(_ag.path_in(pack_root))
    if ground is None:
        return []
    import dataclasses as _dc
    ground = _dc.replace(ground, features=tuple(f for f in ground.features
                                                if f.order in set(kept)))
    rings = [_ring_of(pack_root, getattr(p, "def_path", "")) for p in rows]
    a, s = _ag.taken_out(ground, [p.lon for p in rows], [p.lat for p in rows], rings,
                         [p.heading_deg for p in rows])
    return [int(i) for i in np.flatnonzero(a | s)]


@functools.lru_cache(maxsize=8192)
def _ring_of(pack_root: str, def_path: str) -> _t.Any:
    from . import authored_ground as _ag
    from .obj8 import is_stock_library_resource, parse_obj8, resolve_resource
    if not def_path or is_stock_library_resource(def_path):
        return None
    phys = resolve_resource(def_path, pack_root, None)
    try:
        return _ag.base_ring(parse_obj8(phys)) if phys else None
    except (OSError, ValueError):
        return None


def feature_ids(placements: _t.Sequence[tuple], geometry: _t.Callable[[str], _t.Any],
                authored: "_t.Callable[[_t.Sequence[tuple], _t.Callable], _t.Collection[str]]"
                          " | None" = None) -> frozenset[str]:
    """The obj8 reader's half: ``placements`` are ``(id, def path, xy,
    heading, elevation, kind)``; ``geometry(def path)`` is the parsed
    geometry or ``None``.  The ids of every placement sharing an origin
    (xy, heading, elevation) with a terrain feature, or with a row
    ``authored(placements, geometry)`` takes out (module docstring)."""
    from .msl_feet import origin_key
    from .obj8 import is_stock_library_resource

    def key(xy: _t.Any, heading: float, elev: _t.Any) -> tuple:
        return origin_key(xy, heading) + (round(float(elev or 0.0), 3),)
    verdict: dict[str, bool] = {}
    for _i, d, _xy, _h, _e, _k in placements:
        if d not in verdict:
            verdict[d] = (not is_stock_library_resource(d)
                          and is_terrain_feature(geometry(d)))
    # an OBJECT_MSL row's column is an absolute height, not a lift: the
    # origin set is read without it, as it always was
    rows = [(i, d, xy, h, None if k == "OBJECT_MSL" else e)
            for i, d, xy, h, e, k in placements]
    seeds = {key(xy, h, e) for _i, d, xy, h, e in rows if verdict[d]}
    taken = frozenset(authored(placements, geometry)) if authored is not None else frozenset()
    seeds |= {key(xy, h, e) for i, _d, xy, h, e in rows if i in taken}
    return frozenset(i for i, _d, xy, h, e in rows if seeds and key(xy, h, e) in seeds)
