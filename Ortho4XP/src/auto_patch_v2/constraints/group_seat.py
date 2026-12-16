"""ONE SEAT PER OBJECT GROUP, CHOSEN BETWEEN THE STAGES, AND ITS PADS PINNED
TO IT (owner RULINGS 2026-12-04a (0)/(4), 12-04b, 12-04c, 12-04d, 12-07a (4),
12-07d principle 6; spec ``beta12-seating-core-20261207`` §3, round R2 G2a).

The airside is solved first (stage 1).  Between the stages every
non-excepted object group takes ONE zero ``z0`` -- the height of its
members' authored ``y = 0`` -- and every pad it owns is pinned at ``z0 +
y_k``, ``y_k`` the underside level of the group over that pad.  Stage 2 then
grades roads, lots and ground to the pads; the airside never moves (its
vertices are stage 2's constants and are never pinned here).

THE GROUPS are the GROUP RECORDS (``Airport.group_records``, built once at
the pack stage, ``airport/group_record``; RULINGS 2026-12-07g: the record's
``cls`` is the class).  An excepted class (``long_connector``, ``free_line``,
``soft``, ``pit``, ``shell``, ``bridge``, ``isolated``; 12-04a (5)/(6),
12-04c/d, 12-03d) takes no group zero and is counted.  A record's adapted
parts adapt per part and stay out of its maps and its seat (12-04k (1)); a
group is read through its underside maps (``GroupRecord.under_keys``).

THE PADS (``constraints/group_pads``): a pad is the group's whose cluster it
was minted for, at the level of the group's contact cells over it (an
unwitnessed outline addition at the record's root level, G2 of spec
``group-pads-architecture-review-20261215``); two pads of one group sharing
a vertex are one level.

THE SEAT, in the owner's order (review ``beta12-r2-review-20261207`` §4,
replacing core §3.2):

1. ``airside`` -- THE DOOR LINE (§2, 12-07a (4)): ``z0 = A - y``, ``y``
   the record's WALL door line (the modal bottom of its airside-facing
   walls) and ``A`` the median of stage 1's solved airside level at the
   airside face nearest each door cell (a HELD block's face reads its
   datum ``D``, the pavement solve's weld, 09-30f).  Its held pads are
   reported (``multi``; a storey off: ``held_off``, R4 G2c ties them).
   ONE HEIGHT (owner RULINGS 2026-12-13d (1)): where the group owns rows
   written whole at the zero their pack cut was read from (an object
   floor's seat, ``airport/object_floor.seat_records``), that zero ``F``
   places the group, so ``y`` is the airside-facing wall level (the door
   line or one of its ``others``) that puts ``z0`` within the visibility
   bar of ``F``, when one does (:func:`_floor_door`; KATL's terminal E: two
   wall levels 4.3 m apart, the modal one stood the group 4.3 m under its
   own floor rows).  Where none does the door line stands and the group
   is listed (``floor_off``).
2. ``held`` -- no door line: ``z0 = D - y_k`` of the held pad with the most
   contact cells; every other held witness is reported (``multi``), and
   two more than one storey apart and further than the airside pavement
   can join at its grade are a SEAT CONFLICT (12-04e): the group is not
   seated, pinned or published, and the build says so.
3. ``groundside`` / ``ground`` WITH PADS -- STAGE 2 places the group
   (:data:`FREE`), rigid; ``z0`` is read back off the solved pad (its
   estimate here: the largest groundside contact, else rule 3b, else the
   median ``DEM - y`` of its contacts).
3b. ``airside`` by CONTACT -- no door line, no held pad and no groundside
   contact, the group's largest contact touching the airside (12-04b (2)):
   ``z0`` the median of stage 1's level there less the contact's ``y``,
   read only at stations of the group's FLOOR (its root level, within
   ``LEVEL_DZ``) that stand on a body neither raised nor carried over a
   storey (``airport/outline_support``: never a pier's foot, a walkway or a
   hanging line); one such station seats it (owner 2026-12-15T22:25Z: a
   building touching the apron is seated at the apron's level); its
   pads take it (a pad never re-seats its group: the same seat a pad-less
   group reads on the solved surface at publication).  A pad-carrying
   group with no pavement contact is
   placed the same way (lane lb12r2b's reading: pins come only from rules
   1-3, and no DEM value may pin).
4. (gone: architecture review §6 discards the ``authored`` source.)
5. a pad-less ``groundside`` / ``ground`` group (and a door with no reading
   on one): ``median(S - y)`` over its own floor's cells (I4), ``S`` the
   SOLVED surface, read at publication; nothing is pinned by it.
6. no floor of its own: its own lowest geometry, as 5 (I4).

``isolated`` (I5: a body on the airside) is seated at publication by
``model/foot_seat.seat`` (the isolated seat's) over its lowest contact feet
(``constraints/group_publish``).  A seat read at publication carries
``read`` and its between-stages estimate; a non-excepted group with no
estimate is UNSEATED: counted and listed with its place (bar 0).

THE PINS (B1 on today's regions): each rim vertex of an owned pad that is a
stage-2 unknown is pinned (``Linear`` both sides, as ``group_level.
_pin_rigid`` does); a vertex stage 1 levelled, a vertex a hard ``Pin``
holds, an airside face's vertex, or a vertex two groups ask different
levels of is not -- it is counted (``riser_vertices``).  A HELD pad keeps
its hold, and so does a registered level of it (``landing``).  A pad whose
apron edge stage 1 levelled off ``z0 + y_k`` (by more than :data:`FEET_M`),
that welds a stage-2 apron plateau or a structure, or that a road runs out
to, is not pinned: the seat lists it ``unpinned`` (R7).  A row of the pad
heads (the pad tier of ``[design] hard_conflict_ranks`` and
``pads.FLAT_RULING``) whose vertices this module all pins or ties is dead
(R3: the step between two pads of one group is lawful, 12-04b (1)).

THE PUBLICATION (spec §3.3): EVERY seated group is published (``seats``;
the rebake plan's ``group_seats`` and each record's ``seat``), held-only and
pinless groups too -- the object stage reads no second zero for a rigid
group.

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

import numpy as np

from ..geom import exact as _exact
from ..law import Law
from ..model.constraints import Linear, Source
from ..model.group_record import root_levels
from ..model.planar import PlanarMap
from .group_pads import FEET_M, LEVEL_DZ

__all__ = ["TOUCH_M", "LEVEL_DZ", "REPORT_KEY", "GroupSeat", "seat_groups",
           "FREE", "pin_pads", "group_seat_rewrite", "log_line", "published", "record_seat",
           "warnings_of"]

#: the airside / pavement touch (``group_level.TOUCH_M``, the object stage's)
TOUCH_M = 1.0
#: the most stations a contact piece reads the surface at, and the most
#: cells the ground median reads the DEM at
READ_MAX = 256
#: the reach of a door-line cell to the airside it faces (m): the record's
#: own (``airport/unit_underside.AIRSIDE_NEAR_M``, twin-tested)
_DOOR_NEAR_M = 3.0
#: how far into a face its nearest spot is read (m)
_INTO_M = 0.1
#: the least stations (cells, for a held pad) an other contact is reported with
MULTI_MIN = 3
#: the seats STAGE 2 places: the pads keep their own rows, rigid to each other
#: (a pad-less seat of these sources is read at publication and pins nothing)
FREE = frozenset({"groundside", "ground"})
#: every seat's source, in the owner's order (module doc)
_SOURCES = ("airside", "held", "groundside", "ground", "isolated")
#: the key of the stage-2 report and of the published seats
REPORT_KEY = "group_seat"
#: two pins on one vertex further apart than this leave it unpinned (m)
SAME_M = 0.01
#: a wall level confirms the group's floor zero within the visibility bar
#: on ground and objects (owner RULINGS 2026-09-12y, 12-07d)
_FLOOR_DOOR_M = 0.5
GEN = "group_seat"
#: a HARD head at the pad's own tier (``[design] hard_rulings``, the relax
#: order's pad row): the head ``group_level``'s pins carry
RULING = ("structures.building_pad platform plane (RULINGS 2026-12-04a/b one seat "
          "per group: the pad at z0 + y_k)")
_PROBES = ((0.0, 0.0), (1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0))


@_dc.dataclass(frozen=True)
class GroupSeat:
    """One group's seat: its id, zero, rule (``held`` | ``airside`` |
    ``groundside`` | ``ground``), part ids, pinned pad faces ``(face id, ref, y_k)``, its
    other airside contact pieces ``(stations, their zero)`` (12-04a (4))
    and the stations of the contact that seated it."""

    gid: int
    z0: float
    source: str
    pids: tuple[int, ...]
    faces: tuple[tuple[int, str, float], ...] = ()
    multi: tuple[tuple[int, float], ...] = ()
    stations: int = 0
    #: ``(contact cells over its pads, those within FEET_M of their pad's y_k)``
    feet: tuple[int, int] = (0, 0)
    #: ``(face id, why)`` of its pads left to today's rows (``landing``: a
    #: registered level of its held block)
    kept: tuple[tuple[int, str], ...] = ()
    #: the rule ``constraints/group_publish`` reads its zero by at
    #: publication (``contacts`` | ``isolated``; ``""``: seated here)
    read: str = ""
    #: the face ids of its outline additions (:func:`_addition_ties`)
    adds: tuple[int, ...] = ()


def _cells(m: _t.Any) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """``(e, n, y)`` of a map's ground-contact cells (tread, else foot)."""
    g = m.layers
    h = np.where(np.isfinite(g.tread), g.tread, g.foot)
    ii, jj = np.nonzero(np.asarray(m.plan, dtype=bool) & np.isfinite(h))
    e, n = g.centres(ii, jj)
    return np.asarray(e, float), np.asarray(n, float), np.asarray(h[ii, jj], float)


