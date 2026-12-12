"""ROAD generator (families ``within_shape`` on the road family and
groundside pavement, ``road_cross_section``; RULINGS 2026-08-25g "roads
are laterally flat", owner 2026-08-03 VDOT GS-9 8 %, owner 2026-08-12
groundside = the road limit).

A road ring's pairs split by geometry against THE RING'S OWN LONG AXIS
(the minimum-area rectangle, ``geometry.long_axis``): a pair at or
beyond ``common.road_transverse_axis_min_deg`` off it is the
CROSS-SECTION and prices at ``transverse``; every other pair prices at
``longitudinal``.  ``service_road`` / ``service_junction`` are the road
family (``families.road_cross_section.roles``); ``groundside_pavement``
carries the same caps but no cross-section family — its pairs are all
longitudinal.  M2 binds the contacts only; the core's road clamp (M3)
owns the general road profile.
"""
from __future__ import annotations

import math
import typing as _t

from ..geom import exact
from ..law import Law
from ..law.tables import family, role_cap, role_side
from ..model.airport import Airport
from ..model.constraints import Diff, Row, Source
from ..model.planar import PlanarMap
from .geometry import chords_outside, face_cover, long_axis, pair_is_transverse, pairs_outside
from .precedence import view
from .road_kerb import kerb_pairs, road_edges

__all__ = ["road_within_shape", "road_family_roles", "road_law_caps", "lot_chords_outside",
           "cross_sections_outside",
           "hole_pairs", "ring_pairs",
           "road_pair_reading", "one_ribbon_m", "RIBBON_RULING",
           "NOT_A_PAIR", "NO_FRAME", "road_pair_side", "stage_one_vertices",
           "PAIR_AIRSIDE", "PAIR_WELD", "PAIR_GROUNDSIDE"]

#: §37 (10) (2) THE RIBBON PAIR THAT TOUCHES A MOUTH (owner RULINGS
#: 2026-09-13cs item 4, coordinator 2026-09-13 round 2).  A road RING's
#: vertices include the MOUTH it shares with the apron or taxiway beside
#: it, so a pair this lane newly prices ACROSS a ribbon can bind an
#: AIRSIDE-owned vertex — and a two-sided ``Diff`` pulls it.  AIRSIDE IS
#: KING: such a row is minted ONE-WAY on the ROAD vertex (``follows``),
#: under its own ruling head so it is registered in ``[design]
#: one_way_rulings`` and NOT in ``hard_rulings`` (hard and one-way share
#: ``solve/design``'s single ``shift`` vector and cannot both apply).
RIBBON_RULING = ("roads.road_ribbon airside follower "
                 "(owner 2026-09-13cs item 4; spec §37 (10))")

#: :func:`road_pair_reading` verdicts (§37 (7)).
NOT_A_PAIR = "not_a_pair"     # two routes: a switchback's branches
NO_FRAME = "no_frame"         # no route answers one of them: the chord law

GEN = "roads"

#: :func:`road_pair_side` verdicts (issue #143, lane ``roadrows143``).
PAIR_AIRSIDE = "airside"          # every foot airside: the airside's own pair
PAIR_WELD = "weld"                # airside AND groundside feet: one-way
PAIR_GROUNDSIDE = "groundside"    # no airside foot: the road's own law


def stage_one_vertices(planar: PlanarMap, law: Law) -> frozenset[int]:
    """§20b STAGE 1's vertices — every vertex of an airside-pavement face
    (``model.platform.stage_air_vertices``, the one derivation
    ``solve/design_roles.airside_stage_vertices`` is built on)."""
    from ..model.platform import stage_air_vertices
    return frozenset(stage_air_vertices(planar, law))


