"""THE PATCH INSIDE A PACK'S AUTHORED GROUND MEETS IT (owner 2026-12-16,
the MSFS port; spec msfs-authored-ground-design-20261216 §4).

A pack that ships its terraforming (``airport/authored_ground``) has its
objects kept as authored on that ground, and DEM prep has already written
it into the raster (``O4_Authored_Ground_DEM``); the build reads every
core sharp (``airport/authored_ground.AuthoredDem``).

* A2 (OWNER CALL 1): every map vertex inside a feature's CORE whose faces
  are none of the runway's (:data:`RUNWAY_ROLES`) takes ONE soft target at
  the authored height there (:func:`authored_ground_rows`).  Where the
  authored heights pass our law -- every row among the targeted vertices
  under a ``[design] hard_rulings`` / ``apron_hard_rulings`` /
  ``fronting_hard_rulings`` head, and every ``Flat``, holds at them within
  :data:`KEEP_TOL_M` -- the target is KEPT:
  a yielding pin at the authored height (:func:`keep_legal`, :data:`KEPT`),
  released to the target again only where its own rows will not hold it
  (``solve/pin_yield``); the soft preferences among kept vertices (trend,
  datum, smoothing targets) are withdrawn, so only law can release a pin.
  Elsewhere the target stays soft: the law wins.
  Runways never take an authored row (CIFP wins, OWNER CALL 6).  Inside the
  falloff the raster already carries the blend, and no row is written.
* R2 (OWNER CALL 2): under a pack structure -- authored ground at least
  ``[road_gen] pack_top_min_m`` below stage 1's no-bridge airside -- the
  airside vertex takes the authored ground in stage 2.  Stage 1 stays the
  no-bridge airside there: an airside vertex whose authored ground lies that
  far under the survey takes no authored row (measured KPHX v11: a kept pin
  at the road under a taxiway bridge dragged the taxiway 5 m down)
  (:func:`released_under_structures`): the pack's bridge carries the
  traffic, and the apt.dat pavement drawn there is the pack's defect,
  reported apart (OWNER CALL 3).
"""
from __future__ import annotations

import typing as _t

import numpy as np

from ..geom.authored_ground import Surface
from ..law import Law
from ..law.tables import role_side
from ..model.airport import Airport
from ..model.constraints import Flat, Linear, Pin, Row, Source, row_vertices, row_violation_m
from ..model.planar import PlanarMap
from .terrain_shaped import _ground

__all__ = ["RULING", "KEPT", "KEEP_TOL_M", "RUNWAY_ROLES", "REPORT_KEY", "yield_line",
           "authored_ground_rows", "keep_legal", "released_under_structures"]

#: the ruling head of the target (soft: in no ``[design]`` register)
RULING = "authored_ground target (owner 2026-12-16: MSFS on aprons and taxiways, ours on rwy)"
#: the ruling of a KEPT target: a pin in ``[design] yielding_pin_rulings``
#: and ``groundside_pin_rulings``
KEPT = "authored_ground kept (legal core, spec msfs-authored-ground §4 A2)"
#: "within 0.05 m" (OWNER CALL 1): the pavement visibility bar (RULINGS
#: 2026-10-15, 12y) -- a core whose hard rows hold to this is our law
KEEP_TOL_M = 0.05
#: the roles that never take an authored row: the runway, its crossing, and
#: the runway-centred grounds the runway's own law shapes
RUNWAY_ROLES = frozenset({"runway", "runway_crossing", "runway_clearance",
                          "graded_strip", "ols_cut"})
#: the stage-2 report key of :func:`released_under_structures`
REPORT_KEY = "authored_released"


def _surface(airport: Airport) -> Surface | None:
    ground = getattr(airport, "authored_ground", None)
    if ground is None or not ground.features:
        return None
    lat0, lon0 = airport.frame.origin
    return Surface(ground.features, lon0, lat0)


def _core_z(planar: PlanarMap, airport: Airport, surf: Surface,
            ids: _t.Sequence[int], *, real: bool = False):
    """The authored height and core flag at map vertices ``ids`` (and, with
    ``real``, the survey ground under the overlay there)."""
    xy = np.array([planar.vertices[v].xy for v in ids], dtype=float).reshape(-1, 2)
    _to_xy, to_ll = airport.frame.transformers()
    ll = np.array([to_ll(float(x), float(y)) for x, y in xy], dtype=float).reshape(-1, 2)
    z, core = surf.at(ll[:, 1], ll[:, 0], _ground(airport.dem, xy))
    if not real:
        return z, core & np.isfinite(z)
    return z, core & np.isfinite(z), _ground(getattr(airport.dem, "inner", airport.dem), xy)


def _under_structure(planar: PlanarMap, law: Law, v: int, drop: float) -> bool:
    """An airside vertex whose authored ground lies ``pack_top_min_m`` or more
    under the surveyed surface: the pack's structure carries the pavement
    there, so stage 1 grades it as the no-bridge airside and R2 decides it
    (:func:`released_under_structures`)."""
    return (drop >= float(law.tables.structures.road_gen.pack_top_min_m)
            and any(role_side(law, r) == "airside" for r in planar.roles_at(v)))


def authored_ground_rows(planar: PlanarMap, law: Law, airport: Airport) -> list[Row]:
    """The soft targets (module docstring, A2) of ``airport``'s authored ground."""
    surf = _surface(airport)
    if surf is None or not planar.vertices:
        return []
    ids = [v for v in planar.vertices
           if planar.vertices[v].incident_faces
           and not RUNWAY_ROLES.intersection(planar.roles_at(v))]
    if not ids:
        return []
    z, core, real = _core_z(planar, airport, surf, ids, real=True)
    src = Source("authored_ground", RULING, (airport.authored_ground.sha256,))
    return [Linear(((int(ids[k]), 1.0),), float(z[k]), float(z[k]), src)
            for k in np.flatnonzero(core)
            if not _under_structure(planar, law, int(ids[k]), float(real[k] - z[k]))]


