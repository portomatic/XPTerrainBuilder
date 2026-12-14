"""§37 (6) A GROUNDSIDE ROAD IS A RAMP FROM ITS AIRSIDE CONTACT TO THE DEM
(Fable 2026-09-13; owner RULINGS 2026-09-13j item 5, ruled 2026-09-13aj).

Lane ``v2roadcap2`` measured KCLT's east access road (``dsf:pol51``) held
+13.24 m over its own DEM by NO ROW: ``--why-at`` on a pressure solve of
the same LP names zero binding rows, and the road sits +9.71 m ABOVE its
own ``preferred_road_z`` fit target (203.44) — the OBJECTIVE holds it,
welded by the bending term to the airside fill beside it (``graded_strip``
12.48 m off the DEM).  A weight contest is not a law.

**THE RULE.**  From each AIRSIDE CONTACT of a groundside road — the mouth
where the road meets an apron, pad or lot; that level is the airside's,
airside is king — the road's target along ROUTE distance ``s`` is

    target(s) = max(clamp(s), z_contact - grade * s)

It descends at its DESIGN grade (``[road_contact] ramp_grade``, 5 %) until
it meets the FLOOR and follows it from there; between two contacts the two
ramps meet at their HIGHER envelope; a road with NO airside contact targets
the floor alone.

THE MIRROR, A CUT RAMP (#1531; owner intent 2026-11-03/04: "a road leaves
a held pad at the pad's level and climbs out of the hill on a cut ramp";
RULINGS 2026-10-20d already makes a road climb TO a fill).  Where the floor
stands ABOVE the contact — a pad cut into a hill — the road leaves at the
contact's level and CLIMBS at the same design grade until it meets the
floor (``road_descent.climb``, the same descent on negated levels):

    target(s) = min(max(clamp(s), descent(s)), climb(s))

and the hard ceiling ``target + visual_m`` below IS the cut.  No new row.

THE ROAD'S LONGITUDINAL CAP IS A CEILING, NEVER THE GRADE THE RAMP IS
BUILT AT (owner RULINGS 2026-10-08c (1), 2026-10-09c (2b)): the ramp
steepens toward it only where the design grade cannot meet the floor
— or the next contact's level — in the run the road has, and then at the
smallest grade that does (:mod:`road_descent`, the mapped-tunnel rule of
§34 (1a)).

THE FLOOR IS THE CORE'S CLAMP, NOT THE RAW DEM (§37 (6) amended, owner
RULINGS 2026-09-13be): ``clamp(s)`` is ``cap_lipschitz_profile``'s
mid-envelope — the value the core's own ``include_roads`` would have given
the road, which it does NOT give inside the patch coverage because the
core removes its levelling there.  Where the terrain is cap-lawful the two
coincide.  THE TARGET IS A FUNCTION OF (ROUTE, STATION) ALONE (§37 (8),
RULINGS 2026-09-13bb), so it cannot tilt a section: see
:func:`road_ramp_targets`.  The
target is a DESIGN TARGET at the design-target weight (``[design] law``,
the weight every law row is priced at) and SUPERSEDES ``preferred_road_z``
— the core's clamped soft fit at ``[design] road`` (3) — for the vertices
it governs (:func:`with_road_ramp`, the one superseding site).  It carries
a HARD ceiling ``z <= target + [cockpit] visual_m`` (``RULING_CEILING``,
registered in ``[design] hard_rulings``), so smoothness can never lift the
road back onto the fill.

§37 (1)'s longitudinal cap and the road cross-section are UNCHANGED; the
bank (§37 (3)) then daylights only the short fill at the contact.  §34 (1)
and §36 (5) are the same law for tunnel and EAT ramps.

**THE ROUTE IS WALKED, NEVER CHORDED** (§34 (1)): ``s`` is the shortest
path from a contact along the road's own planar edges — the ribbon's own
graph, the metric ``road_terrain_conformance`` reads a chain in — so a
road that doubles back is priced by the length it runs, not by the chord.

**THE CONTACT LEVEL IS THE AIRSIDE'S OWN PRE-SOLVE LEVEL**: the airside
target published for that vertex where one exists (``apron_trend_z`` /
``taxi_trend_z`` / ``preferred_z``, §8.6/§8.7/§21) and never below the DEM
under it.  MEASURED at KCLT (base arm, 234 contacts): the solved airside
level stands a median 0.59 m and a p95 1.97 m off the DEM at the mouth, so
the estimate is the mouth's level to within the visual threshold at half
the mouths and within 2 m at 95 % of them.  It moves the target ONLY in
the descent leg — where the envelope stands above the DEM — because the
target is the HIGHER of the ramp and the ground.
"""
from __future__ import annotations

import dataclasses as _dc
import math
import typing as _t

from ..geom import exact
from ..geom.parts import nonempty_polygon_parts
from ..geom.ramp_grade import grade_envelope
from ..law import Law
from ..law.reference_code import ref_status
from ..law.tables import (
    contact_roles,
    family,
    is_structure_role,
    is_value_role,
    road_terrain_cap,
    role_cap,
    role_side,
    senior_role,
    zone2_half_width_m,
    zone_edge_offset_m,
)
from ..model.airport import Airport
from ..model.frame import rotated_rectangle
from ..model.grade_separation import crossing_vertices, far_keys, other_side, road_key
from ..model.planar import PlanarMap, is_bank_ref, is_car_lot_ref, is_collar_ref, is_osm_ribbon_ref
from ..model.platform import fill_levels, held_levels
from .foot_lot import foot_vertices, lots_at_foot
from .road_descent import STAND_M, climb, descend, envelope

__all__ = ["deck_refs", "contact_roles", "road_ramp_targets",
           "road_route_frame", "reach_contacts", "merge_routes",
           "with_road_ramp", "RampTargets", "between_levels",
           "road_terrace", "wall_pieces", "wall_terraces", "WallPiece",
           "wall_midline", "mouth_wall_pieces"]

class RampTargets(_t.NamedTuple):
    """The derivation's product: ``targets`` vertex id -> the ramp target,
    ``report`` the figures the build log and the spec's MEASURED block
    quote."""

    targets: dict[int, float]
    report: dict[str, _t.Any]
    #: §37 (7)'s route frame the targets were read in (the SAME one
    #: :func:`with_road_ramp` publishes — derived once per build)
    frame: dict[int, tuple[int, float, float]] = {}


def _road_roles(law: Law) -> frozenset[str]:
    """The GROUNDSIDE ROAD family — ``service_road`` / ``service_junction``,
    read from the ``road_cross_section`` family table, never typed here.
    A ``parking_lot`` has no axis in law (RULINGS 2026-09-04m) and
    ``groundside_pavement`` is not a road: neither ramps."""
    return frozenset(family(law, "road_cross_section").roles)


def deck_refs(pm: PlanarMap) -> frozenset[str]:
    """THE BRIDGE DECKS' refs (``planar/structures.py``: a mapped bridge's
    deck piece is a face of role ``service_road`` named
    ``bridge_deck:<way>``), read off the map's own structure records —
    never off the ref string.

    A DECK IS NOT A ROAD ON THE GROUND.  Its level is STATED by the
    structure: the clearance over the ramp beneath it and, since §33 (4)
    (owner RULINGS 2026-09-13d item 9), a lower bound at the graded
    surface of its two mapped ends, so it "smoothly connects the road on
    either end".  §37 (6) would pull it to the terrain under the crossing
    it spans — MEASURED on the LEMD capture: ``bridge_deck:-3923`` 4.72 m
    and ``-3731`` 4.20 m BELOW their core profile, and at KCLT
    ``bridge_deck:-3595`` 2.84 m — a hard ceiling against a structure's
    own datum.  The deck faces are therefore out of the ramp's population.
    """
    return frozenset(d.ref for tn in pm.structures for d in tn.decks)


def _owned(pm: PlanarMap, roads: _t.AbstractSet[str], law: Law) -> dict[int, str]:
    """Vertex -> its senior role, for every vertex a road face OWNS (the
    ``road_profile.road_family_vertices`` rule, scoped to the road family:
    a vertex shared with an apron or taxiway is the AIRSIDE surface's and
    is a CONTACT, not a road vertex)."""
    decks = deck_refs(pm)
    out: dict[int, str] = {}
    on_deck: set[int] = set()
    # 30e (4): the kerb a mapped-road ribbon shares with a zone band is
    # the BAND's (29r: the band leads) — no ramp target, no ceiling on it
    from ..law.tables import airside_stage_roles as _asr
    kerb = pm.band_kerb_vertices(_asr(law))      # never a pavement rim (#100 r4)
    for fid, f in pm.faces.items():
        if f.role not in roads:
            continue
        vs = [v for cyc in (f.ring, *f.holes) for v in pm.ring_vertices(cyc)]
        if f.ref in decks:
            on_deck.update(vs)
            continue
        for v in vs:
            if v in out or v in kerb:
                continue
            sr = senior_role(law, pm.roles_at(v))
            if sr in roads or (is_osm_ribbon_ref(f.ref) and _only_bank(pm, law, v)):
                out[v] = sr if sr in roads else f.role
    # a vertex the deck SHARES with the road beside it is the deck's (its
    # ring vertices ARE the corridor rim's — ``constraints/structures.py``)
    for v in on_deck:
        out.pop(v, None)
    return out


#: #2121: the reach over which a zone-2 cut kerb's own ground is averaged
#: (about a carriageway's width: both kerbs of the section)
CUT_GROUND_M = 15.0


def _cut_kerb_ground(pm: PlanarMap, law: Law, targets: _t.Mapping[int, float]
                    ) -> dict[int, float]:
    """``{v: DEM}`` over the ribbon vertices standing in a road's own zone-2
    cut that carry no target (#2121, the caller's comment): the zone-2 cut
    kerb (``PlanarMap.band_kerb_vertices`` less the shared kerb), on a road
    face that is no deck.  The ground is the mean DEM of the cut kerb within
    :data:`CUT_GROUND_M` — both kerbs of the section and the stretch along
    it, as the route's own DEM is read along the road and never under one
    kerb (MEASURED KBUF ``big_roads:-6682``: kerb DEM 198.5 m among 202 m
    neighbours, a ditch pixel, sank the road 2.5 m)."""
    from ..law.tables import airside_stage_roles as _asr
    cut = pm.band_kerb_vertices(_asr(law)) - pm.band_kerb_vertices(_asr(law), cut=False)
    if not cut:
        return {}
    roads, decks = _road_roles(law), deck_refs(pm)
    on_road = {v for f in pm.faces.values() if f.role in roads and f.ref not in decks
               for cyc in (f.ring, *f.holes) for v in pm.ring_vertices(cyc)}
    ground = {v: float(pm.vertices[v].dem_z) for v in cut & on_road
              if pm.vertices[v].dem_z is not None and math.isfinite(float(pm.vertices[v].dem_z))}
    out: dict[int, float] = {}
    for v in sorted(ground):
        if v in targets:
            continue
        x, y = pm.vertices[v].xy
        near = [z for u, z in ground.items()
                if exact.dist(pm.vertices[u].xy, (x, y)) <= CUT_GROUND_M]
        out[v] = sum(near) / len(near)
    return out


def _airside_level(pm: PlanarMap, v: int) -> float | None:
    """THE AIRSIDE'S OWN LEVEL at one vertex: the highest of the published
    airside targets it carries (``apron_trend_z`` / ``taxi_trend_z`` /
    ``preferred_z``) and the DEM under it — airside is king, and the
    contact is never sunk below the ground."""
    cands = [z for z in (pm.apron_trend_z.get(v), pm.taxi_trend_z.get(v),
                         pm.preferred_z.get(v)) if z is not None]
    dem = pm.vertices[v].dem_z
    if dem is not None:
        cands.append(float(dem))
    return max(float(z) for z in cands) if cands else None


#: §46 (6) (i): decimals the reach-contact argmin compares its DISTANCE
#: at before falling back to the canonical keys.  A nanometre — three
#: decades under the coarsest thing this repo calls material and the
#: decade of the MEASURED cross-platform projection spread (2.1e-9 m), so
#: it can only ever decide a tie no reading could tell apart.
_CONTACT_TIE_DP = 9


def reach_contacts(pm: PlanarMap, law: Law, owned: _t.Mapping[int, str],
                   mouths: _t.Mapping[int, float],
                   frame: _t.Mapping[int, tuple[int, float, float]],
                   reach_m: float, end_m: float,
                   gaps_out: dict[int, float] | None = None,
                   adj: _t.Mapping[int, _t.Sequence[tuple[int, float]]] | None = None,
                   junctions_out: list | None = None
                   ) -> tuple[dict[int, tuple[int, int, float, float]],
                              list[dict[str, _t.Any]]]:
    """§37 (10) (1) THE CONTACT A ROAD DOES NOT TOUCH (owner RULINGS
    2026-09-13cs item 5): for each ROUTE END that carries no mouth, the
    nearest point on an airside face's EDGE within ``reach_m``.

    Returns ``vertex -> (a, b, u, s)``: the two vertices of the airside
    edge the road contacts, the interpolation parameter along it, and the
    ROUTE distance from the contact to that vertex.  The generator turns
    each into ONE-WAY ceiling ``z[v] <= (1-u)·z[a] + u·z[b] + cap·s``.

    THE CONTACT LEVEL IS NOT ESTIMATED, IT IS THE AIRSIDE'S OWN COLUMN.
    §37 (10) says "at that face's solved level", and pre-solve there is
    no such number: MEASURED at the site, HECA ``pav74``'s ring vertices
    beside ``route0`` carry NO published target at all (``taxi_trend_z``
    / ``apron_trend_z`` / ``preferred_z`` all absent) and their DEM is
    108.12 / 108.51, while the solve puts that edge at 106.77 — the
    taxiway is CUT 1.4 m.  An estimated contact of ``max(published,
    DEM)`` would have RAISED ``route0``'s end to 108.29 and made the
    cliff worse (measured, arm 1).  A row against the airside's own
    columns reads the level the solve gives it, and ``follows`` keeps it
    ONE-WAY: airside is king, no airside vertex moves for a road.

    An END is the road's own extent along its route — the vertices within
    ``end_m`` (one lane width) of its first or last station.  A road that
    runs BESIDE an apron for 400 m takes no contact from it: the mouth is
    where the vehicle crosses, and that is an end.  A vertex with a
    touching MOUTH between it and the end keeps that mouth's ramp; the
    nearer of two reach ends wins.

    ``gaps_out`` (when given) receives ``vertex -> the plan GAP of the end
    that governs it`` (the road end's distance to the airside edge) — the
    figure owner RULINGS 2026-09-27a (11) classifies by: a gap within one
    lane width seeds the ramp like a touching mouth
    (:func:`with_road_ramp`, ``PlanarMap.road_reach_seed``).

    #2116 (d) (owner 2026-11-17T00:13Z): with the road's own graph ``adj``,
    an end the road CARRIES ON from (:func:`_carries_on`, the #2090 B7 /
    RULINGS 2026-11-14e witness) is a JUNCTION, not where a vehicle leaves
    the road for a LOT (``[road_contact] extra_roles``, the groundside
    members of the set): across a gap wider than one lane (``end_m``; a
    narrower gap is a touch, 27a (11)) it takes no contact on the lot.  The
    airside and pad contacts are unchanged (13cs).  MEASURED KDEN: the
    junction of ridge roads -3642/-18149 was bound to the corner of lot
    ``dsf:pol32`` 11 m away (the lot's 1639.7 against a 1645 ridge).

    AN END INSIDE A PAD'S BANK KEEPS ITS RAMP (RULINGS 2026-12-11c (1), spec
    closing K2a): the road leads the bank there, so the bank's edge is the
    road's own kerb and no contact.  MEASURED HECA ``small_roads:-19777#1``
    (one of 80 ends): it read the collar edge between its own two kerbs, lost
    its target to it and stood 1.6 m under the landing 4 m away.
    """
    from shapely.geometry import LineString, Point
    from shapely.strtree import STRtree

    cset = contact_roles(law)
    groundside = frozenset(law.tables.emit.road_contact.extra_roles)
    segs: list[LineString] = []
    ends: list[tuple[int, int]] = []
    lot_seg: list[bool] = []
    bank_seg: list[bool] = []
    on_bank: set[int] = set()
    for fid, f in pm.faces.items():
        # a #2114 CAR LOT is no road's contact: it is solved last, alone,
        # against the roads (``pipeline/car_lot_stage``) — read as one on
        # the one late map (#2206) it re-aimed the pad roads' ramps
        if f.role not in cset or is_car_lot_ref(getattr(f, "ref", "")):
            continue
        for cyc in (f.ring, *f.holes):
            vs = pm.ring_vertices(cyc)
            bank = is_bank_ref(f.ref)
            if bank:
                on_bank.update(vs)
            for a, b in zip(vs, list(vs[1:]) + [vs[0]]):
                pa, pb = pm.vertices[a].xy, pm.vertices[b].xy
                if exact.dist(pa, pb) < 1e-6:
                    continue
                segs.append(LineString([pa, pb]))
                ends.append((a, b))
                lot_seg.append(f.role in groundside)
                bank_seg.append(bank)
    out: dict[int, tuple[int, int, float, float]] = {}
    named: list[dict[str, _t.Any]] = []
    if not segs:
        return out, named
    tree = STRtree(segs)
    by_route: dict[int, list[tuple[float, int]]] = {}
    for v in owned:
        fr = frame.get(v)
        if fr is not None:
            by_route.setdefault(fr[0], []).append((fr[1], v))
    mouth_s: dict[int, list[float]] = {}
    for v in mouths:
        fr = frame.get(v)
        if fr is not None:
            mouth_s.setdefault(fr[0], []).append(fr[1])
    at: dict[int, float] = {}                   # vertex -> its own |Δs|
    for r, items in by_route.items():
        items.sort()
        ms = mouth_s.get(r, ())
        for end_s, group in ((items[0][0], [v for s_, v in items
                                            if s_ <= items[0][0] + end_m]),
                             (items[-1][0], [v for s_, v in items
                                             if s_ >= items[-1][0] - end_m])):
            if any(abs(m - end_s) <= end_m for m in ms):
                continue                       # the end already has a mouth
            # §46 (6) (i) THE SELECTION IS A TOTAL ORDER (owner 2026-09-17,
            # spec §46; measured on release run 35285038635).  This was
            # ``if d >= best[0]: continue`` — strict improvement, so the
            # FIRST candidate reached won every tie, and "first" is the
            # order ``STRtree.query`` returns, which is a compiled GEOS
            # tree's own.  The comparison also runs ACROSS the group's
            # vertices, so two road vertices whose own nearest edges are
            # equidistant decide which of TWO DIFFERENT airside edges the
            # end anchors on — at CYXY, (−281.0, 151.0) m on Windows
            # against (−300.5, 120.5) m on mac and Linux, 36 m apart, on
            # 22 of the 616 ``road_ramp`` rows.  It is not a near-tie in
            # 36 metres: it is an exact tie in ``d`` resolved by
            # enumeration order.  So the key is TOTAL — the distance
            # rounded to the nanometre (below any materiality, and the
            # decade of the measured cross-platform spread), then the
            # CANONICAL KEYS of the road vertex and of the edge's two
            # ends.  No law threshold moves: ``reach_m`` still decides
            # candidacy and ``d`` still decides the winner wherever it
            # differs by more than a nanometre.
            best: tuple[tuple, float, int, int, int] | None = None
            for v in group:
                if v in mouths:
                    continue
                p = Point(pm.vertices[v].xy)
                for i in tree.query(p, predicate="dwithin", distance=reach_m):
                    i = int(i)
                    d = float(segs[i].distance(p))
                    a_, b_ = ends[i]
                    key = (round(d, _CONTACT_TIE_DP), pm.vertices[v].key,
                           pm.vertices[a_].key, pm.vertices[b_].key)
                    if best is None or key < best[0]:
                        best = (key, d, i, v, 0)
            if best is None:
                continue
            _key, _d, _i, at_v, _ = best
            a, b = ends[_i]
            if bank_seg[_i] and not on_bank.isdisjoint(group):
                continue                          # the bank it runs through
            if (adj is not None and lot_seg[_i] and _d > end_m
                    and _carries_on(group, r, adj, frame)):
                if junctions_out is not None:  # #2116 (d): a junction, no end
                    junctions_out.append({"route": r, "gap_m": round(_d, 2),
                                          "at": pm.vertices[at_v].xy})
                continue
            ln = segs[_i]
            p = Point(pm.vertices[at_v].xy)
            u = float((ln.project(p) / ln.length) if ln.length else 0.0)
            n = 0
            for s_, v in items:
                ds = abs(s_ - end_s)
                if any(min(end_s, s_) < m < max(end_s, s_) for m in ms):
                    continue                   # a mouth stands between them
                if v in at and at[v] <= ds:
                    continue                   # a nearer end already governs
                at[v] = ds
                out[v] = (a, b, u, ds)
                if gaps_out is not None:
                    gaps_out[v] = float(_d)
                n += 1
            named.append({"route": r, "governs": n, "gap_m": round(_d, 2),
                          "edge": (a, b), "u": round(u, 3),
                          "at": pm.vertices[at_v].xy})
    return out, named


