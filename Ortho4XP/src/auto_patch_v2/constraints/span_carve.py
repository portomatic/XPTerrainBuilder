"""THE CUT UNDER A PACK ROAD DECK, LEVELLED BETWEEN THE STAGES (owner
RULINGS 2026-12-16a (1); with 2026-12-15e (4), 12-12m (2)).

The pack road decks over an open cutting (``PlanarMap.span_decks``,
``planar/deck_pack_span``) carry the generated deck's cut (``planar/
deck_carve``).  Once the groups are seated (``constraints/group_seat``,
between the stages) each span's underside is known: ``z0 + bottom_y``,
``z0`` the zero of the group owning the span's witnessing underside map
(``GroupRecord.under_keys``), ``bottom_y`` the map's lowest ``low`` over
the span's crossings.  The deck's TOP is that underside plus the
generated slab (``[deck_gen] thickness_m``), flat over its frame, so the
existing stage-2 carve (``constraints/deck_carve.carve_levels``) reads the
underside it reads under a generated deck: ONE cut along the senior
covered road or rail, floor ``min(survey, underside - design clearance)``,
ramping back at the way's grade cap (rail 1.25 %) on vertical curves.

Its ends are the group's (``landings=False``): no end landing, no abutment
rule under the ring -- the pad already stops at the span's footprint
(15e (2)) and nothing here re-seats (15e (3)).  A vertex pinned (a pad
seated at its group's level) or on a pad is never levelled.  A SUNKEN
LEVEL PIECE the cut's path runs onto (a pinned pad standing under the
survey there: a station's platform, 12-12m (2)) holds the floor at its
level over its stretch (:func:`_holds`), so the rail leaves the platform
at its own grade.  Stage 1 never sees any of it; the airside is never
levelled (19s (1)).  Pure: a new constraint set.  Nothing here names an
airport, a pack or an object."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

__all__ = ["span_carve_rewrite", "with_span_carve", "log_line", "REPORT_KEY"]

#: the rewrite report's key
REPORT_KEY = "span_carve"
#: a level piece this far under the survey along the path is sunken (m):
#: the visibility bar for ground (RULINGS 2026-10-15)
_SUNKEN_M = 0.5
#: the role of a pad (the classification's building pad cells)
_PAD_ROLE = "building"


def _zeros(airport: _t.Any, seats: _t.Iterable[_t.Mapping]) -> dict[tuple, tuple[int, float]]:
    """``{underside map key: (gid, z0)}`` of every seated group's maps: its
    record's ``under_keys``, else the group most of the map's parts are in
    (``airport/underside_levels.map_groups``, its adapted parts counted --
    a span keeps its group's seat, 12-15e (3))."""
    z0 = {int(s["gid"]): float(s["z0"]) for s in seats
          if s.get("z0") is not None and s.get("gid") is not None}
    recs = tuple(getattr(airport, "group_records", None) or ())
    out: dict[tuple, tuple[int, float]] = {}
    if getattr(airport, "undersides", None) and getattr(airport, "clusters", None):
        from ..airport.underside_levels import map_groups
        groups = {int(p): int(r.gid) for r in recs for p in getattr(r, "pids", ()) or ()}
        for key, gid in map_groups(airport, groups, frozenset()).items():
            if gid in z0:
                out[tuple(str(k) for k in key)] = (gid, z0[gid])
    for r in recs:
        if int(r.gid) in z0:
            for key in getattr(r, "under_keys", ()) or ():
                out[tuple(str(k) for k in key)] = (int(r.gid), z0[int(r.gid)])
    return out


def _flat_top(db, z: float):
    """The deck's top as a flat Coons patch at ``z`` over its frame."""
    from ..geom.coons_patch import CoonsPatch
    from ..geom.deck_frame import deck_frame
    fr = deck_frame(db)
    if fr is None:
        return None
    flat = ((0.0, z), (1.0, z))
    return CoonsPatch(*fr, flat, flat, flat, flat)


def _pads(pm, law, pinned: _t.Mapping[int, float]) -> list[tuple[_t.Any, float]]:
    """``(polygon, level)`` of every pad face whose ring is pinned whole."""
    from shapely.geometry import Polygon
    out = []
    for f in pm.faces.values():
        if f.role != _PAD_ROLE:
            continue
        vs = pm.ring_vertices(f.ring)
        if len(vs) < 3 or any(v not in pinned for v in vs):
            continue
        poly = Polygon([pm.vertices[v].xy for v in vs]).buffer(0.0)
        if not poly.is_empty:
            out.append((poly, min(pinned[v] for v in vs)))
    return out


def _holds(pads, step: float = 2.0) -> _t.Callable:
    """``holds(path, frame)`` (``constraints/deck_carve._profiles``): the
    stretch of the path over each SUNKEN pad (module doc) at its level."""
    import numpy as np
    from shapely.geometry import LineString

    def holds(p, frame) -> list[tuple[float, float, float]]:
        line = LineString(p.coords)
        s = np.array([t[0] for t in p.terrain])
        r = np.array([t[1] for t in p.terrain])
        out = []
        for poly, z in pads:
            if not line.intersects(poly):
                continue
            x = line.intersection(poly)
            pts = [q for g in getattr(x, "geoms", [x]) for q in getattr(g, "coords", [])]
            if len(pts) < 2:
                continue
            sv, _n = frame.project([q[0] for q in pts], [q[1] for q in pts])
            a, b = float(sv.min()), float(sv.max())
            m = (s >= a - step) & (s <= b + step)
            if b - a > step and m.any() and z < float(r[m].min()) - _SUNKEN_M:
                out.append((a, b, z))
        return out
    return holds


def span_carve_rewrite(pm, law, airport: _t.Any, cs: _t.Any, levels: _t.Mapping[int, float],
                       seats: _t.Iterable[_t.Mapping], fixed: _t.Mapping[int, float]
                       ) -> tuple[_t.Any, dict[int, float], dict]:
    """``(cs, {vertex: level}, report)`` (module doc).  ``levels``: stage
    1's; ``seats``: the group seat rewrite's records (``gid``, ``z0``);
    ``fixed``: the stage-2 constants so far (never re-levelled).  ``cs``
    loses the carved vertices from its flat groups."""
    from ..model.platform import stage_air_vertices
    from .deck_carve import carve_levels
    spans = [d for d in getattr(pm, "span_decks", ()) or () if getattr(d, "carve", None)]
    rep: dict = {"spans": len(spans), "seated": 0, "unseated": [], "underside": {}}
    if not spans:
        return cs, {}, rep
    zeros = _zeros(airport, seats)
    slab = float(law.tables.structures.deck_gen.thickness_m)
    tops, kept = {}, []
    for d in spans:
        gid, z0 = zeros.get(tuple(str(k) for k in d.members), (None, None))
        top = None if z0 is None else _flat_top(d, z0 + float(d.bottom_y) + slab)
        if top is None:
            rep["unseated"].append(d.object_id)
            continue
        tops[d.object_id] = top
        kept.append(d)
        rep["underside"][d.object_id] = [gid, round(z0 + float(d.bottom_y), 3)]
    rep["seated"] = len(kept)
    if not kept:
        return cs, {}, rep
    pinned = {p.v: float(p.z) for p in cs.pins}
    on_pad = {v for f in pm.faces.values() if f.role == _PAD_ROLE
              for c in (f.ring, *f.holes) for v in pm.ring_vertices(c)}
    air = stage_air_vertices(pm, law)
    # never levelled: a pad's vertex, a pinned one, a constant already (the
    # values stand for the airside cone only, ``carve_levels``' kerb)
    held = {**{v: 0.0 for v in on_pad if v not in air}, **pinned, **fixed}
    cut, rep["carve"] = carve_levels(pm, kept, tops, air, levels, held, law, landings=False,
                                     holds=_holds(_pads(pm, law, pinned)))
    if cut:
        flats = tuple(f2 for f2 in (_dc.replace(f, group=tuple(v for v in f.group
                                                               if v not in cut))
                                    for f in cs.flats) if len(f2.group) >= 2)
        rep["flats_left"] = sum(1 for f in cs.flats if set(f.group) & set(cut))
        cs = _dc.replace(cs, flats=flats)
    return cs, cut, rep


def with_span_carve(pm, law, airport: _t.Any, cs: _t.Any, levels: _t.Mapping[int, float],
                    rep: dict) -> _t.Any:
    """THE STAGE-2 REWRITE'S STEP, after the group seat (``pipeline/build``,
    the replay's copy): :func:`span_carve_rewrite` on the seats ``rep``
    carries, its levels joined to ``rep["stage2_fixed"]`` (and out of
    ``stage2_free``), its report at :data:`REPORT_KEY`; returns ``cs``."""
    seats = (rep.get("group_seat") or {}).get("seats") or ()
    cs, cut, rep[REPORT_KEY] = span_carve_rewrite(pm, law, airport, cs, levels, seats,
                                                  rep.get("stage2_fixed") or {})
    if cut:
        rep["stage2_fixed"] = {**(rep.get("stage2_fixed") or {}), **cut}
        if rep.get("stage2_free"):
            rep["stage2_free"] = frozenset(rep["stage2_free"]) - frozenset(cut)
    return cs


def log_line(icao: str, rep: _t.Mapping) -> str:
    """The say-line of the step's report (no line with no span)."""
    r = rep.get(REPORT_KEY) or {}
    if not r.get("spans"):
        return ""
    v = (r.get("carve") or {}).get("_vertices") or {}
    return (f"[{icao}] pack road decks over an open cutting (RULINGS 2026-12-16a): "
            f"{r['spans']} span(s), {r['seated']} seated, unseated {r['unseated']}, "
            f"undersides {r['underside']}, levelled {v.get('levelled', 0)}")
