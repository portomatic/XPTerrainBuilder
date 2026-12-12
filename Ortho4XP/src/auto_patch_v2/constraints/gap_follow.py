"""CONNECTED GROUNDSIDE PAVEMENT IS ONE SURFACE (owner RULINGS 2026-12-12c /
12f / 12i-12n; spec ``groundside-all-pavement-one-solve-spec-20261212.md``
2.3-2.7).

A pack pavement piece (``classify/gap_mint``, ref ``gap:<k>``) and a lot stand
OFF every other cell by the mint's stand-off, so no generator that reads a
shared rim ties them to the pad, road, lot or piece beside them: alone they
follow the terrain and the stand-off becomes a step.  They are unknowns of
stage 2 with the roads, and every contact across the stand-off takes one row
here, the one generator of that relation:

* A FIXED HOLDER -- a ring edge with a solved end (stage 1) or a pad of record
  at its level: ``|z_v - z_ring| <= cap x d``, one term, ``cap`` the tighter of
  the two faces' own and ``d`` counted from the set-back beside a pad (the
  piece meets the pad AT the pad's level).  Where two holders a vertex reaches
  disagree by more than it can span, each keeps its own row and the conflict
  is named: the surface cannot join them there.
* A PAD ONLY WHERE IT IS TOUCHED (12j, 12n): by the road that serves the
  pavement at that contact entering THAT pad (``airport/pad_exits.
  road_touch``), or by pavement no road touches.  Otherwise the pavement runs
  ALONGSIDE: no row, the difference at the rim is ground (the podium edge),
  listed.
* A FREE PAD touched the same way (``constraints/free_pads``, 12k): the same
  bound against the pad's rim, both unknown, TWO-WAY -- the pad follows.  A
  road that enters it and shares no rim vertex with it takes the one row at
  its nearest point.
* ROAD, LOT OR PIECE AGAINST THE OTHER, both unknown: the same bound between
  the vertex and the other ring's nearest point, TWO-WAY -- the surfaces meet.
  Beside a DEAD-END STUB (12h) too: the stub's own floor and ceiling at its
  terrain (``road_ramp.raise_targets``) outrank the contact, so the pavement
  follows.  Never a one-way row: the stub hangs on the road network the
  pavement hangs on too, its leader depends on its follower and the lag runs
  away (HECA: 139 rows, 21 m a round).

Never a contact: across a declared wall's line (``road_terrace['wall']``) or
the ring's DROP edge (``model/planar.drop_edges``); the cells BEHIND a declared
step -- a structure's floor and ramp cells and its wall void
(:class:`BehindStep`); what binds there is the structure's RIM at ground.

The car lots' stage (``constraints/car_lot_follow``) reads the same rings,
bounds and one-term row."""
from __future__ import annotations

import typing as _t

import shapely
from shapely.strtree import STRtree

from ..law import Law
from ..law.tables import (gap_standoff_m, is_rigid_role, role_cap,
                          snap_margin_m)
from ..model.constraints import Linear, Source
from ..model.planar import (PlanarMap, face_edge_ids as _edges,
                            face_vertex_set as _vertices, is_bank_ref, is_gap_ref,
                            is_group_pad_ref, pad_block)

__all__ = ["GEN", "RULING", "MEETS_RULING", "BehindStep", "Contact",
           "standing_rings", "bound_row", "reach_m", "connected_pavement",
           "contact_rows"]

GEN = "gap_follow"
RULING = "gap_piece follows its standing neighbour across the stand-off (owner 2026-10-04o)"
MEETS_RULING = "connected pavement meets across the stand-off (owner 2026-12-12c)"
#: a ring nearer than this is the piece's OWN rim (the apron it welds to)
_OWN_RIM_M = 0.3


class BehindStep(_t.NamedTuple):
    """THE ROLES BEHIND A DECLARED STEP (module docstring, R1) as the caller
    reads them from their owners — ``emit/graded.FLOOR_ROLES`` and the wall
    void's ``planar/basins.WALL_ROLE`` (``pipeline/connected_pavement.BEHIND_STEP``)."""

    floors: frozenset[str]   #: a structure's floor and ramp roles
    void: str                #: the wall void's role

    def edges_not_rim(self, faces) -> set[int]:
        """The edges that are NOT a structure's rim at ground: every edge of
        a floor / ramp cell, and every edge two cells behind the step share
        (the wall's foot, the seam between two wall parts)."""
        seen: set[int] = set()
        out: set[int] = set()
        for f in faces:
            if f.role in self.floors:
                out |= _edges(f)
            elif f.role == self.void:
                own = _edges(f)
                out |= own & seen
                seen |= own
        return out