def road_pair_side(air: _t.AbstractSet[int], vertices: _t.Iterable[int]
                   ) -> tuple[str, tuple[int, ...]]:
    """THE ROAD'S PAIR LAW AGAINST AIRSIDE (issue #143 item 2, lane
    ``roadrows143``; owner 2026-09-30 Q-97/Q-100 "Why would a road EVER move
    airside? It should be welded to airside and then grading DEM to
    maintain its cap"; RULINGS 2026-09-30aa rules 3-4; free-road ruling;
    airside-is-king) — THE ONE HELPER every groundside road row asks.

    ``air`` is :func:`stage_one_vertices`.  Returns ``(verdict, followers)``:

    * :data:`PAIR_AIRSIDE` — every foot is an airside vertex: no road
      LEVEL enters the row, only a cap between two airside points (the
      free-road ruling: a road edge-sharing an apron IS the apron), so the
      pair is minted as before, two-way, and stage 1 solves it with the
      airside.  NOT "no row" (RULINGS 2026-09-30aa rule 3), and that is
      MEASURED, not argued (lane ``roadrows143``, same-capture replays):
      dropping these pairs left airside pairs no airside family prices —
      SPJC ``apron|stub`` cliffs 0.89 m over 1.59 m at -12.03123,
      -77.10710 (CRITICAL motion 0 -> 8), HECA 419 taxi/strip movers up to
      0.39 m with no road within 89 m; the census still prices them.
    * :data:`PAIR_WELD` — airside and groundside feet: the row is minted
      ONE-WAY on its groundside feet (``follows = followers``).  §20b
      stage 1 refuses every row carrying a follower (``solve/design``'s
      conforming filter), so a road row can never reach stage 1 — not even
      through a PINNED groundside foot, which stage 1 never treats as
      foreign (HECA v28332: a §37 (9) join pin welded by
      ``road_cross_section`` to apron ring vertex v7898).  Stage 2 holds
      the airside vertex at stage 1's value and the road takes its cap
      FROM it: the road's law starts at its first groundside vertex.
    * :data:`PAIR_GROUNDSIDE` — the road's own pair, unchanged."""
    vs = tuple(dict.fromkeys(int(v) for v in vertices))
    gs = tuple(v for v in vs if v not in air)
    if len(gs) == len(vs):
        return PAIR_GROUNDSIDE, ()
    if not gs:
        return PAIR_AIRSIDE, ()
    return PAIR_WELD, gs

#: per-generator statistics (``constraints.generate`` publishes them
#: beside the row count as ``road_within_shape.<key>``)
STATS: dict[str, dict[str, int]] = {}


def road_family_roles(law: Law) -> tuple[str, ...]:
    """The roles the cross-section law is defined over — read from the
    family table, never typed here."""
    return tuple(family(law, "road_cross_section").roles)


_ONE_RIBBON: float | None = None


def one_ribbon_m(law: Law | None = None) -> float:
    """§37 (10) (2) ONE RIBBON'S WIDTH — ``[road_contact] pair_lateral_m``.
    Two vertices closer than this in PLAN are on one carriageway however
    many route frames answer them, so ``NOT_A_PAIR`` is never their
    verdict.  The census has no ``Law`` in hand and reads the same key
    through the default tables, so all three readers price one number."""
    global _ONE_RIBBON
    if law is not None:
        return float(law.tables.emit.road_contact.pair_lateral_m)
    if _ONE_RIBBON is None:
        from ..law import load_default
        _ONE_RIBBON = float(
            load_default().tables.emit.road_contact.pair_lateral_m)
    return _ONE_RIBBON


