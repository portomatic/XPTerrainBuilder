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
"""
from __future__ import annotations

import csv
import math
import os
import typing as _t

import numpy as np

__all__ = ["BAR_M", "CSV_NAME", "expected_ground", "authored_layer"]

#: the port plan's bar: drawn ground within this of the author's
BAR_M = 0.3
#: the converter's per-placement record, at the pack root
CSV_NAME = "msfs2xp_placements.csv"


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