def reach_m(law: Law, pad: bool = False) -> float:
    """The stand-off (``classify/gap_mint``: pad set-back + snap margin + one
    identity cell) plus one more identity cell for the snap.

    ``pad`` — THE REACH OF A PAD RING COVERS THE PIECE'S STAND-OFF AT THAT
    PAD (spec §62 (3) R-D rule 1; owner RULINGS 2026-10-09d (1) / 09f "a gap
    part welds to a pad wherever the pad's level is reachable inside the
    part's cap"): the stand-off itself (``law.tables.gap_standoff_m``, the
    mint's own value) plus the noding margin the mesh adds to it — the snap
    margin and two identity cells.  A pad's rim is a FIXED CONTACT of the
    part beside it, and the edge read found the nearest part vertex up to
    3 m off the rim, past the plain reach: with no follow row it followed
    its other stations and stood metres off the pad."""
    ident = float(law.tables.emit.identity.min_distinct_spacing_m)
    if pad:
        return gap_standoff_m(law) + snap_margin_m(law) + 2.0 * ident
    return float(law.tables.structures.building_pad.groundside_cutback_m) \
        + snap_margin_m(law) + 2.0 * ident


class _StandingRings(_t.NamedTuple):
    """THE FIXED RINGS A FOLLOWER READS (:func:`standing_rings`): one line per
    ring edge with a fixed end, its ``meta`` ``(name, z_a, z_b, cap, pad)``,
    the indices of the road rings' lines, and the DROP edges (owner RULINGS
    2026-10-20d) with their ring names."""

    lines: _t.Any
    meta: list
    road_i: list[int]
    drops: _t.Any
    drop_names: list[str]
    knife: float

    def bounds(self, pt, reach: float, reach_pad: float,
               tree: STRtree, drop_tree: STRtree | None) -> dict[str, tuple]:
        """``{ring: (d, z, allow, foot)}`` for the point ``pt``: each ring
        within its reach (a pad's covers the stand-off, R-D) at its NEAREST
        line — the level ``z`` at the foot, the allowance ``cap x d`` (from
        the set-back for a pad) — less the own rim and every ring whose
        nearest edge here is its drop."""
        best: dict[str, tuple] = {}
        for k in tree.query(pt, predicate="dwithin", distance=max(reach, reach_pad)).tolist():
            line = self.lines[k]
            name, za, zb, cap, pad = self.meta[k]
            d = float(shapely.distance(line, pt))
            if d < _OWN_RIM_M or (not pad and d > reach):
                continue
            if name not in best or d < best[name][0]:
                length = float(shapely.length(line))
                t = float(shapely.line_locate_point(line, pt)) / length if length else 0.0
                at = shapely.line_interpolate_point(line, t, normalized=True)
                best[name] = (d, (1.0 - t) * za + t * zb,
                              cap * (max(0.0, d - self.knife) if pad else d), (at.x, at.y))
        if drop_tree is not None and best:
            # a ring whose NEAREST edge here is its drop binds nothing here
            # (never the next edge along it)
            for k in drop_tree.query(pt, predicate="dwithin",
                                     distance=max(reach, reach_pad)).tolist():
                n_ = self.drop_names[int(k)]
                if n_ in best and float(shapely.distance(self.drops[int(k)], pt)) < best[n_][0]:
                    best.pop(n_)
        return best