def road_pair_reading(cap_l: float, cap_t: float, min_deg: float,
                      fa: tuple[int, float, float] | None,
                      fb: tuple[int, float, float] | None,
                      chord: float | None = None,
                      one_ribbon: float = 0.0
                      ) -> tuple[float, bool] | str:
    """§37 (7) A ROAD PAIR IS PRICED ALONG THE ROUTE (owner RULINGS
    2026-09-13av) — THE ONE READING, imported by the generator, the v2
    verify and the v1 census so all three pair the same way.

    ``fa`` / ``fb`` are the two vertices' route frames
    (``PlanarMap.road_route_frame``: ``(route id, station s, signed
    lateral t)``).  Returns ``(bound_m, transverse)``:

    * ``bound = cap_l·|Δs| + cap_t·|Δt|`` — the BOX (the taxi family's own
      reading of a diagonal, RULINGS 2026-09-06q/06s), with ``Δs`` the
      ROUTE distance along the road's centreline and ``Δt`` the offset
      across it.  A pure cross-section pair reads ``cap_t × width``, a
      pure longitudinal pair ``cap_l × route``, and neither is the plan
      chord the law used to read.
    * ``transverse`` — the pair is the CROSS-SECTION when its direction in
      ROUTE COORDINATES is at least ``min_deg`` off the centreline
      (``common.road_transverse_axis_min_deg``, the same number the ring's
      long-axis test used); ``road_cross_section`` prices only those.

    ``NOT_A_PAIR`` when the two vertices sit on DIFFERENT routes: two
    branches of one page (KCLT ``dsf:pol51``'s switchback — 45.6 m apart
    in plan, 279.9 m apart along the road) are not a pair, and the ground
    between them is adjacent ground (§19 / §31).  ``NO_FRAME`` when either
    vertex has no route: the caller keeps the chord law and counts it.
    """
    if fa is None or fb is None:
        return NO_FRAME
    if fa[0] != fb[0]:
        # §37 (10) (2) (owner RULINGS 2026-09-13cs item 4): NOT_A_PAIR is
        # NEVER the answer for two vertices ON ONE RIBBON.  Two routes
        # answering vertices a road's width apart in PLAN are one
        # carriageway — HECA's 3 m ribbon carries route 5936 (a 40 m stub)
        # and route 5934, and the section between them went unpriced and
        # stepped 1.30 m over 3.05 m (42.6 %) against a 1.5 % cap.  The
        # SWITCHBACK the ruling frees is the other case: KCLT
        # ``dsf:pol51``'s two branches stand 45.6 m apart in plan.  Across
        # the ribbon the pair is a CROSS-SECTION and prices at ``cap_t x
        # its plan distance`` — the reading it would have had on one route
        # with ``Δs = 0``.
        if chord is not None and one_ribbon > 0.0 and chord <= one_ribbon:
            # OWNER RULINGS 2026-10-27f (Q186): across a JUNCTION MOUTH
            # between two DIFFERENT public roads the pair is the minor
            # road's LONGITUDINAL grade into the major road's kerb (LGAV
            # -1276 into -1190: the 2 % pair dragged the side street's last
            # 60 m 2.9 m under its DEM).  A frame's fourth field names the
            # public road its route belongs to (``PlanarMap.
            # road_junction_road``, a sized joint's vertices only); one
            # carriageway — and an unsized crossing — keeps the cross-section.
            if junction_mouth(fa, fb):
                return cap_l * float(chord), False
            return cap_t * float(chord), True
        return NOT_A_PAIR
    ds, dt = abs(fa[1] - fb[1]), abs(fa[2] - fb[2])
    transverse = math.degrees(math.atan2(dt, ds)) >= min_deg
    bound = cap_l * ds + cap_t * dt
    # NEVER TIGHTER THAN THE CROSS-SECTION'S OWN CHORD READING.  A
    # projection COLLAPSES: two vertices a metre apart on a bend can share
    # a station and an offset, and the box would then price them at ~0 —
    # tighter than the law was before §37 (7), which prices no pair over
    # ``cap_t x its plan distance``.  The route reading is a RELAXATION of
    # the pair law (that is the whole of the ruling); this floor keeps it
    # one (the census's own ``max(baked, cap*dist)`` convention).
    if chord is not None:
        bound = max(bound, cap_t * float(chord))
    return bound, transverse


def junction_mouth(fa, fb) -> bool:
    """27f: two route frames whose fourth field names two DIFFERENT public
    roads (a frame of three fields names none: one carriageway's reading)."""
    wa = fa[3] if len(fa) > 3 else None
    wb = fb[3] if len(fb) > 3 else None
    return bool(wa) and bool(wb) and wa != wb


def with_public_road(frame: _t.Mapping[int, tuple], roads: _t.Mapping[int, str]
                     ) -> dict[int, tuple]:
    """27f: ``frame`` with each vertex's junction road appended as its
    fourth field (``roads``: ``PlanarMap.road_junction_road``)."""
    if not roads:
        return dict(frame)
    return {v: (*f[:3], roads.get(v)) for v, f in frame.items()}


def _airside(planar: PlanarMap, law: Law, v: int) -> bool:
    """Whether a ring vertex is AIRSIDE-OWNED — the MOUTH test §37 (6)'s
    contacts use (``any(role_side == "airside")`` over ``roles_at``)."""
    return any(role_side(law, r) == "airside" for r in planar.roles_at(v))