def _only_agp_ground(pm: PlanarMap, law: Law, v: int) -> bool:
    """#2090 C3b: every airside-side face at ``v`` is an AGP plate or bank."""
    from ..model.planar import is_agp_ground_ref
    return _airside_all(pm, law, v, is_agp_ground_ref)


def _only_band_ground(pm: PlanarMap, law: Law, v: int) -> bool:
    """#2152: every airside-side face at ``v`` is a runway / taxi ZONE BAND
    (an ``adjacent_ground`` graded strip).  A band carries no level of its
    own -- it grades from its pavement's edge to whatever it meets -- so a
    road vertex on its kerb is no mouth: no ramp seed, no cut source, and
    it never stands in for the road END's contact with the pavement past
    the band (:func:`reach_contacts`).  MEASURED KEGE (39.6428, -106.9000;
    owner sim read 2026-11-18T00:38Z): the 25 kerb vertices a service road
    shares with taxiway pol93's band were mouths at their DEM; seven stood
    0.4-1.9 m over it and cut the road up to 4.2 m into the hill (5.7 m on
    1.0.557), and the three at the road's end hid the taxiway 2.6 m away,
    so the road left it 4.8 m under its edge."""
    from ..model.road_yield import is_band_zone_ref
    return _airside_all(pm, law, v, is_band_zone_ref)


def _only_bank(pm: PlanarMap, law: Law, v: int) -> bool:
    """Every airside-side face at ``v`` is a landing's BANK (``#collar``): a
    mapped road running through it leads it (RULINGS 2026-12-12a), so the
    vertex is the road's and no row ties it to the bank
    (``constraints/platform._bank_rows``)."""
    return _airside_all(pm, law, v, is_collar_ref)


def _welded_pad_levels(pm: PlanarMap) -> dict[int, tuple[float, str]]:
    """``{v: (the level of the pad of record there, its seed id)}`` over the
    rim vertices a mapped road of the base map is welded to -- the block's
    plateau apron with it (the block's hold set, ``model.platform.plateau_vertices``)."""
    from ..model.level_pads import level_pads, pad_seed_id
    from ..model.platform import plateau_vertices
    plateaus = plateau_vertices(pm)
    out: dict[int, tuple[float, str]] = {}
    for pad in level_pads(pm):
        rec = (pad.level, pad_seed_id(pad.block))
        rim = {v for fid in pad.faces for cyc in (pm.faces[fid].ring, *pm.faces[fid].holes)
               for v in pm.ring_vertices(cyc)}
        for v in rim | (plateaus.get(pad.ref) or set()):
            if any(is_osm_ribbon_ref(pm.faces[q].ref)
                   for q in pm.vertices[v].incident_faces if q in pm.faces):
                out[v] = max(out.get(v, rec), rec)
    return out


def _airside_all(pm: PlanarMap, law: Law, v: int, is_ref) -> bool:
    """``v`` carries an airside-side face and ``is_ref`` holds for every
    one's ref."""
    air = [pm.faces[f] for f in pm.vertices[v].incident_faces
           if f in pm.faces and role_side(law, pm.faces[f].role) == "airside"]
    return bool(air) and all(is_ref(f.ref) for f in air)


def _contacts(pm: PlanarMap, roads: _t.AbstractSet[str], law: Law
              ) -> dict[int, float]:
    """THE MOUTHS: every vertex of a road face whose senior role is an
    AIRSIDE one, with the airside's own level there — the published
    airside target (``apron_trend_z`` / ``taxi_trend_z`` / ``preferred_z``)
    where the vertex carries one, never below the DEM under it.  The CUT
    a road climbs out of a held pad on leaves from the pad's own level
    instead (:func:`road_ramp_targets`, #1531, ``model.platform.held_levels``)."""
    out: dict[int, float] = {}
    for fid, f in pm.faces.items():
        if f.role not in roads:
            continue
        for cyc in (f.ring, *f.holes):
            for v in pm.ring_vertices(cyc):
                if v in out:
                    continue
                roles = pm.roles_at(v)
                if not any(role_side(law, r) == "airside" for r in roles):
                    continue
                if _only_agp_ground(pm, law, v):
                    continue                    # #2090 C3b: never a road contact
                z = _airside_level(pm, v)
                if z is not None:
                    out[v] = z
    return out


def _on_retaining(pm: PlanarMap, vs: _t.Iterable[int],
                  retaining: _t.Sequence) -> frozenset[int]:
    """The vertices of ``vs`` standing on (within the identity grid's half
    metre of) a wall that retains its own height (15a (2))."""
    if not retaining:
        return frozenset()
    from shapely.geometry import Point
    from shapely.strtree import STRtree
    tree = STRtree(list(retaining))
    return frozenset(v for v in vs if len(tree.query(Point(pm.vertices[v].xy),
                                                     predicate="dwithin", distance=0.5)))


def _skip_far(far: "frozenset[str] | None"):
    """#2128 R4 (RULINGS 2026-11-17d): the profile ways that never station
    a vertex -- the roads its own road crosses over or under
    (``model/grade_separation.far_keys``); ``None`` for none."""
    if not far:
        return None
    return lambda w: road_key(getattr(w, "ref", "")) in far


def _in_cuts(pm: PlanarMap, vs: _t.Iterable[int]) -> frozenset[int]:
    """The vertices of ``vs`` inside the surveyed cut beside a kept hard
    deck (``PlanarMap.survey_cuts``, #2128 R2 spec R4)."""
    rings = getattr(pm, "survey_cuts", ()) or ()
    if not rings:
        return frozenset()
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union
    from shapely.prepared import prep
    c = prep(unary_union([Polygon(e, h) for e, h in rings]))
    return frozenset(v for v in vs if c.covers(Point(pm.vertices[v].xy)))


def _graph(pm: PlanarMap, nodes: _t.AbstractSet[int],
           apart: _t.AbstractSet[int] = frozenset()
           ) -> dict[int, list[tuple[int, float]]]:
    """The ROAD's own graph: every planar edge whose BOTH endpoints are
    road vertices or mouths, weighted by its length -- never one at a
    vertex in ``apart`` (#2128 R4: where two roads one over the other share
    a vertex, ``model/grade_separation``, neither joins the other)."""
    adj: dict[int, list[tuple[int, float]]] = {}
    for e in pm.edges.values():
        if e.a not in nodes or e.b not in nodes or e.a in apart or e.b in apart:
            continue
        d = exact.dist(pm.vertices[e.a].xy, pm.vertices[e.b].xy)
        adj.setdefault(e.a, []).append((e.b, d))
        adj.setdefault(e.b, []).append((e.a, d))
    return adj


def _connected(adj: _t.Mapping[int, list[tuple[int, float]]],
               seeds: _t.Iterable[int]) -> set[int]:
    """Every vertex the road's own graph joins to a mouth."""
    seen = set(seeds)
    todo = list(seen)
    while todo:
        for w, _d in adj.get(todo.pop(), ()):
            if w not in seen:
                seen.add(w)
                todo.append(w)
    return seen


def _floor_along_route(pm: PlanarMap, law: Law, airport: Airport,
                       profiles=None):
    """``(profiles, per-face answer index)`` for THE RAMP'S FLOOR, read
    ALONG THE ROAD'S OWN CENTRELINE.

    THE FLOOR IS THE CORE'S CLAMP, NOT THE RAW DEM (§37 (6) amended, owner
    RULINGS 2026-09-13be).  Scout ``roadlevel``: the core's
    ``include_roads`` levelling is REMOVED inside the patch coverage + 6 m
    (``O4_Vector_Map.py:1749-1757``), so inside the coverage v2 is the sole
    road authority and it must give the road what the core would have —
    ``cap_lipschitz_profile``'s mid-envelope, which ``RoadProfiles`` already
    carries as each way's ``z``.  Where the terrain is cap-lawful the two
    coincide; where it is not, the road takes the lift or cut the core
    would have given it instead of the terrain's own step.

    IT IS ALSO WHAT KEEPS THE SECTION LEVEL (§37 (8)).  The clamp is
    cap-LIPSCHITZ along the route by construction and the descent envelope
    is too, so their max moves at most ``cap_l x |Δs|`` between two
    stations of ONE route — never more than the §37 (7) pair bound
    ``cap_l·|Δs| + cap_t·|Δt|``.  The RAW DEM is not: measured on the KCLT
    capture, 145 of 2,155 cross-section pairs carried targets already over
    their own 2 % bound (worst 3.51 m against 0.60 m over a 5.8 m station
    difference on ``dsf:pol51``), which is the tilt the surviving
    ``road_cross_section`` rows read.

    THE DEM IS STILL READ ALONG THE ROUTE, never under the kerb, for the
    REPORT (a road page on a side slope spans the hill transversely — KCLT
    ``dsf:pol51`` carries DEM samples from 199.91 to 216.55 m across 48 m
    of one page).
    """
    from .road_profile import RoadProfiles, core_profiles
    if profiles is None:
        prof, per_face = core_profiles(airport, pm, law)
    else:
        # the SAME profiles ``preferred_road_z`` built for this map (it
        # carries its own ``per_face`` answer index): read, never rebuilt
        prof, per_face = profiles, profiles.per_face
    return prof, per_face


def _dem_twin(prof, per_face):
    """The same ways with the clamped ``z`` swapped for the terrain
    ``dem`` — the REPORT's reading of how far the clamp stands off the
    ground under the road."""
    from .road_profile import RoadProfiles
    twin = {id(w): _dc.replace(w, z=w.dem) for w in prof.all_ways}
    dem_prof = RoadProfiles(prof.cap, prof.station_m, prof.lane_width_m,
                            prof.radius_m,
                            tuple(twin[id(w)] for w in prof.ways),
                            walls=getattr(prof, "walls", ()))
    dem_prof.axes = {fid: twin[id(w)] for fid, w in prof.axes.items()}
    per_face_dem = {fid: [(twin[id(w)], r) for w, r in lst]
                    for fid, lst in per_face.items()}
    return dem_prof, per_face_dem


def merge_routes(ways: _t.Sequence, raw: _t.Mapping[int, tuple[int, float, float]],
                 xy: _t.Mapping[int, tuple[float, float]],
                 lateral_m: float, overlap_m: float, slack_m: float,
                 walls: _t.Sequence = ()
                 ) -> tuple[dict[int, int], list[dict[str, _t.Any]]]:
    """§37 (10) (2) TWO ROUTES ARE ONE CARRIAGEWAY WHEN THEIR CORRIDORS
    INTERPENETRATE (owner RULINGS 2026-09-13cs item 4).

    ``raw`` is the per-vertex ``(route, s, t)`` answer before the merge.
    Two routes whose frames place vertices within ``lateral_m`` of each
    other over at least ``overlap_m`` of arc are ONE route: returns
    ``route -> the route it merges into`` and the named pairs.

    A 3 m ribbon at HECA carries route 5936 (a 40 m stub) and route 5934,
    so every pair across it read ``NOT_A_PAIR``, the section was never
    priced and the road stepped 1.30 m over 3.05 m (42.6 %) against a
    1.5 % cap.  ``NOT_A_PAIR`` must never be the answer for two vertices
    on ONE ribbon.

    THE MERGE IS ONE-WAY, INTO THE LONGER ROUTE, AND ONLY WHERE THE
    SHORTER ONE LIES INSIDE IT (every station of the shorter way within
    ``lateral_m + slack_m`` of the longer's line).  Without that test one
    6 m proximity chains route to route across a whole network and the
    stations of the survivor mean nothing; with it a crossing (two routes
    meeting at a point, no arc together) and two roads with ground
    between them stay two routes.
    """
    from shapely.geometry import Point, box
    from shapely.strtree import STRtree

    from .wall_sides import crosses_wall
    vs = [v for v in raw if v in xy]
    if len(vs) < 2:
        return {}, []
    pts = [Point(xy[v]) for v in vs]
    tree = STRtree(pts)
    span: dict[tuple[int, int], list[float]] = {}
    hits = tree.query(pts, predicate="dwithin", distance=lateral_m)
    # the vertices a pair from could cross a wall: within the pairing
    # distance of a wall's footprint box
    by_wall = set()
    for w in walls:
        x0, y0, x1, y1 = w.poly.bounds
        by_wall.update(int(k) for k in tree.query(
            box(x0 - lateral_m, y0 - lateral_m, x1 + lateral_m, y1 + lateral_m)))
    for i, j in zip(hits[0].tolist(), hits[1].tolist()):
        if i == j:
            continue
        ra, sa, _ = raw[vs[i]]
        rb, sb, _ = raw[vs[j]]
        if ra == rb:
            continue
        # two ways ACROSS a retaining wall are never one carriageway (#1633
        # round 3, spec §1 (3): the wall is 5.3 m wide, the pairing 6 m)
        if i in by_wall and crosses_wall(xy[vs[i]], xy[vs[j]], walls):
            continue
        span.setdefault((ra, rb), []).append(sa)
    cand: set[tuple[int, int]] = set()
    for (ra, rb), ss in span.items():
        if max(ss) - min(ss) >= overlap_m:
            cand.add((min(ra, rb), max(ra, rb)))
    if not cand:
        return {}, []

    def length(r: int) -> float:
        w = ways[r]
        return float(w.s[-1]) if len(w.s) else 0.0

    parent: dict[int, int] = {}

    def find(r: int) -> int:
        while parent.get(r, r) != r:
            parent[r] = parent.get(parent[r], parent[r])
            r = parent[r]
        return r

    named: list[dict[str, _t.Any]] = []
    order = sorted(cand, key=lambda p: -max(length(p[0]), length(p[1])))
    for ra, rb in order:
        a, b = find(ra), find(rb)
        if a == b:
            continue
        if length(a) < length(b):
            a, b = b, a
        line = ways[a].line
        wb = ways[b]
        far = max(line.distance(Point(float(x), float(y)))
                  for x, y in wb.xy)
        if far > lateral_m + slack_m:
            continue
        parent[b] = a
        named.append({"into": a, "into_ref": ways[a].ref,
                      "into_kind": ways[a].kind, "route": b,
                      "ref": wb.ref, "kind": wb.kind,
                      "length_m": round(length(b), 1),
                      "max_lateral_m": round(far, 2)})
    return {r: find(r) for r in parent}, named


def road_route_frame(pm: PlanarMap, law: Law, airport: Airport,
                     profiles=None) -> tuple[dict[int, tuple[int, float, float]],
                                             dict[str, _t.Any]]:
    """§37 (7) THE ROAD'S ROUTE FRAME — vertex -> ``(route id, station s,
    signed lateral t)`` for EVERY road-family ring vertex (owner RULINGS
    2026-09-13av).

    A road pair is priced ALONG THE ROUTE, never across the plan chord:
    ``s`` is the arclength along the road's own centreline — the SAME way
    the ramp reads its DEM on (an OSM way, a mapped route, or the face's
    own axis, ``airport/road_profile.core_profiles``) — and ``t`` the
    signed offset across it, so two kerbs of one section stand a road
    width apart in ``t`` and zero apart in ``s``.  Two vertices on
    DIFFERENT routes are NOT A PAIR (a switchback's two branches, 45 m
    apart in plan and 280 m apart along the road at KCLT ``dsf:pol51``);
    a vertex no way answers has no frame and keeps the chord law.

    DECKS ARE IN: §37 (6)'s deck exclusion is about the ramp TARGET (a
    deck's level is §33 (4)'s), not about how its pairs are priced.
    """
    from .road_profile import core_profiles
    if profiles is None:
        prof, per_face = core_profiles(airport, pm, law)
    elif isinstance(profiles, tuple):
        prof, per_face = profiles           # already unpacked by the caller
    else:
        prof, per_face = profiles, profiles.per_face
    from shapely.geometry import Point
    roads = _road_roles(law)
    far = far_keys(getattr(pm, "road_crossings", ()) or ())
    rid = {id(w): i for i, w in enumerate(prof.all_ways)}
    out: dict[int, tuple[int, float, float]] = {}
    xy: dict[int, tuple[float, float]] = {}
    seen: set[int] = set()
    for fid, f in pm.faces.items():
        if f.role not in roads:
            continue
        for cyc in (f.ring, *f.holes):
            for v in pm.ring_vertices(cyc):
                if v in seen:
                    continue
                seen.add(v)
                vx = pm.vertices[v]
                # THE FACE IS THE ROAD: a way running THROUGH the face
                # answers EVERY vertex of it whatever the lateral distance
                # (``road_profile``'s own rule for through-ways, the core's
                # lateral levelling).  The ramp TARGET reads them within
                # the face's answer radius, because a value must not be
                # borrowed from a road 40 m away; a STATION may be, and
                # must: the 174 KCLT vertices outside the radius were
                # exactly the outer kerbs of the wide pages whose pairs
                # then fell back to the chord law and kept the switchback
                # bound (measured: ``dsf:pol51`` v16836 unframed, cut
                # 6.75 m).
                through: list = []
                for g in vx.incident_faces:
                    through.extend((w, math.inf) for w, _r in per_face.get(g, ()))
                a = prof.answer(vx.xy, vx.dem_z or 0.0, through, _skip_far(far.get(v)))
                if a.way is None:
                    continue
                out[v] = (rid.get(id(a.way), -1), float(a.s), float(a.t))
                xy[v] = vx.xy
    # §37 (10) (2): two routes on ONE ribbon are ONE carriageway.  The
    # merged route is RE-STATIONED on the survivor's own centreline, so
    # every reader — the pair law, the ramp's floor, the coverage join —
    # sees one route with one station axis and NOT_A_PAIR is never the
    # answer for two vertices of one ribbon.
    from .road_profile import _signed_offset
    rc = law.tables.emit.road_contact
    all_ways = prof.all_ways
    into, merged = merge_routes(all_ways, out, xy, rc.pair_lateral_m,
                                rc.pair_overlap_m, prof.lane_width_m,
                                getattr(prof, "walls", ()))
    if into:
        lines = {r: all_ways[r].line for r in set(into.values())}
        for v, (r, s_, t_) in list(out.items()):
            dst = into.get(r)
            if dst is None:
                continue
            ln = lines[dst]
            p = Point(xy[v])
            s2 = float(ln.project(p))
            out[v] = (dst, s2, _signed_offset(ln, s2, xy[v]))
    own, refs = runout_frames(pm, base=len(all_ways))
    out.update(own)
    rep = {"vertices": len(seen), "framed": len(out),
           "runout_routes": len(refs),
           "merged_routes": len(into), "merged_pairs": merged,
           "no_route": len(seen) - len(out), "routes": len(prof.all_ways),
           # the ways BY ROUTE ID, so a caller reads the clamp on the route
           # THIS frame names (§37 (8)) instead of asking for a second
           # nearest-way answer that can pick another way for the kerb
           "_ways": dict(enumerate(prof.all_ways))}
    return out, rep