def standing_rings(planar: PlanarMap, law: Law, fixed: _t.Mapping[int, float],
                   cap_p: float, skip: _t.Callable[[_t.Any], bool],
                   behind_step: BehindStep | None = None) -> _StandingRings | None:
    """The fixed rings of every face ``skip`` does not name, each edge with
    a fixed end bound at that end (``cap`` the tighter of ``cap_p`` and the
    ring's own); ``None`` when there is none.  A floor cell behind a
    declared step binds nothing, a wall void only its rim (R1)."""
    faces = planar.faces
    V = planar.vertices
    floors = behind_step.floors if behind_step else frozenset()
    not_rim = behind_step.edges_not_rim(faces.values()) if behind_step else set()
    from .roads import road_family_roles
    road_roles = frozenset(road_family_roles(law))
    from ..model.planar import drop_edges
    walled = drop_edges(planar)
    segs, meta, road_i, drop_segs, drop_names = [], [], [], [], []
    for f in faces.values():
        if skip(f) or f.role in floors:
            continue
        rc = role_cap(law, f.role)
        cap = min(cap_p, float(rc.longitudinal)) if rc and rc.longitudinal else cap_p
        pad = is_rigid_role(law, f.role)
        for e in _edges(f):
            if e in not_rim:
                continue
            ed = planar.edges[e]
            if frozenset((ed.a, ed.b)) in walled:
                drop_segs.append([V[ed.a].xy, V[ed.b].xy])
                drop_names.append(f"{f.role}:{str(f.ref).split('#')[0]}")
                continue
            # a follower follows every FIXED point of a neighbouring ring:
            # an edge with one fixed end binds at that end
            ends = [v for v in (ed.a, ed.b) if v in fixed]
            if ends:
                p, q = ends[0], ends[-1]
                segs.append([V[p].xy, V[q].xy])
                meta.append((f"{f.role}:{str(f.ref).split('#')[0]}",
                             float(fixed[p]), float(fixed[q]), cap, pad))
                if f.role in road_roles:
                    road_i.append(len(segs) - 1)
    if not segs:
        return None
    knife = float(law.tables.structures.building_pad.groundside_cutback_m) \
        + snap_margin_m(law)
    return _StandingRings(shapely.linestrings(segs), meta, road_i,
                         shapely.linestrings(drop_segs) if drop_segs else None,
                         drop_names, knife)


class Contact(_t.NamedTuple):
    """ONE CONTACT ACROSS THE STAND-OFF: vertex ``v`` of pavement face
    ``face`` against face ``other``'s nearest point, ``t`` along its edge
    ``(a, b)``, bound within ``cap x d`` (``d`` from the set-back beside a pad)."""

    v: int
    face: int
    other: int
    a: int
    b: int
    t: float
    d: float
    cap: float


def connected_pavement(planar: PlanarMap, law: Law) -> tuple[list, list, list]:
    """``(the pack pieces, the lots, the roads)`` of the map: the groundside
    pavement stage 2 solves as one surface (a later stage's own cells --
    a ramp foot's run-out, a car lot -- are none)."""
    from ..model.planar import is_car_lot_ref, runout_faces
    from .groundside import groundside_face_roles
    from .roads import road_family_roles
    later = {f.id for f in runout_faces(planar)}
    roads_r, side = frozenset(road_family_roles(law)), frozenset(groundside_face_roles(law))
    pieces, lots, roads = [], [], []
    for f in sorted(planar.faces.values(), key=lambda q: q.id):
        if f.id in later or is_car_lot_ref(f.ref) or is_bank_ref(f.ref):
            continue
        if is_gap_ref(f.ref):
            pieces.append(f)
        elif f.role in roads_r:
            roads.append(f)
        elif f.role in side and not is_rigid_role(law, f.role):
            lots.append(f)
    return pieces, lots, roads


def _wall_tree(planar: PlanarMap) -> STRtree:
    """The declared walls' lines (``road_terrace['wall']``)."""
    walls = (getattr(planar, "road_terrace", None) or {}).get("wall") or {}
    return STRtree([shapely.make_valid(shapely.Polygon(r["line"]))
                    for _k, r in sorted(walls.items()) if len(r.get("line") or ()) >= 4])


