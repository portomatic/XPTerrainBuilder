"""THE PATCH INSIDE A PACK'S AUTHORED GROUND MEETS IT (owner 2026-12-16,
the MSFS port).

A pack that ships its terraforming (``airport/authored_ground``) has its
objects kept as authored on that ground, and DEM prep has already written
it into the raster (``O4_Authored_Ground_DEM``).  The raster's posting
blurs a narrow ribbon and a plate's edge, and pavement follows the ground
only through its long-wave trend (``constraints/surface_trend``), so every
map vertex inside a feature's CORE whose faces are all groundside or
apron takes ONE soft target at the authored height there (at the law
weight, like ``constraints/terrain_shaped``).  Runway, taxiway, strip and
every other airside role keep their own law: the owner's decision
2026-12-16, "MSFS on aprons, ours on rwy/twy".  Inside the falloff the
raster already carries the blend, and no row is written.
"""
from __future__ import annotations

import numpy as np

from ..geom.authored_ground import compose
from ..law import Law
from ..law.tables import role_side
from ..model.airport import Airport
from ..model.constraints import Linear, Row, Source
from ..model.planar import PlanarMap
from .terrain_shaped import _ground

__all__ = ["RULING", "AUTHORED_ROLES", "authored_ground_rows"]

#: the ruling head of the target (soft: in no ``[design]`` register)
RULING = "authored_ground target (owner 2026-12-16: MSFS on aprons, ours on rwy/twy)"

#: the airside roles the authored ground shapes besides every groundside one
AUTHORED_ROLES = frozenset({"apron"})


def _shaped(law: Law, role: str) -> bool:
    return role in AUTHORED_ROLES or role_side(law, role) == "groundside"


def authored_ground_rows(planar: PlanarMap, law: Law, airport: Airport) -> list[Row]:
    """The rows (module docstring) of ``airport``'s authored ground."""
    ground = getattr(airport, "authored_ground", None)
    if ground is None or not ground.features or not planar.vertices:
        return []
    ids = [v for v in planar.vertices
           if planar.vertices[v].incident_faces
           and all(_shaped(law, r) for r in planar.roles_at(v))]
    if not ids:
        return []
    xy = np.array([planar.vertices[v].xy for v in ids], dtype=float)
    _to_xy, to_ll = airport.frame.transformers()
    ll = np.array([to_ll(float(x), float(y)) for x, y in xy], dtype=float)
    z, core = compose(ground.features, ll[:, 1], ll[:, 0], _ground(airport.dem, xy))
    src = Source("authored_ground", RULING, (ground.sha256,))
    return [Linear(((int(ids[k]), 1.0),), float(z[k]), float(z[k]), src)
            for k in np.flatnonzero(core & np.isfinite(z))]