def runout_frames(pm: PlanarMap, base: int = 0
                  ) -> tuple[dict[int, tuple[int, float, float]], tuple[str, ...]]:
    """§37 (7) for a landing's RUN-OUT strip (``planar/landing_runout``,
    ``registries.landing_runouts``; issue #711): the strip IS its own route.
    ``(vertex -> (route id, s, t), the strip refs)``, ``s`` the distance
    along the strip's direction of travel from the foot's lip and ``t`` the
    signed offset across it — the axis its run-out rows
    (``constraints/ramp_runout``) read.  Route ids start at ``base`` (past
    every mapped way), one per strip.  MEASURED (HECA, #1068): the strips
    were answered by the mapped ways crossing them (up to six routes on one
    strip, stations running backwards), so their pairs priced the run-out's
    10 % descent at 8.3 % and the run-out ceiling was relaxed by 1-2 m."""
    recs = getattr(getattr(pm, "registries", None), "landing_runouts", None) or {}
    if not recs:
        return {}, ()
    out: dict[int, tuple[int, float, float]] = {}
    refs = tuple(sorted(recs))
    rid = {r: base + k for k, r in enumerate(refs)}
    for f in pm.faces.values():
        rec = recs.get(str(f.ref))
        if rec is None:
            continue
        (x0, y0), (dx, dy) = rec["lip"], rec["dir"]
        for cyc in (f.ring, *f.holes):
            for v in pm.ring_vertices(cyc):
                x, y = pm.vertices[v].xy
                out[v] = (rid[str(f.ref)], float((x - x0) * dx + (y - y0) * dy),
                          float(-(x - x0) * dy + (y - y0) * dx))
    return out, refs


def _floors(pm: PlanarMap, owned: _t.Iterable[int],
            frame: _t.Mapping[int, tuple[int, float, float]],
            ways: _t.Mapping[int, _t.Any]) -> dict[int, float]:
    """THE RAMP'S FLOOR per governed vertex: the core's clamp at the
    station of THE ROUTE THE FRAME NAMES (§37 (6) amended, RULINGS
    2026-09-13be).  A vertex with no frame, no way or no DEM has none."""
    out: dict[int, float] = {}
    for v in owned:
        f_ = frame.get(v)
        w_ = ways.get(f_[0]) if f_ is not None else None
        if w_ is not None and pm.vertices[v].dem_z is not None:
            out[v] = float(w_.at(f_[1]))
    return out


def _ramp_figures(ramps: _t.Sequence[_t.Mapping[str, _t.Any]], design: float,
                  cap: float) -> dict[str, _t.Any]:
    """The report's figures for the ramps :func:`road_descent.descend`
    built (the keys ``road_descent.descent_line`` prints).  A ramp is
    classed by its STEEPEST run: one run over the design grade makes it
    steepened, one at the cap makes it at the cap."""
    at_cap = [r for r in ramps if r["steepest"] >= cap - 1e-9]
    steep = [r for r in ramps if design + 1e-9 < r["steepest"] < cap - 1e-9]
    worst = sorted(steep + at_cap, key=lambda r: (-r["steepest"], -r["length_m"], r["mouth"]))
    return {"design": design, "ramps": len(ramps),
            "ramps_at_design": len(ramps) - len(steep) - len(at_cap),
            "ramps_steepened": len(steep), "ramps_at_cap": len(at_cap),
            "ramps_over_cap": sum(1 for r in ramps if not r["fits"]),
            "ramp_total_m": round(sum(r["length_m"] for r in ramps), 1),
            "ramp_longest_m": round(max((r["length_m"] for r in ramps), default=0.0), 1),
            "ramps_steepest": [(r["mouth"], round(r["steepest"], 4), round(r["length_m"], 1),
                                r["why"]) for r in worst[:8]]}


def _route_cap(items: _t.Sequence[tuple[float, int]], floor_of: _t.Mapping[int, float],
               cap: float, follow: float) -> float:
    """The grade a route's CUT labels are lifted onto it at (§37 (8)): the
    road cap, or ``follow`` (the steep-ground cap, RULINGS 2026-11-17) on a
    route whose own floor somewhere runs steeper than the road cap -- there
    a cut follows its floor's rise (:func:`road_descent.climb`'s
    ``follow``), and the lower envelope must not cut those labels back to
    the cap.  ``items`` the route's sorted ``(station, vertex)``."""
    from .public_road import steepest_run
    run = steepest_run((s_, floor_of[v]) for s_, v in items if v in floor_of)
    return max(follow, cap) if run > cap + 1e-9 else cap


def _runs_on_past(pm: PlanarMap, all_ways: _t.Mapping[int, _t.Any],
                  by_route: _t.Mapping[int, _t.Sequence[tuple[float, int]]], lane: float
                  ) -> _t.Callable[[int, int], bool]:
    """``(route, which end)`` -> whether the mapped road GOES ON PAST THE
    PATCH'S EDGE there: a lane width beyond the route's last vertex its way,
    or another way leaving the way's own end node, stands on no face.  Such an
    end is no end of the road: a ramp keeps its design grade over it and the
    road runs on outside (owner RULINGS 2026-12-12d;
    ``classify/pad_road_exit.extend_graded_roads``)."""
    memo: dict = {}
    cover: list = []
    at_node: dict[tuple, list] = {}

    def node(w, k: int) -> tuple[float, float]:
        return (round(float(w.xy[k][0]), 1), round(float(w.xy[k][1]), 1))

    def open_ground(w, s: float) -> bool:
        if not float(w.s[0]) <= s <= float(w.s[-1]):
            return False
        if not cover:
            from shapely.prepared import prep
            from ..geom.coverage import coverage_polygon
            cover.append(prep(coverage_polygon(pm)))
        return not cover[0].covers(w.line.interpolate(s))

    def leaves(w, s: float, k: int) -> bool:
        if float(w.s[0]) <= s <= float(w.s[-1]):
            return open_ground(w, s)
        if not at_node:
            for q in all_ways.values():
                for i in range(len(q.s)):
                    at_node.setdefault(node(q, i), []).append((q, float(q.s[i])))
        return any(q is not w and (open_ground(q, t - lane) or open_ground(q, t + lane))
                   for q, t in at_node[node(w, k)])

    def runs_on(r: int, end: int) -> bool:
        if (r, end) not in memo:
            w, lo, hi = all_ways.get(r), by_route[r][0][0], by_route[r][-1][0]
            # a route of one section (the patch's edge at its first station)
            # leaves by either end
            memo[r, end] = w is not None and any(
                leaves(w, s, k) for k, s in ((0, lo - lane), (-1, hi + lane))
                if (k == 0) == (end == 0) or hi - lo <= lane)
        return memo[r, end]
    return runs_on


def _carried_on_end(adj, frame, route_end, by_route, lane: float):
    """#2090 B7: the road's-end reader of a DECK END's ramp — ``route_end``,
    but ``None`` (no end) where any vertex of that route end's group (the
    route's vertices within ``lane`` of that end) has a neighbour on
    ANOTHER route (the frame's route id): the road carries on there
    (``airport/road_descent``'s module doc)."""
    memo: dict = {}

    def end_of(v: int):
        e = route_end(v)
        if e is None:
            return None
        if e not in memo:
            r, k = e
            items = by_route.get(r) if r != "" else None
            if not items:
                group = [v]
            elif k == 0:
                group = [w for s_, w in items if s_ - items[0][0] <= lane]
            else:
                group = [w for s_, w in items if items[-1][0] - s_ <= lane]
            memo[e] = not _carries_on(group, r, adj, frame)
        return e if memo[e] else None
    return end_of


def _carries_on(group: _t.Iterable[int], r, adj, frame) -> bool:
    """The road CARRIES ON past a route end (#2090 B7, RULINGS 2026-11-14e;
    #2116 (d)): a vertex of the end's ``group`` has a neighbour in the
    road's own graph ``adj`` on ANOTHER route of ``frame`` -- or, on a loop,
    across the seam its two ends meet at."""
    return any(frame.get(u) is not None and frame.get(w) is not None and (
                   frame[u][0] != r or abs(frame[u][1] - frame[w][1]) > 10.0 * (d + 1.0))
               for w in group for u, d in adj.get(w, ()))