class _Rims:
    """The ring edges of ``faces``, asked for the contacts of a vertex: the
    nearest edge per ``key(face)`` within ``reach``, never a drop edge, never
    across a wall and never across a ``through`` pavement carrying both: a road's
    far kerb is the road's own surface, bound by the road's own rows, and the
    lot beyond it is met through the road."""

    def __init__(self, planar: PlanarMap, law: Law, faces, walls: STRtree,
                 reach: float, setback: float, key, through=()) -> None:
        from ..model.planar import drop_edges
        self.V, self.reach, self.setback, self.walls = planar.vertices, reach, setback, walls
        self.cap = {f.id: cap_of(law, f.role) for f in faces}
        self.key = {f.id: key(f) for f in faces}
        self.drops = drop_edges(planar)
        self.own, self.ends = [], []
        for f in faces:
            for e in sorted(_edges(f)):
                self.own.append(f.id)
                self.ends.append((planar.edges[e].a, planar.edges[e].b))
        self.lines = shapely.linestrings(
            [[self.V[a].xy, self.V[b].xy] for a, b in self.ends]) if self.ends else []
        self.tree = STRtree(self.lines)
        self.through = frozenset(through)

    def _one_sheet(self, v: int, at: _t.Iterable[int]) -> bool:
        """Does one pavement carry the vertex and the ends ``at`` it meets?"""
        near = self.through.intersection(self.V[v].incident_faces)
        for q in at:
            near = near.intersection(self.V[q].incident_faces) if near else near
        return bool(near)

    def contacts(self, todo: _t.Sequence[tuple[int, int]], caps: _t.Mapping[int, float],
                 of: _t.Mapping[int, _t.AbstractSet]) -> _t.Iterator[Contact]:
        """The contacts of every ``(vertex, its face)`` of ``todo`` with the
        rings whose key is not in ``of[vertex]`` (the faces carrying it)."""
        if not todo or not self.ends:
            return
        pts = shapely.points([self.V[v].xy for v, _f in todo])
        pi, li = self.tree.query(pts, predicate="dwithin", distance=self.reach)
        dist = shapely.distance(pts[pi], [self.lines[k] for k in li.tolist()])
        along = shapely.line_locate_point([self.lines[k] for k in li.tolist()], pts[pi],
                                          normalized=True)
        best: dict[tuple[int, _t.Any], tuple[float, int]] = {}
        for i, k, d, t in zip(pi.tolist(), li.tolist(), dist.tolist(), along.tolist()):
            a, b = self.ends[k]
            if self.through and self._one_sheet(
                    todo[i][0], ([a] if t < 1.0 else []) + ([b] if t > 0.0 else [])):
                continue
            at = (i, self.key[self.own[k]])
            if at[1] not in of[todo[i][0]] and (at not in best or (d, k) < best[at]):
                best[at] = (d, k)
        for (i, _key), (d, k) in sorted(best.items(), key=lambda q: (q[0][0], q[1][1])):
            (v, face), (a, b) = todo[i], self.ends[k]
            if frozenset((a, b)) in self.drops or (d > 0.0 and len(self.walls.query(
                    shapely.shortest_line(pts[i], self.lines[k]), predicate="intersects"))):
                continue
            t = float(shapely.line_locate_point(self.lines[k], pts[i], normalized=True))
            cap = self.cap[self.own[k]] or caps[face]
            yield Contact(v, face, self.own[k], a, b, t, max(0.0, d - self.setback),
                          min(caps[face], cap))


def cap_of(law: Law, role: str) -> float:
    """The role's own longitudinal cap, 0 without one (a pad)."""
    c = role_cap(law, role)
    return float(c.longitudinal) if c and c.longitudinal else 0.0


class SideRoad:
    """THE ROAD THAT SERVES A PIECE OR A LOT AT ONE CONTACT: the nearest road
    ribbon among those the face touches (a shared rim, or across the stand-off)."""

    def __init__(self, planar: PlanarMap, roads) -> None:
        self.V, self.pm = planar.vertices, planar
        self.road = {f.id: f for f in roads}
        self.touched: dict[int, set[int]] = {}
        self._plan: dict[int, _t.Any] = {}

    def at(self, v: int, face: int):
        """The road face serving ``face`` at ``v``, ``None`` where no road touches it."""
        pt = shapely.Point(self.V[v].xy)
        got = min(sorted(self.touched.get(face) or ()), default=None,
                  key=lambda j: float(shapely.distance(self._of(j), pt)))
        return None if got is None else self.road[got]

    def _of(self, j: int):
        if j not in self._plan:
            f = self.road[j]
            self._plan[j] = shapely.make_valid(shapely.Polygon(
                [self.V[u].xy for u in self.pm.ring_vertices(f.ring)],
                [[self.V[u].xy for u in self.pm.ring_vertices(h)] for h in f.holes]))
        return self._plan[j]


