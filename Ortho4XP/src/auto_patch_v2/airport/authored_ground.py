"""AUTHORED GROUND: the ground a scenery pack's author SHAPED, shipped with
the pack as data, taken as the airport's ground (owner 2026-12-16, the
MSFS port: "this should define how the terrain should be shaped for the
objects").

A converted MSFS pack carries its author's terraforming beside its
placements, ``<pack>/msfs_terrain.geojson`` (written by msfs2xp, schema
:data:`SCHEMA`).  Where it shapes the ground the pack's objects stand on
it as authored, so the engine never reads or seats them (owner
2026-12-16: "in lieu of XPTerrainBuilder doing any object reading, or
seating").  Three readers take it:

* DEM PREP (``O4_Airport_Elevation_Insets.overlay_authored_ground``)
  substitutes :func:`compose` into the tile raster after the flat-site
  substitution and before the ``.alt`` write, so the mesh and the solve
  sample one surface, outside the patch too;
* THE SOLVE (``constraints/authored_ground``) gives every groundside and
  apron vertex inside a feature's CORE one target at the authored height,
  sharper than the DEM posting; runway and taxiway law stays hard (owner
  decision 2026-12-16: "MSFS on aprons, ours on rwy/twy");
* THE OBJECT STAGE keeps every placement of such a pack as authored and
  never read (:func:`pack_has_ground`; the terrain-feature path, RULINGS
  2026-10-20aq): msfs2xp writes the rows inside the footprints at their
  MSFS altitude and the rest ``OBJECT_AGL`` (owner 2026-12-16).

THE FEATURES (``properties.kind``), heights metres MSL:

* ``flatten`` -- a Polygon held at ``z_m``, blended to the ground below
  over ``falloff_m`` outside its edge;
* ``ribbon`` -- a LineString of ``[lon, lat, z]``, ``width_m`` wide (full
  width), its height interpolated along the line, the same falloff;
* ``heightmap`` -- read only when ``footprint_confirmed``; none is yet
  (the port thread could not fix MSFS's convention), so every one is
  counted and skipped.

Features compose in ``layer`` order (MSFS draw order: a higher layer is
drawn over a lower one), file order within a layer.  The falloff weight
is a smoothstep of the distance past the core, 1 at the core's edge and 0
at ``falloff_m``.

The rule reads the FILE only (RULINGS 05e -- no names, no airport table).
"""
from __future__ import annotations

import dataclasses as _dc
import hashlib
import json
import math
import os
import typing as _t

import numpy as np

from ..geom.authored_ground import Feature, compose

__all__ = ["ENABLED", "FILENAME", "SCHEMA", "read", "path_in", "pack_has_ground", "digest",
           "log_line"]

#: the file a pack ships its authored ground in, at its root
FILENAME = "msfs_terrain.geojson"
#: the schema the reader accepts
SCHEMA = "xptb.authored_ground/1"

@_dc.dataclass(frozen=True)
class Ground:
    """A pack's authored ground: its shaping features (composition order),
    what it skipped, and the file's identity."""

    path: str
    sha256: str
    features: tuple[Feature, ...]
    skipped: _t.Mapping[str, int]

    def bounds(self, pad_deg: float = 0.0) -> tuple[float, float, float, float] | None:
        if not self.features:
            return None
        b = np.array([f.bounds() for f in self.features])
        return (float(b[:, 0].min()) - pad_deg, float(b[:, 1].min()) - pad_deg,
                float(b[:, 2].max()) + pad_deg, float(b[:, 3].max()) + pad_deg)


#: Owner 2026-12-17T05:31Z: MSFS authored ground is DISABLED until a
#: better export (two misses, lmsfsA/lmsfsB).  Off, a pack's file is never
#: seen: its objects go through our grouping and seating like any pack.
ENABLED = False


def path_in(pack_root: str | None) -> str:
    """The authored-ground file of a pack (``""`` without a pack, or while
    authored ground is disabled)."""
    return os.path.join(pack_root, FILENAME) if pack_root and ENABLED else ""


def pack_has_ground(pack_root: str | None) -> bool:
    """Does the pack ship authored ground?  Its objects are then kept as
    authored and never read (module docstring)."""
    p = path_in(pack_root)
    return bool(p) and os.path.isfile(p)


def digest(pack_root: str | None) -> str:
    """The sha256 of the pack's file (16 hex), ``""`` without one: the
    patch freshness stamp's witness that the shaping changed."""
    p = path_in(pack_root)
    if not p or not os.path.isfile(p):
        return ""
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:16]


def read(path: str) -> Ground | None:
    """The file at ``path`` (``None`` when absent, unreadable or of
    another schema).  Never raises on a bad feature: it is counted under
    ``skipped`` and left out."""
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
        doc = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        return None
    if str(doc.get("height_datum", "msl")).lower() != "msl":
        return None
    feats: list[Feature] = []
    skipped: dict[str, int] = {}

    def skip(why: str) -> None:
        skipped[why] = skipped.get(why, 0) + 1
    for i, f in enumerate(doc.get("features") or ()):
        try:
            got = _feature(f, i)
        except (TypeError, ValueError, KeyError, IndexError):
            got = "malformed"
        if isinstance(got, Feature):
            feats.append(got)
        else:
            skip(got)
    feats.sort(key=lambda f: (f.layer, f.order))
    return Ground(path, hashlib.sha256(raw).hexdigest()[:16], tuple(feats), skipped)


def _feature(f: _t.Mapping, order: int) -> "Feature | str":
    props = f.get("properties") or {}
    kind = str(props.get("kind", ""))
    geom = f.get("geometry") or {}
    falloff = max(0.0, float(props.get("falloff_m") or 0.0))
    layer = int(props.get("layer") or 0)
    if kind == "flatten":
        if geom.get("type") != "Polygon":
            return "flatten without a polygon"
        rings = tuple(tuple((float(p[0]), float(p[1])) for p in r)
                      for r in geom["coordinates"] if len(r) >= 3)
        z = float(props["z_m"])
        if not rings or not math.isfinite(z):
            return "flatten without a ring or height"
        return Feature("flatten", rings, z, 0.0, falloff, layer, order)
    if kind == "ribbon":
        if geom.get("type") != "LineString":
            return "ribbon without a line"
        pts = tuple((float(p[0]), float(p[1]), float(p[2])) for p in geom["coordinates"])
        width = float(props.get("width_m") or 0.0)
        if len(pts) < 2 or width <= 0.0 or not all(math.isfinite(p[2]) for p in pts):
            return "ribbon without a line, width or heights"
        return Feature("ribbon", (pts,), math.nan, width, falloff, layer, order)
    if kind == "heightmap":
        return ("heightmap (footprint confirmed, not yet read)"
                if props.get("footprint_confirmed") else "heightmap (footprint unconfirmed)")
    return f"unknown kind {kind!r}"


def log_line(icao: str, ground: Ground | None) -> str:
    """The build log's one line on an airport's authored ground."""
    if ground is None:
        return f"[authored-ground] {icao}: none"
    kinds: dict[str, int] = {}
    for f in ground.features:
        kinds[f.kind] = kinds.get(f.kind, 0) + 1
    got = ", ".join(f"{n} {k}" for k, n in sorted(kinds.items())) or "no features"
    skip = "; skipped " + ", ".join(f"{n} {k}" for k, n in sorted(ground.skipped.items())) \
        if ground.skipped else ""
    return (f"[authored-ground] {icao}: {got} from {os.path.basename(ground.path)} "
            f"(sha {ground.sha256}){skip}; the pack's objects are kept as authored")