def road_law_caps(planar: PlanarMap, law: Law, airport: Airport | None = None
                  ) -> dict[int, float]:
    """Road-family face -> the STRICTEST longitudinal cap of any governed
    face sharing a ring edge with it OR present in any of its stations'
    laterally-contiguous cross-sections (``contiguity.station_caps``,
    the census's own walk), where stricter than its own (LATERAL
    CONTIGUITY, owner FINAL 2026-08-02 clause 2; RULINGS 2026-08-25b,
    2026-08-28 Amendment 2).  Without ``airport`` the strip keep-out
    (clause 5) is not applied — stricter, never looser.

    §37 (1) (RULINGS 2026-09-13q KCLT item 5): THIS IS THE TRANSVERSE
    CAP AND ONLY THE TRANSVERSE CAP.  Lateral contiguity exists so a
    road does not TEAR against the surface beside it — a lateral
    relation, priced across the road's section.  Binding the road's
    LONGITUDINAL law to it as well made KCLT's east access road
    (``dsf:pol51``, shapeIDs 945/946) descend at 1.4 % where its DEM
    falls 9 %, ending +14.22 m in the air at 35.2074982, -80.9296586 —
    0.015 on 42 of KCLT's 121 groundside faces, the 1:3 bank then
    walking 34 m to daylight the fill.  A road's longitudinal cap stays
    its own (``service_road`` 8 %); the value here is stamped as
    ``o4_grade_law_cap_t`` and bounds the CROSS-SECTION pairs only."""
    vw = view(planar, law)
    roads = road_family_roles(law)
    out: dict[int, float] = {}
    from .contiguity import face_station_cap, road_station_caps
    for fid, sts in road_station_caps(planar, law, airport, vw).items():
        c = face_station_cap(sts)
        mc = vw.caps.get(fid)
        if c is not None and mc is not None and c < mc[0]:
            out[fid] = c
    for e in planar.edges.values():
        if e.left_face is None or e.right_face is None:
            continue
        for me, other in ((e.left_face, e.right_face), (e.right_face, e.left_face)):
            fm = planar.faces[me]
            if fm.role not in roads:
                continue
            oc = vw.caps[other]
            mc = vw.caps[me]
            if oc is None or mc is None or oc[0] >= mc[0]:
                continue
            out[me] = min(out.get(me, mc[0]), oc[0])
    return out