def contact_rows(planar: PlanarMap, law: Law, fixed: _t.Mapping[int, float],
                 enters: _t.Callable[[_t.Any, str], bool],
                 behind_step: BehindStep | None = None,
                 free: _t.Container[str] = ()) -> tuple[list[Linear], dict]:
    """THE ROWS OF THE CONNECTED PAVEMENT (module docstring) and the report:
    ``meets`` the pavement|pavement :class:`Contact`s, ``holds`` ``(vertex,
    level, allowance, holder)`` per fixed holder touched, ``touches`` /
    ``alongside`` the :class:`Contact`s with a pad it touches or passes,
    ``welds`` those of ``touches`` with a pad block of ``free``.
    ``fixed``: the levels of stage 1 and of the pads of record;
    ``enters(road face, pad block)``: the touch reader's answer
    (``airport/pad_exits.road_touch``).  A contact with a
    pad neither in ``fixed`` nor ``free`` takes no row."""
    pieces, lots, roads = connected_pavement(planar, law)
    sheet, net = [*pieces, *lots], [*pieces, *lots, *roads]
    rep: dict = {"meets": [], "holds": [], "touches": [], "alongside": [], "welds": []}
    if not net:
        return [], rep
    F, walls = planar.faces, _wall_tree(planar)
    caps = {f.id: cap_of(law, f.role) for f in net}
    pads = [f for f in F.values() if is_rigid_role(law, f.role)
            and not (is_bank_ref(f.ref) or is_group_pad_ref(f.ref))]
    of: dict[int, set] = {}
    for f in net:
        for v in _vertices(planar, f):
            of.setdefault(v, set()).add(f.id)
    for f in pads:
        for v in _vertices(planar, f):
            of.setdefault(v, set()).add(pad_block(f.ref))
    road_ids = {f.id for f in roads}
    knife = float(law.tables.structures.building_pad.groundside_cutback_m) + snap_margin_m(law)
    on_sheet = sorted({(v, f.id) for f in sheet for v in _vertices(planar, f)})
    # the pavement with itself: from the sheet's vertices against every ring,
    # from the roads' against the sheet's
    pave = _Rims(planar, law, net, walls, reach_m(law), 0.0, lambda f: f.id, caps)
    side = _Rims(planar, law, sheet, walls, reach_m(law), 0.0, lambda f: f.id, caps)
    meets = [*pave.contacts(on_sheet, caps, of),
             *side.contacts(sorted({(v, f.id) for f in roads for v in _vertices(planar, f)}),
                            caps, of)]
    serve = SideRoad(planar, roads)
    for v, f in on_sheet:
        serve.touched.setdefault(f, set()).update(road_ids.intersection(
            q for q in of[v] if isinstance(q, int)))
    for c in meets:
        for f, j in ((c.face, c.other), (c.other, c.face)):
            if j in road_ids and f not in road_ids:
                serve.touched.setdefault(f, set()).add(j)
    rows: list[Linear] = []
    seen: set[tuple] = set()
    for c in meets:
        terms = _meeting_terms(c)
        if all(v in fixed for v, _w in terms) or (c.v, c.a, c.b) in seen:
            continue
        seen.add((c.v, c.a, c.b))
        src = (f"face:{c.face}", str(F[c.face].ref), str(F[c.other].ref))
        allow = c.cap * c.d
        rows.append(Linear(terms, -allow, allow, Source(GEN, MEETS_RULING, src)))
        rep["meets"].append(c)
    holds: dict[int, dict[str, tuple]] = {}
    rims = _Rims(planar, law, pads, walls, reach_m(law, pad=True), knife,
                 lambda f: pad_block(f.ref))
    for c in rims.contacts(on_sheet, caps, of):
        road = serve.at(c.v, c.face)
        ref = str(F[c.other].ref)
        touch = road is None or enters(road, pad_block(ref))
        rep["touches" if touch else "alongside"].append(c)
        if touch and pad_block(ref) in free:
            rep["welds"].append(c)
        elif touch and c.a in fixed and c.b in fixed and c.v not in fixed:
            holds.setdefault(c.v, {})[f"{F[c.other].role}:{ref.split('#')[0]}"] = (
                c.d, (1.0 - c.t) * fixed[c.a] + c.t * fixed[c.b], c.cap * c.d, None)
    rep["welds"] += _road_ends(rims, roads, planar, caps, of, enters, free, fixed)
    for c in rep["welds"]:
        allow = c.cap * c.d
        rows.append(Linear(_meeting_terms(c), -allow, allow, Source(
            GEN, MEETS_RULING, (f"face:{c.face}", str(F[c.face].ref), str(F[c.other].ref)))))
    _standing_holds(planar, law, fixed, on_sheet, caps, {f.id for f in (*net, *pads)},
                    behind_step, holds)
    for v, best in sorted(holds.items()):
        rep["holds"] += [(v, z, allow, name) for name, (_d, z, allow, _at) in sorted(best.items())]
        lo, hi = (max(z - a for _d, z, a, _p in best.values()),
                  min(z + a for _d, z, a, _p in best.values()))
        # two holders the stand-off cannot join keep a row each: the conflict
        # is named by the feasibility check, never split between them
        for part in ([best] if lo <= hi else [{n: b} for n, b in sorted(best.items())]):
            rows.append(bound_row(v, planar.vertices[v].xy, part, [], GEN, RULING))
    rep["rows"] = len(rows)
    return rows, rep