def road_ramp_targets(pm: PlanarMap, law: Law, airport: Airport,
                      profiles=None, retaining: _t.Sequence = (),
                      foot: _t.Mapping[int, float] | None = None, *,
                      deck_ends: _t.Mapping[int, tuple[float, float]] | None = None
                      ) -> RampTargets:
    """§37 (6)'s target for every groundside-road vertex, AS A FUNCTION OF
    (ROUTE, STATION) ALONE — §37 (8)'s "the ramp target is the road's
    CENTRELINE profile per station" (owner RULINGS 2026-09-13bb).

    ``target(r, s) = min(max(clamp_r(s), envelope_r(s)), cut_r(s))``

    * ``clamp_r(s)`` — the core's own cap-Lipschitz profile at that station
      of THE ROUTE THE FRAME NAMES (§37 (6) amended, RULINGS 2026-09-13be),
      never a second nearest-way answer;
    * ``envelope_r(s)`` — the mouths' descent over the road's own graph,
      each ramp at the grade it is BUILT at (:func:`road_descent.descend`:
      the design grade, steepened toward the cap only where the run cannot
      fit it; RULINGS 2026-10-09c (2b)),
      LIFTED ONTO THE ROUTE as the cap-Lipschitz upper envelope of the
      stations it reached;
    * ``cut_r(s)`` — its MIRROR (#1531): the climb out of every contact
      that stands under the road's floor (a pad cut into a hill), the same
      walk on negated levels (:func:`road_descent.climb`), lifted as the
      cap-Lipschitz LOWER envelope; ``+inf`` where no cut reaches.  The
      report counts ``cuts`` / ``on_cut`` / ``max_below_dem_m``.

    Both terms are cap-Lipschitz in ``s``, so two vertices of one section
    differ by at most ``cap_l × |Δs|`` — inside §37 (7)'s pair bound
    ``cap_l·|Δs| + cap_t·|Δt|`` — and the hard ceiling can no longer TILT a
    section.  MEASURED on the KCLT capture: of 2,155 cross-section pairs,
    145 carried targets over their own 2 % bound when the target was a
    per-VERTEX reading of the raw DEM (worst 3.51 m against 0.60 m), 129
    still did with the clamp read per vertex (worst 3.67 m over a 1.2 m
    station difference — the descent envelope and the floor were each read
    per vertex, and two kerbs of one station can sit on different graph
    distances and different nearest ways); per (route, station) it is 0 by
    construction.

    ONE derivation, called ONCE per build from :func:`with_road_ramp`,
    which publishes it as ``PlanarMap.road_ramp_z``; the generator
    (:func:`road_ramp_rows`) reads that channel.  ``profiles`` is the road
    profile set ``preferred_road_z`` already built for this map (same cap,
    same lane width); it is rebuilt here when absent.

    ``retaining`` — the plan polygons of the walls that RETAIN THEIR OWN
    HEIGHT (owner RULINGS 2026-10-15a (2), "the wall is the step"): a road
    vertex shared with the airside ON such a wall is no mouth — the road
    does not leave the airside there, it runs at the wall's foot, and no
    ramp descends from the wall's top edge.

    ``foot`` -- A ROAD LEAVES A FOOT LOT FROM THE FOOT (#1952): ``{vertex:
    foot}`` of the lots at a wall's foot (``airport/foot_lot.
    foot_vertices``).  A road vertex on such a ring is at the lot's foot
    (its foot Band, ``constraints/road_ramp._foot_lot_rows``); the road's
    ramp is SEEDED there -- a cut (:func:`road_descent.climb`) where the
    foot stands over ``STAND_M`` under the road's floor, a mouth
    (:func:`road_descent.descend`) where over -- and beyond it the road
    climbs or descends at the design grade, cap-limited.  The vertex's own
    target is withdrawn by :func:`with_road_ramp` (``rep["_foot"]``), as a
    mouth's is.  MEASURED KMCI ``small_roads:-12627`` shares five ring
    vertices with lot ``dsf:objpav660`` (foot 299.82 m) and carried "ramp
    to the DEM" targets 303.29-303.43 m there: the lot tilted to 301.47 m.

    ``deck_ends`` -- A ROAD LEAVES A PACK DECK'S END AS IT LEAVES A FOOT LOT
    (#1971, spec ``interchange-levels-v2-20261113.md`` §3.4; owner question
    Q1's default): ``{vertex: (zero + the plate's top, distance to the end
    line)}`` of a deck stack's end-line road vertices (``airport/deck_ends.
    deck_end_seeds``: the end line and the approach slab beyond it).  They
    join the feet with ONE difference, the HOLD: a vertex ``d`` beyond the
    end line seeds the descent at ``top + g x (H - d)`` and the cut at
    ``top - g x (H - d)`` (``g`` the design grade, ``H`` ``[bridge]
    abutment_sample_step_m``), so the ramp starts one sample step out of
    the end line and the road keeps the deck's level over that step (each
    vertex itself is held at the top by ``constraints/deck_stack``).
    """
    roads = _road_roles(law)
    owned = _owned(pm, roads, law)
    mouths = _contacts(pm, roads, law)
    mouths = {v: z for v, z in mouths.items() if v not in owned}
    # #2152: a zone band's kerb is no mouth (:func:`_only_band_ground`); it
    # stays a node of the road's walk, so a ramp passes through it
    kerb = frozenset(v for v in mouths if _only_band_ground(pm, law, v))
    mouths = {v: z for v, z in mouths.items() if v not in kerb}
    # #2128 R2 spec R4: INSIDE THE SURVEYED CUT beside a kept hard deck no
    # road-ramp seed, ramp or cut ceiling applies -- the target is the
    # road's own profile there, and no level walks through it
    in_cut = _in_cuts(pm, set(owned) | set(mouths) | kerb)
    mouths = {v: z for v, z in mouths.items() if v not in in_cut}
    # RULINGS 2026-10-20d (round 3 D3): a mouth on a LANDING is at its highest
    # predicted level, never its DEM — the road reaches the high side, and
    # the ceiling may not hold it on the ground the fill covers; the road
    # climbs to the fill by this alone (no second road profile)
    plat, bank = held_levels(pm)
    for rec in fill_levels(pm).values():
        for v in rec["vertices"] & mouths.keys():
            mouths[v] = max(mouths[v], rec["z_hi"])
    # RULINGS 2026-12-11c (1) "they must start at the pad": a mouth on the rim
    # of a pad of record a mapped road is welded to is at the PAD's level, the
    # one its other seeds read (``airport/pad_exits``), and moves with the
    # block (``road_ramp_group``) -- at its DEM it stood under the road as a
    # contact to come down to at once, at a fill's highest estimate its ramp
    # stood over every other seed of the pad (HECA 2.5 m)
    welded = {v: z for v, (z, _pid) in _welded_pad_levels(pm).items() if v in mouths}
    mouths.update(welded)
    # a mouth on a pad's BANK alone is no contact: the bank is ground beside
    # the road, so the vertex is the walk's node and nothing more
    toe = {v for v in mouths if v not in welded and _airside_all(pm, law, v, is_bank_ref)}
    kerb |= toe
    mouths = {v: z for v, z in mouths.items() if v not in toe}
    walled = _on_retaining(pm, mouths, retaining)
    mouths = {v: z for v, z in mouths.items() if v not in walled}
    # #1531, THE MIRROR: the level a CUT leaves from.  A mouth on a held pad
    # (a block or a landing) is at the pad's own level — a pad cut INTO a
    # hill stands under the ground it was cut out of, and the road leaves it
    # there and climbs out (``road_descent.climb``); the DEM is not
    # consulted.  A mouth on the pad's BANK (its collar) takes the pad's
    # level only where that is under the ground: a bank in a cut falls to
    # the pad, one round a fill keeps its toe on the ground.  The pad's
    # level is its HIGH estimate (``held_levels``): the cut is a ceiling,
    # and a ceiling under the pad's solved level would pull the pad.  The
    # descent keeps ``mouths`` as it was (its target only lifts the road).
    # A CUT LEAVES ONLY FROM A CONTACT THAT CANNOT MOVE (owner 2026-11-04T04:20Z:
    # "... between pads, lots, or airside that can't move"): a held pad, its
    # landing or bank, or an airside / lot contact whose own published level
    # stands over its ground.  A contact whose level is the DEM under it
    # stands on its ground and makes no cut — the road follows its floor
    # there.  MEASURED VHHH: ``dsf:pol270`` on the DEM at 10.35 cut
    # ``small_roads:-5194#6`` 11.4 m into a DEM bump.  (A published airside
    # level UNDER its ground is a pre-solve estimate, not a held row; read
    # as a cut's level it cut that road 16.8 m — measured, not taken.)
    cut_from = {v: z for v, z in mouths.items()
                if v in plat or v in bank or pm.vertices[v].dem_z is None
                or z > float(pm.vertices[v].dem_z) + STAND_M}
    for v in cut_from.keys() & plat.keys():
        cut_from[v] = plat[v]
    for v in cut_from.keys() & bank.keys():
        cut_from[v] = min(cut_from[v], bank[v])
    caps = [role_cap(law, r).longitudinal for r in roads if role_cap(law, r)]
    cap = min(caps) if caps else None
    rep: dict[str, _t.Any] = {"vertices": len(owned), "mouths": len(mouths),
                              "mouths_on_retaining_wall": len(walled),
                              "decks_excluded": len(deck_refs(pm)),
                              "cap": cap, "targets": 0, "on_dem": 0,
                              "on_ramp": 0, "no_contact": 0, "no_route": 0,
                              "max_above_dem_m": 0.0, "max_reach_m": 0.0,
                              "max_route_off_vertex_dem_m": 0.0,
                              "max_clamp_over_dem_m": 0.0,
                              "reach_contacts": 0, "reach_ends": [],
                              "survey_cut_vertices": len(in_cut)}
    if not owned or cap is None:
        return RampTargets({}, rep, {})
    prof_f, per_face_f = _floor_along_route(pm, law, airport, profiles)
    dem_prof, per_face_dem = _dem_twin(prof_f, per_face_f)
    frame, frep = road_route_frame(pm, law, airport, (prof_f, per_face_f))
    ways = frep.pop("_ways")
    rep["_route_ways"] = ways          # 27f: the road each route belongs to
    rep["no_route"] = frep["no_route"]
    rep["merged_routes"] = frep.get("merged_routes", 0)
    rep["merged_pairs"] = frep.get("merged_pairs", [])
    rep["_merged"] = frozenset(m["into"] for m in rep["merged_pairs"])
    # §37 (10) (1): the contact a road does not TOUCH — the road ENDS
    # within reach of an airside face's edge and takes that face's level
    # there.  It is NOT a seed of this envelope: the level is the airside
    # EDGE's own column, which pre-solve nobody knows (at HECA ``pav74``
    # carries no published target and its DEM stands 1.4 m ABOVE the level
    # the solve gives it, so seeding the estimate RAISED ``route0``'s end
    # to 108.29 — measured, arm 1).  It is a ROW: see
    # ``constraints/road_ramp.road_contact_rows``.
    rc = law.tables.emit.road_contact
    gaps: dict[int, float] = {}
    # #2128 R4 (RULINGS 2026-11-17d): two roads one over the other are not
    # joined where their faces meet, and no level crosses between them
    crossings = tuple(getattr(pm, "road_crossings", ()) or ())
    other, x_vs = other_side(crossings), crossing_vertices(crossings)
    rep["grade_separated_crossings"] = len(crossings)
    rep["grade_separated_vertices"] = len(x_vs)
    adj = _graph(pm, (set(owned) | set(mouths) | kerb) - in_cut, x_vs)
    junctions: list = []
    contact, reach_named = reach_contacts(pm, law, owned, mouths, frame,
                                          rc.contact_reach_m,
                                          prof_f.lane_width_m, gaps, adj=adj,
                                          junctions_out=junctions)
    rep["reach_junction_ends"] = junctions
    # R2 spec R4: no airside-contact row on a road vertex in the surveyed cut
    contact = {v: c for v, c in contact.items() if v not in in_cut}
    gaps = {v: g_ for v, g_ in gaps.items() if v not in in_cut}
    # 15a (2): a reach contact ACROSS a wall that retains its height (its
    # edge on the wall's line, or the way to it through the wall) is no
    # contact — the road at the wall's foot does not meet the top edge
    if retaining:
        from shapely.strtree import STRtree

        from ..law.tables import airside_stage_roles
        stage1 = airside_stage_roles(law)
        rtree = STRtree(list(retaining))

        def _on_pavement(a: int) -> bool:
            # the airside PAVEMENT above (§20b stage 1), never a pad: a
            # building's own wall is its facade, not a terrace for the road
            # that reaches its frontage (KCLT ``building57``'s hangar wall)
            return any(pm.faces[f].role in stage1 for f in pm.vertices[a].incident_faces)
        cut = {v for v, (a, b, u, _s) in contact.items()
               if _on_pavement(a) and _on_pavement(b)
               and _way_crosses(pm, v, a, b, u, retaining, rtree)}
        contact = {v: c for v, c in contact.items() if v not in cut}
        gaps = {v: g_ for v, g_ in gaps.items() if v not in cut}
        rep["reach_contacts_across_retaining_wall"] = len(cut)
    rep["reach_contacts"] = len(reach_named)
    rep["reach_governed"] = len(contact)
    rep["reach_ends"] = reach_named
    by_route: dict[int, list[tuple[float, int]]] = {}
    for v in set(owned) | set(mouths) | kerb:
        f_ = frame.get(v)
        if f_ is not None:
            by_route.setdefault(f_[0], []).append((f_[1], v))
    for items in by_route.values():
        items.sort()
    # THE HIGHER ENVELOPE OF THE MOUTHS (§37 (6)), EACH RAMP AT THE GRADE IT
    # IS BUILT AT (owner RULINGS 2026-10-09c (2b), ``airport/road_descent``):
    # the design grade, steepened toward the cap only where the run the
    # road has cannot fit it.  ``g`` is the highest ramp standing over a
    # vertex.
    lane = float(prof_f.lane_width_m)
    floor_of = _floors(pm, owned, frame, ways)
    # #1952: the road leaves a foot lot from the foot (docstring ``foot``)
    feet = {v: float(z) for v, z in (foot or {}).items() if v in floor_of and v not in in_cut}
    seeds = {**mouths, **{v: z for v, z in feet.items() if z > floor_of[v] + STAND_M}}
    cut_from = {**cut_from, **{v: z for v, z in feet.items()
                               if z < floor_of[v] - STAND_M}}
    rep["foot_seeds"] = len(seeds) - len(mouths)
    rep["foot_cuts"] = sum(1 for v, z in feet.items() if z < floor_of[v] - STAND_M)
    # #1971 v2 §3.4: the deck ends, a foot with the HOLD (docstring)
    step = float(law.tables.structures.bridge.abutment_sample_step_m)
    holds = {v: float(rc.ramp_grade) * max(0.0, step - float(off))
             for v, (_z, off) in (deck_ends or {}).items() if v in floor_of}
    ends = {v: float(z) for v, (z, _off) in (deck_ends or {}).items()
            if v in floor_of and v not in in_cut}
    seeds.update({v: z + holds[v] for v, z in ends.items() if z > floor_of[v] + STAND_M})
    cut_from.update({v: z - holds[v] for v, z in ends.items() if z < floor_of[v] - STAND_M})
    rep["deck_end_seeds"] = sum(1 for v, z in ends.items() if z > floor_of[v] + STAND_M)
    rep["deck_end_cuts"] = sum(1 for v, z in ends.items() if z < floor_of[v] - STAND_M)
    rep["_foot"] = frozenset(feet) | frozenset(ends)

    def _level(v: int) -> float | None:
        if v in seeds:
            return seeds[v]
        return floor_of.get(v)

    runs_on = _runs_on_past(pm, ways, by_route, lane)

    def _route_end(v: int) -> tuple | None:
        """(route, which end) where ``v`` stands within a lane width of its
        route's first or last station — ``reach_contacts``' END; ``None``
        where the road goes on past the patch's edge (:func:`_runs_on_past`)."""
        f_ = frame.get(v)
        items = by_route.get(f_[0]) if f_ is not None else None
        if not items:
            return ("", v)
        end = 0 if f_[1] - items[0][0] <= lane else 1 if items[-1][0] - f_[1] <= lane else None
        return None if end is None or runs_on(f_[0], end) else (f_[0], end)

    design = float(rc.ramp_grade)
    # #2090 B7 (RULINGS 2026-11-14e): a deck end's ramp follows its road to
    # the bridge whatever its length — a route end another route carries on
    # from is no end of that road; nor is it one for a ramp off a pad's rim
    # (RULINGS 2026-12-11c (2): through the junctions, as far as needed)
    carried_end = _carried_on_end(adj, frame, _route_end, by_route, lane)
    dsc = descend(adj, seeds, _level, floor_of, design, cap, lane, _route_end,
                  end_of_for={v: carried_end for v in seeds
                              if v in welded or (v in ends and v not in mouths)})
    g, reach, ramps = dsc.label, dsc.walked, dsc.ramps
    # #2090 G2-B′: every deck-end ramp's record (grade, steepest, why)
    rep["deck_end_ramps"] = [{**r, "xy": tuple(round(float(c), 2) for c in pm.vertices[
        r["mouth"]].xy)} for r in ramps if r["mouth"] in ends and r["mouth"] in pm.vertices]
    rep.update(_ramp_figures(ramps, design, cap))
    # THE MIRROR (#1531): a contact cut INTO the hill stands under the
    # road's floor, and the road climbs out of it on a cut ramp — the SAME
    # descent on negated levels (``road_descent.climb``), its lower
    # envelope a ceiling on the target.  The mouths' own seeds carry no
    # cone of their own (a contact the road can follow its floor from
    # builds none), so only the vertices a cut reached are lifted.
    # owner sim read 2026-11-17T22:34Z (#2122): a cut is up on the road's
    # floor where the road ENDS -- its far end, never the end it leaves from
    # and (RULINGS 2026-11-17, steep ground) it follows its floor up ground
    # steeper than the road cap at up to the steep-ground cap -- a cut
    # climbing a hill never sinks deeper under the road's ground than it
    # stood after leaving its contact
    follow = road_terrain_cap(law)
    from_ends = {_route_end(m) for m in cut_from} - {None}

    def _far_end(v: int):
        e = _route_end(v)
        return None if e in from_ends else e

    cut_lab, _cw, cut_ramps, _cs = climb(adj, cut_from,
                                    lambda v: cut_from[v] if v in cut_from else floor_of.get(v),
                                    floor_of, design, cap, lane, follow=follow,
                                    end_of=_far_end)
    cut_fig = _ramp_figures(cut_ramps, design, cap)
    rep.update({"cuts": cut_fig["ramps"], "cuts_steepened": cut_fig["ramps_steepened"],
                "cuts_at_cap": cut_fig["ramps_at_cap"], "cut_total_m": cut_fig["ramp_total_m"],
                "cuts_steepest": cut_fig["ramps_steepest"], "on_cut": 0,
                "max_below_dem_m": 0.0})
    joined = _connected(adj, mouths)
    # ONTO THE ROUTE (§37 (8)): per route, the cap-Lipschitz UPPER envelope
    # of the descent values at the stations that carry one — so the ramp is
    # ONE VALUE PER STATION and not one per vertex.
    env: dict[int, dict[float, float]] = {}
    env_c: dict[int, dict[float, float]] = {}
    for r, items in by_route.items():
        ss = [s_ for s_, _v in items]
        # #2128 R4: a vertex of a road this route crosses over or under
        # lends it no level (RULINGS 2026-11-17d)
        far = other.get(road_key(ways[r].ref), frozenset()) if r in ways else frozenset()
        # the cap-Lipschitz envelope; the LOWER one for the cut ramps'
        # ceilings (#1531, the mirror)
        up = [-math.inf if v in far else g.get(v, -math.inf) for _s, v in items]
        lo = [cut_lab.get(v, math.inf) if v not in mouths else math.inf for _s, v in items]
        env[r] = grade_envelope(ss, up, cap)
        env_c[r] = grade_envelope(ss, lo, _route_cap(items, floor_of, cap, follow), lower=True)
    targets: dict[int, float] = {}
    rep["_deck_ramp"] = {}
    for v in sorted(owned):
        vx = pm.vertices[v]
        f_ = frame.get(v)
        if f_ is None or vx.dem_z is None:
            continue
        r, st, _lat = f_
        if v not in floor_of:
            continue
        floor = floor_of[v]                   # the core's clamp AT THAT STATION
        # R2 spec R4: in the surveyed cut the target is the road's own
        # profile, as for any groundside road -- no ramp, no cut ceiling
        ramp = env.get(r, {}).get(st, -math.inf) if v not in in_cut else -math.inf
        cut = env_c.get(r, {}).get(st, math.inf) if v not in in_cut else math.inf
        t = min(max(floor, ramp), cut)        # the cut ramp's ceiling wins
        targets[v] = t
        # the REPORT reads the terrain under the same station
        through_d: list = []
        for fid in vx.incident_faces:
            through_d.extend(per_face_dem.get(fid, ()))
        a_d = dem_prof.answer(vx.xy, float(vx.dem_z), through_d)
        dem_route = float(a_d.z)
        rep["max_route_off_vertex_dem_m"] = max(
            rep["max_route_off_vertex_dem_m"], abs(dem_route - float(vx.dem_z)))
        rep["max_clamp_over_dem_m"] = max(rep["max_clamp_over_dem_m"],
                                          abs(floor - dem_route))
        if v not in joined:
            rep["no_contact"] += 1
        if cut <= floor - STAND_M:
            rep["on_cut"] += 1
            if dem_route - t > rep["max_below_dem_m"]:
                rep["max_below_dem_m"], rep["_deepest_cut"] = dem_route - t, v
        elif ramp >= floor + STAND_M:
            rep["on_ramp"] += 1
            if dsc.src.get(v) in ends or dsc.src.get(v) in welded:
                # #2090 B8: a deck end's ramp; a pad's
                rep["_deck_ramp"][v] = (int(dsc.src[v]), float(floor))
            rep["max_above_dem_m"] = max(rep["max_above_dem_m"], t - dem_route)
            rep["max_reach_m"] = max(rep["max_reach_m"], reach.get(v, 0.0))
        else:
            rep["on_dem"] += 1
    rep["targets"] = len(targets)
    rep["max_above_dem_m"] = round(rep["max_above_dem_m"], 3)
    rep["max_below_dem_m"] = round(rep["max_below_dem_m"], 3)
    rep["max_reach_m"] = round(rep["max_reach_m"], 1)
    rep["max_route_off_vertex_dem_m"] = round(rep["max_route_off_vertex_dem_m"], 3)
    rep["max_clamp_over_dem_m"] = round(rep.get("max_clamp_over_dem_m", 0.0), 3)
    rep["_frame_report"] = frep
    rep["_contact_edge"] = contact
    rep["_contact_gap"] = gaps
    rep["_in_cut"] = in_cut
    rep["_floor"] = floor_of
    return RampTargets(targets, rep, frame)


#: OWNER RULINGS 2026-09-29x: two pavements are on OPPOSITE sides of a road
#: vertex when the unit vectors to their feet point this far apart (cos
#: of 107 deg) — a geometric reading, not a law.
_OPPOSITE_COS = -0.3
#: A strip vertex stands BETWEEN its road vertex and its own foot when it is
#: nearer that pavement than the road vertex is and its run to the road
#: vertex is at most this multiple of the road vertex's run to the pavement.
_BETWEEN_SLACK = 1.5


class _FeetIndex:
    """THE PAVEMENT FEET a road vertex stands beside (29x / 29ad, shared by
    :func:`between_levels` and :func:`road_terrace`): every ring edge of a
    face whose role is in ``roles``, each reaching its OWN class's zone-2
    half width (``zones.toml [adjacent_ground]``; a pavement with no zone
    class the taxi class's DEFAULT) plus the groundside cut-back plus one
    ribbon's width (``[road_contact] pair_lateral_m``) — the adjacent
    ground the pavement owns, read at the road's whole width.

    ``feet(p, refs=None)`` -> ``{ref: (d, a, b, u, (ux, uy))}``: the
    nearest foot per pavement ref within that pavement's reach."""

    def __init__(self, pm: PlanarMap, edges, reach: float, role_of):
        from shapely import STRtree
        from shapely.geometry import LineString
        self.pm, self.edges, self.reach, self.role_of = pm, edges, reach, role_of
        xy = lambda v: pm.vertices[v].xy                   # noqa: E731
        self.tree = STRtree([LineString([xy(a), xy(b)]) for a, b, _r, _h in edges])

    def __call__(self, p, refs=None) -> dict[str, tuple]:
        from shapely.geometry import Point
        xy = lambda v: self.pm.vertices[v].xy              # noqa: E731
        best: dict[str, tuple] = {}
        for k in self.tree.query(Point(p).buffer(self.reach)):
            a, b, ref, h = self.edges[int(k)]
            if refs is not None and ref not in refs:
                continue
            (ax, ay), (bx, by) = xy(a), xy(b)
            vx, vy = bx - ax, by - ay
            l2 = vx * vx + vy * vy
            u = 0.0 if l2 < 1e-18 else max(0.0, min(
                1.0, ((p[0] - ax) * vx + (p[1] - ay) * vy) / l2))
            fx, fy = ax + u * vx, ay + u * vy
            d = exact.hypot(p[0] - fx, p[1] - fy)
            if d > h or d < 1e-6:
                continue
            if ref not in best or d < best[ref][0]:
                best[ref] = (d, a, b, u, ((fx - p[0]) / d, (fy - p[1]) / d))
        return best


def _feet_index(pm: PlanarMap, law: Law, roles: _t.AbstractSet[str]
                ) -> _FeetIndex | None:
    """:class:`_FeetIndex` over the faces of ``roles`` (``None`` when no
    such face carries an edge)."""
    prec = law.tables.precedence
    fam = {r: "runway" for r in prec.runway_family.members}
    fam.update({r: "junction" for r in prec.taxi_family.members})
    cut = float(law.tables.zones.adjacent_ground.groundside_cutback_m)
    # "BOTH ZONES OVERLAP ITS CORRIDOR" (29x) is a test on the road's WHOLE
    # WIDTH: a band reaching the near kerb reaches every vertex of the
    # section, so the reach from any road vertex adds one ribbon's width
    # (``[road_contact] pair_lateral_m``).  Measured HECA round 1: per
    # vertex alone, route19's far kerb stood 13-19 m from ``objpav99`` —
    # past its class's half width — and the road was never published.
    ribbon = float(law.tables.emit.road_contact.pair_lateral_m)
    edges: list[tuple[int, int, str, float]] = []
    role_of: dict[str, str] = {}
    seen: set[tuple[int, int]] = set()
    # A runway- or taxi-family pavement reaches its zone's edge offset
    # (``tables.zone_edge_offset_m``: the taxiway strip is a centreline
    # figure, RULINGS 2026-10-15l (1)).  A pavement with NO zone class (an
    # apron) has no graded strip for row 3 to re-base: it keeps the reach it
    # had, the taxi table's DEFAULT figure (``zones.toml
    # [adjacent_ground.taxi] half_width_m.default``) — the #291 wall-terrace
    # contact (``test_wallterrace291``: a 1206 route 10 m off an apron).
    taxi_default = zone2_half_width_m(law, "junction", None, None)
    status_of = getattr(pm, "runway_status_of_ref", None)      # #811
    for fid, f in pm.faces.items():
        if f.role not in roles:
            continue
        role = fam.get(f.role)
        half = (zone_edge_offset_m(law, role, f.code_number, f.code_letter,
                                   status=ref_status(status_of, f.ref))
                if role is not None else taxi_default)
        if not half:
            continue
        ref = f.ref.split("+")[0]
        role_of.setdefault(ref, f.role)
        for cyc in (f.ring, *f.holes):
            vs = list(pm.ring_vertices(cyc))
            for k in range(len(vs)):
                a, b = vs[k], vs[(k + 1) % len(vs)]
                key = (min(a, b), max(a, b))
                if a == b or key in seen:
                    continue
                seen.add(key)
                edges.append((a, b, ref, float(half) + cut + ribbon))
    if not edges:
        return None
    return _FeetIndex(pm, edges, max(h for *_x, h in edges), role_of)