def road_within_shape(planar: PlanarMap, law: Law, airport: Airport
                      ) -> list[Row]:
    """All pairs of every road-family / groundside ring, cross-section
    pairs at the transverse cap; a road laterally contiguous with a
    stricter class carries that class's cap as its TRANSVERSE cap and
    keeps its own longitudinal one (``road_law_caps``, §37 (1))."""
    vw = view(planar, law)
    roads = road_family_roles(law)
    law_caps = road_law_caps(planar, law, airport)   # §37 (1): TRANSVERSE only
    # §37 (7) (owner RULINGS 2026-09-13av): the road's own route frame,
    # published by ``airport/road_ramp.road_route_frame``.  Absent (a v1
    # map, a probe that skipped the publisher) the chord law stands.
    frame = getattr(planar, "road_route_frame", None) or {}
    # 27f: each frame carries the public road its route belongs to
    frame = with_public_road(frame, getattr(planar, "road_junction_road", None) or {})
    # §37 (10) (2): the routes a MERGE fused.  A pair on one of them may
    # be one the merge NEWLY prices (before it, the two frames were two
    # routes and the verdict was NOT_A_PAIR) — and 8 of HECA's 24 newly
    # priced pairs bind a MOUTH.
    merged = getattr(planar, "road_route_merged", None) or frozenset()
    stats = STATS.setdefault("road_within_shape",
                             {"routed": 0, "chord": 0, "not_a_pair": 0,
                              "ring_edge": 0, "ribbon_follower": 0,
                              "ribbon_airside_pair": 0,
                              "airside_pair": 0, "weld_follower": 0,
                              "hole_pair": 0, "outside_face": 0, "road_kerb": 0})
    for k in stats:
        stats[k] = 0
    min_deg = law.tables.common.road_transverse_axis_min_deg
    ribbon = one_ribbon_m(law)          # §37 (10) (2): one ribbon's width
    min_d = law.tables.emit.identity.min_distinct_spacing_m
    air = stage_one_vertices(planar, law)   # issue #143: the pair law
    rows: list[Row] = []

    def _mint(a: int, b: int, cap: float, d: float, src: Source) -> None:
        """issue #143 (``road_pair_side``): a ONE-WAY row on the
        groundside foot of a pair welded to airside."""
        side, gs = road_pair_side(air, (a, b))
        if side == PAIR_AIRSIDE:
            stats["airside_pair"] += 1
        if side == PAIR_WELD:
            stats["weld_follower"] += 1
            rows.append(Diff(a, b, cap, d, src, follows=gs))
            return
        rows.append(Diff(a, b, cap, d, src))

    # groundside classes without a cross-section axis: all pairs at the
    # role's longitudinal cap (parking_lot: owner 2026-09-04j, 5 %)
    roles = tuple(roads) + ("groundside_pavement", "parking_lot")
    kerbs = road_edges((f.ref, cyc) for f in vw.faces_of_role(tuple(roads))
                       for cyc in (vw.rings[f.id], *vw.holes[f.id]))
    for f in vw.faces_of_role(roles):
        cap = role_cap(law, f.role)
        if cap is None:
            continue
        # §37 (1): the longitudinal cap is the ROLE'S OWN; lateral
        # contiguity binds the transverse cap only
        cap_l = cap.longitudinal
        cap_t = min(cap.transverse, cap_l,
                    law_caps.get(f.id, cap.transverse))
        ring = vw.rings[f.id]
        axis = None
        if f.role in roads:
            ax = long_axis([vw.xy[v] for v in ring])
            axis = ax[0] if ax else None
        src_l = Source(GEN, "common.roles longitudinal (2026-08-03)",
                       (f"face:{f.id}", f.ref))
        src_t = Source(GEN, "road_cross_section (2026-08-25g)",
                       (f"face:{f.id}", f.ref))
        src_ribbon = Source(GEN, RIBBON_RULING, (f"face:{f.id}", f.ref))
        # #2099 G4 C: a LOT's chord that leaves its face is not a pair
        outside = lot_chords_outside(f.role, [vw.xy[v] for v in ring],
                                     [[vw.xy[v] for v in h] for h in vw.holes[f.id]], law)
        for cyc in [ring, *vw.holes[f.id]]:
            n = len(cyc)
            # #1951: the pairs past the spacing floor and inside the face,
            # read as arrays (every pair, as before)
            pairs, n_out = ring_pairs([vw.xy[v] for v in cyc], min_d,
                                      outside if cyc is ring else ())
            stats["outside_face"] += n_out
            led = kerb_pairs(cyc, kerbs) if f.role not in roads else ()
            across: list[tuple[int, int, int]] = []     # (row, i, j)
            for i, j, d in pairs:
                if (i, j) in led:           # the road's own kerb
                    stats["road_kerb"] += 1
                    continue
                a, b = cyc[i], cyc[j]
                # §37 (7): the ROUTE reading where the map carries the
                # road's own frame; the chord law where it does not
                fa, fb = frame.get(a), frame.get(b)
                read = road_pair_reading(cap_l, cap_t, min_deg,
                                         fa, fb, d, ribbon) \
                    if frame else NO_FRAME
                # §37 (10) (2): a pair ACROSS THE RIBBON is the one
                # verdict this lane changed from NOT_A_PAIR, so it is
                # the one that may newly bind a mouth
                priced = read not in (NO_FRAME, NOT_A_PAIR)
                # ACROSS THE RIBBON: two routes, so before §37 (10)
                # the verdict was NOT_A_PAIR and the row is NEW.
                cross = (priced and fa is not None and fb is not None
                         and fa[0] != fb[0])
                # ON A MERGED ROUTE: the row MAY be new (the two
                # frames were two routes before the merge).  A pair
                # touching a mouth is made ONE-WAY — which can only
                # reduce the pull on airside — but NEVER dropped,
                # because a pair that was already priced here must not
                # lose its row.
                fused = (priced and not cross and fa is not None
                         and fa[0] in merged)
                if read == NOT_A_PAIR:
                    # A RING EDGE IS ALWAYS PRICED (the census's own
                    # R19-5 floor): two ADJACENT ring vertices are
                    # neighbours whatever route answers them — a way
                    # BOUNDARY mid-road must not leave a step
                    # unpriced.  Only a non-adjacent cross-route pair
                    # is the switchback the ruling frees.
                    if j != i + 1 and not (i == 0 and j == n - 1):
                        stats["not_a_pair"] += 1
                        continue
                    read = NO_FRAME
                    stats["ring_edge"] += 1
                if read != NO_FRAME:
                    bound, transverse = read
                    stats["routed"] += 1
                    if cross or fused:
                        air_a, air_b = _airside(planar, law, a), \
                            _airside(planar, law, b)
                        if cross and air_a and air_b:
                            # two AIRSIDE vertices are not a road pair
                            # at all — before §37 (10) this was
                            # NOT_A_PAIR and the road family never
                            # priced it.  It stays theirs.
                            stats["ribbon_airside_pair"] += 1
                            continue
                        if air_a or air_b:
                            stats["ribbon_follower"] += 1
                            if transverse:
                                across.append((len(rows), i, j))
                            rows.append(Diff(a, b, bound / d, d,
                                             src_ribbon,
                                             follows=(b if air_a else a,)))
                            continue
                    if transverse:
                        across.append((len(rows), i, j))
                    _mint(a, b, bound / d, d,
                          src_t if transverse else src_l)
                    continue
                stats["chord"] += 1
                (ax_, ay_), (bx_, by_) = vw.xy[a], vw.xy[b]
                if axis is not None and pair_is_transverse(
                        axis, bx_ - ax_, by_ - ay_, min_deg):
                    across.append((len(rows), i, j))
                    _mint(a, b, cap_t, d, src_t)
                else:
                    _mint(a, b, cap_l, d, src_l)
            if cyc is ring:
                off = cross_sections_outside(
                    [vw.xy[v] for v in cyc], [[vw.xy[v] for v in h] for h in vw.holes[f.id]],
                    [(i, j) for _k, i, j in across
                     if not (cyc[i] in air and cyc[j] in air)], law)   # stage 1's own pair stands
                gone = {k for k, i, j in across if (i, j) in off}
                if gone:
                    k0 = min(gone)
                    stats["outside_face"] += len(gone)
                    rows[k0:] = [r for k, r in enumerate(rows[k0:], k0) if k not in gone]
        if f.role not in roads:
            for a, b, d in hole_pairs(vw.xy, ring, vw.holes[f.id], min_d):
                stats["hole_pair"] += 1
                _mint(a, b, cap_l, d, Source(
                    GEN, src_l.ruling, (*src_l.inputs, "hole")))
    return rows


