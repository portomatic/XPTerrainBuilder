"""THE PATCH HOLDS A PACK'S KEPT AUTHORED GROUND (owner 2026-12-16, the
MSFS port; hybrid spec msfs-authored-ground-hybrid-spec-20261216 §3,
option D, owner yes 23:21Z).

DEM prep judged every feature once (``airport/authored_ground.classify``)
and the build holds only the KEPT ones (class 1 JOIN, class 2 CUT); the
build reads each core sharp (``airport/authored_ground.AuthoredDem``).

* Every map vertex inside a kept core is a HARD pin at the authored height
  (:func:`authored_ground_rows`, :data:`KEPT`), taxiway faces included --
  the class test is what makes our free airside outside able to meet it
  within the law (class 1), or what says the ground there lies under a
  pack structure (class 2, the cut: apt.dat pavement over it drapes on the
  cut floor under the pack's bridge, OWNER CALL 2).
* Runways never take an authored row (CIFP wins, OWNER CALL 6): a vertex
  on a runway-family face or on a RUNWAY's own zone face (a strip, a
  clearance, an OLS cut) is ours.  A TAXIWAY's strip zone
  (``adjacent_ground:taxi:...``) is ground and follows its core.
* Inside the falloff the raster already carries the blend: no row.
* The pins' law rows are counted apart (``tools/check_grade.
  stamp_authored``, Rule H): never dropped, never in the airside count.
"""
from __future__ import annotations

import typing as _t

import numpy as np

from ..geom.authored_ground import Surface
from ..law import Law
from ..model.airport import Airport
from ..model.constraints import Pin, Row, Source
from ..model.planar import PlanarMap
from .terrain_shaped import _ground

__all__ = ["KEPT", "CUT_KEPT", "RUNWAY_FAMILY", "RUNWAY_ZONE_ROLES", "TAXI_ZONE",
           "authored_ground_rows"]

#: the ruling head of a pin in a class-1 (JOIN) core
KEPT = "authored_ground kept (hybrid spec §3, class 1)"
#: the ruling head of a pin in a class-2 (CUT) core: under a pack structure
CUT_KEPT = "authored_ground kept (hybrid spec §3, class 2: under pack structure)"
#: the runway's own faces
RUNWAY_FAMILY = frozenset({"runway", "runway_crossing"})
#: zone roles a runway AND a taxiway draw: read by their parent (the ref)
RUNWAY_ZONE_ROLES = frozenset({"runway_clearance", "graded_strip", "ols_cut"})
#: a taxiway's zone face ref (``planar/zones``: ``adjacent_ground:<family>:...``)
TAXI_ZONE = "adjacent_ground:taxi:"


def _runway_owned(planar: PlanarMap, v: int) -> bool:
    """Does a RUNWAY own vertex ``v`` (module docstring)?"""
    for f in planar.vertices[v].incident_faces:
        face = planar.faces[f]
        if face.role in RUNWAY_FAMILY:
            return True
        if face.role in RUNWAY_ZONE_ROLES and not str(face.ref).startswith(TAXI_ZONE):
            return True
    return False


def authored_ground_rows(planar: PlanarMap, law: Law, airport: Airport) -> list[Row]:
    """The hard pins (module docstring) of ``airport``'s kept authored ground."""
    from ..airport.authored_ground import CUT
    ground = getattr(airport, "authored_ground", None)
    if ground is None or not ground.features or not planar.vertices:
        return []
    ids = [v for v in planar.vertices
           if planar.vertices[v].incident_faces and not _runway_owned(planar, v)]
    if not ids:
        return []
    lat0, lon0 = airport.frame.origin
    xy = np.array([planar.vertices[v].xy for v in ids], dtype=float).reshape(-1, 2)
    _to_xy, to_ll = airport.frame.transformers()
    ll = np.array([to_ll(float(x), float(y)) for x, y in xy], dtype=float).reshape(-1, 2)
    z, core, order = Surface(ground.features, lon0, lat0).at(
        ll[:, 1], ll[:, 0], _ground(airport.dem, xy), which=True)
    cls = getattr(ground, "classes", {}) or {}
    rows: list[Row] = []
    n_cut = 0
    for k in np.flatnonzero(core & np.isfinite(z)):
        c = cls.get(int(order[k]))
        cut = c is not None and c.cls == CUT
        n_cut += cut
        rows.append(Pin(int(ids[k]), float(z[k]),
                        Source("authored_ground", CUT_KEPT if cut else KEPT,
                               (ground.sha256, str(int(order[k]))))))
    print(f"  [authored-ground] hard pins (hybrid spec §3): {len(rows)} vertices in kept "
          f"cores, {n_cut} of them in class-2 cuts (under pack structures)")
    return rows