def between_levels(pm: PlanarMap, law: Law,
                   owned: _t.Mapping[int, str]) -> dict[str, dict]:
    """OWNER RULINGS 2026-09-29x (Q-97 (b), issue #97, HECA 30.126819,
    31.4099299): a GROUNDSIDE road lying inside the adjacent-ground bands
    of TWO airside pavements — a runway- or taxi-family ring edge within
    its own class's zone-2 half width (plus the groundside cut-back) on
    EACH side of a road vertex — is published here, from geometry alone.

    Pre-solve no one knows which pavement is the lower (HECA ``objpav115``
    is cut 2 m under its DEM by the solve), so the publication carries both
    feet and every graded-strip vertex standing between the road and a
    foot; ``constraints/road_ramp.between_levels_rewrite`` reads stage 1's
    solved levels between §20b's stages and applies the ruling there: the
    road takes the LOWER foot's level, and the strip on the HIGHER side is
    one bank from the road's far kerb to the pavement edge (the cut-back
    strip is part of that bank's run)."""
    out: dict[str, dict] = {"road": {}, "strip": {}}
    feet = _feet_index(pm, law, contact_roles(law))
    if feet is None:
        return out
    xy = lambda v: pm.vertices[v].xy                       # noqa: E731
    reach = feet.reach

    road: dict[int, tuple] = {}
    for r, role in sorted(owned.items()):
        if role_side(law, role) != "groundside":
            continue
        fs = sorted(feet(xy(r)).items(), key=lambda kv: (kv[1][0], kv[0]))
        if len(fs) < 2:
            continue
        # THE PAIR ON OPPOSITE SIDES with the least total run — never "the
        # nearest and whatever faces it": at a road's mouth the nearest
        # foot is the pavement it ENTERS (HECA route19 at ``pav130``),
        # which stands along the road, not beside it
        pair = min(((fs[i][1][0] + fs[j][1][0], fs[i][0], fs[j][0], i, j)
                    for i in range(len(fs)) for j in range(i + 1, len(fs))
                    if fs[i][1][4][0] * fs[j][1][4][0]
                    + fs[i][1][4][1] * fs[j][1][4][1] < _OPPOSITE_COS),
                   default=None)
        if pair is None:
            continue
        (refA, A), (refB, Bf) = fs[pair[3]], fs[pair[4]]
        road[r] = ((A[1], A[2], A[3], refA, A[0]),
                   (Bf[1], Bf[2], Bf[3], refB, Bf[0]))
    out["road"] = {r: (fa[:4], fb[:4]) for r, (fa, fb) in road.items()}
    if not road:
        return out
    from scipy.spatial import cKDTree
    rids = sorted(road)
    rtree = cKDTree([xy(r) for r in rids])
    strip: dict[int, tuple] = {}
    for fid, f in pm.faces.items():
        if f.role != "graded_strip":
            continue
        for cyc in (f.ring, *f.holes):
            for s_ in pm.ring_vertices(cyc):
                if s_ in strip or s_ in road:
                    continue
                # GROUND only: a strip ring vertex a pavement ring shares is
                # the PAVEMENT's (airside is king), never a bank vertex
                if set(pm.roles_at(s_)) != {"graded_strip"}:
                    continue
                p = xy(s_)
                w, j = rtree.query(p)
                if w > reach or w < 1e-6:
                    continue
                r = rids[int(j)]
                fa, fb = road[r]
                own = feet(p, {fa[3], fb[3]})
                if not own:
                    continue
                ref, (d, a, b, u, _dir) = min(own.items(),
                                              key=lambda kv: (kv[1][0], kv[0]))
                d_road = fa[4] if ref == fa[3] else fb[4]
                # BETWEEN: nearer the pavement than the road is, and within
                # reach of the road beside it (a vertex offset ALONG the road
                # between two 55 m stations still stands between — HECA's
                # zone2#76 ridge, 3.2 m from the apron and 6.1 m from route19)
                if d >= d_road or w > _BETWEEN_SLACK * d_road + 1e-9:
                    continue
                strip[s_] = (r, (a, b, u, ref), float(w), float(d))
    out["strip"] = strip
    return out


def road_terrace(pm: PlanarMap, law: Law, owned: _t.Mapping[int, str],
                 frame: _t.Mapping[int, tuple[int, float, float]],
                 walls: _t.Sequence = (),
                 retaining: _t.Sequence = ()) -> dict[str, dict]:
    """OWNER RULINGS 2026-10-03b (#100, NLWF): THE ROAD TERRACE — the
    segmentation of every groundside ROAD's course into BORDERED and BARE
    runs, from geometry alone (the levels are stage 1's and are applied
    between §20b's stages, ``constraints/road_ramp.terrace_rewrite``).

    EVERY ROAD, NOT ONLY THE RIBBON (issue #291, RULINGS 2026-10-03c): the
    mapped-road ribbon, the apt.dat 1206 corridor (``route{i}``) and the
    DSF road page (``dsf:…``) alike — one rule at this one derivation site.
    A bridge DECK is not a road on the ground (:func:`deck_refs`) and is
    out.  MEASURED (HECA cargo area 30.1132604, 31.4052094, lane
    roadterrace100 on sw1018): 1206 ``route3`` beside apron ``objpav433``
    (103.88 m, the wall top) sat at 101.6-101.8 m, 2.1 m under it, because
    10-03b reached ribbons only.  The 1206 corridor's coverage-join pins
    stay stage 2's (roadsfree143) and anchor its profile like a ribbon's.

    A road-owned vertex is BORDERED when it stands inside the ADJACENT
    GROUND of an airside pavement — within that pavement's own zone-2 half
    width plus the cut-back plus one ribbon width, the reach
    :func:`between_levels` already reads (29x/29ad): the runway STRIP for a
    runway, the taxiway strip for the taxi family, the taxi DEFAULT for an
    apron.  No new distance: "borders the runway strip" is "stands in the
    strip", and the strip's width is the zone table's.  MEASURED (NLWF
    capture at 3d870a8e): road −3 runs 28-46 m off 07/25's edge along the
    runway and 7-25 m off the terminal pad and the apron behind it — a lane
    width (4 m) or the contact reach (15 m) would call the whole runway run
    bare.

    ONLY AT A SHARED NODE (owner 2026-11-17T16:38Z, #2122 NZWN: "the road
    is only anchored to the apron where it touches, any gap allows it to be
    at a different level"; 17d (1)): of the pavements within that reach, a
    vertex takes the level of one whose RING CARRIES IT (:func:`_shared_refs`)
    — a ``foot``, ``pad`` or ``level`` is never read across a gap, so a road
    beside pavement climbs at its own grade between the nodes it shares.
    MEASURED NZWN: road ``-2556`` held at apron ``dsf:pol107``'s 8-8.7 m for
    the 47 m it borders it, its ground rising to 16.5 m.

    * ``foot`` — the NEAREST §20b STAGE-1 pavement foot (runway family,
      taxi family, apron): ``v -> (a, b, u, ref)``.  Its level is stage 1's
      constant, so the weld is ONE-WAY by construction (airside untouched).
    * ``pad`` — a vertex bordered by a PAD (a pad's frontage) and by no
      stage-1 pavement: ``v -> ref``.  A pad's level is its apron's own
      level at the frontage (10-02ag (1)), which stage 1 does not carry for
      the pad's ring, so a pad-bordered run is held at the level of the
      stage-1 run it continues (interpolated between two, held flat beyond
      the last) — it never climbs away from the pad it runs beside.
    * ``level`` — a vertex bordered by an UPPER PAD's level (``planar/
      group_up``, #2068) rather than a floor pad: ``v -> level ref``; the
      road climbs to it at the cap (spec 2068 A1 (2) (a),
      ``constraints/road_ramp.terrace_profile``).  ``rim`` — a road vertex
      ON that level: ``v -> level ref``, held by the level's landing rows
      alone (A1 (2) (b)).
    * ``station`` — ``v -> (route, s)`` for every ribbon-owned vertex the
      route frame answers (bordered or bare), and every ribbon vertex the
      ribbon shares with a zone band (``kerb``, see below).
    * ``shared`` — ``v -> (route, s)``: the SHARED NODES, a road vertex on
      a stage-1 pavement's ring (:func:`_shared_stations`); each route's
      road reaches their stage-1 level inside its cap.
    * ``runway`` — the ``foot`` vertices whose foot is a RUNWAY-family
      pavement: a road inside a runway's band sits at or below the band's
      grade (owner 2026-10-19, #951), so the terrace may cut it down to the
      runway's level and never lift it there
      (``constraints/road_ramp.terrace_rewrite``; owner sim read
      2026-10-28T14:26Z point 6: a road beside a runway on a 17 m
      embankment "does not rise up to the runway height ... cut into the
      embankment with a retaining wall").

    ``walls`` — the WALL-CLASS pack pieces (plan polygons,
    ``airport/wall_class.wall_class_components``): a road vertex whose
    way to a groundside lot crosses one does NOT meet that lot (RULINGS
    2026-10-03c: the wall IS the step between the road at the airside level
    and the lot at its building's level — ``wall_terrace``).

    ``retaining`` — the pieces of the walls that RETAIN THEIR OWN HEIGHT
    (``WallPiece.retains``): owner RULINGS 2026-10-15a (2), "the wall is
    the step" — a road vertex whose way to a pavement foot crosses one (or
    starts inside one) is NOT bordered by that pavement: the road below a
    retaining wall sits at the lower ground, released from the upper level
    (:func:`_across_retaining`).

    ``at_mouth`` -- THE MOUTH SETS THE RAMP (owner RULINGS 2026-11-06c (5),
    #1939): a road vertex of a piece that enters a structure's mouth (the
    piece shares a vertex with a structure FLOOR, :func:`_mouth_floors`) and
    stands nearer that floor than its stage-1 pavement foot is at the
    mouth, below the pavement over it: where it carries its own ramp
    target, that target is its terrace level in place of its foot's
    (``constraints/road_ramp.terrace_profile``), so the runs beside it link
    down to the mouth."""
    from ..law.tables import airside_stage_roles
    out: dict[str, dict] = {"foot": {}, "pad": {}, "station": {}, "kerb": {},
                            "meet": {}, "runway": {}, "level": {}, "rim": {}}
    runway_fam = frozenset(law.tables.precedence.runway_family.members)
    decks = deck_refs(pm)
    roads = _road_roles(law)
    ribbon_v: set[int] = set()          # every ROAD vertex (#291), decks out
    for f in pm.faces.values():
        if f.role in roads and f.ref not in decks:
            ribbon_v.update(v for cyc in (f.ring, *f.holes)
                            for v in pm.ring_vertices(cyc))
    stage1 = airside_stage_roles(law)
    # THE BAND KERB IS THE RIBBON'S KERB TOO (30e (4) gave it to the band so
    # no DEM-read ramp target would contest the band's mandatory-down rows;
    # the terrace level IS the pavement's, the direction the band already
    # leads).  MEASURED (NLWF capture at 3d870a8e): road −1 along 07/25 is
    # band kerb on BOTH sides for 600 m — no owned vertex, no road row
    # reaches it — and it stood 4.0 m over the runway edge 24 m away
    # (v367 8.54 m, runway 4.52 m) on a strip whose outer edge is at 4.0 m.
    kerb = pm.band_kerb_vertices(stage1)
    # A1 (2) (a): a road bordered by an UPPER PAD's level climbs to it
    ups = _upper_levels(pm)
    pads = frozenset(r for r in contact_roles(law)
                     if role_side(law, r) == "airside" and r not in stage1)
    feet = _feet_index(pm, law, stage1 | pads)
    # owner 2026-11-17T16:38Z (#2122): a road takes a pavement's level only
    # at the nodes it SHARES with it (gap 0); across any gap it climbs on
    # its own grade (17d (1): a road never takes a level laterally)
    touch = _shared_refs(pm, stage1 | pads)
    from shapely.strtree import STRtree
    wtree = STRtree(list(walls)) if walls else None
    # #1071 (owner 2026-10-20): a page that is a road only by its SHAPE
    # (§110 ``Face.road_by_proportions``) AT A WALL'S FOOT is the LOT, and a
    # lot is not in the road terrace — no foot, no station;
    # :func:`wall_terraces` reads it as the lot.  Every other by-shape page
    # stays in the terrace.  MEASURED HECA ``dsf:objpav2`` (86 m², 1.4 m
    # wide) at ``metal_strip_2.obj`` comp 12; unscoped, ``dsf:objpav397``
    # (no wall) left the terrace and moved 1.28 m
    lot_v = _walled_shape_pages(pm, roads, feet, stage1, walls, wtree)
    vs = sorted(v for v in ribbon_v if (v in owned or v in kerb) and v in frame
                and v not in lot_v)
    out["kerb"] = {v: True for v in vs if v in kerb}
    if not vs:
        return out
    # owner RULINGS 2026-11-18b (#2152): a road running ALONG inside a taxi
    # band grades with the band -- it takes the band's pavement level with
    # no shared node; where it leaves the run it is bare and descends
    from .band_run import band_runs, ramp_banks
    out["band_run"] = band_runs(pm, law, vs, kerb, frame, feet)
    # THE MEET: a road vertex within one lane width of a GROUNDSIDE VALUE
    # face that is not a road — a lot, a groundside pavement page — which is
    # outside this rule and grades on its own target, so the road must
    # arrive at ITS level there, at the cap, like at a coverage join
    # (MEASURED CYXY build: ribbon ``-441`` welded to its apron 0.85 m under
    # the pavement it abuts at 60.71532, -135.07815 — a ramp-ceiling hard
    # conflict).  Since #291 every ROAD is in the rule, so a road meets no
    # road here (10-03b's ribbon-to-1206 meet — HECA ``small_roads:-4043``
    # 2.0 m under DSF road ``objpav405`` — is now one rule on both: they
    # share their bordering pavement's level).
    from shapely.geometry import Point
    from shapely.geometry import Polygon as _Poly
    lane = float(law.tables.emit.road_profile.lane_width_m)

    def _meets(role: str) -> bool:
        return role not in roads and (
            role_side(law, role) == "groundside" and is_value_role(law, role))
    others = [_Poly([pm.vertices[v].xy for v in pm.ring_vertices(f.ring)])
              for f in pm.faces.values()
              if _meets(f.role) and len(pm.ring_vertices(f.ring)) >= 3]
    others = [g if g.is_valid else g.buffer(0.0) for g in others]
    out["walled"] = {}
    if others:
        otree = STRtree(others)
        for v in vs:
            p = Point(pm.vertices[v].xy)
            hits = otree.query(p, predicate="dwithin", distance=lane)
            if not len(hits):
                continue
            # 10-03c: a lot AT A WALL is not met — the wall is the step.  A
            # wall-class piece within one lane width of the road vertex that
            # also stands within one lane width of the lot (on its edge, or
            # between the two) takes the meet away.  MEASURED HECA (sw1018
            # capture): ``route3`` shares its kerb with lot ``dsf:objpav394``
            # and ``metal_strip_2.obj`` comp 117 stands 0.7-0.9 m off the
            # kerb INSIDE the lot's edge — no straight way crosses it, and
            # 56 meets held the road at its DEM, 2.1 m under the apron
            near_w = ([walls[int(j)] for j in wtree.query(p, predicate="dwithin",
                                                          distance=lane)]
                      if wtree is not None else [])
            free = False
            for k in hits:
                g = others[int(k)]
                if not any(wg.distance(g) <= lane for wg in near_w):
                    free = True
                    break
            if free:
                out["meet"][v] = True
            else:
                out["walled"][v] = True
    # A 1206 CORRIDOR / DSF PAGE IS GOVERNED ON ITS BORDERED RUNS ONLY
    # (``own``: bordered, or straight between two bordered stations of its
    # route).  Unlike a ribbon (#100 option (c)) it IS a pad's frontage, so
    # holding its pad-bordered run at a distant stage-1 level drags the pad
    # that levels FROM it — MEASURED HECA arm (sw1018 capture): ``route3``
    # held beside ``building12`` sank 2.8 m (95.6 -> 92.8, DEM 103.6) and
    # the pad and lot ``pav57`` followed it; its bare and pad-bordered runs
    # keep their own §37 (6) targets.
    rib_v = {v for f in pm.faces.values()
             if f.role in roads and is_osm_ribbon_ref(f.ref)
             for cyc in (f.ring, *f.holes) for v in pm.ring_vertices(cyc)}
    # #786: a DSF page / 1206 corridor that runs BESIDE a ribbon of its own
    # route is that road's other carriageway — one road, one profile (the
    # #291 intent for this very pair), so it is not ``own``
    beside = _beside_ribbon(pm, roads, decks, frame,
                            [v for v in vs if v not in rib_v])
    out["own"] = {v: True for v in vs if v not in rib_v and v not in beside}
    rtree = STRtree(list(retaining)) if retaining else None
    out["below_wall"] = {}
    out["at_mouth"] = {}
    mouth_v, floors = _mouth_floors(pm, law, roads, decks)
    for v in vs:
        r, s_, _t_ = frame[v]
        out["station"][v] = (int(r), float(s_))
        if feet is None:
            continue
        fs = feet(pm.vertices[v].xy)
        if rtree is not None and any(
                feet.role_of.get(ref) in stage1
                and _across_retaining(pm, v, f_, retaining, rtree)
                for ref, f_ in fs.items()):
            # 15a (2): a road vertex with the airside PAVEMENT above it
            # across a retaining wall is BELOW the wall — it leaves the
            # terrace whole (no foot, no pad, no station: no straight run
            # links it to a bordered level beyond) and sits at its own
            # ground.  MEASURED KATL (NE I-285 mouth): keeping the next
            # pavement's foot put the road in the cut on the taxiway deck's
            # level (293.7 -> 301.7 m), and a station kept it linked
            # straight between two decks (target 301.5 m over a 290 m floor)
            out["station"].pop(v, None)
            out["below_wall"][v] = True
            continue
        shared = touch.get(v, frozenset())
        if v in out["band_run"]:
            shared = shared | {out["band_run"][v]}
        lev = sorted(((d, ref, a, b, u) for ref, (d, a, b, u, _dir) in fs.items()
                      if feet.role_of.get(ref) in stage1 and ref in shared),
                     key=lambda t: (t[0], t[1]))
        if lev and v in mouth_v and _nearer_floor(pm, v, lev[0][0], floors):
            # 06c (5), #1939: at the mouth the road is on the floor's ramp,
            # never the pavement over the structure.  MEASURED ESSA
            # ``small_roads:-291#3`` 4.5 m from the floor, 13.2 m from
            # taxiway ``pav24#3`` (31.42 m) held its approach 4.8 m over lidar
            out["at_mouth"][v] = True
        if lev:
            d, ref, a, b, u = lev[0]
            out["foot"][v] = (a, b, u, ref)
            if feet.role_of.get(ref) in runway_fam:
                out["runway"][v] = True
            continue
        pad = sorted((d, ref) for ref, (d, *_x) in fs.items()
                     if feet.role_of.get(ref) in pads and ref in shared)
        if pad:
            out["level" if pad[0][1] in ups else "pad"][v] = pad[0][1]
    out["rim"] = _upper_rims(pm, ups, ribbon_v)
    # 18b: the band beside the road where it leaves its run comes down to it
    out["bank"] = ramp_banks(pm, law, out["band_run"], out["station"])
    out["shared"] = _shared_stations(pm, _shared_refs(pm, stage1), ribbon_v,
                                     frame, set(vs))
    return out