def ring_pairs(xy: _t.Sequence[tuple[float, float]], min_d: float,
               outside: _t.Collection[tuple[int, int]] = ()
               ) -> tuple[list[tuple[int, int, float]], int]:
    """EVERY index pair ``(i, j)``, ``i < j``, of one cycle with its plan
    distance ``d`` (:func:`geom.exact.hypot`, the same double as
    ``View.dist``), in ``(i, j)`` order — less those closer than ``min_d``
    and those in ``outside`` (:func:`lot_chords_outside`), whose count is
    returned beside them.  The all-pairs walk of :func:`road_within_shape`
    as arrays (#1951 part 2: 10.3 M pairs at KMCI, 8.1 M of them chords
    leaving their lot)."""
    import numpy as np
    n = len(xy)
    if n < 2:
        return [], 0
    pts = np.asarray(xy, dtype=float)
    ii, jj = np.triu_indices(n, 1)
    d = exact.hypot_array(pts[ii, 0] - pts[jj, 0], pts[ii, 1] - pts[jj, 1])
    keep = d >= min_d
    n_out = 0
    if outside:
        code = np.fromiter((i * n + j for i, j in outside), dtype=np.int64, count=len(outside))
        out = keep & np.isin(ii * n + jj, code)
        n_out = int(out.sum())
        keep &= ~out
    return list(zip(ii[keep].tolist(), jj[keep].tolist(), d[keep].tolist())), n_out