def keep_legal(rows: list[Row], law: Law, counts: dict[str, int]) -> list[Row]:
    """``rows`` with every authored target whose core passes our law KEPT
    (module docstring, A2): a vertex is kept unless a hard row among the
    targeted vertices fails at the authored heights by more than
    :data:`KEEP_TOL_M`, or another generator pins it elsewhere."""
    target = {r.terms[0][0]: float(r.lo) for r in rows
              if isinstance(r, Linear) and r.source.generator == "authored_ground"}
    if not target:
        return rows
    d = law.tables.emit.design
    heads = frozenset({*d.hard_rulings, *d.apron_hard_rulings, *d.fronting_hard_rulings})
    drop: set[int] = set()
    pinned: set[int] = set()
    why: dict[str, int] = {}
    for r in rows:
        if r.source.generator == "authored_ground":
            continue
        if isinstance(r, Pin):
            if r.v in target:
                pinned.add(r.v)
                if abs(float(r.z) - target[r.v]) > KEEP_TOL_M:
                    drop.add(r.v)
            continue
        vs = row_vertices(r)
        if not all(v in target for v in vs):
            continue
        head = r.source.ruling.split(" (")[0].strip()
        if isinstance(r, Flat):
            zs = [target[v] for v in vs]
            bad = max(zs) - min(zs) > KEEP_TOL_M
        else:
            bad = head in heads and row_violation_m(r, target) > KEEP_TOL_M
        if bad:
            drop.update(vs)
            why[head] = why.get(head, 0) + 1
    kept = {v for v in target if v not in drop and v not in pinned}
    counts["authored_ground.kept"] = len(kept)
    counts["authored_ground.soft"] = len(target) - len(kept) - len(pinned - drop)
    top = sorted(why.items(), key=lambda kv: -kv[1])[:6]
    print(f"  [authored-ground] A2 (spec §4): {len(target)} core vertices, {len(kept)} kept "
          f"at the author's height, {len(drop)} soft (our law fails there: {top}), "
          f"{len(pinned - drop)} already pinned")
    if not kept:
        return rows
    out: list[Row] = []
    withdrawn = 0
    for r in rows:
        if (isinstance(r, Linear) and r.source.generator == "authored_ground"
                and r.terms[0][0] in kept):
            out.append(Pin(r.terms[0][0], float(r.lo),
                           Source("authored_ground", KEPT, r.source.inputs)))
        elif (isinstance(r, Linear) and r.source.generator != "authored_ground"
              and r.source.ruling.split(" (")[0].strip() not in heads
              and all(v in kept for v, _c in r.terms)):
            withdrawn += 1         # a preference among kept vertices (spec §4 A1/A2)
        else:
            out.append(r)
    counts["authored_ground.preferences_withdrawn"] = withdrawn
    return out


def released_under_structures(planar: PlanarMap, law: Law, airport: Airport,
                              levels: _t.Mapping[int, float]
                              ) -> tuple[dict[int, float], dict]:
    """R2 (module docstring): ``({vertex: authored z}, report)`` for every
    stage-1 airside vertex (``levels``, the no-bridge airside) in an
    authored core at least ``[road_gen] pack_top_min_m`` below its level,
    runways aside."""
    surf = _surface(airport)
    rep: dict = {"vertices": 0, "max_drop_m": 0.0, "sites": []}
    if surf is None or not levels:
        return {}, rep
    ids = [int(v) for v in levels if int(v) in planar.vertices
           and not RUNWAY_ROLES.intersection(planar.roles_at(int(v)))]
    if not ids:
        return {}, rep
    z, core = _core_z(planar, airport, surf, ids)
    lv = np.array([float(levels[v]) for v in ids])
    drop = lv - z
    under = core & (drop >= float(law.tables.structures.road_gen.pack_top_min_m))
    out = {ids[k]: float(z[k]) for k in np.flatnonzero(under)}
    if out:
        _to_xy, to_ll = airport.frame.transformers()
        worst = sorted(np.flatnonzero(under), key=lambda k: -drop[k])[:5]
        rep = {"vertices": len(out), "max_drop_m": round(float(drop[under].max()), 2),
               "sites": [tuple(round(float(c), 6) for c in to_ll(*planar.vertices[ids[k]].xy))
                         + (round(float(drop[k]), 2),) for k in worst]}
    return out, rep


def yield_line(pin_yield: _t.Sequence[dict], planar: PlanarMap, airport: Airport,
               top: int = 8) -> str:
    """The kept authored pins the solve released (OWNER CALL 3: authored
    banks reported apart): how many, by role, and the worst sites."""
    recs = [r for r in pin_yield or () if str(r.get("ruling", "")).startswith("authored_ground")]
    if not recs:
        return ""
    roles: dict[str, int] = {}
    for r in recs:
        for role in planar.roles_at(int(r["v"]))[:1]:
            roles[role] = roles.get(role, 0) + 1
    to_ll = airport.frame.transformers()[1]
    worst = sorted(recs, key=lambda r: -abs(float(r["excess_m"])))[:top]
    sites = ", ".join("%.6f,%.6f %+.2f" % (*to_ll(*r["xy"]), float(r["excess_m"])) for r in worst)
    return (f"authored ground kept pins released by the law: {len(recs)} "
            f"{dict(sorted(roles.items(), key=lambda kv: -kv[1]))}; worst {sites}")