def _road_ends(rims: _Rims, roads, planar: PlanarMap, caps, of, enters,
               free: _t.Container[str], fixed: _t.Container[int]) -> list[Contact]:
    """The nearest contact of every road with each ``free`` pad block it
    enters and shares no rim vertex with."""
    on = {f.id: _vertices(planar, f) for f in roads}
    best: dict[tuple[int, str], Contact] = {}
    for c in rims.contacts(sorted((v, i) for i, vs in on.items() for v in vs), caps, of):
        block = pad_block(planar.faces[c.other].ref)
        if block not in free or c.v in fixed or not enters(planar.faces[c.face], block) \
                or any(block in of[v] for v in on[c.face]):
            continue
        at = (c.face, block)
        if at not in best or (c.d, c.v) < (best[at].d, best[at].v):
            best[at] = c
    return [c for _at, c in sorted(best.items())]


def _meeting_terms(c: Contact) -> tuple[tuple[int, float], ...]:
    """``z_v`` less the other ring's level at the foot."""
    return ((c.v, 1.0), *((u, -w) for u, w in ((c.a, 1.0 - c.t), (c.b, c.t)) if w > 1e-9))


def _standing_holds(planar: PlanarMap, law: Law, fixed, on_sheet, caps, skip,
                    behind_step, holds: dict) -> None:
    """The bounds of every other fixed ring -- airside pavement and ground, a
    structure's rim -- on the sheet's unknowns, into ``holds``."""
    from ..model.planar import is_car_lot_ref, runout_faces
    later = {f.id for f in runout_faces(planar)}
    by_cap: dict[float, list[int]] = {}
    for v, f in on_sheet:
        if v not in fixed:
            by_cap.setdefault(caps[f], []).append(v)
    reach, reach_pad = reach_m(law), reach_m(law, pad=True)
    for cap, vs in sorted(by_cap.items(), reverse=True):      # the stricter cap last
        rings = standing_rings(planar, law, fixed, cap, lambda f: f.id in skip or f.id in later
                               or is_car_lot_ref(f.ref) or is_group_pad_ref(f.ref), behind_step)
        if rings is None:
            continue
        tree = STRtree(rings.lines)
        drops = STRtree(rings.drops) if rings.drops is not None else None
        for v in sorted(set(vs)):
            got = rings.bounds(shapely.Point(planar.vertices[v].xy), reach, reach_pad,
                               tree, drops)
            if got:
                holds.setdefault(v, {}).update(got)


def bound_row(v: int, xy, best: _t.Mapping[str, tuple], conflicts: list,
              gen: str, ruling: str) -> Linear:
    """THE ONE-TERM FOLLOW ROW of vertex ``v`` from its ring bounds ``best``
    (:meth:`_StandingRings.bounds`): ``max(z - allow) <= z_v <= min(z +
    allow)``; where two fixed neighbours disagree the vertex stands BETWEEN
    them and the pair is appended to ``conflicts`` with both levels.  The
    row cites the two rings that bound it (the floor's, the ceiling's)."""
    lo_n, lo = max(((z - a, n) for n, (_d, z, a, _at) in best.items()))[::-1]
    hi_n, hi = min(((z + a, n) for n, (_d, z, a, _at) in best.items()))[::-1]
    if lo > hi:
        conflicts.append({
            "v": v, "xy": tuple(xy), "gap_m": round(lo - hi, 3),
            "upper": lo_n, "upper_m": round(best[lo_n][1], 3),
            "lower": hi_n, "lower_m": round(best[hi_n][1], 3)})
        lo, hi = hi, lo
    return Linear(((v, 1.0),), lo, hi, Source(gen, ruling, (lo_n, hi_n)))