def _shared_stations(pm: PlanarMap, on_pavement: _t.Mapping[int, frozenset[str]],
                     road_v: _t.AbstractSet[int],
                     frame: _t.Mapping[int, tuple[int, float, float]],
                     owned: _t.AbstractSet[int]) -> dict[int, tuple[int, float]]:
    """``{shared node: (route, s)}`` -- every road vertex a stage-1
    pavement's ring carries (the CONTACT, airside-owned, so never one of
    the terrace's own vertices) on a route of the frame: where the road
    takes the pavement's level and leaves it at its own grade (owner
    2026-11-17T16:38Z, #2122; ``constraints/road_ramp.terrace_profile``'s
    ``shared``)."""
    return {v: (int(frame[v][0]), float(frame[v][1])) for v in road_v
            if v in on_pavement and v in frame and v not in owned}


def _shared_refs(pm: PlanarMap, roles: _t.AbstractSet[str]
                 ) -> dict[int, frozenset[str]]:
    """``{vertex: refs}`` -- the pavements of ``roles`` (refs normalised as
    :func:`_feet_index` names them) whose rings carry the vertex: the NODES
    a road SHARES with a pavement, where alone it takes that pavement's
    level (owner 2026-11-17T16:38Z, #2122; 17d (1): never laterally)."""
    out: dict[int, set[str]] = {}
    for f in pm.faces.values():
        if f.role in roles:
            ref = f.ref.split("+")[0]
            for cyc in (f.ring, *f.holes):
                for v in pm.ring_vertices(cyc):
                    out.setdefault(v, set()).add(ref)
    return {v: frozenset(r) for v, r in out.items()}


def _upper_levels(pm: PlanarMap) -> frozenset[str]:
    """The refs of the UPPER PADS' levels (``planar/group_up``, #2068)."""
    from ..model.registries import GROUP_UP
    lands = getattr(getattr(pm, "registries", None), "landings", None) or {}
    return frozenset(r for r, rec in lands.items() if rec.get("witness") == GROUP_UP)


def _upper_rims(pm: PlanarMap, ups: _t.AbstractSet[str],
                road_v: _t.AbstractSet[int]) -> dict[int, str]:
    """``{road vertex on an upper pad's level: the level's ref}`` — the
    level's RIM, held by the level's landing rows alone (spec 2068 A1
    (2) (b))."""
    out: dict[int, str] = {}
    for f in pm.faces.values():
        if str(f.ref) in ups:
            for cyc in (f.ring, *f.holes):
                for v in pm.ring_vertices(cyc):
                    if v in road_v:
                        out.setdefault(v, str(f.ref))
    return out


def _walled_shape_pages(pm: PlanarMap, roads: _t.AbstractSet[str], feet,
                        stage1: _t.AbstractSet[str], walls: _t.Sequence,
                        wtree) -> set[int]:
    """#1071: the own vertices (:func:`_shape_only_vertices`) of every page
    that is a road only by its SHAPE and FRONTS A WALL — one of its vertices
    has its nearest stage-1 pavement foot across a wall-class piece
    (10-03c: the wall is the step).  A by-shape page at no wall is not
    here: it stays in the road terrace."""
    if feet is None or wtree is None:
        return set()
    own = _shape_only_vertices(pm, roads)
    out: set[int] = set()
    for f in pm.faces.values():
        if f.role not in roads or not f.road_by_proportions:
            continue
        page = {v for cyc in (f.ring, *f.holes)
                for v in pm.ring_vertices(cyc)} & own
        if page and any(_foot_across_wall(pm, v, feet, stage1, walls, wtree)
                        for v in page):
            out |= page
    return out


def _foot_across_wall(pm: PlanarMap, v: int, feet, stage1, walls, wtree) -> bool:
    """The way from ``v`` to its nearest stage-1 pavement foot crosses a
    wall-class piece."""
    lev = sorted((d, ref, a, b, u)
                 for ref, (d, a, b, u, _dir) in feet(pm.vertices[v].xy).items()
                 if feet.role_of.get(ref) in stage1)
    if not lev:
        return False
    _d, _ref, a, b, u = lev[0]
    return _way_crosses(pm, v, a, b, u, walls, wtree)


def _shape_only_vertices(pm: PlanarMap, roads: _t.AbstractSet[str]) -> set[int]:
    """#1071: the road vertices every road face of which is a road by its
    SHAPE alone (§110 ``Face.road_by_proportions``) — a page's own
    vertices, never one it shares with a road by evidence."""
    shape_v: set[int] = set()
    other_v: set[int] = set()
    for f in pm.faces.values():
        if f.role not in roads:
            continue
        into = shape_v if f.road_by_proportions else other_v
        into.update(v for cyc in (f.ring, *f.holes) for v in pm.ring_vertices(cyc))
    return shape_v - other_v


def _beside_ribbon(pm: PlanarMap, roads: _t.AbstractSet[str],
                   decks: _t.AbstractSet[str],
                   frame: _t.Mapping[int, tuple[int, float, float]],
                   cands: _t.Iterable[int]) -> set[int]:
    """Issue #786: the non-ribbon road vertices (``cands``) whose route
    station a RIBBON EDGE of the same route spans — the ribbon's pavement
    stands beside them in one cross-section, so they are one road with it.
    A page that only continues a ribbon end to end is spanned by no ribbon
    edge and stays ``own`` (owner RULINGS 2026-10-03l).

    MEASURED (HECA 30.133878, 31.412821): DSF page ``dsf:objpav405`` and
    ribbon ``small_roads:-4043`` are one route side by side; the ribbon took
    apron ``objpav115``'s level (75.46 m) by 10-03b, the page left the
    terrace by 10-03l and kept its DEM target (77.1 m): ``mid_edge_step``
    rows of 0.55-1.37 m along the seam of one road."""
    import bisect

    spans: dict[int, list[tuple[float, float]]] = {}
    for f in pm.faces.values():
        if f.role not in roads or f.ref in decks or not is_osm_ribbon_ref(f.ref):
            continue
        for cyc in (f.ring, *f.holes):
            ring = list(pm.ring_vertices(cyc))
            for a, b in zip(ring, ring[1:] + ring[:1], strict=True):
                if a in frame and b in frame and frame[a][0] == frame[b][0]:
                    sa, sb = float(frame[a][1]), float(frame[b][1])
                    spans.setdefault(int(frame[a][0]), []).append((min(sa, sb), max(sa, sb)))
    merged: dict[int, tuple[list[float], list[float]]] = {}
    for r, lst in spans.items():
        lo: list[float] = []
        hi: list[float] = []
        for a, b in sorted(lst):
            if lo and a <= hi[-1]:
                hi[-1] = max(hi[-1], b)
            else:
                lo.append(a)
                hi.append(b)
        merged[r] = (lo, hi)
    out: set[int] = set()
    for v in cands:
        if v not in frame or int(frame[v][0]) not in merged:
            continue
        lo, hi = merged[int(frame[v][0])]
        s_ = float(frame[v][1])
        i = bisect.bisect_right(lo, s_) - 1
        if i >= 0 and s_ <= hi[i]:
            out.add(v)
    return out


def _mouth_floors(pm: PlanarMap, law: Law, roads: _t.AbstractSet[str],
                  decks: _t.AbstractSet[str]) -> tuple[set[int], tuple]:
    """The vertices of every road piece (decks out) that shares a vertex
    with a structure FLOOR -- a face of a structure role that carries a
    value (a tunnel, door or garage ramp; never a wall) -- and the floors'
    ``(polygons, STRtree)`` (:func:`road_terrace`'s ``at_mouth``)."""
    from shapely.geometry import Polygon
    from shapely.strtree import STRtree

    from ..law.tables import is_structure_role, is_value_role
    floor_roles = {r for r in law.tables.precedence.roles
                   if is_structure_role(law, r) and is_value_role(law, r)}
    floor_v: set[int] = set()
    polys = []
    for f in pm.faces.values():
        if f.role in floor_roles:
            ring = pm.ring_vertices(f.ring)
            floor_v.update(ring)
            if len(ring) >= 3:
                g = Polygon([pm.vertices[v].xy for v in ring])
                polys.append(g if g.is_valid else g.buffer(0.0))
    out: set[int] = set()
    if not floor_v:
        return out, ((), None)
    for f in pm.faces.values():
        if f.role in roads and f.ref not in decks:
            vs = {v for cyc in (f.ring, *f.holes) for v in pm.ring_vertices(cyc)}
            if vs & floor_v:
                out |= vs
    return out, (polys, STRtree(polys) if polys else None)


def _nearer_floor(pm: PlanarMap, v: int, d: float, floors: tuple) -> bool:
    """A structure floor of ``floors`` stands within ``d`` of vertex ``v``."""
    from shapely.geometry import Point
    polys, tree = floors
    if tree is None:
        return False
    p = Point(pm.vertices[v].xy)
    return any(polys[int(j)].distance(p) < d
               for j in tree.query(p, predicate="dwithin", distance=d))


def _across_retaining(pm: PlanarMap, v: int, foot: tuple,
                      retaining: _t.Sequence, rtree) -> bool:
    """Owner RULINGS 2026-10-15a (2): the way from road vertex ``v`` to its
    pavement foot ``(d, a, b, u, dir)`` (the nearest point of edge a-b)
    crosses — or starts inside — a wall that retains its own height."""
    _d, a, b, u, _dir = foot
    return _way_crosses(pm, v, a, b, u, retaining, rtree)


def _way_crosses(pm: PlanarMap, v: int, a: int, b: int, u: float,
                 retaining: _t.Sequence, rtree) -> bool:
    """The way from vertex ``v`` to the point ``u`` along edge a-b touches
    one of the ``retaining`` walls (within the identity grid's half
    metre: a vertex ON the wall's line stands in it)."""
    from shapely.geometry import LineString
    (ax, ay), (bx, by) = pm.vertices[a].xy, pm.vertices[b].xy
    p = pm.vertices[v].xy
    q = (ax + (bx - ax) * u, ay + (by - ay) * u)
    if exact.dist(p, q) < 1e-9:
        q = (p[0] + 1e-6, p[1])
    seg = LineString([p, q]).buffer(0.5)
    return any(retaining[int(j)].intersects(seg)
               for j in rtree.query(seg, predicate="intersects"))


class WallPiece(_t.NamedTuple):
    """One footprint piece of a wall-class pack component (frame xy);
    ``retains`` — the component retains its own height
    (``airport/wall_class``, owner RULINGS 2026-10-15a (2))."""

    poly: _t.Any
    height_m: float
    label: str          # ``<resource>#comp<N>``
    retains: bool = False
    #: a walled tunnel MOUTH's piece (:func:`mouth_wall_pieces`): its outline
    #: bounds the open cut too, so it declares only the step it carries
    mouth: bool = False
    #: the UPPER face's line of a wall that retains its height
    #: (``airport/wall_sides``, #1633 round 3), ``None`` where not read
    upper_face: _t.Any = None
    #: the wall's top as it sits along its upper face, absolute
    #: (``WallSides.top_profile``, #1661)
    top_profile: tuple | None = None
    #: the LOWER face's line and the wall's foot along it
    #: (``WallSides.lower_face`` / ``foot_profile``, #1662)
    lower_face: _t.Any = None
    foot_profile: tuple | None = None
    #: the band beside the LOWER face (``WallSides.lower``) and what
    #: witnessed the low side's ground (``WallComponent.low_side_source``,
    #: #1952): a lot touching that band of a ``"sheets"`` wall takes its foot
    lower_band: _t.Any = None
    low_side: str = ""
    #: #2099 F2 P4b: the placement id and, for a wall the entrance re-read
    #: seats, that zero (``WallComponent.reseated``; ``None`` otherwise)
    placement: str = ""
    reseat_z: float | None = None
    #: 2120-W3 F1: a retaining block's fill drop under its upper face
    #: (``WallSides.fill_drop_m``), ``None`` for every other wall
    fill_drop_m: float | None = None


def wall_pieces(airport: Airport | None, cfg=None) -> tuple[WallPiece, ...]:
    """The WALL-CLASS pack pieces — the one classifier,
    :func:`airport.wall_class.wall_class_components` (fences excluded by
    name, 29h) — less every piece SHORTER THAN ITS OWN HEIGHT (#291: a post,
    a pier or a stub is not a wall a terrace runs along; HECA's witness
    carried 9 sub-metre records).  Empty with no partition.

    ``cfg`` is ``classify/rules.toml``'s ``[service]`` record, supplied BY
    THE CALLER: ``airport`` may not read ``classify``
    (``test_model.py::test_dependency_direction``), and the ruleset table
    is bound to ``classify/rules.toml`` beside its loader.  Empty without
    it — no thresholds, no wall class."""
    if airport is None or getattr(airport, "partition", None) is None \
            or cfg is None:
        return ()
    from .wall_class import wall_class_components
    sides = tuple(getattr(airport, "retaining_walls", ()) or ())
    out = []
    for c in wall_class_components(airport, cfg):
        # 2026-11-09a (14): a retaining wall's height is the height it
        # retains, never its solid height (its footing is below ground)
        h = float(c.retained_m if c.retains and c.retained_m > 0.0 else c.height_m)
        for g in c.pieces:
            if _piece_length(g) >= h:
                side = next((w for w in sides if w.poly.equals(g)), None)
                out.append(WallPiece(g, h, f"{c.resource}#comp{c.comp}",
                                     bool(c.retains), False,
                                     getattr(side, "upper_face", None),
                                     getattr(side, "top_profile", None),
                                     getattr(side, "lower_face", None),
                                     getattr(side, "foot_profile", None),
                                     getattr(side, "lower", None),
                                     str(getattr(c, "low_side_source", "") or ""),
                                     str(getattr(c.member, "id", "") or ""),
                                     c.seat_z if getattr(c, "reseated", False) else None,
                                     getattr(side, "fill_drop_m", None)))
    return tuple(out)


def mouth_wall_pieces(pm: PlanarMap) -> tuple[WallPiece, ...]:
    """THE WALLED MOUTH EDGES as wall pieces (owner RULINGS 2026-10-15a
    (1)/(2), #714): the covered-ground deck's edge where a pack portal's
    walls bound it (``PlanarMap.mouth_walls``, derived once in
    ``planar/covered_ground``) — a wall that retains its height, the
    portal's own depth tall: the road past the mouth runs at its own floor
    and the step across the edge is declared."""
    from shapely.geometry import Polygon as _Poly
    out = []
    for ring, depth, path in getattr(pm, "mouth_walls", ()) or ():
        g = _Poly(ring)
        g = g if g.is_valid else g.buffer(0.0)
        if not g.is_empty and g.geom_type == "Polygon":
            out.append(WallPiece(g, float(depth), f"{path}#mouth", True, True))
    return tuple(out)


def _piece_length(g) -> float:
    """A thin piece's length along its own course: half its outline less
    its width (``2·area / perimeter``) — a bent wall is as long as it runs,
    not as its rectangle."""
    if g.length <= 0.0:
        return 0.0
    return g.length / 2.0 - 2.0 * g.area / g.length


def wall_midline(g) -> list[tuple[float, float]]:
    """The wall LINE of a thin piece: the midline of its minimum rotated
    rectangle along the long axis (the witness's own reading)."""
    cs = list(rotated_rectangle(g).exterior.coords)
    if len(cs) < 5:
        return []
    e = sorted(((cs[i], cs[i + 1]) for i in range(4)), key=lambda ab: -exact.dist(*ab))
    (a0, a1), (b0, b1) = e[0], e[1]
    return [((a0[0] + b1[0]) / 2, (a0[1] + b1[1]) / 2),
            ((a1[0] + b0[0]) / 2, (a1[1] + b0[1]) / 2)]


def _is_lot_page(face, lot_roles: frozenset, roads: frozenset) -> bool:
    """A LOT at a wall's foot (10-03c): a groundside lot / pavement page —
    or a page that became a road only by its SHAPE (§110
    ``road_by_proportions``; owner 2026-10-20, #1071: HECA ``dsf:objpav2``
    at ``metal_strip_2.obj`` comp 12 still counts as the lot).  A #2114 CAR
    LOT never is (spec 2112-2114-R2 census row 12): it is solved alone in
    the last stage against the wall's levels as constants, its one relation
    to them its own follow row (``constraints/car_lot_follow``).  MEASURED
    (KBNA replay): read as one, it declared a 160 m wall terrace at
    ``KBNA_Terminal-part3.obj`` comp 30 the map without it does not carry."""
    if is_car_lot_ref(getattr(face, "ref", "")):
        return False
    if face.role in lot_roles:
        return True
    return (face.role in roads and face.side == "groundside"
            and bool(getattr(face, "road_by_proportions", False)))


def _pad_roles(law: Law) -> frozenset[str]:
    """The roles of a PAD (an airside contact outside §20b's stage 1)."""
    from ..law.tables import airside_stage_roles
    stage1 = airside_stage_roles(law)
    return frozenset(r for r in contact_roles(law)
                     if role_side(law, r) == "airside" and r not in stage1)


def _lot_roles(law: Law) -> frozenset[str]:
    """The roles of a LOT (10-03c): groundside value roles, no road, no
    structure."""
    roads = _road_roles(law)
    return frozenset(r for r in law.tables.precedence.roles
                     if r not in roads and role_side(law, r) == "groundside"
                     and is_value_role(law, r) and not is_structure_role(law, r))


def _foot_vertices(pm: PlanarMap, law: Law, walls: _t.Sequence[WallPiece]
                   ) -> dict[int, float]:
    """``airport/foot_lot.foot_vertices`` over every lot page of ``pm``
    (:func:`_is_lot_page`) -- for the road that leaves a foot lot
    (:func:`road_ramp_targets` ``foot``)."""
    from shapely.geometry import Polygon as _Poly
    lot_roles, roads = _lot_roles(law), _road_roles(law)
    lot_f: dict[int, _t.Any] = {}
    for fid, f in pm.faces.items():
        ring = list(pm.ring_vertices(f.ring))
        if _is_lot_page(f, lot_roles, roads) and len(ring) >= 3:
            g = _Poly([pm.vertices[v].xy for v in ring])
            lot_f[fid] = g if g.is_valid else g.buffer(0.0)
    return foot_vertices(pm, lot_f, walls, _pad_roles(law)) if lot_f else {}


