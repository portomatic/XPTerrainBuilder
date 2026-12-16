"""THE LOWER ROAD HOLDS ITS CLEARANCE UNDER A GENERATED ROAD BRIDGE (owner
2026-11-17 18:30Z: "Be sure the cut goes all the way under anywhere we add
a bridge"; 19:08Z: 4.2 m over a small road).

``planar/road_bridge_clear`` cuts the survey under the span where it is
short (a ground the road profile and every ``preferred_z`` reader read),
but a ground is a TARGET: the solve may still lift the lower road under the
span -- MEASURED ESSA road bridge ``-260`` over ``-3078``: the road ramped
2.8 m over its survey (22.37) from the generated deck's mouth beside the
bridge, 1.47 m into the 5.0 m clearance, its ramp ceiling at 25.70 and no
row binding (the objective held it).  So every map vertex on a lower
road's carriageway under the span takes ONE hard ceiling ``Band``: the deck
line there (``model/road_clearance.deck_at`` between the ends' levels, at the
vertex's projection on the axis) less the road's clearance
(``structure_approach.design_clearance_m``).  Groundside law (the
``groundside`` tier): the lower road moves, the bridge's ends never do.
Nothing here names an airport; no generated road bridge, no row.

THE PACK'S SPANS (owner RULINGS 2026-12-15e (4); pads review 2026-12-15
stage 3): a group's own road deck over a mapped rail is a span too
(``classify/pad_span_cut.spans``), and the rail leaving the group's level
under it is a span-floor run-out (``planar/span_floor``) whose record
carries, per deck it passes, the crossing's plan and the ceiling there over
the LEVEL (the deck's underside less the clearance, both in the group's one
frame).  Every strip vertex inside a crossing takes ONE hard row against the
level's own vertex ``D`` (``ramp_runout.level_vertex``)::

    z_v - z_D  <=  ceiling

so the ground under the deck stands its clearance under it wherever the
solve seats the group (the deck and the level are one rigid group: 15e (3)).
"""
from __future__ import annotations

from shapely.geometry import LineString, Point, Polygon
from shapely.prepared import prep

from ..model.constraints import Band, Linear, Row, Source

__all__ = ["road_bridge_ceiling_rows", "GEN", "RULING", "SPAN_RULING"]

GEN = "road_bridge_ceiling"
#: the ruling HEAD ``[design] hard_rulings`` names
RULING = "structures.road_bridge clearance under the span (owner 2026-11-17 18:30Z)"
#: the pack spans' ceiling (RULINGS 2026-12-15e (4))
SPAN_RULING = "structures.pack span clearance over the rail under it (owner 2026-12-15e (4))"


def road_bridge_ceiling_rows(planar, law, airport) -> list[Row]:
    """One hard ceiling per lower-road vertex under each generated road
    bridge's span (module doc)."""
    from ..model.road_clearance import carriageway_width_m, deck_at, design_clearance_m
    spans = _span_ceiling_rows(planar, law)
    bridges = [b for b in getattr(airport, "road_bridges", ()) or ()
               if b.get("levels") and len(b.get("axis_xy") or ()) >= 2
               and len(b.get("span_xy") or ()) >= 3]
    if not bridges:
        return spans
    ways = {str(w.id): w for w in getattr(airport, "osm_ways", ()) or ()}
    hi: dict[int, tuple[float, Source]] = {}
    for b in bridges:
        axis = LineString(b["axis_xy"])
        lv = (float(b["levels"][0]), float(b["levels"][1]))
        span = Polygon(b["span_xy"])
        for wid in b.get("over") or ():
            w = ways.get(str(wid))
            if w is None or len(w.points) < 2:
                continue
            region = LineString(w.points).buffer(carriageway_width_m(w.tags, law) / 2.0,
                                                 cap_style="flat").intersection(span)
            if region.is_empty:
                continue
            clear = design_clearance_m(w.tags, law)
            src = Source(GEN, RULING, (f"road_bridge:{b['id']}", f"osm:{wid}"))
            pr, (x0, y0, x1, y1) = prep(region), region.bounds
            for v, vx in planar.vertices.items():
                x, y = vx.xy
                if not (x0 <= x <= x1 and y0 <= y <= y1) or not pr.covers(Point(x, y)):
                    continue
                z = deck_at(lv, axis.length, axis.project(Point(x, y))) - clear
                if v not in hi or z < hi[v][0]:
                    hi[v] = (z, src)
    return [Band(v, None, z, src) for v, (z, src) in sorted(hi.items())] + spans


def _span_ceiling_rows(planar, law) -> list[Row]:
    """THE PACK'S SPANS (module doc): one hard row ``z_v - z_D <= ceiling``
    per span-floor strip vertex inside a deck's crossing (the lowest
    ceiling where two crossings hold it); a vertex a rigid face holds (a
    pad, the level) is that face's, never the strip's."""
    from ..law.tables import is_rigid_role
    from ..model.planar import face_vertex_set
    from ..planar.span_floor import KIND
    from .platform import landing_vertices
    from .ramp_runout import level_vertex
    reg = getattr(getattr(planar, "registries", None), "landing_runouts", None) or {}
    recs = {r: v for r, v in reg.items()
            if isinstance(v, dict) and v.get("kind") == KIND and v.get("ceil")}
    if not recs:
        return []
    lands = landing_vertices(planar)
    hi: dict[int, tuple[float, int, Source]] = {}
    for f in sorted(planar.faces.values(), key=lambda q: q.id):
        rec = recs.get(str(f.ref))
        if rec is None:
            continue
        dv = level_vertex(planar, rec.get("level") or rec["landing"], lands)
        if dv is None:
            continue
        for q, c in rec["ceil"]:
            pr, (x0, y0, x1, y1) = prep(q.buffer(0.5)), q.bounds
            src = Source(GEN, SPAN_RULING, (str(f.ref), f"level:{rec.get('level')}"))
            for v in face_vertex_set(planar, f):
                x, y = planar.vertices[v].xy
                if v == dv or not (x0 - 0.5 <= x <= x1 + 0.5 and y0 - 0.5 <= y <= y1 + 0.5) \
                        or not pr.covers(Point(x, y)) or any(
                            q in planar.faces and is_rigid_role(law, planar.faces[q].role)
                            for q in planar.vertices[v].incident_faces):
                    continue
                if v not in hi or c < hi[v][0]:
                    hi[v] = (float(c), dv, src)
    return [Linear(((v, 1.0), (dv, -1.0)), None, c, src)
            for v, (c, dv, src) in sorted(hi.items())]