def _levels(z: np.ndarray) -> np.ndarray:
    """A level label per zero: sorted zeros less than :data:`LEVEL_DZ`
    apart are one contact level."""
    order = np.argsort(z)
    lab = np.empty(len(z), dtype=int)
    lab[order] = np.concatenate(([0], np.cumsum(np.diff(z[order]) > LEVEL_DZ)))
    return lab


def _faces_at(tree: _t.Any, e: np.ndarray, n: np.ndarray) -> np.ndarray:
    """Per point the index into the tree's geometries covering it, else -1."""
    import shapely
    out = np.full(len(e), -1, dtype=np.int64)
    if tree is None or not len(e):
        return out
    pi, fi = tree.query(shapely.points(e, n), predicate="intersects")
    out[pi] = fi
    return out


class _Surface:
    """The planar map read at points: faces' roles, stage 1's levels (the
    barycentric reading ``group_level.witness_terms`` takes) and the DEM."""

    def __init__(self, planar: PlanarMap, law: Law, airport: _t.Any,
                 levels: _t.Mapping[int, float]) -> None:
        from shapely.strtree import STRtree

        from ..law import tables as _T
        from .face_index import FaceIndex
        self.fi = FaceIndex(planar, law)
        self.tree = STRtree(self.fi._polys) if self.fi._polys else None
        roles = [planar.faces[f].role for f in self.fi._fids]
        rolled = _T.rolled_on_roles(law)
        pave = set(_T.pavement_roles(law))
        ground = {r for r in pave - set(rolled) if not _T.is_rigid_role(law, r)}
        self.air = np.fromiter((r in rolled for r in roles), bool, len(roles))
        self.gs = np.fromiter((r in ground for r in roles), bool, len(roles))
        from ..model.planar import face_vertex_set
        #: the vertices groundside pavement faces carry (a road ending ON a pad)
        self.gs_vertices = set().union(*(face_vertex_set(planar, f)
                                         for f in planar.faces.values() if f.role in ground))
        self.levels, self.dem = levels, airport.dem
        self._near: dict[bytes, tuple] = {}

    def touching(self, e: np.ndarray, n: np.ndarray, kind: np.ndarray
                 ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """``(hit, x, y)``: whether each point stands on, or within
        :data:`TOUCH_M` of, a face of ``kind``, and the probe that found it."""
        hit = np.zeros(len(e), bool)
        x, y = e.copy(), n.copy()
        if not len(kind):
            return hit, x, y
        for dx, dy in _PROBES:
            px, py = e + dx * TOUCH_M, n + dy * TOUCH_M
            f = _faces_at(self.tree, px, py)
            new = ~hit & (f >= 0) & kind[np.maximum(f, 0)]
            x[new], y[new], hit = px[new], py[new], hit | new
        return hit, x, y

    def nearest(self, e: np.ndarray, n: np.ndarray, kind: np.ndarray, reach: float
                ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """``(point index, face index, x, y)``: each point's nearest face of
        ``kind`` within ``reach`` and the nearest spot of it, :data:`_INTO_M`
        inside its edge (the face's own level, never its neighbour's)."""
        import shapely
        from shapely.strtree import STRtree
        key = kind.tobytes()
        if key not in self._near:
            idx = np.nonzero(kind)[0]
            self._near[key] = (idx, STRtree([self.fi._polys[i] for i in idx]) if len(idx)
                               else None)
        idx, tree = self._near[key]
        if tree is None or not len(e):
            return (np.zeros(0, int),) * 2 + (np.zeros(0),) * 2
        pts = shapely.points(e, n)
        pi, fj = tree.query_nearest(pts, max_distance=reach, all_matches=False)
        faces = idx[fj]
        spot = shapely.shortest_line(shapely.points(e[pi], n[pi]),
                                     np.asarray(self.fi._polys, dtype=object)[faces])
        end = shapely.get_point(spot, 1)
        x, y = shapely.get_x(end), shapely.get_y(end)
        dx, dy = x - e[pi], y - n[pi]
        d = _exact.hypot_array(dx, dy)
        step = np.where(d > 0.0, _INTO_M / np.maximum(d, 1e-9), 0.0)
        return pi, faces, x + dx * step, y + dy * step

    def airside_z(self, x: float, y: float) -> "float | None":
        """Stage 1's level at ``(x, y)`` over its own vertices, or ``None``."""
        t = [(int(v), float(w)) for v, w in self.fi.terms_at((float(x), float(y))) or ()
             if int(v) in self.levels]
        tot = sum(w for _v, w in t)
        return sum(w * float(self.levels[v]) for v, w in t) / tot if t and tot > 0 else None

    def ground(self, x: float, y: float) -> "float | None":
        """The DEM at ``(x, y)``, or ``None`` off it."""
        try:
            z = self.dem.z(float(x), float(y))
        except Exception:
            return None
        return None if z is None or z != z else float(z)


def _thin(idx: np.ndarray) -> np.ndarray:
    k = max(1, -(-len(idx) // READ_MAX))
    return idx[::k]


def _contact_seat(e, n, h, hit, x, y, read
                  ) -> "tuple[float, int, list[tuple[int, float]]] | None":
    """The LARGEST contact's zero -- the median ``read - y`` of the contact
    level (:func:`_levels`) the most stations stand at -- its stations, and
    every other level's ``(stations, median)``, largest first."""
    at = _thin(np.nonzero(hit)[0])
    got = [(z - float(h[i])) for i in at if (z := read(x[i], y[i])) is not None]
    if not got:
        return None
    z = np.asarray(got, dtype=float)
    lab = _levels(z)
    out = sorted(((int((lab == k).sum()), float(np.median(z[lab == k])))
                  for k in np.unique(lab)), key=lambda r: (-r[0], r[1]))
    return out[0][1], out[0][0], out[1:]


def _held(planar: PlanarMap, law: Law, levels: _t.Mapping[int, float]) -> dict[int, float]:
    """``face id -> D``: every pad face holding a held block's datum column
    (``model.platform.datum_vertices``), at stage 1's level of it -- the
    pavement solve's weld of that pad to the airside (09-30f), kept.  A
    bank (``model.planar.is_bank_ref``: a level's riser strip, a collar, a
    sheet) is no flat level and holds none: a riser strip sharing the
    column's vertex spans down to the lower level, whose pads it would
    leave unpinned (KATL lane llevelkatl: ``building131/p1#strip`` under
    ``building39``'s column left the 290 m level to stage 2 as a riser)."""
    from ..model.planar import face_vertex_set, is_bank_ref
    from ..model.platform import datum_vertices
    col = {int(v) for v in datum_vertices(planar, law).values() if int(v) in levels}
    out: dict[int, float] = {}
    for fid, f in (getattr(planar, "faces", None) or {}).items():
        if is_bank_ref(f.ref):
            continue
        hit = col & face_vertex_set(planar, f)
        if hit:
            out[int(fid)] = float(levels[min(hit)])
    return out


def _door_seat(surf: _Surface, rec: _t.Any, held_d: _t.Mapping[int, float]
               ) -> "tuple[float, str, int, list] | None":
    """THE DOOR LINE (module doc, 1): ``(z0, source, cells read, their
    points)`` -- ``A - y`` with ``A`` the median of stage 1's level at the
    airside face nearest each door-line cell (within :data:`_DOOR_NEAR_M`; a
    held block's face reads its datum ``D``), or ``None`` with none read."""
    door = getattr(rec, "door_line", None)
    xy = getattr(rec, "door_xy", ()) or ()
    if door is None or not xy:
        return None
    e = np.asarray([p[0] for p in xy], float)
    n = np.asarray([p[1] for p in xy], float)
    held = np.fromiter((f in held_d for f in surf.fi._fids), bool, len(surf.fi._fids))
    pi, faces, x, y = surf.nearest(e, n, surf.air | held, _DOOR_NEAR_M)
    got: list[tuple[float, bool, tuple]] = []
    for k, i in enumerate(pi):
        fid = surf.fi._fids[int(faces[k])]
        z = held_d[fid] if fid in held_d else surf.airside_z(x[k], y[k])
        if z is not None:
            got.append((float(z), fid in held_d, (float(e[i]), float(n[i]))))
    if not got:
        # no airside face within reach (a pad face between): stage 1's own
        # level at the cells, where stage 1 levelled the face under them
        got = [(float(z), False, (float(a), float(b))) for a, b in zip(e, n, strict=True)
               if (z := surf.airside_z(a, b)) is not None]
    if not got:
        return None
    a = float(np.median([z for z, _h, _p in got]))
    return a - float(door.y), "airside", len(got), [p for _z, _h, p in got]


def _floor_zeros(planar: PlanarMap, recs: _t.Sequence[_t.Any]) -> dict[int, float]:
    """``gid -> F``: the zero the pack cut of an object floor was read from,
    ``E - offset``, of every group owning a row written whole at it (module
    doc, rule 1; a row cut between groups is its largest group's), the
    value most of its rows give."""
    from collections import Counter

    from ..airport import object_floor as _of
    from ..airport import terrain_shaped as _ts
    floors = tuple(getattr(planar, "object_floors", ()) or ())
    if not floors:
        return {}
    at = {str(r["id"]): float(r["elevation"]) for r in _of.seat_records(floors)
          if r.get("seat") in (_ts.OBJECT_FLOOR_SEAT, _of.FRAME_SEAT)}
    best: dict[str, tuple[int, int, float]] = {}
    for rec in recs:
        for m in rec.members:
            row = str(m.row)
            if row in at and len(m.pids) > best.get(row, (-1,))[0]:
                best[row] = (len(m.pids), int(rec.gid), at[row] - float(m.offset_m))
    votes: dict[int, Counter] = {}
    for _n, gid, f in best.values():
        votes.setdefault(gid, Counter())[round(f, 3)] += 1
    return {g: max(c.items(), key=lambda kv: (kv[1], kv[0]))[0] for g, c in votes.items()}


def _floor_door(door: tuple, rec: _t.Any, f: float) -> "tuple | None":
    """:func:`_door_seat`'s seat re-read on the airside-facing wall level
    (the door line or one of its ``others`` of :data:`MULTI_MIN` cells) that
    stands ``z0`` within :data:`_FLOOR_DOOR_M` of the floor zero ``f``
    (module doc, rule 1), or ``None`` when none does."""
    line = rec.door_line
    a = door[0] + float(line.y)
    ys = [float(line.y)] + [float(y) for y, k in (line.others or ()) if int(k) >= MULTI_MIN]
    y = min(ys, key=lambda v: abs(a - v - f))
    return None if abs(a - y - f) > _FLOOR_DOOR_M else (a - y, *door[1:])


def _floor_body(airport: _t.Any, storey: float) -> "_t.Callable | None":
    """``f(e, n) -> bool`` per frame point: it stands on a body of the
    footprint view's outline that is neither a hanging line nor raised nor
    carried over ``storey`` (``airport/outline_support``, read as the link
    test reads it); ``None`` for a view drawn without the support."""
    from ..airport.outline_support import reader
    drawn = getattr(getattr(getattr(airport, "partition", None), "footprint", None),
                    "outline", None)
    read = reader(getattr(drawn, "support", ()) or ()) if drawn is not None else None
    if read is None:
        return None
    g = drawn.grid

    def on(e: np.ndarray, n: np.ndarray) -> np.ndarray:
        rows, cols = g.cells(e, n, g.step)
        body, raised, carried = read(rows, cols)
        return body & ~(raised > storey) & ~(carried > storey)
    return on


def _seat_of(surf: _Surface, st: list, cs: list, door: "tuple | None", held: list,
             paved: bool = False, floor: "float | None" = None,
             body: "_t.Callable | None" = None) -> "tuple | None":
    """``(z0, rule, other witnesses, stations)`` of one group by the
    owner's order (module doc), or ``None`` with no ground under it.
    ``door``: :func:`_door_seat`'s; ``held``: ``[(D - y_k, cells)]`` of its
    held pads; ``paved``: groundside pavement ends on one of its pads (a
    shared vertex) or its perimeter has a pavement stretch, a groundside
    contact the stations may not reach; ``floor``: the y of its root level
    (``GroupRecord.root_y``; ``None``: its lowest station), the only
    stations rule 3b reads; ``body(e, n)``: the stations standing on a body
    of the group's floor (:func:`_floor_body`; ``None``: every station)."""
    held = sorted(held, key=lambda r: -r[1])
    if door is not None:
        return door[0], door[1], [(c, z) for z, c in held], door[2]
    if held:
        return held[0][0], "held", [(c, z) for z, c in held[1:]], held[0][1]
    e, n, h = (np.concatenate(a) for a in zip(*st, strict=True))
    if len(e):
        hit, x, y = surf.touching(e, n, surf.gs)
        got = _contact_seat(e, n, h, hit, x, y, surf.ground)
        if got is not None:
            return got[0], "groundside", (), got[1]
        # a group whose only pavement contact is the airside is seated by
        # stage 1's level there, so its pads take the seat and never re-seat
        # it (owner 2026-12-15T13:33Z; a pad-less group reads the same
        # surface at publication).  Read AFTER the groundside contact: read
        # first, it pinned a pad welded to a sloping apron 1.1 m under its
        # weld (lonepad4 KATL replay: 22 relaxed pad rows)
        # ... and only where its OWN floor meets the airside: a raised
        # part over an apron is no contact (lonepad4 OMDB g1935: a rail
        # deck 11.34 m over its zero hanging over an apron re-seated the
        # group 12.18 m)
        hit, x, y = surf.touching(e, n, surf.air)
        fl = float(np.min(h)) if floor is None else float(floor)
        hit = hit & (np.abs(h - fl) <= LEVEL_DZ)
        # ... never at a pier's foot, a raised or carried part's (owner
        # 2026-12-15T22:25Z; OMDB g1940's contacts are pier feet): any
        # floor station on the apron seats it
        if body is not None and hit.any():
            hit = hit & body(e, n)
        got = _contact_seat(e, n, h, hit, x, y, surf.airside_z)
        if got is not None:
            return got[0], "airside", [(c, z) for c, z in got[2]], got[1]
    ce, cn, ch = (np.concatenate(a) for a in zip(*cs, strict=True))
    zs = [z - float(ch[i]) for i in _thin(np.arange(len(ce)))
          if (z := surf.ground(ce[i], cn[i])) is not None]
    return (float(np.median(zs)), "groundside" if paved else "ground", (), 0) if zs else None


def _conflict(gid: int, wits: _t.Sequence[tuple], storey: float, grade: float
              ) -> "dict | None":
    """R6 (owner RULINGS 2026-12-04e): the group's airside witnesses
    ``(zero, cells, kind, plan geometry)`` -- its door line and each held pad's
    ``D - y_k`` -- more than one storey apart AND closer than the airside
    pavement can join at its grade cap (``grade`` x their plan distance) are
    a seat conflict: the worst such pair, with the nearest points of the two
    contacts (``xy``); ``None`` when every pair is lawful."""
    from shapely.ops import nearest_points
    worst = None
    for i, a in enumerate(wits):
        for b in wits[i + 1:]:
            gap = abs(a[0] - b[0])
            if storey <= 0.0 or gap <= storey:
                continue
            d = float(a[3].distance(b[3]))
            if gap <= grade * d or (worst is not None and gap - grade * d <= worst[0]):
                continue
            lo, hi = (a, b) if a[0] <= b[0] else (b, a)
            pl, ph = nearest_points(lo[3], hi[3])
            worst = (gap - grade * d, {
                "gid": int(gid), "zeros": [round(lo[0], 3), round(hi[0], 3)],
                "gap": round(gap, 3), "dist_m": round(d, 1), "cells": [lo[1], hi[1]],
                "by": [lo[2], hi[2]], "xy": [[pl.x, pl.y], [ph.x, ph.y]]})
    return None if worst is None else worst[1]


def _witnesses(door: "tuple | None", held: _t.Sequence[tuple],
               xy: _t.Mapping[int, tuple]) -> list[tuple]:
    """``[(zero, cells, kind, geometry)]``: the door line's cells
    (:func:`_door_seat`) and each held pad's rim (``held``: ``(D - y_k,
    cells, vertices)``)."""
    from shapely.geometry import MultiPoint
    out = [(door[0], door[2], "door", MultiPoint(door[3]))] if door is not None else []
    out.extend((z, c, "held", MultiPoint([xy[v] for v in vs if v in xy]))
               for z, c, vs in held)
    return [w for w in out if not w[3].is_empty]


def warnings_of(rep: "_t.Mapping[str, _t.Any] | None") -> list[str]:
    """The WARNING lines of a rewrite's seat conflicts (owner RULINGS
    2026-12-04e (2)): the engine's warning path (``auto_patch/driver``,
    ``UI.loud_warning``) says each once -- a defect report, never a mode."""
    return [f"object group g{c['gid']} meets the airside at {c['zeros'][0]} m "
            f"({c['by'][0]}, {c['at'][0]}) and {c['zeros'][1]} m ({c['by'][1]}, "
            f"{c['at'][1]}): {c['gap']} m apart over {c['dist_m']} m, more than the "
            f"pavement can join within grade -- the group is not seated (RULINGS "
            f"2026-12-04e: fix the grouping or the pavement grading/classification)"
            for c in (rep or {}).get("conflicts", ())]


def _feet(pads: _t.Sequence[_t.Any]) -> tuple[int, int]:
    return (sum(p.cells for p in pads), sum(p.feet for p in pads))


def _place(rec: _t.Any, cells: list, to_ll: _t.Callable) -> "str | None":
    """``"lat, lon"`` of a group: its root level's centre, else its door
    line's, else its first contact cell's."""
    at = next((lv.at for lv in getattr(rec, "levels", ()) or () if lv.kind == "root"),
              getattr(getattr(rec, "door_line", None), "at", None))
    if at is None and cells and len(cells[0][0]):
        at = to_ll(float(cells[0][0][0]), float(cells[0][1][0]))
    return None if at is None else "{:.6f}, {:.6f}".format(*at)


def _ground_at(surf: _Surface, rec: _t.Any, to_xy: _t.Callable) -> "float | None":
    """The DEM under a group (its ``y = 0`` on the ground): under its root
    level, else any level, its perimeter, its posts or floors."""
    lv = sorted(getattr(rec, "levels", ()) or (), key=lambda v: v.kind != "root")
    pts = [*(v.at for v in lv), *(s.at for s in getattr(rec, "perimeter", ()) or ()),
           *(p[:2] for p in (*(getattr(rec, "posts", ()) or ()),
                             *(getattr(rec, "floors", ()) or ())))]
    return next((z for at in pts
                 if (z := surf.ground(*to_xy(float(at[1]), float(at[0])))) is not None), None)


def _record_maps(airport: _t.Any, recs: _t.Sequence[_t.Any]
                 ) -> tuple[dict, dict, dict]:
    """``(cells, stations, pid -> gid)`` of the seated groups' underside
    maps (``GroupRecord.under_keys``)."""
    maps = getattr(airport, "undersides", None) or {}
    cells: dict[int, list] = {}
    stations: dict[int, list] = {}
    for r in recs:
        for key in getattr(r, "under_keys", ()) or ():
            m = maps.get(key)
            if m is None:
                continue
            cells.setdefault(r.gid, []).append(_cells(m))
            stations.setdefault(r.gid, []).append(
                (np.asarray(m.e, float), np.asarray(m.n, float), np.asarray(m.h, float)))
    groups = {int(p): int(r.gid) for r in recs for p in r.pids}
    return cells, stations, groups


def seat_groups(planar: PlanarMap, law: Law, airport: _t.Any,
                levels: _t.Mapping[int, float], out_rep: "dict | None" = None
                ) -> list[GroupSeat]:
    """Every non-excepted group's seat and the pads it owns (module doc),
    from the GROUP RECORDS (``Airport.group_records``; their ``under_keys``
    and ``adapted_pids`` as ``airport/group_record.with_planar`` set them).
    ``out_rep`` takes the counters: ``classes``, ``unseated`` (with their
    place), ``conflicts``, ``floor_door`` / ``floor_off`` (rule 1's floor
    zero: door levels it moved / groups it confirms no level of),
    ``held_off`` (a held pad a storey off the door
    line's zero), ``no_riser``.  Rules 0 and 4-6 and ``isolated`` come out
    with their ``read`` (module doc)."""
    from ..law.tables import storey_m
    from ..model.group_record import class_counts
    from ..model.planar import face_vertex_set
    from .group_pads import owned_pads
    from .precedence import view
    rep = out_rep if out_rep is not None else {}
    recs = tuple(getattr(airport, "group_records", None) or ())
    rep["classes"] = class_counts(recs)
    conflicts = rep.setdefault("conflicts", [])
    unseated = rep.setdefault("unseated", [])
    held_off = rep.setdefault("held_off", [])
    floor_off = rep.setdefault("floor_off", [])
    if not recs:
        return []
    seat = [r for r in recs if not r.excepted]
    iso = [r for r in recs if r.cls == "isolated"]
    skip = frozenset(r.gid for r in recs if r.excepted)
    cells, stations, groups = _record_maps(airport, seat)
    pads = owned_pads(planar, law, airport, groups, skip, cells, root_levels(seat)) \
        if cells else {}
    held_d = _held(planar, law, levels)
    surf = _Surface(planar, law, airport, levels)
    storey = storey_m(law)
    grade = float(law.tables.common.pavement_max_grade)
    vxy = view(planar, law).xy
    to_xy, to_ll = airport.frame.transformers()
    out: list[GroupSeat] = []
    rep["no_riser"] = sum(1 for ps in pads.values() for p in ps if p.how == "no_riser")
    from .group_pads import VOTED
    # one-pad review rows 21/38: pads owned by their stamp, and the voted rest
    rep["pads_stamped"], rep["pads_voted"] = VOTED.get("stamped", 0), VOTED.get("voted", 0)
    floor = _floor_zeros(planar, seat)
    on_body = _floor_body(airport, storey)
    rep["floor_door"] = 0
    for rec in seat:
        gid = int(rec.gid)
        pids = tuple(sorted(int(p) for p in rec.pids if p not in set(rec.adapted_pids)))
        own = pads.get(gid, ())
        hp = [p for p in own if p.how != "registered"
              and any(f in held_d for f, _r in p.faces)]
        held = [(next(held_d[f] for f, _r in p.faces if f in held_d) - p.yk, p.cells)
                for p in hp]
        door = _door_seat(surf, rec, held_d)
        if door is not None and gid in floor:
            on = _floor_door(door, rec, floor[gid])
            if on is None:
                floor_off.append({"gid": gid, "z0": round(door[0], 3), "floor": floor[gid],
                                  "at": _place(rec, [], to_ll)})
            else:
                rep["floor_door"] += int(abs(on[0] - door[0]) > 1e-9)
                door = on
        if door is None:
            bad = _conflict(gid, _witnesses(None, [
                (z, c, set().union(*(face_vertex_set(planar, planar.faces[f])
                                     for f, _r in p.faces)))
                for (z, c), p in zip(held, hp, strict=True)], vxy), storey, grade)
            if bad is not None:
                conflicts.append({**bad, "at": ["{:.6f}, {:.6f}".format(*to_ll(x, y))
                                                for x, y in bad["xy"]]})
                continue
        elif any(abs(z - door[0]) > storey for z, _c in held):
            # 12-07a (4): the door line seats; a held pad a storey off is
            # listed (R4 G2c ties held blocks at their door-line difference)
            held_off.append({"gid": gid, "z0": round(door[0], 3),
                             "held": [round(z, 3) for z, _c in held],
                             "at": _place(rec, [], to_ll)})
        paved = (any(s.face == "pavement" for s in rec.perimeter)
                 or any(face_vertex_set(planar, planar.faces[f]) & surf.gs_vertices
                        for p in own for f, _r in p.faces))
        got = _seat_of(surf, (), (), door, held) if door is not None or held else None
        if got is not None:
            pass                                     # rules 1-2
        elif own:
            # rule 3: a group with pads stage 2 places (FREE), its estimate
            # the contact median as R2 read it, else the DEM's
            if gid in cells:
                got = _seat_of(surf, stations[gid], cells[gid], None, [], paved,
                               rec.root_y, on_body)
            if got is None:
                got = (_estimate(rec, surf, to_xy), "groundside" if paved else "ground", (), 0)
            if got[0] is None:
                unseated.append({"gid": gid, "at": _place(rec, [], to_ll)})
                continue
        else:
            # rules 5-6: pad-less -- read on the solved surface at publication
            out.append(_later(rec, pids, "contacts", surf, to_xy,
                              "groundside" if paved else "ground"))
            continue
        z0, src, multi, nst = got
        multi = [(c, z) for c, z in multi if c >= MULTI_MIN]
        hk = {p.key for p in hp}
        kept = tuple((f, "landing") for p in own if p.how == "registered" and p.block in hk
                     for f, _r in p.faces)
        out.append(GroupSeat(
            gid, round(float(z0), 3), src, pids,
            tuple(sorted((f, r, p.yk) for p in own if p.key not in hk
                         and not (p.how == "registered" and p.block in hk)
                         for f, r in p.faces)),
            tuple((int(c), round(float(z), 3)) for c, z in multi), int(nst),
            _feet(own), kept,
            adds=tuple(sorted(f for p in own if p.addition for f, _r in p.faces))))
    for rec in iso:
        # §3: its class seat, read at publication over its lowest feet
        out.append(_later(rec, tuple(sorted(int(p) for p in rec.pids
                                            if p not in set(rec.adapted_pids))),
                          "isolated", surf, to_xy, "isolated"))
    by = {int(r.gid): r for r in recs}
    unseated.extend({"gid": s.gid, "at": _place(by[s.gid], [], to_ll)}
                    for s in out if s.z0 != s.z0)    # no estimate: unseated
    return [s for s in out if s.z0 == s.z0]


def _estimate(rec: _t.Any, surf: _Surface, to_xy: _t.Callable) -> "float | None":
    """The between-stages estimate of a seat read at publication: the
    median ``DEM - y`` over its contact samples, else its pack-stage zero,
    else the DEM under its root (its ``y = 0`` on the ground)."""
    zs = [z - float(y) for la, lo, y in getattr(rec, "contacts", ()) or ()
          if (z := surf.ground(*to_xy(float(lo), float(la)))) is not None]
    if zs:
        return float(np.median(zs))
    return rec.z0_est if rec.z0_est is not None else _ground_at(surf, rec, to_xy)


def _later(rec: _t.Any, pids: tuple, how: str, surf: _Surface, to_xy: _t.Callable,
           source: "str | None" = None) -> "GroupSeat":
    """A seat READ AT PUBLICATION (``constraints/group_publish``): no pads,
    no pins; its ``z0`` the estimate (``nan``: none)."""
    z = _estimate(rec, surf, to_xy)
    return GroupSeat(int(rec.gid), float("nan") if z is None else round(float(z), 3),
                     source or how, pids, read=how)


def _row_vertices(row: _t.Any) -> tuple[int, ...]:
    if hasattr(row, "terms"):
        return tuple(int(v) for v, _c in row.terms)
    if hasattr(row, "group"):
        return tuple(int(v) for v in row.group)
    if hasattr(row, "a"):
        return (int(row.a), int(row.b))
    return (int(row.v),)


def _apron_held(s: GroupSeat, yk: float, vs: _t.Iterable[int], const: _t.Container[int],
                levels: _t.Mapping[int, float], welds: _t.Mapping[int, list]
                ) -> tuple[bool, list[float]]:
    """``(the airside holds this face, |constant - z0 - y_k| on it)``: a
    stage-1 constant on the face standing more than :data:`FEET_M` off
    ``z0 + y_k`` (its flat rows die beside a pin, R3), or one welded to a
    vertex of it by a row allowing at most :data:`FEET_M` (``welds``:
    vertex -> [(constant, allowed dz)]) standing further off than the row
    allows by more than :data:`SAME_M` (the row outranks the pin) -- or, for
    a seat stage 2 places (:data:`FREE`), any such constant: the apron edge
    levels that face, not the group (23a)."""
    on = [float(levels[v]) for v in vs if v in const]
    weld = [(float(levels[c]), w) for v in vs for c, w in welds.get(v, ())]
    dev = [abs(z - s.z0 - yk) for z in on]
    if s.source in FREE:
        return bool(on or weld), dev
    return (any(d > FEET_M for d in dev)
            or any(abs(z - s.z0 - yk) - w > SAME_M for z, w in weld)), dev


def _pins(planar: PlanarMap, seats: _t.Sequence[GroupSeat], const: _t.Container[int],
          held: _t.Container[int], levels: _t.Mapping[int, float],
          soft: _t.Mapping[int, str] = _t.cast(_t.Mapping[int, str], {}),
          runout: _t.Container[str] = (),
          welds: _t.Mapping[int, list] = _t.cast(_t.Mapping[int, list], {}),
          held_v: _t.Container[int] = (),
          floors: _t.Container[str] = ()) -> tuple[dict, int, list[float], dict]:
    """``(vertex -> (its seat, y_k, ref), riser vertices, |constant - z0 -
    y_k|, gid -> [(face, why)] left unpinned)``.  A face is left to stage 2
    whole when it welds a stage-2 airside or a structure vertex (``soft``,
    :func:`_welded`), is a landing a road runs out to at its grade
    (``runout``), or the airside holds it (``"apron"``,
    :func:`_apron_held`: a pinned interior would fold the pad against it,
    23a).  A vertex two pads ask different levels of (pads of two groups:
    one group's are one level, ``group_pads``) is a RISER no pad here can
    stand on: both faces are left to today's rows (``"riser"``; B2 mints
    the riser strip) -- the count is of those vertices; so is a face meeting
    a level today's rows hold (:func:`_meets_today`).  A LEVEL PIECE
    (``floors``: ``classify/level_pieces``, by base ref) is the floor the
    structure beside it stands back from (#1903): a structure vertex never
    leaves it to stage 2, it stands at its level."""
    from ..model.planar import pad_base_ref
    from ..model.planar import face_vertex_set
    dev: list[float] = []
    back: dict[int, list[tuple[int, str]]] = {}
    cand: list[tuple[GroupSeat, int, str, float, set]] = []
    kept = {v for s in seats for f, _w in s.kept
            for v in face_vertex_set(planar, planar.faces[f])}
    for s in seats:
        if s.kept:
            back.setdefault(s.gid, []).extend(s.kept)
        for fid, ref, yk in s.faces:
            vs = face_vertex_set(planar, planar.faces[fid])
            apron, off = _apron_held(s, yk, vs, const, levels, welds)
            dev.extend(off)
            lvl = pad_base_ref(ref) in floors
            why = ("runout" if ref in runout else
                   next((soft[v] for v in vs if v in soft
                         and not (lvl and soft[v] == "structure")), "apron" if apron else
                        "riser" if _meets_today(s, vs, kept, held_v) else None))
            if why:
                back.setdefault(s.gid, []).append((fid, why))
            else:
                cand.append((s, fid, ref, yk, {v for v in vs if v not in const
                                                and v not in held}))
    want: dict[int, list[tuple[GroupSeat, float, str]]] = {}
    for s, _f, ref, yk, vs in cand:
        for v in vs:
            want.setdefault(v, []).append((s, yk, ref))
    risers = {v for v, ts in want.items()
              if max(s.z0 + yk for s, yk, _r in ts) - min(s.z0 + yk for s, yk, _r in ts) > SAME_M}
    out: dict[int, tuple[GroupSeat, float, str]] = {}
    for s, fid, ref, yk, vs in cand:
        if vs & risers:
            back.setdefault(s.gid, []).append((fid, "riser"))
            continue
        for v in vs:
            out.setdefault(v, (s, yk, ref))
    return out, len(risers), dev, back


#: why a face is left to stage 2 that an outline addition rides its own
#: group's pad through (:func:`_addition_ties`)
_TIE_WHY = frozenset({"plateau", "riser", "apron"})


def _addition_ties(planar: PlanarMap, seats: _t.Sequence[GroupSeat], back: _t.Mapping,
                   pinned: _t.Container[int], const: _t.Container[int],
                   keep_out: _t.Container[int]
                   ) -> dict[int, tuple[GroupSeat, int, float, str]]:
    """``vertex -> (seat, datum vertex, rise, ref)``: AN ADDITION RIDES ITS GROUP'S
    PAD (spec ``group-pads-architecture-review-20261215`` G2).  An outline
    addition never fronts the airside, so it is left to stage 2 only through
    the pad of its own group it shares a rim with (a held root a door-line
    seat does not pin: ``riser``; a root an apron plateau places: ``plateau``,
    ``apron``) -- one level with it (``group_pads``: a shared vertex is one
    level).  Left free it drifts off that level (MEASURED KATL g4226: the
    root 0.17 m, its additions 0.45-0.55 m off ``z0``, sharing no vertex
    with it).  Each such addition's vertices are tied rigid (``rise`` =
    the two pads' ``y_k`` apart) to ONE datum vertex: one it shares with
    its group's other pads (a stage-1 constant first, then a pinned one),
    else the nearest vertex of its group's roots (an addition's where the
    group has no root face); never a vertex an airside face carries unless
    a constant, and no tied vertex is a constant, a pinned or an airside
    one -- as a seat stage 2 places is (:func:`pin_pads`)."""
    from ..model.planar import face_vertex_set
    out: dict[int, tuple[GroupSeat, int, float, str]] = {}
    for s in seats:
        why = dict(back.get(s.gid, ()))
        tie = [f for f in s.adds if why.get(f) in _TIE_WHY]
        if not tie:
            continue
        ref = {f: r for f, r, _y in s.faces}
        yk = {f: y for f, _r, y in s.faces}
        roots = [f for f in yk if f not in s.adds] or [f for f in yk if f not in tie]
        at: dict[int, float] = {}
        for f in roots:
            for v in face_vertex_set(planar, planar.faces[f]):
                if v in const or v not in keep_out:
                    at.setdefault(v, yk[f])
        if not at:
            continue
        for f in tie:
            vs = face_vertex_set(planar, planar.faces[f])
            shared = sorted(vs & set(at))
            if shared:
                d = min(shared, key=lambda v: (v not in const, v not in pinned, v))
            else:
                c = np.mean([planar.vertices[v].xy for v in vs], axis=0)
                d = min(at, key=lambda v: (float(np.hypot(*(np.asarray(planar.vertices[v].xy)
                                                             - c))), v))
            for v in vs:
                if v != d and v not in const and v not in keep_out and v not in pinned:
                    out.setdefault(v, (s, d, round(yk[f] - at[d], 3), ref.get(f, "")))
    return out


def _meets_today(s: GroupSeat, vs: _t.Collection[int], kept: _t.Container[int],
                 held_v: _t.Container[int]) -> bool:
    """A pad face meeting a level today's rows hold: a kept landing (its
    held block's datum column) or a held pad's face, unless its own seat is
    that held pad's zero (a group's pads sharing a vertex are one level,
    ``group_pads``).  Pinned, it would stand a riser against them (HECA:
    an airside-seated pad 0.8 m off its held block's landing)."""
    return any(v in kept or (v in held_v and s.source != "held") for v in vs)


def _welds(cs: _t.Any, const: _t.Container[int]) -> dict[int, list[tuple[int, float]]]:
    """``vertex -> [(stage-1 constant, allowed dz)]``: the grade rows
    (``Diff``) holding a stage-2 vertex within :data:`FEET_M` of a
    constant -- a pad rim welded to the apron edge beside it."""
    out: dict[int, list[tuple[int, float]]] = {}
    for r in cs.diffs:
        w = float(r.cap) * float(r.d)
        a, b = int(r.a), int(r.b)
        if w <= FEET_M and (a in const) != (b in const):
            v, c = (b, a) if a in const else (a, b)
            out.setdefault(v, []).append((c, w))
    return out


def _two_sided(terms: tuple, rhs: float, src: Source) -> tuple[Linear, Linear]:
    return (Linear(terms, None, rhs, src),
            Linear(tuple((v, -c) for v, c in terms), None, -rhs, src))


def _runout_pads(planar: PlanarMap) -> frozenset[str]:
    """The pads a road runs out to at its own grade
    (``registries.landing_runouts``, #711): the landing code levels them."""
    reg = getattr(getattr(planar, "registries", None), "landing_runouts", None) or {}
    return frozenset(str(r["landing"]) for r in reg.values()
                     if isinstance(r, dict) and r.get("landing"))


def _welded(planar: PlanarMap, law: Law, cs: _t.Any, const: _t.Container[int]
            ) -> dict[int, str]:
    """``vertex -> why`` a pad face carrying it is left to stage 2: a stage-2
    airside vertex (``"plateau"``: an apron plateau stage 2 places from its
    building) or a structure's (``"structure"``: a tunnel ramp or wall the
    structure code shapes), and every vertex a row ties to one."""
    from ..law.tables import airside_stage_roles, is_structure_role
    from ..model.planar import face_vertex_set
    air = airside_stage_roles(law)
    out: dict[int, str] = {}
    for f in planar.faces.values():
        why = ("structure" if is_structure_role(law, f.role)
               else "plateau" if f.role in air else None)
        if why:
            for v in face_vertex_set(planar, f):
                if why == "structure" or v not in const:
                    out.setdefault(v, why)
    seed = dict(out)
    for name in ("diffs", "flats", "bands", "offsets", "linears"):
        for r in getattr(cs, name):
            vs = _row_vertices(r)
            why = next((seed[v] for v in vs if v in seed), None)
            if why:
                for v in vs:
                    out.setdefault(v, why)
    return out


def pin_pads(planar: PlanarMap, law: Law, seats: _t.Sequence[GroupSeat], cs: _t.Any,
             levels: _t.Mapping[int, float], free: _t.Collection[int] = ()
             ) -> "tuple[_t.Any, dict]":
    """``cs`` with every pad face of ``seats`` at ``z0 + y_k`` (module doc,
    THE PINS), and the counts.  A seat that STAGE 2 places (:data:`FREE`:
    the level its groundside pavement reaches) is held RIGID instead -- each
    vertex at its ``y_k`` over the group's datum vertex, the counts'
    ``datums`` (gid -> (vertex, y_k)) -- and keeps its rows.  ``free``:
    stage 1's vertices a rewrite before this one handed to stage 2 (no
    constants).  A vertex an airside face carries (stage 1's roles, a
    stage-2 apron plateau included) is never pinned: airside is king (23a)."""
    from ..law.tables import airside_stage_roles
    from ..model.planar import face_vertex_set
    const = {int(v) for v in levels} - {int(v) for v in free}
    air = airside_stage_roles(law)
    keep_out = {int(p.v) for p in cs.pins}.union(*(
        face_vertex_set(planar, f) for f in planar.faces.values() if f.role in air))
    soft = _welded(planar, law, cs, const)
    runout = _runout_pads(planar)
    held_v = ({v for f in _held(planar, law, levels)
               for v in face_vertex_set(planar, planar.faces[f])}
              if getattr(planar.registries, "held", None) else set())
    at, riser, dev, back = _pins(planar, seats, const, keep_out, levels, soft, runout,
                                 _welds(cs, const), held_v,
                                 frozenset(getattr(planar, "pad_levels", None) or ()))
    from .sheet_pins import sheet_pins
    sheet = sheet_pins(planar, law, seats, keep_out | const | set(at))
    at.update(sheet)
    ties = _addition_ties(planar, seats, back, at, const, keep_out)
    pins = {v: s.z0 + yk for v, (s, yk, _r) in at.items() if s.source not in FREE}
    heads = _pad_heads(law)

    def _live(row: _t.Any) -> bool:
        # R3: a pad-head row over this module's vertices only (and, beside a
        # pin, stage 1's constants) is dead -- the pins and ties name it
        if row.source.ruling.split(" (")[0].strip() not in heads:
            return True
        vs = _row_vertices(row)
        if not any(v in at for v in vs):
            return True
        pinned = any(v in pins for v in vs)
        return not all(v in at or (pinned and v in const) for v in vs)
    kept = {f: tuple(r for r in getattr(cs, f) if _live(r))
            for f in ("diffs", "flats", "bands", "offsets", "linears")}
    dead = sum(len(getattr(cs, f)) - len(r) for f, r in kept.items())
    rows: list[Linear] = []
    datums: dict[int, tuple[int, float]] = {}
    for v, (s, yk, ref) in sorted(at.items()):
        src = Source(GEN, RULING, (f"group_seat:g{s.gid}", ref))
        if v in pins:
            rows.extend(_two_sided(((v, 1.0),), pins[v], src))
            continue
        d, yd = datums.setdefault(s.gid, (v, yk))
        if d != v:
            rows.extend(_two_sided(((v, 1.0), (d, -1.0)), yk - yd, src))
    for v, (s, d, rise, ref) in sorted(ties.items()):
        rows.extend(_two_sided(((v, 1.0), (d, -1.0)), rise,
                               Source(GEN, RULING, (f"group_seat:g{s.gid}", ref))))
    kept["linears"] = (*kept["linears"], *rows)
    return _dc.replace(cs, **kept), {
        "pinned": len(pins), "rigid": len(at) - len(pins), "addition_ties": len(ties),
        "riser_vertices": riser,
        "dead_rows": dead, "constant_off": sum(1 for d in dev if d > SAME_M),
        "sheet_pins": len(sheet),
        "unpinned": {k: sum(1 for b in back.values() for _f, w in b if w == k)
                     for k in ("apron", "plateau", "structure", "runout", "landing",
                               "riser")},
        "datums": datums, "back": back}


def _pad_heads(law: Law) -> frozenset[str]:
    """R3: the pad tier of ``[design] hard_conflict_ranks`` and the pad's
    own flatness head (``pads.FLAT_RULING``)."""
    from ..law.tables import design
    from .pads import FLAT_RULING
    d = design(law)
    tiers = list(d.hard_conflict_tiers)
    tier = d.hard_conflict_ranks[tiers.index("pad")] if "pad" in tiers else ()
    return frozenset((*tier, FLAT_RULING))


def group_seat_rewrite(planar: PlanarMap, law: Law, airport: _t.Any, cs: _t.Any,
                       levels: _t.Mapping[int, float],
                       free: _t.Collection[int] = ()) -> "tuple[_t.Any, dict]":
    """BETWEEN THE STAGES: every group seated (:func:`seat_groups`) and its
    pads pinned (:func:`pin_pads`).  The report carries EVERY seat
    (``seats``, :func:`published`'s input; spec §3.3), the seat conflicts
    (R6), the unseated groups and the counts (``by_source`` over all)."""
    rep: dict[str, _t.Any] = {}
    seats = seat_groups(planar, law, airport, levels, rep)
    rep.update(seats=(), groups=len(seats),
               by_source={k: sum(1 for s in seats if s.source == k) for k in _SOURCES})
    if not seats:
        return cs, rep
    cs, counts = pin_pads(planar, law, seats, cs, levels, free)
    datums, back = counts.pop("datums"), counts.pop("back")
    rep["seats"] = tuple(
        {**_record(s), **({"datum": list(datums[s.gid])} if s.gid in datums else
                          {"read": "contacts"} if s.source in FREE and not s.read else {}),
         **({"unpinned": [[f, w] for f, w in back[s.gid]]} if s.gid in back else {})}
        for s in seats)
    rep.update(counts, faces=sum(len(s.faces) for s in seats),
               multi=sum(1 for s in seats if s.multi),
               feet=[sum(s.feet[0] for s in seats), sum(s.feet[1] for s in seats)])
    return cs, rep


def log_line(icao: str, rep: _t.Mapping[str, _t.Any]) -> str:
    """The say-lines of the rewrite's report: the counts, then one line per
    seat conflict (R6: both zeros, the gap, their cells, where) and per
    unseated group (bar 0: its place)."""
    keep = {k: (len(v) if k in ("unseated", "conflicts", "held_off", "floor_off") else v)
            for k, v in rep.items()
            if k != "seats"}
    out = [f"[{icao}] group seats (RULINGS 2026-12-04a/b, 12-07a (4)): {keep}"]
    out.extend(f"[{icao}]   WARNING: {w}" for w in warnings_of(rep))
    out.extend(f"[{icao}]   UNSEATED: object group g{u['gid']} at {u['at']} takes no zero"
               for u in rep.get("unseated", ()))
    out.extend(f"[{icao}]   held pad off the door line: g{h['gid']} z0 {h['z0']} held "
               f"{h['held']} at {h['at']}" for h in rep.get("held_off", ()))
    out.extend(f"[{icao}]   floor zero off every wall level: g{h['gid']} z0 {h['z0']} floor "
               f"{h['floor']} at {h['at']}" for h in rep.get("floor_off", ()))
    return "\n".join(out)


def _record(s: GroupSeat) -> dict:
    return {"gid": s.gid, "z0": s.z0, "source": s.source, "stations": s.stations,
            "feet": list(s.feet), "pids": list(s.pids),
            "faces": [list(f) for f in s.faces], "multi": [list(m) for m in s.multi],
            **({"adds": list(s.adds)} if s.adds else {}),
            **({"read": s.read} if s.read else {})}


def published(records: _t.Iterable[_t.Mapping[str, _t.Any]], surf: _t.Any = None,
              *, planar: _t.Any = None, law: "Law | None" = None, airport: _t.Any = None,
              counts: "dict | None" = None) -> tuple[dict, ...]:
    """THE REBAKE PLAN'S ``group_seats``: the rewrite's records (its report's
    ``seats``) -- ``{"gid", "z0", "source", "stations", "feet", "pids",
    "faces": [[face, ref, y_k]], "multi": [[stations, z0]]}``, ``z0`` the
    MSL height of every member's authored ``y = 0``.  A seat stage 2 placed
    (``datum``: [vertex, y_k]) reads its ``z0`` off the solved ``surf``
    (``emit/graded.GradedSurface``).  A seat with a ``read`` (rules 4-6,
    ``isolated``, a FREE seat left without a datum) is read on the solved
    surface by ``constraints/group_publish`` (``planar``, ``law`` and the
    ``airport`` with its records given; else its estimate stands);
    ``counts`` takes its counts by rule."""
    recs = tuple(records or ())
    z = ({int(v.id): float(v.z) for v in getattr(surf, "vertices", ()) or ()}
         if any("datum" in r for r in recs) else {})
    out = []
    for r in recs:
        r = dict(r)
        d = r.pop("datum", None)
        if d is not None and int(d[0]) in z:
            r["z0"] = round(z[int(d[0])] - float(d[1]), 3)
        out.append({**r, "pids": sorted(int(p) for p in r.get("pids") or ())})
    if any("read" in r for r in out) and None not in (planar, law, airport, surf):
        from .group_publish import SolvedReader, resolve
        by = {int(g.gid): g for g in getattr(airport, "group_records", None) or ()}
        out, got = resolve(out, by, SolvedReader(planar, law, surf, airport), law)
        if counts is not None:
            counts.update(got)
    return tuple({k: v for k, v in r.items() if k != "read"} for r in out)


def record_seat(seat: "_t.Mapping[str, _t.Any] | None",
                conflict: "_t.Mapping[str, _t.Any] | None" = None) -> "dict | None":
    """A group record's ``seat`` (``model/group_record.GroupRecord.seat``)
    from its published seat, or its seat ``conflict``; ``None`` for
    neither (an excepted or unseated group)."""
    if conflict is not None:
        return {"conflict": dict(conflict)}
    if seat is None:
        return None
    return {"z0": seat["z0"], "source": seat["source"], "stations": seat.get("stations", 0),
            "multi": list(seat.get("multi") or ()), "pads": list(seat.get("faces") or ()),
            "feet": list(seat.get("feet") or (0, 0)),
            **({"refused": seat["refused"]} if seat.get("refused") else {})}