def wall_terraces(pm: PlanarMap, law: Law, walls: _t.Sequence[WallPiece],
                  terr: _t.Mapping[str, _t.Mapping], reach: float
                  ) -> dict[int, dict[str, _t.Any]]:
    """OWNER RULINGS 2026-10-03c (issue #291, HECA cargo area 30.1132604,
    31.4052094): A PLACED WALL BETWEEN THE AIRSIDE LEVEL AND A LOWER LOT IS
    A DECLARED TERRACE — geometry only, pre-solve.

    A wall piece (:func:`wall_pieces`) qualifies when, within ``reach``
    (``[service] retaining_wall_reach_m``, the §47 reader's "along") of its
    footprint, an AIRSIDE-LEVEL vertex — a road vertex the terrace BORDERS
    (``terr['foot']``) or a §20b stage-1 pavement vertex — and a LOT vertex
    (a groundside lot / pavement page, not a road, not a pad) stand ACROSS
    it (the segment to the nearest one of the other kind crosses the
    piece).  Per qualifying piece ``{line, height_m, label, upper, lower,
    lots, pairs}``:

    * ``line`` — the piece's own OUTLINE (a pack wall bends: the declared
      joint and the release read the footprint, never a chord of it);
    * ``upper`` / ``lower`` — the airside-level and lot vertices across the
      wall from each other (the step the publication declares and measures;
      ``constraints/road_ramp.wall_release`` withdraws the pair rows
      between the two sides);
    * ``pairs`` — ``(lot vertex, pad vertex)``: every ``lower`` vertex with
      the nearest ring vertex of ITS building (the nearest pad within two
      reaches) — the lot→pad coupling, one one-way stage-2 row each
      (``constraints/road_ramp.wall_terrace_rows``): the lot at the wall's
      foot is at its building's level, the wall is the step.

    OWNER RULINGS 2026-10-15a (2) (#715, KATL ``muro_concreto5``): at a
    wall that RETAINS ITS OWN HEIGHT (``WallPiece.retains``; a walled
    tunnel mouth, :func:`mouth_wall_pieces`, is one) the LOWER side is a
    road's too, a road vertex inside the wall is below it, and no lot is
    needed: the roads below sit at the lower ground, released from the
    upper level (the road terrace no longer borders them across the wall —
    :func:`road_terrace`'s ``retaining`` — and ``wall_release`` withdraws
    their rows across the line; the bending skips it, ``solve/wall_cut``).

    MEASURED (lane roadterrace100, sw1018): apron ``objpav433`` 103.88 m
    (the wall top), lot ``objpav394`` 100.67 m at the wall foot,
    ``building8`` 100.62 m; ``concrete_3.obj`` comp 37 3.19 m tall — the
    apron minus the lot is the wall height within 0.02 m."""
    out: dict[int, dict[str, _t.Any]] = {}
    if not walls:
        return out
    from shapely.geometry import LineString, Point
    from shapely.geometry import Polygon as _Poly
    from shapely.strtree import STRtree

    from ..law.tables import airside_stage_roles
    stage1 = airside_stage_roles(law)
    roads = _road_roles(law)
    pad_roles = _pad_roles(law)
    lot_roles = _lot_roles(law)
    lane = float(law.tables.emit.road_profile.lane_width_m)
    foot = terr.get("foot") or {}
    # every vertex with a side to stand on
    up_v: set[int] = set(foot)
    lot_f: dict[int, _t.Any] = {}
    pad_f: dict[int, _t.Any] = {}
    for fid, f in pm.faces.items():
        ring = list(pm.ring_vertices(f.ring))
        if f.role in stage1:
            up_v.update(ring)
        elif _is_lot_page(f, lot_roles, roads) and len(ring) >= 3:
            g = _Poly([pm.vertices[v].xy for v in ring])
            lot_f[fid] = g if g.is_valid else g.buffer(0.0)
        elif f.role in pad_roles and len(ring) >= 3:
            g = _Poly([pm.vertices[v].xy for v in ring])
            pad_f[fid] = g if g.is_valid else g.buffer(0.0)
    if not up_v or not (lot_f or pad_f or any(w.retains for w in walls)):
        return out
    ids = sorted(pm.vertices)
    vtree = STRtree([Point(pm.vertices[v].xy) for v in ids])
    lot_ids, pad_ids = list(lot_f), list(pad_f)
    ltree = STRtree([lot_f[i] for i in lot_ids]) if lot_ids else None
    ptree = STRtree([pad_f[i] for i in pad_ids]) if pad_ids else None
    air_or_pad = up_v | {v for i in pad_ids for v in pm.ring_vertices(pm.faces[i].ring)}
    all_foot: dict[int, float] = {}
    for w in walls:
        all_foot.update(lots_at_foot(w, lot_f))
    # a vertex a pad also carries is the pad's: the lot steps down from it
    # (owner RULINGS 2026-11-10a (2), the kerb ``planar/foot_kerb``)
    at_foot = {v for i in all_foot for v in _face_vertices(pm, i)}
    pad_v = at_foot - foot_vertices(pm, lot_f, walls, pad_roles).keys()
    wall_polys = [w.poly for w in walls]
    wall_tree = STRtree(wall_polys)
    for k, w in enumerate(walls):
        # THE WALL IS ITS OWN FOOTPRINT, never a chord of it: a pack wall
        # bends (HECA ``metal_strip_2.obj`` comp 117: one 262 m piece fills
        # 1.9 % of its minimum rotated rectangle), so "across the wall" is
        # "the segment crosses the piece" and the declared line is the
        # piece's own outline
        ring = list(w.poly.exterior.coords)
        if len(ring) < 4:
            continue
        zone = w.poly.buffer(reach)
        near = [ids[int(j)] for j in vtree.query(zone, predicate="intersects")]
        # a vertex INSIDE the wall stands on neither side — except, at a wall
        # that retains its height, a ROAD vertex no airside face shares: it
        # is below (15a (2); a portal's open cut, a road under the wall)
        near = [v for v in near if not w.poly.contains(Point(pm.vertices[v].xy))
                or (w.retains and v not in air_or_pad and any(
                    pm.faces[g_].role in roads for g_ in pm.vertices[v].incident_faces))]
        upper_all = [v for v in near if v in up_v]
        lots = sorted({lot_ids[int(j)] for j in ltree.query(zone, predicate="intersects")}
                      if ltree is not None else set())
        # #1139: a PACK wall that retains its height is a declared step
        # whether or not a road, a lot or a pavement stands within reach of
        # it (KATL ``muro_ladrillo``: the taxiway's adjacent ground above,
        # the tower's pad below) — its record may carry empty sides; the
        # adjacent ground reads its line (``constraints/wall_zone``)
        bare = w.retains and not w.mouth
        if (not upper_all or not (lots or w.retains)) and not bare:
            continue
        lot_set = set(lots)

        def _low(v: int) -> bool:
            # a lot vertex (10-03c); at a wall that RETAINS ITS OWN HEIGHT
            # a road vertex too (15a (2): "roads and lots below sit at the
            # lower ground, released from the upper level") — a road the
            # terrace still borders is in ``up_v`` and never here
            inc = pm.vertices[v].incident_faces
            on_road = any(pm.faces[g_].role in roads
                          and not pm.faces[g_].road_by_proportions for g_ in inc)
            if w.retains and on_road:
                return True
            return not on_road and any(g_ in lot_set for g_ in inc)
        low_all = [v for v in near if v not in air_or_pad and _low(v)]
        if not low_all and not bare:
            continue

        def across(a: int, b: int) -> bool:
            return LineString([pm.vertices[a].xy, pm.vertices[b].xy]).intersects(w.poly)

        def nearest(v: int, pool: list[int]) -> int:
            x, y = pm.vertices[v].xy
            return min(pool, key=lambda q: (exact.hypot(pm.vertices[q].xy[0] - x,
                                                       pm.vertices[q].xy[1] - y), q))
        # the LOWER side: lot vertices whose nearest airside-level vertex is
        # across the wall; the UPPER side: airside-level vertices whose
        # nearest lot vertex is across it (the wall stands BETWEEN them)
        lower = [v for v in low_all if across(v, nearest(v, upper_all))] \
            if upper_all else []
        upper = [v for v in upper_all if across(v, nearest(v, low_all))] \
            if low_all else []
        if (not lower or not upper) and not bare:
            continue
        # THE LOT AT THE WALL'S FOOT (10-03c: "graded flat to the
        # building's level at the wall's foot"): every lower lot vertex
        # takes the level of ITS building — the nearest pad within two
        # reaches of it.  Never the whole lot page: MEASURED HECA arm
        # (sw1018 capture) — lot ``dsf:objpav394`` is one 264-vertex page
        # over 8 m of relief (95.6-104.0 m), and coupling all of it to
        # ``building15`` (99.04 m) left it at 96.3-103.6 m, flat nowhere
        # #1952 (R5): a lot at the foot of a wall whose low side the pack's
        # sheets name is flat at that foot, never at a building's level
        # (its vertices stay LOWER: the rows across the wall are released)
        # A FOOT LOT IS AT THE FOOT FOR EVERY WALL (2026-11-10a (2)): no
        # other wall's lot->pad pair lifts it to a building's level (MEASURED
        # KMCI: ``dsf:objpav405``, at ``wallslat.obj``'s foot too, followed
        # ``building26/b1`` to 304.86 m over a 299.82 m foot)
        foot_lots = lots_at_foot(w, {i: lot_f[i] for i in lots})
        lots = [i for i in lots if i not in all_foot]
        pairs: list[tuple[int, int]] = []
        for lv in lower:
            if lv in at_foot or _on_road(pm, lv, roads):
                continue          # 2120-WF2 W1: a LOT vertex pairs, never a road's
            p = Point(pm.vertices[lv].xy)
            cand = ([pad_ids[int(j)] for j in ptree.query(p, predicate="dwithin",
                                                          distance=2.0 * reach)]
                    if ptree is not None else [])
            pv = _same_side_pad(pm, lv, sorted(cand, key=lambda i: (pad_f[i].distance(p), i)),
                                pad_f, w, wall_tree, wall_polys)
            if pv is not None:
                pairs.append((lv, pv))
        out[k] = {"line": [tuple(c) for c in ring], "height_m": w.height_m,
                  "label": w.label, "retains": bool(w.retains),
                  "mouth": bool(w.mouth),
                  "upper_face": (None if getattr(w, "upper_face", None) is None
                                 else [tuple(c) for c in w.upper_face.coords]),
                  "top_profile": (None if getattr(w, "top_profile", None) is None
                                  else [tuple(t) for t in w.top_profile]),
                  "lower_face": (None if getattr(w, "lower_face", None) is None
                                 else [tuple(c) for c in w.lower_face.coords]),
                  "foot_profile": (None if getattr(w, "foot_profile", None) is None
                                   else [tuple(t) for t in w.foot_profile]),
                  "upper": upper, "lower": lower,
                  "low_side": str(getattr(w, "low_side", "") or ""),
                  "placement": str(getattr(w, "placement", "") or ""),
                  "reseat_z": getattr(w, "reseat_z", None),
                  "fill_drop_m": getattr(w, "fill_drop_m", None),
                  "lower_band": [[tuple(c) for c in part.exterior.coords]
                                 for part in nonempty_polygon_parts(w.lower_band)]
                  if getattr(w, "lower_band", None) is not None else None,
                  "lots": lots, "pairs": pairs,
                  "foot_lots": {v: z for i, z in sorted(foot_lots.items())
                                for v in _face_vertices(pm, i) if v not in pad_v}}
    return out


def _on_road(pm: PlanarMap, v: int, roads: frozenset) -> bool:
    """A vertex a mapped road's face carries (a road by its shape alone,
    ``road_by_proportions``, is the lot's page: :func:`_is_lot_page`)."""
    return any(pm.faces[g].role in roads and not pm.faces[g].road_by_proportions
               for g in pm.vertices[v].incident_faces)


def _same_side_pad(pm: PlanarMap, lv: int, cand: _t.Sequence[int], pad_f: _t.Mapping,
                   w: WallPiece, wall_tree, wall_polys: _t.Sequence) -> "int | None":
    """THE LOT'S OWN BUILDING (10-03c as 2120-WF2 W1 reads it): the ring
    vertex, nearest the lot vertex ``lv``, of the nearest pad face of
    ``cand`` (nearest first) on the lot's SIDE -- the segment between them
    crosses no wall -- that is no riser strip or collar (a level's storey
    or bank, never a building: KATL katl125's road stood 5 m over its
    ground, held by a terminal landing's collar) and no UPPER pad (nearer
    the wall's upper face than its lower).  ``None`` where none is."""
    from shapely.geometry import LineString

    from ..model.planar import COLLAR_SUFFIX, STRIP_SUFFIX
    x, y = pm.vertices[lv].xy
    for i in cand:
        ref = str(pm.faces[i].ref)
        if ref.endswith(STRIP_SUFFIX) or ref.endswith(COLLAR_SUFFIX):
            continue
        g = pad_f[i]
        if (w.upper_face is not None and w.lower_face is not None
                and g.distance(w.upper_face) < g.distance(w.lower_face)):
            continue
        ring = list(dict.fromkeys(pm.ring_vertices(pm.faces[i].ring)))
        pv = min(ring, key=lambda q: (exact.hypot(pm.vertices[q].xy[0] - x,
                                                 pm.vertices[q].xy[1] - y), q))
        seg = LineString([(x, y), pm.vertices[pv].xy])
        # ACROSS a wall is through its interior: a lot vertex on its foot's
        # outline touches it and stays on its own side
        if any(wall_polys[int(j)].relate_pattern(seg, "T********")
               for j in wall_tree.query(seg)):
            continue
        return pv
    return None


def _face_vertices(pm: PlanarMap, fid: int) -> list[int]:
    """A face's ring and hole vertices."""
    f = pm.faces[fid]
    return list(dict.fromkeys([*pm.ring_vertices(f.ring),
                               *(v for h in getattr(f, "holes", ()) or ()
                                 for v in pm.ring_vertices(h))]))


def gate_merged(spans: _t.Sequence[tuple[float, float, float]],
                cap: float | None) -> list[tuple[float, float, float]]:
    """OWNER RULINGS 2026-10-04p (A, issue #8): A GAP BETWEEN TWO WALL-
    WITNESS SPANS OF ONE ROUTE NO LONGER THAN ``2·h / cap`` IS A GATE — the
    terrace runs through it.  ``spans`` are ``(lo, hi, wall height)`` along
    one route; ``h`` is the LOWER of the two walls and ``cap`` the road's
    own longitudinal cap, so the bound is the there-and-back ramp the road
    would need to leave the wall top and return to it: a shorter gap is an
    opening in one wall, not two terraces.  No cap, no merge.

    MEASURED (HECA capture at 28500ecf): ``route3`` beside apron
    ``dsf:objpav433`` runs along ``metal_strip_2.obj`` in three spans; the
    57.4 m gate at s 294-351 dropped the terrace and the road dipped 3.08 m
    under the apron it shares a kerb with."""
    out: list[tuple[float, float, float]] = []
    for lo, hi, h in sorted(spans):
        if out and cap and lo - out[-1][1] <= 2.0 * min(out[-1][2], h) / cap:
            p = out[-1]
            out[-1] = (p[0], max(p[1], hi), min(p[2], h))
        else:
            out.append((lo, hi, h))
    return out


def wall_keyed(terr: _t.Mapping[str, _t.Mapping],
               cap: float | None = None) -> tuple[dict, int]:
    """OWNER RULINGS 2026-10-03l (#315 / #316, amends 10-03g): A NON-RIBBON
    ROAD (DSF road page, 1206 corridor, apt.dat pavement classed road —
    ``terr['own']``) JOINS THE TERRACE ONLY ALONG A PLACED-WALL WITNESS
    (10-03c, ``terr['wall']`` = :func:`wall_terraces`), never by adjacency.
    Kept: an ``own`` vertex whose route station lies within the span of one
    wall's ``upper`` road vertices on that route (both kerbs of the run the
    wall stands along).  Every other ``own`` vertex LEAVES the terrace — no
    foot, no pad, no station (so no linked straight run), no kerb, no meet —
    and keeps its own §37 (6) target.  A ribbon is untouched (10-03b).

    OWNER RULINGS 2026-10-04p (A, issue #8), both HERE at the one trim:
    (1) the spans of one route are joined across a GATE
    (:func:`gate_merged`, ``cap`` = the road's longitudinal cap); (2)
    INSIDE A KEYED SPAN THE ROAD LEADS — a kept ``own`` vertex carries no
    ``meet`` (the anchor at its own DEM target where a lot stands within a
    lane width but its wall does not): the lot meets the road, never the
    road the lot.  MEASURED (HECA, same capture): eight such anchors held
    ``route3`` 1.23 m under apron ``dsf:objpav433`` on average.

    MEASURED (CYXY capture at a43fc86a): DSF page ``dsf:pol120`` stood
    703.06 m beside apron ``dsf:pol130`` over a DEM of 700.38 (a real 2.7 m
    bank between them), and ``pav29#2`` ran 489 m straight between ``pav16``
    and ``pav21`` up to 3.57 m under its ground.  Returns the terrace and
    the count of vertices that left it."""
    own = terr.get("own") or {}
    station = terr.get("station") or {}
    if not own:
        return dict(terr), 0
    spans: dict[int, list[tuple[float, float, float]]] = {}
    for rec in (terr.get("wall") or {}).values():
        by_route: dict[int, list[float]] = {}
        for v in rec.get("upper", ()):
            if v in own and v in station:
                r, s_ = station[v]
                by_route.setdefault(int(r), []).append(float(s_))
        for r, ss in by_route.items():
            spans.setdefault(r, []).append(
                (min(ss), max(ss), float(rec.get("height_m", 0.0))))
    spans = {r: gate_merged(lst, cap) for r, lst in spans.items()}

    def left(v: int) -> bool:
        if v not in own:
            return False
        if v not in station:
            return True
        r, s_ = station[v]
        return not any(lo - 1e-9 <= float(s_) <= hi + 1e-9
                       for lo, hi, _h in spans.get(int(r), ()))
    gone = {v for v in own if left(v)}
    out = dict(terr)
    for key in ("foot", "pad", "station", "kerb", "meet", "walled", "runway"):
        out[key] = {v: x for v, x in (terr.get(key) or {}).items()
                    if v not in gone}
    out["meet"] = _road_leads(out["meet"], own)
    return out, len(gone)


def _road_leads(meet: _t.Mapping[int, _t.Any],
                own: _t.Mapping[int, _t.Any]) -> dict[int, _t.Any]:
    """04p (A) (2): the meets less every ``own`` vertex — called on the
    TRIMMED terrace, where the only ``own`` vertices left are the keyed
    ones."""
    return {v: x for v, x in meet.items() if v not in own}


