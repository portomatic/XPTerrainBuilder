"""THE RUN-OUT'S PROFILE ROWS (issue #669; owner RULINGS 2026-10-14c (5)):
the strip ``classify/ramp_runout`` mints off an object ramp's graded foot is
graded at road grade from the ground's level there to the raw DEM.

Solved in the PAD ROADS' stage (``pipeline/late_stage``, ``roads_only``),
where everything the strip meets is a constant.  On every free vertex of a
run-out face ONE design row, ``s`` its distance along the direction of
travel from where the strip leaves the patch, ``z0`` the level there:

    z[v] = z0 + ramp_delta(dem[v], z0, dem0, g, s)

— the ramp law of ``geom/ramp_profile``, here off the
patch's edge at the foot (``dem0`` the ground there): at the design grade
``[road_contact] ramp_grade`` toward the terrain never past it, or closing
the foot's offset over its ground where the ground falls away.  Absolute: the strip's start is a
constant of the stage, so the row can pull nothing standing.  The road's
own caps (the role's hard longitudinal cap, 10 %) stay; where a standing
face stops the strip short, they steepen it.

A MAPPED ROAD RUN ON PAST THE PATCH'S EDGE (``classify/pad_road_exit``; owner
RULINGS 2026-12-12d) takes the SAME row, its axis its own edges
(:func:`_road_run_rows`): ``s`` is the distance walked along the road from the
nearest standing vertex, ``z0`` / ``dem0`` that vertex's."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

from ..geom import exact
from ..geom.ramp_profile import axis_ground, lead_section, strip_level
from ..law import Law
from ..model.constraints import Band, ConstraintSet, Diff, Linear, Pin, Source
from ..model.planar import PlanarMap, face_vertex_set, is_lead_face
from ..geom.ramp_profile import ramp_delta

__all__ = ["RUNOUT_RULING", "BANK_RULING", "runout_rows", "landing_runout_rows", "level_vertex",
           "runout_exempt", "stand_off_m", "GEN", "STATS"]

GEN = "ramp_runout"

#: a generator's own statistics (``constraints.generate`` publishes them)
STATS: dict[str, dict[str, int]] = {}

#: The ruling head of the run-out's profile row.
RUNOUT_RULING = ("roads.ramp_runout ramp foot to raw DEM "
                 "(owner 2026-10-14c (5); issue #669)")


def stand_off_m(law: Law) -> float:
    """How far a ribbon the arrangement could not weld to a rim NODE stands
    off that rim (``planar/ribbons._ribbons_pass_c``: notched by the
    hot-pixel band, ``max(1.5, 2) x`` the identity spacing, and snapped
    once more) — three identity cells bound it."""
    return 3.0 * float(law.tables.emit.identity.min_distinct_spacing_m)


def runout_rows(planar: PlanarMap, law: Law, cs: ConstraintSet,
                levels: _t.Mapping[int, float] | None = None, dem=None
                ) -> tuple[ConstraintSet, dict[str, _t.Any]]:
    """``cs`` with the run-out profile rows added (module docstring).
    ``dem`` (the airport's, ``.z(x, y)``): the ground the profile reads is
    the strip's AXIS at the vertex's station, never the vertex's own — the
    road's cross-fall cap holds the two sides together, and a target off
    each side's ground contests it (MEASURED, KCLT #1093: an 11 % cross
    slope under the strip's end; HECA #711 the same for the landing's)."""
    from ..law.tables import is_rigid_role
    from ..model.planar import COLLAR_SUFFIX
    runs = getattr(planar, "ramp_runouts", None) or {}
    rep = {"faces": 0, "rows": 0, "bank_faces": 0, "bank_rows": 0}
    if not runs:
        return cs, rep
    g = float(law.tables.emit.road_contact.ramp_grade)
    levels = levels or {}
    F = planar.faces
    seen: set[int] = set()
    roads = [f for f in F.values()
             if f.role == "service_road" and runs.get(str(f.ref)) == ()]
    rows = _road_run_rows(planar, law, roads, levels, g)
    rep["faces"] += len(roads)
    for f in F.values():
        r = runs.get(str(f.ref))
        if not r or f.role != "service_road":
            continue
        rep["faces"] += 1
        x0, y0, dx, dy, z0, d0 = r
        bank = str(f.ref) + COLLAR_SUFFIX       # the strip's own 1:3 bank (#1093)
        lead = _lead(planar, f, r, levels)
        for v in sorted(face_vertex_set(planar, f)):
            if v in levels or v in seen or any(
                    q in F and is_rigid_role(law, F[q].role) and str(F[q].ref) != bank
                    for q in planar.vertices[v].incident_faces):
                continue
            dv = planar.vertices[v].dem_z
            if dv is None:
                continue
            seen.add(v)
            x, y = planar.vertices[v].xy
            s = max(0.0, (x - x0) * dx + (y - y0) * dy)
            if dem is not None:
                t = strip_level(s, z0, d0, axis_ground(dem, x0, y0, dx, dy), g, lead)
            else:
                t = z0 + ramp_delta(float(dv), z0, d0, g, s)
            rows.append(Linear(((v, 1.0),), t, t,
                               Source(GEN, RUNOUT_RULING, (f"vertex:{v}", str(f.ref)))))
    rep["rows"] = len(rows)
    brows = _bank_rows(planar, law, runs, levels, seen, dem, rep)
    rows.extend(brows)
    if not rows:
        return cs, rep
    rows, rep["clamped"] = _within_caps(rows, cs, levels)
    return _dc.replace(cs, linears=tuple(cs.linears) + tuple(rows)), rep


def _road_run_rows(planar: PlanarMap, law: Law, roads: _t.Sequence,
                   levels: _t.Mapping[int, float], g: float) -> list[Linear]:
    """The profile row of every free vertex of the mapped roads run on past
    the patch's edge (module doc): off the NEAREST standing vertex along the
    road -- the road it leaves, or a surface it is welded to on the way."""
    from ..law.tables import is_rigid_role
    from .frontage_ramp import _walk
    F, V = planar.faces, planar.vertices
    nodes = {v: str(f.ref) for f in roads for v in face_vertex_set(planar, f)}
    start = {v: (0.0, (v,)) for v in nodes if v in levels and V[v].dem_z is not None}
    if not start:
        return []
    rows = []
    for v, (s, (a,)) in sorted(_walk(planar, start, set(nodes)).items()):
        if v in levels or V[v].dem_z is None or any(
                q in F and is_rigid_role(law, F[q].role) for q in V[v].incident_faces):
            continue
        z0 = float(levels[a])
        t = z0 + ramp_delta(float(V[v].dem_z), z0, float(V[a].dem_z), g, s)
        rows.append(Linear(((v, 1.0),), t, t,
                           Source(GEN, RUNOUT_RULING, (f"vertex:{v}", nodes[v], f"from:{a}"))))
    return rows


def _within_caps(rows: list, cs: ConstraintSet, levels: _t.Mapping[int, float]
                 ) -> tuple[list, int]:
    """Each one-vertex design row's target, clamped into what the HARD caps
    to the stage's constants allow (``|z_v - z_c| <= cap d`` of every hard
    ``Diff`` from ``v`` to a constant ``c``) — the module's own rule, "where
    a standing face stops the strip short, the road's caps steepen it",
    read off the caps themselves.  MEASURED (KCLT east foot, #1093 r4): the
    strip's vertex 8.5 m from the standing ``gap:0`` corner it starts at
    took a target 0.17 m over what the road's 10 % cap from that corner
    and its 1.5 % airside-follower cap to ``big_roads:-6300`` let it reach
    together, a design miss on every solve.  ``(rows, clamped)``."""
    ids = {r.terms[0][0] for r in rows if len(r.terms) == 1}
    lo_b: dict[int, float] = {}
    hi_b: dict[int, float] = {}
    for r in cs.diffs:
        if r.soft is not None:
            continue
        # ``-w <= (z_a - z_b) - rel <= w``
        for v, c, sgn in ((r.a, r.b, 1.0), (r.b, r.a, -1.0)):
            if v in ids and c in levels:
                w, mid = r.cap * r.d, float(levels[c]) + sgn * float(r.rel)
                lo_b[v] = max(lo_b.get(v, -1e9), mid - w)
                hi_b[v] = min(hi_b.get(v, 1e9), mid + w)
    out, n = [], 0
    for r in rows:
        v = r.terms[0][0] if len(r.terms) == 1 else None
        if v in lo_b and r.lo == r.hi:
            # two caps that cannot both hold leave the target at the
            # nearer of them (the solve holds the vertex between them)
            a, b = sorted((lo_b[v], hi_b[v]))
            t = min(b, max(a, float(r.lo)))
            if t != r.lo:
                n += 1
                r = _dc.replace(r, lo=t, hi=t)
        out.append(r)
    return out, n


def _lead(planar: PlanarMap, f, r: tuple, levels: _t.Mapping[int, float]
          ) -> list[tuple[float, float]]:
    """The LEAD a strip face rides (``geom/ramp_profile.strip_level``): its
    own vertices that a standing mapped road shares, ``(s, level)``."""
    x0, y0, dx, dy = r[:4]
    runs = frozenset(getattr(planar, "ramp_runouts", None) or ())
    F = planar.faces
    pts = []
    for v in face_vertex_set(planar, f):
        if v in levels and any(q in F and is_lead_face(F[q], runs)
                               for q in planar.vertices[v].incident_faces):
            x, y = planar.vertices[v].xy
            pts.append(((x - x0) * dx + (y - y0) * dy, float(levels[v])))
    return lead_section(pts)


def _on_standing_edges(planar: PlanarMap, f, own: _t.AbstractSet[str],
                       levels: _t.Mapping[int, float], reach: float, standing: bool = True
                       ) -> dict[int, tuple[int, int, float, float]]:
    """``{v: (a, b, u, distance)}`` for each unknown vertex of ``f`` within
    ``reach`` of an edge ``a``-``b`` of ANOTHER face — whose two ends are
    constants (``standing``), else one with an unknown end (a follower's:
    a run-out of the same stage) — the nearest such edge, the fraction
    ``u`` of its foot along it, and the distance.  Within the stand-off the
    bank's node stands ON that edge (the rim rule of
    ``pipeline/stage_one_map.late_rim_levels``, here for a follower's own
    node the arrangement notched off the edge; MEASURED, KCLT, lane lramp2:
    bank nodes beside the apron ``pav14``'s edge took their DEM, 0.95-2.38 m
    off the apron's edge, four mid-edge steps; lane l1093r3: a bank node
    beside the pad road ``-8201``'s edge took its DEM, a 5.18 m coverage
    join); farther out a standing edge is what the bank banks off (#1093
    round 3: the foot's held ground, or a standing neighbour)."""
    import shapely
    xy = planar.vertices
    vs = [v for v in face_vertex_set(planar, f) if v not in levels]
    if not vs:
        return {}
    box = shapely.box(*shapely.MultiPoint([xy[v].xy for v in vs]).bounds).buffer(reach)
    F = planar.faces
    segs = []
    for e in planar.edges.values():
        if (e.a in levels and e.b in levels) != standing:
            continue
        sides = [F[q] for q in (e.left_face, e.right_face) if q is not None and q in F]
        if not sides or all(str(q.ref) in own for q in sides):
            continue
        line = shapely.LineString([xy[e.a].xy, xy[e.b].xy])
        if line.intersects(box):
            segs.append((line, e.a, e.b))
    out: dict[int, tuple[int, int, float, float]] = {}
    for v in vs:
        p = shapely.Point(xy[v].xy)
        near = [sab for sab in segs if v not in (sab[1], sab[2])]
        best = min(near, key=lambda sab: sab[0].distance(p), default=None)
        if best is None or best[0].distance(p) > reach:
            continue
        line, ea, eb = best
        u = line.project(p, normalized=True) if line.length > 0.0 else 0.0
        out[v] = (ea, eb, float(u), float(line.distance(p)))
    return out


def _weld_row(v: int, a: int, b: int, u: float, levels: _t.Mapping[int, float], src):
    """``z_v = (1 - u) z_a + u z_b``: a node ON the edge ``a``-``b``, the
    edge's known ends moved to the row's bound."""
    terms, rhs = [(v, 1.0)], 0.0
    for q, c in ((a, 1.0 - u), (b, u)):
        if q in levels:
            rhs += c * float(levels[q])
        elif c != 0.0:
            terms.append((q, -c))
    return Linear(tuple(terms), rhs, rhs, src)


def _bank_rows(planar: PlanarMap, law: Law, runs: _t.Mapping[str, tuple],
               levels: _t.Mapping[int, float], seen: set[int], dem, rep: dict) -> list:
    """THE STRIP'S BANK LIES ON ITS 1:3 LINE TO THE GROUND (#1093; RULINGS
    2026-10-20aw trial, 20ay "no visible edge"): every unknown vertex of a
    run-out's bank ``runout:<k>#collar`` (``classify/ramp_runout``, minted to
    its daylight line) takes ONE design row at its own raw ground, clamped
    into the 1:3 cone off the nearest point ``q`` of its strip —
    ``clamp(DEM(v), z(q) - k d, z(q) + k d)``, ``d = |v - q|``, ``z(q)`` the
    strip's profile there.  At the daylight line that is the DEM: the toe is
    on the ground (lane l1093b's bank had no such row; its toe stood
    -2.00 / +2.37 m off the DEM).  The collar's hard 1:3 rows stay
    (``constraints/platform._with_runouts``)."""
    import shapely
    from shapely.geometry import Point, Polygon
    from shapely.ops import nearest_points

    from ..model.planar import is_collar_ref, platform_ref_of
    if dem is None:
        return []
    k = float(law.tables.emit.design.bank_slope)
    g = float(law.tables.emit.road_contact.ramp_grade)
    notch = stand_off_m(law)
    bank_max = max(notch, float(law.tables.structures.building_pad.platform_collar_max_m))
    F = planar.faces
    strips: dict[str, list] = {}
    for f in F.values():
        if str(f.ref) in runs and f.role == "service_road":
            strips.setdefault(str(f.ref), []).append(
                (f, Polygon([planar.vertices[v].xy for v in planar.ring_vertices(f.ring)])))
    out: list = []
    for f in sorted(F.values(), key=lambda q: q.id):
        if not is_collar_ref(f.ref):
            continue
        sref = platform_ref_of(f.ref)
        r = runs.get(sref)
        if r is None or sref not in strips:
            continue
        rep["bank_faces"] += 1
        x0, y0, dx, dy, z0, d0 = r
        body = shapely.union_all([q for _f, q in strips[sref]])
        lead = lead_section([p for sf, _q in strips[sref] for p in _lead(planar, sf, r, levels)])
        src = Source(GEN, BANK_RULING, (f"face:{f.id}", str(f.ref)))
        own = {str(f.ref), sref}
        edge = _on_standing_edges(planar, f, own, levels, bank_max)
        weld = _on_standing_edges(planar, f, own, levels, notch, standing=False)
        for v in sorted(face_vertex_set(planar, f)):
            # a vertex another face shares is that face's (a pad road, a
            # lot): the bank lies between them, it never lifts them
            if v in levels or v in seen or any(
                    q in F and str(F[q].ref) not in own for q in planar.vertices[v].incident_faces):
                continue
            seen.add(v)
            x, y = planar.vertices[v].xy
            q = nearest_points(body, Point(x, y))[0]
            d = float(q.distance(Point(x, y)))
            sq = max(0.0, (q.x - x0) * dx + (q.y - y0) * dy)
            zq = strip_level(sq, z0, d0, axis_ground(dem, x0, y0, dx, dy), g, lead)
            # the bank banks off what it lies against: its strip, or the
            # nearer STANDING edge of another face (the foot's held ground,
            # a neighbour) — on that edge within the stand-off
            e, w = edge.get(v), weld.get(v)
            if w is not None and (e is None or w[3] < e[3]):
                # on a FOLLOWER's edge: the node rides it, whatever it solves to
                out.append(_weld_row(v, w[0], w[1], w[2], levels, src))
                continue
            if e is not None:
                ze = float(levels[e[0]]) + e[2] * (float(levels[e[1]]) - float(levels[e[0]]))
            if e is not None and e[3] <= notch:
                t = ze
            else:
                if e is not None and e[3] < d:
                    zq, d = ze, e[3]
                t = min(zq + k * d, max(zq - k * d, float(dem.z(x, y))))
            out.append(Linear(((v, 1.0),), t, t, src))
    rep["bank_rows"] = len(out)
    return out


#: The ruling head of a run-out BANK's row (#1093; RULINGS 2026-10-20aw trial).
BANK_RULING = ("roads.ramp_runout ramp foot to raw DEM, the strip's 1:3 bank to the ground "
               "(owner 2026-10-20aw trial, 20ay; issue #1093)")


#: The ruling head of a LANDING run-out's level row (#711).
LANDING_RUNOUT_RULING = ("roads.ramp_runout landing run-out at road grade "
                         "(owner 2026-10-14c (5) at a 10-03e landing; issue #711)")


def _dz_at(profile: _t.Sequence[tuple[float, float]], s: float) -> float:
    """A long section's value at ``s``: linear between its samples, its
    last value beyond."""
    if s <= profile[0][0]:
        return float(profile[0][1])
    for (s0, z0), (s1, z1) in zip(profile, profile[1:], strict=False):
        if s <= s1:
            t = 0.0 if s1 <= s0 else (s - s0) / (s1 - s0)
            return float(z0 + t * (z1 - z0))
    return float(profile[-1][1])


def _chord_rows(planar: PlanarMap, sides: _t.Mapping[bool, list], cap: float,
                xcap: float, src) -> list:
    """The strip's own CHORDS: along each side, consecutive vertices by
    station at the road cap; across, a vertex and the other side's vertex
    at its station (within one metre) at the cross-fall cap.  The level
    rows bound the strip against its landing; these bound it between its
    own vertices (MEASURED, HECA: a 19.6 % chord inside the bounds)."""
    xy = planar.vertices
    rows: list = []

    def d(a: int, b: int) -> float:
        (ax, ay), (bx, by) = xy[a].xy, xy[b].xy
        return exact.hypot(ax - bx, ay - by)
    for pts in sides.values():
        pts = sorted(pts)
        rows.extend(Diff(a, b, cap, d(a, b), src) for (_s0, a), (_s1, b) in zip(pts, pts[1:])
                    if d(a, b) > 0.0)
    if xcap > 0.0 and len(sides) == 2:
        other = sorted(sides[False])
        for s0, a in sides[True]:
            near = min(other, key=lambda q: abs(q[0] - s0))
            if abs(near[0] - s0) <= 1.0 and d(a, near[1]) > 0.0:
                rows.append(Diff(a, near[1], xcap, d(a, near[1]), src))
    return rows


def landing_runout_rows(planar: PlanarMap, law: Law, airport=None) -> list:
    """THE LANDING'S RUN-OUT COMES DOWN AT ROAD GRADE (issue #711; owner
    RULINGS 2026-10-14c (5) at a 10-03e landing).  Every vertex of a run-out
    strip (``planar/landing_runout``, ``planar.registries.landing_runouts``),
    ``s`` its distance along the direction of travel from the foot's lip,
    takes ONE hard row against its block's DATUM COLUMN ``D`` (the
    landing's own row, ``constraints/platform.landing_rows``, is
    ``z_L - z_D = y``)::

        y + max(-cap * s, min(-g * s, dG(s) - g * s))  <=  z_v - z_D  <=  y

    — never above the landing; never below the design ramp off it (the
    shared ramp law's two profiles, ``geom/ramp_profile.ramp_delta``:
    toward the ground at ``g``, or closing the landing's offset over a
    ground ``dG`` falling away beside it), nor steeper than the road's own
    cap.  Linear in ``D``, so the strip follows the SOLVED landing wherever
    the solve holds its block.  ONE ceiling (a ``Band``)::

        z_v  <=  max(dem_axis(s), z_hi + profile(s)) + visual_m

    — the same profile off the HIGHEST level the solve may hold the landing
    at (``z_hi``: the predicted datum + its widest reach band + ``y``,
    ``planar/landing_runout``), or the raw ground on the strip's AXIS at
    that station once that profile has met it: the strip comes down onto
    its DEM by its end (the ground objective alone held HECA's strip end
    1.5 m over it, MEASURED, no row binding).  And the strip's own CHORDS
    (:func:`_chord_rows`).  Like the landing's, a stage-2 row:
    ``D`` is stage 1's constant, nothing airside follows the strip.  A
    vertex of a rigid face other than a bank of its own (the landing's
    collar, the strip's side bank ``<run-out>#collar``) — the landing
    platform, another pad — is not the strip's."""
    from ..law.tables import is_rigid_role
    from ..model.planar import COLLAR_SUFFIX
    from ..model.platform import datum_vertices
    STATS.pop("landing_runout_rows", None)
    runouts = planar.registries.landing_runouts
    if not runouts:
        return []
    held = datum_vertices(planar, law)
    band = float(law.tables.emit.cockpit.visual_m)
    from ..law.tables import role_cap
    rc = role_cap(law, "service_road")
    xcap = float(rc.transverse) if rc is not None else 0.0
    F = planar.faces
    rows: list = []
    seen: set[int] = set()
    n = n_none = 0
    lv = None
    for f in sorted(F.values(), key=lambda q: q.id):
        rec = runouts.get(str(f.ref))
        if rec is None or f.role != "service_road":
            continue
        dv = held.get(rec["block"])
        y_rec = float(rec["y"])
        if rec.get("from_level"):
            # a lower REGION's road run-out climbs off the LEVEL itself,
            # whatever holds it (a block's datum, a group's zero): ``D`` is
            # one of the level's own rigid vertices and ``y`` is 0
            if lv is None:
                from .platform import landing_vertices
                lv = landing_vertices(planar)
            got = level_vertex(planar, rec.get("level") or rec["landing"], lv)
            dv, y_rec = (got, 0.0) if got is not None else (None, y_rec)
        if dv is None:
            n_none += 1
            continue
        n += 1
        banks = {rec["landing"] + COLLAR_SUFFIX, str(f.ref) + COLLAR_SUFFIX}
        (x0, y0), (dx, dy) = rec["lip"], rec["dir"]
        g, cap, y = float(rec["g"]), float(rec["cap"]), y_rec
        # a run-out that CLIMBS out of a lower region (``sign`` -1,
        # ``planar/cut_runout`` roads): every row mirrored -- never below the
        # level, never above the design ramp up off it, a floor for the band
        sg = -1.0 if float(rec.get("sign", 1.0)) < 0.0 else 1.0
        w = float(rec.get("width_m", 0.0))
        sides: dict[bool, list[tuple[float, int]]] = {}
        z_hi = float(rec["z0_pred"]) + sg * float(rec.get("reach_m", 0.0))
        src = Source(GEN, LANDING_RUNOUT_RULING,
                     (f"face:{f.id}", str(f.ref), f"landing:{rec['landing']}"))
        own = rec.get("design") is not None
        for v in sorted(face_vertex_set(planar, f)):
            # a span floor YIELDS at its rim: a vertex it shares with any
            # other face (a road, a lot) is that face's, never pulled down
            # into the cut (``planar/span_floor``)
            if v in seen or v == dv or any(
                    q in F and str(F[q].ref) not in banks and (
                        is_rigid_role(law, F[q].role) or (own and str(F[q].ref) != str(f.ref)))
                    for q in planar.vertices[v].incident_faces):
                continue
            seen.add(v)
            x, yy = planar.vertices[v].xy
            s = max(0.0, (x - x0) * dx + (yy - y0) * dy)
            dg = _dz_at(rec["ground"], s)
            design = rec.get("design")
            # a span floor (``planar/span_floor``) carries its own long
            # section, held under the decks it passes: the strip rides it
            prof = (_dz_at(design, s) if design else
                    sg * max(-cap * s, min(-g * s, sg * dg - g * s)))
            rows.append(Linear(((v, 1.0), (dv, -1.0)), *sorted((y + prof, y)), src))
            if design:
                if abs(t := -(x - x0) * dy + (yy - y0) * dx) >= 0.25 * w:
                    sides.setdefault(t > 0.0, []).append((s, v))
                continue
            # the ceiling: the same profile off the HIGHEST level the solve
            # may hold the landing at, or the vertex's own ground where that
            # profile has met it — so the strip comes down onto its DEM by
            # its end however the solved datum falls inside its reach band
            # the ground the ceiling reads is the AXIS's at this station
            # (``ground``), never the vertex's own: the cross-fall cap holds
            # the two sides together and a ceiling off each side's DEM
            # contested it (MEASURED, HECA: 0.26-0.43 m cross rows relaxed)
            dem = rec.get("dem0")
            if dem is not None and sg > 0.0:
                hi = max(float(dem) + dg, z_hi + prof) + band
                rows.append(Band(v, None, hi, src))
            elif dem is not None:
                lo = min(float(dem) + dg, z_hi + prof) - band
                rows.append(Band(v, lo, None, src))
            t = -(x - x0) * dy + (yy - y0) * dx
            if abs(t) >= 0.25 * w:
                sides.setdefault(t > 0.0, []).append((s, v))
        rows.extend(_chord_rows(planar, sides, cap, xcap, src))
    STATS["landing_runout_rows"] = {"runouts": n, "runouts_no_datum": n_none,
                                    "rows": len(rows)}
    return rows


def level_vertex(planar: PlanarMap, ref: str,
                 landings: "_t.Mapping[str, _t.Sequence[int]] | None" = None) -> "int | None":
    """One rigid vertex of the level ``ref`` a run-out climbs off: a
    registered landing's (``platform.landing_vertices``), else the lowest
    vertex id of the faces whose base ref is ``ref`` (a group's level piece,
    ``classify/level_pieces``); ``None`` when no face holds it."""
    from ..model.planar import is_bank_ref, pad_base_ref
    got = (landings or {}).get(ref)
    if got:
        return int(sorted(got)[0])
    vs = [v for f in planar.faces.values()
          if pad_base_ref(f.ref) == ref and not is_bank_ref(f.ref)
          for v in face_vertex_set(planar, f)]
    return int(min(vs)) if vs else None


def _row_vs(row) -> tuple[int, ...]:
    """Every vertex a row names (``Pin``/``Band``, ``Diff``/``Offset``,
    ``Linear``, ``Flat``)."""
    if hasattr(row, "v"):
        return (int(row.v),)
    if hasattr(row, "a") and hasattr(row, "b"):
        return (int(row.a), int(row.b))
    if hasattr(row, "terms"):
        return tuple(int(v) for v, _c in row.terms)
    return tuple(int(v) for v in getattr(row, "group", ()))


def runout_exempt(rows: list, planar: PlanarMap) -> tuple[list, int]:
    """A MAPPED ROAD ON A LANDING'S RUN-OUT RIDES IT (#711; RULINGS 14i "the
    road carries the run-out", option 3 "where a mapped road dead-ends at
    the landing the run-out starts there"): the §37 ramp rows
    (``constraints/road_ramp``: the target and the ceiling off the road's
    DEM-based profile) of every vertex the strip holds are withdrawn — the
    run-out's own rows (:func:`landing_runout_rows`) are that vertex's
    road-grade profile.  MEASURED (HECA, ``small_roads:-3964`` / ``-19455``
    inside ``runout:building4/landing3``): 8 ramp-ceiling rows relaxed by
    6.4-12.5 m against the strip.  ``(rows, withdrawn)``."""
    # a ramp foot's run-out (``runout_rows``, #1093) the same: its own
    # profile rows are the road-grade profile of every vertex it holds —
    # MEASURED (KCLT, ``runout:1``): the §37 target off the DEM held the
    # strip's mid vertex 1.9 m under its run-out profile
    late = getattr(planar, "ramp_runouts", None) or {}
    runouts = {**planar.registries.landing_runouts, **late}
    from .road_ramp import GEN as _ROAD_RAMP
    if not runouts:
        return rows, 0
    held = {v: str(f.ref) in late for f in planar.faces.values() if str(f.ref) in runouts
            for v in face_vertex_set(planar, f)}
    if not held:
        return rows, 0
    # a §37 (9) join on the LAST stage's run-out stays in the set: that stage
    # releases it and records the yield (``late_stage.follower_join_yields``),
    # so the core's ribbon takes the level the run-out solves to
    out = [r for r in rows if not (
        r.source.generator == _ROAD_RAMP and all(v in held for v in _row_vs(r))
        and not (isinstance(r, Pin) and held[int(r.v)]))]
    return out, len(rows) - len(out)