def lot_chords_outside(role: str, xy: _t.Sequence[tuple[float, float]],
                       holes: _t.Sequence[_t.Sequence[tuple[float, float]]], law: Law
                       ) -> set[tuple[int, int]]:
    """THE LOT'S CHORDS THAT LEAVE ITS FACE (#2099 G4 C; RULINGS 2026-09-05ae
    (1), the apron's rule, applied to lots): the index pairs ``(i, j)`` of
    the outer ring ``xy`` of a lot (``classify/lot_roads.LOT_ROLES``) whose
    straight chord crosses a hole or the exterior -- not pairs; the ring
    edges and the inside chords carry the lot law around the notch.  Empty
    for any other role.  ONE predicate (``geometry.chords_outside``): the
    generator here, the verify stage's ``within_shape`` and the census's
    plane branch ask it.  MEASURED CYYZ pol88: all 23 within_shape rows were
    chords from the frontage across the lot's notch to its back strip."""
    from ..law.tables import LOT_ROLES, snap_margin_m
    if role not in LOT_ROLES:
        return set()
    return set(chords_outside(xy, holes, snap_margin_m(law),
                              float(law.tables.emit.identity.min_distinct_spacing_m)))


def cross_sections_outside(xy: _t.Sequence[tuple[float, float]],
                           holes: _t.Sequence[_t.Sequence[tuple[float, float]]],
                           pairs: _t.Iterable[tuple[int, int]], law: Law
                           ) -> set[tuple[int, int]]:
    """THE ROAD'S CROSS-SECTIONS THAT LEAVE ITS FACE (the lots' rule above,
    on the road family): of the index ``pairs`` of the outer ring ``xy`` a
    reader took as CROSS-SECTIONS, the non-adjacent ones whose chord crosses
    a hole or the exterior.  A road's section runs across its own pavement;
    a chord from one arm of a forked pack page to the other does not, and at
    2 % it holds the two arms level.  ONE predicate for the generator, the
    verify stage and the census.  MEASURED (HECA, pack pages): 1,960 such
    rows over 25 m, the longest 355 m."""
    from ..law.tables import snap_margin_m
    n = len(xy)
    far = [(i, j) for i, j in pairs if abs(i - j) not in (1, n - 1)]
    cover = face_cover(xy, holes, snap_margin_m(law)) if far else None
    if cover is None:
        return set()
    return set(pairs_outside(cover, xy, [i for i, _j in far], [j for _i, j in far]))


def hole_pairs(xy: _t.Mapping[int, tuple[float, float]],
               ring: _t.Sequence[int], holes: _t.Iterable[_t.Sequence[int]],
               min_d: float) -> list[tuple[int, int, float]]:
    """OWNER RULINGS 2026-10-04p (C, issue #360): A LOT'S OWN GRADE CAP
    BINDS ACROSS ITS HOLES — ``(hole vertex, nearest outer-ring vertex,
    plan distance)`` for every hole-ring vertex of one face.  The ring
    loop above pairs each cycle with ITSELF only, so a hole ring was
    coupled to the page it is cut from by no row at all.  MEASURED (HECA
    capture at 28500ecf): lot ``pav57``'s hole ring round pads
    ``building19`` / ``building23`` stood 105.29 m at 30.1156466,
    31.4091106, +8.3 m over the lot's outer ring 4.3 m away.

    A vertex the hole SHARES with the outer ring, or closer to it than
    ``min_d`` (one emitted point), is no pair.  Ties go to the first
    outer-ring vertex in ring order."""
    import numpy as np
    outer = list(dict.fromkeys(int(v) for v in ring))
    if not outer:
        return []
    on_outer = set(outer)
    pts = np.array([xy[v] for v in outer], dtype=float)
    out: list[tuple[int, int, float]] = []
    for hole in holes:
        for v in dict.fromkeys(int(v) for v in hole):
            if v in on_outer:
                continue
            x, y = xy[v]
            dd = exact.hypot_array(pts[:, 0] - x, pts[:, 1] - y)
            k = int(np.argmin(dd))
            if float(dd[k]) >= min_d:
                out.append((v, outer[k], float(dd[k])))
    return out