def _ramp_groups(pm: PlanarMap, airport: Airport, deck_ramp: _t.Mapping[int, tuple],
                 seed_stack: _t.Mapping[int, str]) -> dict[int, tuple[str, float]]:
    """#2090 B8 (census row 13): ``{vertex: (AGP group id, floor)}`` of every
    governed vertex on a ramp whose seed is a deck end of a stack riding an
    AGP group's datum (``DeckStack.datum_group``) — the stage-2 datum
    rewrite moves that vertex's target (``constraints/agp_level``)."""
    from ..model.agp_group import AGP_GROUP_PREFIX
    from ..model.deck_stack import live_stacks
    gid = {str(st.id): str(st.datum_group) for st in
           live_stacks(tuple(getattr(airport, "deck_stacks", ()) or ()), pm)
           if getattr(st, "datum_group", "")}
    # a plate's seed (part C) and a pad exit's (RULINGS 2026-12-11c) name
    # their group / block themselves
    from ..model.level_pads import PAD_SEED_PREFIX
    gid.update({s: s for s in set(seed_stack.values())
                if str(s).startswith((AGP_GROUP_PREFIX, PAD_SEED_PREFIX))})
    if not gid:
        return {}
    return {int(v): (gid[seed_stack[m]], float(fl)) for v, (m, fl) in deck_ramp.items()
            if seed_stack.get(m) in gid}


def _plate_ramp_under_deck(pm: PlanarMap, airport: Airport, deck_ramp, seed_stack,
                           targets) -> list[tuple[int, float]]:
    """#2090 C3c, a STOP: ``[(vertex, height over its floor)]`` of every
    vertex under a joined or riding deck's ring that a PLATE's ramp stands
    0.05 m or more over its floor at (the road under the bridge keeps its
    floor, owner Q1 (a))."""
    from ..geom.agp_plate import under_rings
    from ..model.agp_group import AGP_GROUP_PREFIX
    from ..model.agp_plate import riding_rings
    vs = [(v, pm.vertices[v].xy) for v, (m, _fl) in deck_ramp.items()
          if str(seed_stack.get(m, "")).startswith(AGP_GROUP_PREFIX)]
    if not vs:
        return []
    under = under_rings(vs, riding_rings(pm, airport))
    return sorted((int(v), round(float(targets[v]) - float(deck_ramp[v][1]), 3))
                  for v in under if v in targets
                  and float(targets[v]) - float(deck_ramp[v][1]) >= 0.05)


def _dominated_pad_seeds(pm: PlanarMap, law: Law, ends: _t.Mapping[int, tuple],
                         seed_stack: _t.Mapping[int, str]) -> set[int]:
    """RULINGS 2026-12-11c: the pad-exit seeds (``airport/pad_exits``) that
    stand under ANOTHER pad seed's design-grade cone over the road's own
    graph (:func:`road_descent.envelope`; over a pad under its ground, the
    mirror): two exit walks reached one road by routes of different length,
    the higher ramp passes over the lower seed, and a seed left there would
    read as a contact the ramp must come down to.  A road welded to the pad's
    rim (:func:`_welded_pad_levels`) leaves from there: its cone counts."""
    from ..model.level_pads import PAD_SEED_PREFIX
    pads = {v: float(z) for v, (z, _o) in ends.items()
            if str(seed_stack.get(v, "")).startswith(PAD_SEED_PREFIX)}
    if not pads:
        return set()
    pads = {**{v: z for v, (z, _pid) in _welded_pad_levels(pm).items()}, **pads}
    g = float(law.tables.emit.road_contact.ramp_grade)
    roads = _road_roles(law)
    adj = _graph(pm, {v for f in pm.faces.values() if f.role in roads
                      for v in pm.ring_vertices(f.ring)})
    floor = {v: float(pm.vertices[v].dem_z) for v in pads if pm.vertices[v].dem_z is not None}
    out: set[int] = set()
    for sgn in (1.0, -1.0):
        mine = {v: sgn * z for v, z in pads.items() if sgn * (z - floor.get(v, z)) >= 0.0}
        if mine:
            lab, _w, src = envelope(adj, mine, g)
            out |= {v for v in mine if src.get(v, v) != v and lab[v] > mine[v] + 1e-6}
    return out & ends.keys()


def _carried_seed(pm: PlanarMap, seed: _t.Mapping[int, tuple],
                  targets: _t.Collection[int],
                  paved: _t.Callable[[int], bool]) -> dict[int, tuple]:
    """``seed`` carried past its routes over the road's graph, the nearest
    contact on airside pavement (``paved``, stage 1's) first: ``{v: (a, b,
    u, s, True)}`` beside a route's own ``(a, b, u, s)``.  The level across
    a gap is no one route's: raised alone, the route stood off the road it
    joins (HECA ``small_roads:-18780``, 3.7 m in one 3 m step)."""
    own = {v: -float(q[3]) for v, q in seed.items() if paved(q[0]) and paved(q[1])}
    if not own:
        return dict(seed)
    far, _w, src = envelope(_graph(pm, set(targets) | set(own)), own, 1.0)
    return {**seed, **{v: (*seed[src[v]][:3], -float(d), True) for v, d in far.items()
                       if v in targets and src[v] != v}}


def with_road_ramp(pm: PlanarMap, law: Law, airport: Airport,
                   report: dict[str, _t.Any] | None = None,
                   profiles=None, *, service=None) -> PlanarMap:
    """THE ONE DERIVATION SITE (§37 (6)): publish the ramp target as
    ``PlanarMap.road_ramp_z`` and WITHDRAW ``preferred_road_z``'s soft fit
    for every vertex it governs — one target per vertex, not two
    authorities in a weight contest.  The rows are the generator's
    (:func:`road_ramp_rows`).

    Runs LAST of the target channels (``pipeline/build.py``, and the same
    order in ``tools/v2_solve_replay.py``): a mouth's level is read from
    the airside's own published target where it carries one.
    """
    # the pack walls first (15a (2)): a wall that retains its height takes
    # the mouths on it away from the ramp, the feet across it from the
    # terrace, and the rows across it from the road (``wall_release``)
    walls = wall_pieces(airport, service) + mouth_wall_pieces(pm)
    # ... and a storey shell's kerbs (#2062 A2 (3)): the road on a kerb's
    # high side meets the wall, never the cut below it
    from .riser_wall import shell_kerbs
    retaining = tuple(w.poly for w in walls if w.retains) + shell_kerbs(pm)
    from .deck_ends import deck_end_seeds
    seed_stack: dict[int, str] = {}
    ends = deck_end_seeds(pm, law, airport, seed_stack)
    for v in _dominated_pad_seeds(pm, law, ends, seed_stack):
        del ends[v]
    for v, (_z, pid) in _welded_pad_levels(pm).items():
        seed_stack.setdefault(v, pid)
    tg = road_ramp_targets(pm, law, airport, profiles, retaining,
                           _foot_vertices(pm, law, walls) if walls else None,
                           deck_ends=ends)
    deck_ramp = tg.report.pop("_deck_ramp", {})
    ramp_group = _ramp_groups(pm, airport, deck_ramp, seed_stack)
    under = _plate_ramp_under_deck(pm, airport, deck_ramp, seed_stack, tg.targets)
    if report is not None:
        report["agp_ramp_under_deck"] = under
    frame = tg.frame
    frep = tg.report.pop("_frame_report", {})
    frep.pop("_ways", None)            # the Way objects are not a report
    if report is not None:
        report.update(tg.report)
        report.update({f"frame_{k}": v for k, v in frep.items()})
    contact = tg.report.pop("_contact_edge", {})
    gaps = tg.report.pop("_contact_gap", {})
    merged = tg.report.pop("_merged", frozenset())
    route_ways = tg.report.pop("_route_ways", {})
    floor_of = tg.report.pop("_floor", {})
    # a pad exit's seed is no foot (RULINGS 2026-12-11c): nothing else
    # holds that ribbon vertex, so it keeps its ramp target
    from ..model.level_pads import PAD_SEED_PREFIX
    on_foot = frozenset(v for v in tg.report.pop("_foot", frozenset())
                        if not str(seed_stack.get(v, "")).startswith(PAD_SEED_PREFIX))
    # R2 spec R4 (#2128 round 4; RULINGS 2026-11-17d): a road in the
    # surveyed cut takes no level from the pavement beside it -- out of the
    # terrace and the between-levels publication below
    in_cut = tg.report.pop("_in_cut", frozenset())
    free = {v: r for v, r in _owned(pm, _road_roles(law), law).items() if v not in in_cut}
    # §37 (10) (1) AT THE MOUTH THE LEVEL IS THE AIRSIDE'S, AND ONLY THE
    # AIRSIDE'S.  A road END that takes a reach contact carries the §37 (6)
    # ramp target too — the clamp of its own terrain, which at HECA
    # ``route0`` is 108.29 while ``pav74``'s edge solves at 106.77 — and
    # the two are priced at the SAME ``[design] law`` weight, so the end
    # split the difference and landed 0.70 m short of the contact
    # (measured, arm 3).  A weight contest is not a law: the target is
    # WITHDRAWN over the end group (route distance under one lane width,
    # where the contact row's own allowance ``cap x s`` is under 0.32 m),
    # exactly as ``preferred_road_z`` is withdrawn under the ramp.
    lane = float(law.tables.emit.road_profile.lane_width_m)
    at_mouth = {v for v, (_a, _b, _u, s_) in contact.items() if s_ <= lane}
    # #1201 (owner RULINGS 2026-10-27t): a road vertex ON a walled plate
    # (or on its inner edge) ramps to no DEM — the plate hides that ground
    # and its ceiling governs it (``constraints/walled_plate``)
    from .plate_ground import vertices_on_plates
    on_plate = vertices_on_plates(
        {v: pm.vertices[v] for v in tg.targets if v in pm.vertices},
        getattr(airport, "walled_plates", ()),
        float(law.tables.structures.walled_plate.station_inset_m))
    # §46 (7): the targets are DEM levels; published on the read grid so
    # the last bits PROJ's inverse leaves in a sample never reach a row
    targets = {v: z for v, z in tg.targets.items()
               if v not in at_mouth and v not in on_plate and v not in on_foot}
    if report is not None:
        report["contact_mouth_withdrawn"] = len(tg.targets) - len(targets)
        report["foot_withdrawn"] = sum(1 for v in tg.targets if v in on_foot)
    # OWNER RULINGS 2026-09-27a (11) (Q-22, TFFJ ``dsf:objpav0#1`` ending
    # 0.5 m short of apron ``pav2`` 3.7 m over its DEM): A REACH CONTACT
    # WITHIN ONE LANE WIDTH SEEDS THE RAMP FROM STAGE 1's SOLVED APRON
    # LEVEL, LIKE A TOUCHING ONE.  Pre-solve that level does not exist
    # (the reason §37 (10) made the contact a row and not a seed — HECA
    # ``pav74``, arm 1), so the seed is PUBLISHED here as the contact's
    # edge and route distance and applied BETWEEN §20b's stages
    # (``constraints/road_ramp.reach_seed_rewrite``), where the airside
    # edge's level is a constant: every governed vertex's ramp target and
    # its hard ceiling become ``max(target, z_edge - cap * s)``.  ACROSS A
    # STAND-OFF of airside pavement the same (RULINGS 2026-12-12a): its
    # contact row alone met the road's own ceiling a lane width on, and the
    # end hung 3 m under the apron (HECA ``small_roads:-3932``).  A lot or a
    # pad over a lane width away stays §37 (10)'s row alone.
    from ..law.tables import airside_stage_roles
    stage1 = airside_stage_roles(law)

    def _pavement(a: int) -> bool:
        return any(pm.faces[f].role in stage1 for f in pm.vertices[a].incident_faces)
    seed = {v: contact[v] for v in targets if v in contact
            and (gaps.get(v, math.inf) <= lane
                 or (_pavement(contact[v][0]) and _pavement(contact[v][1])))}
    seed = _carried_seed(pm, seed, targets, _pavement)
    if report is not None:
        report["reach_seeded"] = len(seed)
    keep = {v: z for v, z in pm.preferred_z.items() if v not in tg.targets}
    if report is not None:
        report["preferred_withdrawn"] = len(pm.preferred_z) - len(keep)
    # OWNER RULINGS 2026-09-29x (Q-97 (b)): the between-levels publication
    # — geometry only; the levels are applied between §20b's stages
    bl = between_levels(pm, law, free)
    if report is not None:
        report["between_levels_road"] = len(bl.get("road", {}))
        report["between_levels_strip"] = len(bl.get("strip", {}))
    # OWNER RULINGS 2026-10-03b: the ribbon's bordered / bare segmentation
    # — geometry only; the levels are stage 1's, applied between the stages
    terr = road_terrace(pm, law, free, frame,
                        tuple(w.poly for w in walls), retaining)
    # OWNER RULINGS 2026-10-03c (#291): the wall between the airside level
    # and a lower lot is a DECLARED TERRACE — geometry only, read off the
    # terrace's own bordered set; rows ``constraints/road_ramp.
    # wall_terrace_rows``, joint ``pipeline/publication`` (``wall_terrace``)
    terr = {**terr, "wall": wall_terraces(
        pm, law, walls, terr,
        float(service.retaining_wall_reach_m)) if walls else {}}
    # issue #359: the lot over a declared wall takes its pad's level — its
    # own key, rows only in the follower pass (``constraints/lot_follow``)
    from .lot_level import lot_level
    terr["lot_level"] = lot_level(pm, law, terr["wall"])
    # OWNER RULINGS 2026-10-03l: a non-ribbon road is in the terrace only
    # along that wall witness (the ONE trim, here at the derivation site)
    road_caps = [role_cap(law, r).longitudinal for r in _road_roles(law)
                 if role_cap(law, r)]
    terr, left = wall_keyed(terr, min(road_caps) if road_caps else None)
    # owner RULINGS 2026-10-20d, 2026-10-27i (spec fill-step-at-road-kerb
    # §2 (4)): THE FILL'S RISERS at its road's far kerb, minted with the fill
    # (``planar/fill_riser``) and read here as one declared wall each
    # (``airport/riser_wall``).  After the trim: they are no placed-wall
    # witness for 10-03l
    from .riser_wall import riser_walls
    edge = riser_walls(pm, law, report)
    if edge:
        walls_ = dict(terr.get("wall") or {})
        k0 = max(walls_, default=-1) + 1
        walls_.update({k0 + i: rec for i, rec in enumerate(edge)})
        terr = {**terr, "wall": walls_}
    # 15a (2): a road BELOW a retaining wall is between no two levels (29x
    # would hand it the lower of the two decks it stands between)
    below = terr.get("below_wall") or {}
    if below and bl.get("road"):
        bl = {**bl, "road": {v: x for v, x in bl["road"].items() if v not in below}}
    if report is not None:
        report["terrace_own_left"] = left
        report["terrace_stations"] = len(terr.get("station", {}))
        report["terrace_foot"] = len(terr.get("foot", {}))
        report["terrace_pad"] = len(terr.get("pad", {}))
        report["terrace_walled"] = len(terr.get("walled", {}))
        report["wall_terraces"] = len(terr.get("wall", {}))
        report["lot_level"] = len((terr.get("lot_level") or {}).get("pairs") or ())
        report["terrace_below_wall"] = len(below)
    # OWNER RULINGS 2026-10-22h (#1254): the public-road faces whose own
    # target runs over the road cap — the rows yield there
    # (``constraints/public_road_release``) and the census lifts them
    from .public_road import (
        public_road_faces,
        public_road_lifts,
        public_routes,
        steep_road_faces,
        steep_road_lifts,
    )
    from .road_joint import junction_joints
    # 27f (Q186): the public road each route belongs to — the junction mouth
    # between two of them is the minor road's longitudinal grade — and 27s
    # (Q197): the side street leaves the main road's kerb over a car-smooth
    # transition
    pub_routes = public_routes(route_ways, law, airport)
    # the routes' own frame, in which ``floor_of`` was read: the two ground
    # lifts below read the ground on it.  ``junction_joints`` re-frames a side
    # street's mouth onto the main road, and its floor read against the main
    # road's floor is two roads, never one road's ground (HECA -1219: 25.8 %
    # over 1.04 m released a flat road to the steep-ground cap)
    floor_frame = frame
    targets, frame, junction_road, joint_rep = junction_joints(
        pm, law, frame, targets, route_ways, pub_routes)
    if report is not None:
        report["junction_joints"] = joint_rep
    # #2121: a road in its own cut through zone 2 follows its own ground
    # (owner RULINGS 2026-10-20c (39)) — its ribbon vertices there are the
    # band's kerb, no route owns them and no target reached them, so the
    # objective alone held them (MEASURED KLAX 33.94757, -118.39978: 0.89 m
    # under the DEM, no row binding).  Each takes its own ground; the band's
    # ceiling caps it between the stages (``constraints/cut_kerb``)
    cut_ground = _cut_kerb_ground(pm, law, targets)
    targets = {**cut_ground, **targets}
    # the two lifts below are THE GROUND'S (RULINGS 2026-11-17 "when terrain
    # demands it"): read off the road's floor, never off a ramp over it
    ground = {**cut_ground, **floor_of}
    lifted = public_road_lifts(pm, law, public_road_faces(pm, law, airport), ground,
                               floor_frame)
    if report is not None:
        report["public_road_lifted"] = len(lifted)
        report["public_road_steepest"] = max(lifted.values(), default=0.0)
    # 2026-11-17 (#2122): the other mapped roads on ground steeper than the
    # road cap — their cap rises with the ground, to the steep-ground cap
    steep = steep_road_lifts(pm, law, steep_road_faces(pm, law, airport), ground,
                             floor_frame)
    if report is not None:
        report["steep_road_lifted"] = len(steep)
    if steep:
        print(f"  [road_ramp] steep ground (2026-11-17): {len(steep)} road face(s) "
              f"over the road cap take the {max(steep.values()):.0%} cap")
    # #2073: the page a deckless mapped bridge carries is not graded over
    # the span (``constraints/bridge_span_release``)
    from .bridge_span import bridge_span_faces
    from .plate_ground import under_plate_vertices
    under = under_plate_vertices(pm, getattr(airport, "walled_plates", ()))
    from .road_profile import at_grade_rsa_vertices
    # the terrace's band KERB is an AT-GRADE road's only (28p (1), #1982):
    # a service road's kerb takes its bordering taxiway's / apron's level
    # (``constraints/road_ramp.terrace_rewrite``); a public road's follows
    # its own ground (20c (39))
    at_grade = at_grade_rsa_vertices(airport, pm, law, families=("runway", "taxi"))
    terr = {**terr, "kerb": {v: x for v, x in (terr.get("kerb") or {}).items()
                             if v in at_grade}}
    # §46 (7): the targets are DEM levels, published on the read grid so
    # the last bits PROJ's inverse leaves in a sample never reach a row
    targets = {v: exact.on_read_grid(z) for v, z in targets.items()}
    return _dc.replace(pm, road_ramp_z=targets, road_route_frame=frame,
                       road_ramp_group={v: g for v, g in ramp_group.items() if v in targets},
                       plate_under=under,
                       rsa_at_grade=at_grade_rsa_vertices(airport, pm, law),
                       road_contact_edge=contact, road_route_merged=merged,
                       road_reach_seed=seed, preferred_z=keep,
                       road_between_levels=bl, road_terrace=terr,
                       public_road_lifted=lifted, steep_road_lifted=steep,
                       road_junction_road=junction_road,
                       bridge_span=bridge_span_faces(pm, law, airport))
