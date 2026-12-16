"""THE GROUP RECORD BUILDER (spec ``beta12-seating-core-20261207`` §2.2;
the record itself is ``model/group_record``).

Built ONCE at the pack stage (``pipeline/build.pack_stage``, after the
view, the clusters and the underside and water maps), in this order:

1. VIEW GROUPS after connector parting -- ``group_routing.seat_plan``'s
   groups (``footprint_view.cut_view``: a cut connector, a long thin one
   with its supports, a group of its own, 12-04c/g); free lines in none.
2. CLASSES, one per group, first match: ``long_connector`` (a cut
   connector's group), ``bridge`` (a free bridge's member, or a group
   made only of members of ALL-DECK frames, ``placement_family.
   frame_is_bridge``: a road bridge or viaduct on its piers is no rigid
   group, the bridge code seats it, 12-04a (5), 10-22d), ``pit`` (a
   runway-end walled plate or a portal in a cut), ``shell`` (most parts
   adapt per part: a terrain-adapted frame, 12-04k (1)), ``soft`` (12-04a
   (6), 12-03d), else ``building``; a ``building`` body no seed carries
   whose contacts stand mostly on routed airside pavement, or whose every
   part stands in a self-placed family, is ``isolated`` (architecture
   review I5: no door line, no pad, read on S at its lowest contact feet;
   a parked aircraft or vehicle, stairs; no aircraft is identified); a
   SEED (a floor of its own) only when both hold (:func:`_isolates`).
   ``free_line`` (no group) is counted, never assigned here.  Read before the
   solve: the object stage's own
   class seats (an airside deck, a refused bridge, a plate-led pit) are
   post-solve and are not here.
3. MAPS: the underside maps (the seat cells: ``underside_levels.
   group_contacts``) and the water maps (the contact map) each group owns.
4. LEVELS: ``underside_levels.group_read`` (spec one-seat-s2d §4, 12-07a
   applied), the root first.
5. PERIMETER and DOOR LINE: ``airport/group_perimeter``.
6. WITNESSES: ``airport/level_witness`` on the pre-solve zero (§3.4).
7. ENDS of each long connector: the parts at the two ends of its long axis
   and the groups the line meets there (:func:`_meets`: a building before a
   ground sheet or another soft group).
8. SLOPED BASE: every member's authored bottom one plane the pack's own
   base read admits (``geom/pad_base_slope``, 11-19o (1); spec §4.1).
9. PIECES (``airport/group_attach``; owner RULINGS 2026-12-08l/p): a
   body with no floor of its own is a separate object -- the gap test on
   full geometry parted it -- and rides nothing: near its anchor its
   authored zero goes on our ground (:func:`_stands`; held where a
   placement outside the plan touches it), far from it its own lowest
   geometry stands; every record's PLACE and the CONTACTS its ground seat
   reads (I4: its own floor, else its own lowest geometry).

The record decides nothing in R1 (spec §7 R1: plans differ only by
``groups``).  Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import dataclasses as _dc
import time
import typing as _t
from collections import Counter

import numpy as np

from ..model.group_record import End, Ends, GroupRecord, Level, Member, class_counts
from .underside_levels import group_read

__all__ = ["SAMPLES", "build", "attach_group_records", "with_planar", "log_line"]

#: post bottoms and floor undersides kept per group for the scorecard (O5, O7)
SAMPLES = 48
#: the touching value for walls, roofs and decks (m; 12-07a (6))
TOUCH_WALL_M = 1.0
#: the long connector's slope cap's law key (``deck_profile``)
CAP_KEY = "deck.shear_max_grade"
#: the most door-line cells a record keeps for the seat's airside read
DOOR_MAX = 256
#: the ground visibility bar (RULINGS 2026-09-12y): a self-placed row's
#: lowest geometry within this of its ground line stands on its feet
GROUND_BAR_M = 0.5
#: the most door cells and contact samples a record serialises (the card's)
CELLS_MAX = 64


def _keys_of(by_map: _t.Mapping[tuple, int]) -> dict[int, tuple]:
    """``gid -> its map keys`` (sorted) of a ``map key -> gid`` reading."""
    out: dict[int, list] = {}
    for k, gid in by_map.items():
        out.setdefault(gid, []).append(k)
    return {g: tuple(sorted(v, key=str)) for g, v in out.items()}


def _projector(frame: _t.Any) -> _t.Callable:
    """``to_ll(e, n) -> (lats, lons)`` over arrays in the airport frame."""
    if getattr(frame, "crs", None):
        from .unit_perimeter import projector
        inv = projector(frame)[1]

        def to_ll(e, n):
            lo, la = inv(e, n)
            return la, lo
        return to_ll
    one = frame.transformers()[1]

    def to_ll_pts(e, n):
        pts = [one(float(x), float(y)) for x, y in zip(np.ravel(e), np.ravel(n), strict=True)]
        return (np.array([p[0] for p in pts], float), np.array([p[1] for p in pts], float))
    return to_ll_pts


def _dem_of(airport: _t.Any) -> _t.Callable[[np.ndarray, np.ndarray], np.ndarray]:
    """``z(e, n)`` of the airport's DEM over arrays (``nan`` unread)."""
    dem = getattr(airport, "dem", None)
    many = getattr(dem, "z_many", None)

    def z(e, n):
        e, n = np.asarray(e, float), np.asarray(n, float)
        if dem is None or not len(e):
            return np.full(len(e), np.nan)
        if many is not None:
            return np.asarray(many(e, n), float)
        out = np.full(len(e), np.nan)
        for k, (x, y) in enumerate(zip(e, n, strict=True)):
            try:
                v = dem.z(float(x), float(y))
            except Exception:
                v = None
            out[k] = np.nan if v is None else float(v)
        return out
    return z


def _cell_union(cells: np.ndarray, g: _t.Any) -> _t.Any:
    """The union of ``cells`` on grid ``g`` (frame metres), each grid row's
    runs as one box; raw (no closing, no simplification)."""
    import shapely
    gi, gj = g.gi[cells], g.gj[cells]
    order = np.lexsort((gj, gi))
    gi, gj = gi[order], gj[order]
    brk = np.r_[True, (gi[1:] != gi[:-1]) | (gj[1:] != gj[:-1] + 1)]
    starts = np.nonzero(brk)[0]
    ends = np.r_[starts[1:], len(gi)] - 1
    s = g.s
    x0 = (g.j0 + gj[starts]) * s
    x1 = (g.j0 + gj[ends] + 1) * s
    y0 = (g.i0 + gi[starts]) * s
    return shapely.union_all(shapely.box(x0, y0, x1, y0 + s))


def _outline(cells: np.ndarray, g: _t.Any, min_m2: float = 0.0) -> _t.Any:
    """The plan outline (frame metres) of ``cells`` on grid ``g`` as
    BUILDING EDGES (spec beta12-seating-core §4.2, the G3a STOP: a cell
    staircase is ~1 vertex per m2): each grid row's runs as boxes, unioned;
    pieces within the wall touching value of one another joined (a closing
    by half :data:`TOUCH_WALL_M`, 12-07a (6)); holes under ``min_m2``
    filled (a fragment merges into the level around it) and pieces under
    ``min_m2`` dropped (the one minimum floor area, judged per piece,
    12-07a (3)/(6)); the rest simplified at the CELL'S DIAGONAL -- a
    straight edge rasterised on the grid stays within it of its chord, so
    a staircase inside it is the grid, not an edge."""
    import shapely
    from shapely.geometry import Polygon
    if not len(cells):
        return Polygon()
    u = _cell_union(cells, g)
    r = 0.5 * TOUCH_WALL_M
    s = g.s
    u = u.buffer(r, join_style="mitre").buffer(-r, join_style="mitre")
    keep = []
    for poly in getattr(u, "geoms", [u]):
        if poly.is_empty or not hasattr(poly, "exterior") or poly.area < min_m2:
            continue
        holes = [h for h in poly.interiors if Polygon(h).area >= min_m2]
        keep.append(Polygon(poly.exterior, holes).simplify(s * np.sqrt(2.0)))
    return shapely.union_all(keep) if keep else Polygon()


def _rings(cells: np.ndarray, c: _t.Any, g: _t.Any, to_ll: _t.Callable, min_m2: float = 0.0
           ) -> tuple[tuple[tuple[float, float], ...], ...]:
    """The outline rings (lat/lon) of ``cells`` on grid ``g``
    (:func:`_outline`): exteriors and holes as separate rings."""
    return _poly_rings(_outline(cells, g, min_m2), to_ll)


def _contact_footprint(c: _t.Any, g: _t.Any, cells: np.ndarray, meets: np.ndarray,
                       y: float, split: float, storey: float, min_m2: float, close_m: float
                       ) -> _t.Any:
    """THE ROOT'S PAD FOOTPRINT (owner RULINGS 2026-12-08q (1)-(3), 12-08p
    (A)): where the group COMES DOWN to its root -- ``cells`` ground-meeting
    (nothing of it lower close by) from ``split`` under ``y`` to under a
    ``storey`` over it: wall bottoms, column feet, a floor on the ground (an
    underside a storey up is carried or an overhang, 12-08q (2)/(3)) --
    closed across ``close_m`` (a door
    in a wall, the bay between two feet: ``[building_pad] contact_close_m``),
    every hole the group itself covers filled (inside its walls is not an
    overhang, 12-08q (2)), and never beyond the group's own plan.  An
    underside standing higher outside that line (an eave, a balcony, a
    canopy's roof past its feet) is no part of it.  Pieces under ``min_m2``
    are dropped and the rest simplified as :func:`_outline` does."""
    import shapely
    from shapely.geometry import Polygon
    dy = c.h[cells] - y
    on = cells[meets[cells] & (dy >= -split) & (dy < storey)]
    if not len(on):
        return Polygon()
    u = _cell_union(on, g)
    plan = _cell_union(cells, g).buffer(0.5 * TOUCH_WALL_M, join_style="mitre")
    u = u.buffer(close_m, join_style="mitre").buffer(-close_m, join_style="mitre")
    keep = []
    for poly in getattr(u, "geoms", [u]):
        if poly.is_empty or not hasattr(poly, "exterior"):
            continue
        holes = [h for h in poly.interiors
                 if Polygon(h).intersection(plan).area < 0.5 * Polygon(h).area]
        keep.append(Polygon(poly.exterior, holes))
    u = shapely.union_all(keep).intersection(plan) if keep else Polygon()
    out = [p.simplify(g.s * np.sqrt(2.0)) for p in getattr(u, "geoms", [u])
           if p.geom_type == "Polygon" and p.area >= min_m2]
    return shapely.union_all(out) if out else Polygon()


def _poly_rings(u: _t.Any, to_ll: _t.Callable
                ) -> tuple[tuple[tuple[float, float], ...], ...]:
    """The rings (lat/lon) of the frame-metre polygon(s) ``u``."""
    out = []
    for poly in getattr(u, "geoms", [u]):
        if poly.is_empty or not hasattr(poly, "exterior"):
            continue
        for ring in (poly.exterior, *poly.interiors):
            xy = np.asarray(ring.coords, float)
            la, lo = to_ll(xy[:, 0], xy[:, 1])
            out.append(tuple((round(float(a), 7), round(float(b), 7))
                             for a, b in zip(la, lo, strict=True)))
    return tuple(out)


def _centre(cells: np.ndarray, c: _t.Any, to_ll: _t.Callable) -> tuple[float, float]:
    if not len(cells):
        return (0.0, 0.0)
    la, lo = to_ll(np.array([float(np.mean(c.e[cells]))]), np.array([float(np.mean(c.n[cells]))]))
    return (round(float(la[0]), 7), round(float(lo[0]), 7))


def _sample(idx: np.ndarray, c: _t.Any, y: np.ndarray, to_ll: _t.Callable
            ) -> tuple[tuple[float, float, float], ...]:
    """At most :data:`SAMPLES` of the cells ``idx`` (an even stride), as
    ``(lat, lon, y)``."""
    if not len(idx):
        return ()
    idx = idx[np.linspace(0, len(idx) - 1, min(len(idx), SAMPLES)).astype(np.int64)]
    la, lo = to_ll(c.e[idx], c.n[idx])
    return tuple((round(float(a), 7), round(float(b), 7), round(float(v), 3))
                 for a, b, v in zip(la, lo, y[idx], strict=True))


def _classes(airport: _t.Any, seat: _t.Any, members_of: _t.Mapping[int, list]) -> dict[int, str]:
    """``gid -> class`` (module doc, step 2)."""
    from .placement_family import frame_is_bridge
    bridge = {str(m) for fb in getattr(airport, "free_bridges", ()) or ()
              for m in getattr(fb, "members", ()) or ()}
    decks = {id(m) for u in airport.partition.units if frame_is_bridge(u) for m in u.members}
    pit = {str(i) for wp in getattr(airport, "walled_plates", ()) or ()
           for i in getattr(wp, "ids", ()) or ()}
    pit |= {str(getattr(cp, "object_id", "")) for cp in getattr(airport, "cut_portals", ()) or ()}
    # a group whose every row stands in a structure floor's frame IS the
    # structure (spec pack-pads-beyond-gate-20261215 R4): no pad
    frame = frozenset(getattr(airport, "floor_frame_ids", None) or ())
    adapted = frozenset(seat.adapted)
    soft = {g for g, why in (seat.routed or {}).items() if why == "soft"}
    out: dict[int, str] = {}
    for gid, mems in members_of.items():
        ids = {str(m.id) for m, _pids in mems}
        pids = [p for _m, ps in mems for p in ps]
        # an ELEVATED STRUCTURE (lonepad5 fix 4 (a); OMDB's people-mover
        # rail, owner 2026-12-15T13:40Z): every member a deck on piers
        # (``Member.elevated_deck``, ``deck_signature.elevated_deck``'s pier
        # test: its underside clears the ground, no floor at grade) is no
        # pad group; the deck path seats it as a bridge's
        out[gid] = ("long_connector" if gid in seat.connectors else
                    "bridge" if ids & bridge or all(id(m) in decks for m, _p in mems)
                    or (mems and all(getattr(m, "elevated_deck", False) for m, _p in mems))
                    else
                    "pit" if ids & pit or (frame and ids and ids <= frame) else
                    "shell" if pids and 2 * sum(p in adapted for p in pids) > len(pids) else
                    "soft" if gid in soft else "building")
    return out


def _pids_by_group(groups: _t.Mapping[int, int]) -> dict[int, list[int]]:
    """``gid -> [pid]`` of a ``pid -> gid`` relation."""
    out: dict[int, list[int]] = {}
    for q, g in groups.items():
        out.setdefault(int(g), []).append(int(q))
    return out


def _members_of(part: _t.Any, groups: _t.Mapping[int, int]
                ) -> tuple[dict[int, list], dict[int, float], dict[int, bool]]:
    """``(gid -> [(member, its pids in the group)], pid -> its unit's AGL,
    pid -> stands on feet)``, partition order."""
    out: dict[int, list] = {}
    agl: dict[int, float] = {}
    feet: dict[int, bool] = {}
    for u in part.units:
        for m in u.members:
            by: dict[int, list[int]] = {}
            for p in m.parts:
                q = int(p.pid)
                agl[q] = float(getattr(u, "agl_m", 0.0) or 0.0)
                feet[q] = bool(getattr(p, "feet", ()) or ())
                if q in groups:
                    by.setdefault(groups[q], []).append(q)
            for gid, pids in by.items():
                out.setdefault(gid, []).append((m, tuple(pids)))
    return out, agl, feet


def _box_xy(part: _t.Any, to_xy: _t.Callable) -> dict[int, tuple[float, float, float, float]]:
    """``pid -> (e0, n0, e1, n1)`` of every part's plan box in the frame."""
    pids, b = [], []
    for u in part.units:
        for m in u.members:
            for p in m.parts:
                pids.append(int(p.pid))
                b.append(p.box)
    if not b:
        return {}
    a = np.asarray(b, float).reshape(-1, 4)
    x0, y0 = to_xy(a[:, 1], a[:, 0])
    x1, y1 = to_xy(a[:, 3], a[:, 2])
    return {q: (min(x0[k], x1[k]), min(y0[k], y1[k]), max(x0[k], x1[k]), max(y0[k], y1[k]))
            for k, q in enumerate(pids)}


def _verts_xy(p: _t.Any, xy_of: _t.Callable) -> np.ndarray:
    """Part ``p``'s plan vertices in the frame: its outline rings, else its
    box corners."""
    ll = [(float(v[0]), float(v[1])) for r in getattr(p, "rings", ()) or () for v in r]
    ll = ll or [(p.box[i], p.box[j]) for i in (0, 2) for j in (1, 3)]
    return np.column_stack(xy_of([a for a, _b in ll], [b for _a, b in ll]))


def _ends(gid: int, pids: _t.Sequence[int], base: _t.Mapping[int, float],
          box: _t.Mapping[int, tuple], groups: _t.Mapping[int, int], contacts: _t.Mapping,
          to_ll: _t.Callable, cls: _t.Mapping[int, str], ring: _t.Mapping[int, np.ndarray]
          ) -> "Ends | None":
    """A long connector's two ends (module doc, step 7); ``ring``: the
    connector parts' plan vertices."""
    pids = [q for q in pids if q in box]
    if len(pids) < 1:
        return None
    b = np.asarray([box[q] for q in pids], float)
    cx, cy = 0.5 * (b[:, 0] + b[:, 2]), 0.5 * (b[:, 1] + b[:, 3])
    pts = np.column_stack([np.r_[b[:, 0], b[:, 2]], np.r_[b[:, 1], b[:, 3]]])
    mu = pts.mean(axis=0)
    _w, v = np.linalg.eigh(np.cov((pts - mu).T) if len(pts) > 2 else np.eye(2))
    ax = v[:, -1]
    s = (np.column_stack([cx, cy]) - mu) @ ax
    corner = (pts - mu) @ ax
    v = np.concatenate([ring[q] for q in pids])
    sv = (v - mu) @ ax
    out = []
    for k, side in ((int(np.argmin(s)), -1.0), (int(np.argmax(s)), 1.0)):
        q = pids[k]
        touched = Counter(groups[o] for o in contacts.get(q, ()) if groups.get(o, gid) != gid)
        tip = v[side * sv >= side * s[k]]
        tip = np.vstack([np.reshape(box[q], (2, 2)), tip])
        la, lo = to_ll(np.array([cx[k]]), np.array([cy[k]]))
        out.append(End(_meets(gid, touched, (*tip.min(axis=0), *tip.max(axis=0)), box, groups,
                              cls),
                       (round(float(la[0]), 7), round(float(lo[0]), 7)),
                       round(float(base.get(q, 0.0)), 3)))
    return Ends(out[0], out[1], round(float(corner.max() - corner.min()), 1), CAP_KEY)


def _meets(gid: int, touched: Counter, tip: tuple, box: _t.Mapping[int, tuple],
           groups: _t.Mapping[int, int], cls: _t.Mapping[int, str]) -> int:
    """The group a long connector meets at one end (-1 none): most of those
    its end part touches, else of those standing within the touching value
    of ``tip`` -- the end part's box and the line beyond it (a guideway
    runs on past its last pier into the building).  A soft group (a ground
    sheet, trees) is the end only where nothing else is."""
    hard = Counter({g: n for g, n in touched.items() if cls.get(g) != "soft"})
    if not hard:
        x0, y0, x1, y1 = tip
        near = Counter(groups[o] for o, (a0, b0, a1, b1) in box.items()
                       if o in groups and groups[o] != gid and a0 <= x1 + TOUCH_WALL_M
                       and a1 >= x0 - TOUCH_WALL_M and b0 <= y1 + TOUCH_WALL_M
                       and b1 >= y0 - TOUCH_WALL_M)
        hard = Counter({g: n for g, n in near.items() if cls.get(g) != "soft"}) or touched or near
    return hard.most_common(1)[0][0] if hard else -1


def _z0_estimate(door_modal: np.ndarray, door_y: "float | None", c: _t.Any, dem: np.ndarray,
                 seat: _t.Any, seat_dem: np.ndarray, root: float, split: float,
                 lows: np.ndarray) -> "float | None":
    """The pre-solve zero (§3.4): an airside group's DEM under its door
    stations less the door line; else the median ``ground - y`` over its
    root contact cells (its seat cells off the lower levels, else its
    contact-map cells at the root)."""
    def med(v):
        v = v[np.isfinite(v)]
        return float(np.median(v)) if len(v) else None
    if door_y is not None and len(door_modal):
        g = med(dem[door_modal])
        if g is not None:
            return round(g - door_y, 3)
    if seat is not None and len(seat.h):
        keep = ~lows if len(lows) == len(seat.h) else np.ones(len(seat.h), bool)
        g = med((seat_dem - seat.h)[keep])
        if g is not None:
            return round(g, 3)
    at = np.abs(c.h - root) <= split
    return None if not at.any() else (lambda v: None if v is None else round(v, 3))(
        med((dem - c.h)[at]))


def _level(kind: str, y: float, area: float, pieces: int, cells: np.ndarray, c: _t.Any,
           g: _t.Any, to_ll: _t.Callable, *, lift: float = float("nan"),
           standing: float = 0.0, inside: float = 0.0, witness: str = "none",
           accepted: bool = True, why: str = "root", move: "float | None" = None,
           min_m2: float = 0.0) -> Level:
    return Level(kind, round(float(y), 3), round(float(area), 1), int(pieces),
                 _rings(cells, c, g, to_ll, min_m2), round(float(lift), 3) if lift == lift else 0.0,
                 round(float(standing), 3), round(float(inside), 3), witness, bool(accepted),
                 why, move, _centre(cells, c, to_ll))


def _ll_of(cells: np.ndarray, c: _t.Any, y: np.ndarray, to_ll: _t.Callable, most: int
           ) -> tuple:
    """At most ``most`` of ``cells`` (an even stride) as ``(lat, lon, y)``."""
    if not len(cells):
        return ()
    idx = cells[np.linspace(0, len(cells) - 1, min(len(cells), most)).astype(np.int64)]
    la, lo = to_ll(c.e[idx], c.n[idx])
    return tuple((round(float(a), 7), round(float(b), 7), round(float(v), 3))
                 for a, b, v in zip(la, lo, y[idx], strict=True))


def _contact_level(c: _t.Any, meets: np.ndarray, tol: float, root: float
                   ) -> tuple[np.ndarray, "float | None"]:
    """``(cells, y)``: what a ground seat reads (review §4 rule 5) -- the
    group's ROOT, its own read (architecture review I4: a seat contact is
    the body's own lowest floor, never the largest underside -- MEASURED
    KMCI g15849 root 0.0 read at +12.5, a canopy's underside, seated 12.5 m
    low; LDSP g9650 a pipe rack's deck at +5.0 over its posts at 0.0):
    its ground-meeting cells within ``tol`` of the root, else any of its
    cells there, else the ground-meeting cells of its LOWEST touch with the
    root's ``y`` (a floor raised under a storey keeps ``y = 0`` on the
    ground, 12-04i)."""
    fin = np.isfinite(c.h)
    near = fin & (np.abs(c.h - root) <= tol)
    for sel in (near & meets, near):
        at = np.nonzero(sel)[0]
        if len(at):
            return at, None
    at = np.nonzero(meets & fin)[0]
    if not len(at):
        return at, None
    return at[c.h[at] <= float(np.min(c.h[at])) + tol], float(root)


def _solid(parts: _t.Sequence[_t.Any]) -> list:
    """The parts that are the body's geometry (no line), else all: a
    scatter piece is geometry the body stands on (MEASURED KMCI masts: the
    pole, a scatter piece of its trimsheet, is the only part reaching
    their base at -15.20)."""
    return [p for p in parts if not getattr(p, "line", False)] or list(parts)


def _part_feet(parts: _t.Sequence[_t.Any], tol: float,
               lift: _t.Callable[[int], float] = lambda q: 0.0) -> tuple:
    """A group with no water cell (M4): its LOWEST SOLID parts' centres and
    bases ``(lat, lon, y)`` in its frame (within ``tol`` of the lowest) --
    its own lowest geometry (architecture review I4: never a footed part
    standing higher, MEASURED KMCI masts' lamp platforms at +17.33 over
    their bases at -15.20) -- its place and what rule 6 reads."""
    solid = _solid(parts)
    if not solid:
        return ()
    ys = [float(p.base_y) + lift(int(p.pid)) for p in solid]
    lo = min(ys)
    return tuple((round(float(p.lat), 7), round(float(p.lon), 7), round(y, 3))
                 for p, y in zip(solid, ys, strict=True) if y <= lo + tol)[:CELLS_MAX]


def _base_y(parts: _t.Sequence[_t.Any], lift: _t.Callable[[int], float]) -> "float | None":
    """I4: the lowest height of the group's solid geometry in its frame."""
    solid = _solid(parts)
    return round(min(float(p.base_y) + lift(int(p.pid)) for p in solid), 3) if solid else None


def build(airport: _t.Any, law: _t.Any, *, framed: bool = True
          ) -> tuple[tuple[GroupRecord, ...], dict]:
    """THE GROUP RECORDS of ``airport`` (module doc) and the build's stats
    (``seconds``, ``reader_s``, ``classes``, ``levels`` by kind/verdict,
    ``pieces`` -- every raw piece off a root as ``(y, m2, verdict)``,
    ``candidates`` -- the upper candidates with their shares -- and
    ``frames``: per several-family group its families, ``P`` spread and the
    door cells' share by family).  ``framed`` (default): every height in
    the group's ONE frame (``airport/group_frame``, architecture review I1);
    ``False`` reads each map in its own (the census's "before")."""
    from ..geom.pad_base_slope import _qualifies
    from . import underside_levels as _ul
    from .group_perimeter import airside_near
    from .group_perimeter import read as _perimeter
    from .group_routing import seat_plan
    from .level_witness import judge
    t0 = time.perf_counter()
    part = getattr(airport, "partition", None)
    stats: dict[str, _t.Any] = {"seconds": 0.0, "reader_s": 0.0, "pieces": [],
                                "candidates": [], "isolated": {}}
    if part is None or getattr(part, "footprint", None) is None:
        return (), stats
    seat = seat_plan(None, airport, law)
    groups = dict(seat.groups)
    members_of, _agl, feet = _members_of(part, groups)
    cls = _classes(airport, seat, members_of)
    from .author_ground import AuthorGround
    from .group_frame import flat_lifts, member_zeros, pid_p, reference_lift, references
    p_of, u_of = pid_p(airport)
    area = {int(p.pid): float(p.area_m2) for u in part.units for m in u.members for p in m.parts}
    refs = references(groups, area, p_of, u_of)
    ref = refs if framed else None
    # THE FLAT FRAME, ONE DATUM (owner RULINGS 2026-12-13d (1); ``group_frame``)
    zeros = member_zeros(part.units)
    steps: dict = {}
    lifts = {gid: flat_lifts(qs, area, p_of, u_of, zeros, steps)
             for gid, qs in _pids_by_group(groups).items()}
    # the pack author's own ground (one-pad review 2026-12-15 §3 witness (1))
    author = AuthorGround(airport) if framed else None
    over_pack = ({gid: reference_lift(qs, area, u_of, zeros)
                  for gid, qs in _pids_by_group(groups).items()} if author else {})
    stats["steps"] = steps

    def lift(gid: int, q: int) -> float:
        """Part ``q``'s move into group ``gid``'s frame (I1, flat: 13d)."""
        return lifts.get(gid, {}).get(q, 0.0) if framed else 0.0
    kw = _ul.water_law(law)
    split, storey = float(kw["split_m"]), float(kw["storey"])
    pkw = {"split_m": split, "storey": storey, "min_m2": float(kw["level_min_m2"]),
           "grade_max": float(law.tables.emit.design.bank_slope)}
    cells_min = int(law.tables.structures.building_pad.level_cells_min)
    rms_max = float(law.tables.structures.base_profile.sloped_pad_rms_m)
    by_map = _ul.map_groups(airport, seat.groups, seat.skip, seat.adapted)
    by_water = (_ul.map_groups(airport, seat.groups, seat.skip, seat.adapted,
                               maps=airport.water) if getattr(airport, "water", None) else {})
    keys: dict[int, list] = {}
    for k, gid in [*by_map.items(), *by_water.items()]:
        keys.setdefault(gid, []).append(k)
    ukeys = _keys_of(by_map)
    contacts = _ul.group_contacts(airport, by_map, ref)
    water = _ul._water_cells(airport, by_water, ref)
    to_ll = _projector(airport.frame)
    to_xy = None
    if getattr(airport.frame, "crs", None):
        from .unit_perimeter import projector
        to_xy = projector(airport.frame)[0]
    zdem = _dem_of(airport)
    near = airside_near(airport, TOUCH_WALL_M)
    base = {int(p.pid): float(p.base_y) + lift(groups[int(p.pid)], int(p.pid))
            if int(p.pid) in groups else float(p.base_y)
            for u in part.units for m in u.members for p in m.parts}
    pc: dict[int, set] = {}
    for a, b in getattr(part, "contacts", ()) or ():
        pc.setdefault(int(a), set()).add(int(b))
        pc.setdefault(int(b), set()).add(int(a))
    box = _box_xy(part, to_xy) if to_xy is not None else {}
    part_of = {int(p.pid): p for u in part.units for m in u.members for p in m.parts}

    def xy_of(la, lo):
        la, lo = np.asarray(la, float), np.asarray(lo, float)
        if to_xy is not None:
            return to_xy(lo, la)
        one = airport.frame.transformers()[0]
        pts = [one(float(b), float(a)) for a, b in zip(la, lo, strict=True)]
        return (np.array([q[0] for q in pts], float), np.array([q[1] for q in pts], float))
    contents = set()
    fv = part.footprint
    if getattr(fv, "contents", None) is not None:
        contents = {int(q) for q, k in zip(fv.pids.tolist(), fv.contents.tolist(), strict=True)
                    if k}
    lines = {gid: [p for _m, ps in members_of[gid] for p in ps]
             for gid in members_of if cls[gid] == "long_connector" and box}
    ends = {gid: _ends(gid, ps, base, box, groups, pc, to_ll, cls,
                       {q: _verts_xy(part_of[q], xy_of) for q in ps})
            for gid, ps in lines.items()}
    # pass 1: every seated group's read, door line and pre-solve zero
    reads: dict[int, tuple] = {}
    tr = 0.0
    for gid in sorted(members_of):
        c = water.get(gid)
        if c is None or not len(c.h) or gid in seat.skip:
            continue
        t1 = time.perf_counter()
        sc = contacts.get(gid)
        rd, how, ev = group_read(c, sc, kw, cells_min)
        tr += time.perf_counter() - t1
        g = _ul._Grid(c)
        stretches, door, modal, air, meets = _perimeter(
            c, g, near, _ul.LEVEL_DZ, to_ll, float(kw["frontage_m"]), float(kw["band_m"]))
        dem = zdem(c.e, c.n)
        lows = (g.covers(np.concatenate([lv.cells for lv in rd.levels if lv.kind == "lower"]),
                         sc.e, sc.n)
                if sc is not None and any(lv.kind == "lower" for lv in rd.levels)
                else np.zeros(0, bool))
        sdem = zdem(sc.e, sc.n) if sc is not None else np.zeros(0)
        z0 = _z0_estimate(modal, None if door is None else door.y, c, dem, sc, sdem, rd.root,
                          split, lows)
        reads[gid] = (c, g, rd, how, stretches, door, dem, air, z0, modal, meets)
        stats["pieces"].extend((gid, *p) for p in rd.pieces)
        stats["candidates"].extend((gid, u) for u in rd.candidates)
    stats["reader_s"] = round(tr, 2)
    stats["frames"] = _families(members_of, reads, p_of, u_of, refs)
    # the connector ends each level may land on: (e, n, z from the other group's zero)
    land: dict[int, list] = {}
    if to_xy is not None:
        for en in ends.values():
            if en is None:
                continue
            for here, there in ((en.a, en.b), (en.b, en.a)):
                z_other = reads.get(there.gid, (None,) * 11)[8]
                if here.gid < 0 or z_other is None:
                    continue
                x, y = to_xy(np.array([here.at[1]]), np.array([here.at[0]]))
                land.setdefault(here.gid, []).append((float(x[0]), float(y[0]),
                                                      z_other + here.y))
    # SEEDS: a building group with a floor of its own.  The PIECE rules
    # (``group_attach``, ``full_links.supports``) are deleted with the
    # outline groups (RULINGS 2026-12-13a/d (2): a piece is in its group
    # and moves with it; lane L2 restates the seat)
    att: dict = {g: "seed" for g in _seeds(members_of, cls, reads, kw)}
    stats["attach"] = att
    stands: dict = {}
    stats["stand"] = {}
    on_air = _airside_test(airport)
    # I5/I7 (owner RULINGS 2026-12-08c (1)): an object of SELF-PLACED
    # families stands on the ground as authored (:func:`_isolates`)
    placed = (_self_placed(part, box, to_xy, members_of, u_of, law)
              if to_xy is not None else frozenset())
    stats["self_placed"] = sorted(placed)
    stats["isolation"] = {}
    out = []
    for gid in sorted(members_of):
        mems = members_of[gid]
        pids = tuple(sorted(p for _m, ps in mems for p in ps))
        rows = tuple(sorted({str(m.id) for m, _ps in mems}))
        en = ends.get(gid)
        rides = None
        if not any(feet.get(p) for p in pids):
            votes = Counter(groups[o] for p in pids for o in pc.get(p, ())
                            if groups.get(o, gid) != gid)
            rides = votes.most_common(1)[0][0] if votes else None
        members = []
        for m, ps in mems:
            zy = float(getattr(m, "zero_y", 0.0) or 0.0)
            rel = ("inside" if all(p in contents for p in ps) else
                   f"connects:{en.a.gid},{en.b.gid}" if en is not None else
                   f"rides:{rides}" if rides is not None else "rigid")
            # I1/I2 on the flat frame (13d): the row's file origin over the
            # group's ONE datum (``lift - zero_y``): it stands at ``z0 + offset_m``
            members.append(Member(str(m.id), tuple(ps), rel,
                                  "exact" if len(rows) == 1 or zy != 0.0 else "assumed",
                                  round(lift(gid, ps[0]) - zy, 4)))
        parts = [part_of[q] for q in pids if q in part_of]
        rec = GroupRecord(gid, cls[gid], pids, rows, tuple(members),
                          tuple(sorted(p for p in pids if p in seat.adapted)), ends=en,
                          sloped_base=bool(mems) and all(_qualifies(m, rms_max) for m, _ps in mems),
                          aloft_m=getattr(att.get(gid), "aloft_m", None),
                          map_keys=tuple(sorted(keys.get(gid, ()), key=str)),
                          under_keys=ukeys.get(gid, ()))
        if gid in reads:
            rec = _with_levels(rec, reads[gid], land.get(gid, ()), storey, split,
                               float(kw["band_m"]), to_ll, judge, float(kw["level_min_m2"]),
                               float(kw["close_m"]),
                               author=_author_of(author, reads[gid][0], over_pack.get(gid, 0.0)),
                               pieces_kw=pkw)
        def lf(q: int, g: int = gid) -> float:
            return lift(g, q)
        seed, air = att.get(gid) == "seed", on_air(rec.contacts)
        if rec.cls == "building" and (seed or gid in placed or air):
            stats["isolation"][gid] = (seed, gid in placed, air, 0 if rec.door_line is None
                                       else int(rec.door_line.stations))
        held = stands.get(gid, ("",))[0] == "held"
        if rec.cls == "building" and not held and _isolates(seed, gid in placed, air):
            # (a piece held by what stands outside the plan moves with it,
            # 12-08p (C): never isolated)
            # I5: a body standing on the airside takes it as it is -- no door
            # line, no pad; read on S at its lowest contact feet
            rec = _dc.replace(rec, cls="isolated", door_line=None, door_xy=(), door_cells=())
            stats["isolated"][gid] = None
        if rec.cls == "isolated":
            rec = _dc.replace(rec, contacts=_lowest_feet(parts, law, lf))
        elif gid in stands:
            # a separate piece (12-08p): its authored zero on our ground at
            # its own lowest parts, or where what holds it stands
            rec = _dc.replace(rec, contacts=stands[gid][1])
        elif gid not in reads or rec.root_how == "none":
            # I4: no floor of its own read -- its own lowest geometry
            rec = _dc.replace(rec, contacts=_part_feet(parts, _ul.LEVEL_DZ, lf))
        # a piece held or at its anchor keeps its place on itself
        at = _place_of(_dc.replace(rec, contacts=()) if gid in stands else rec, parts)
        out.append(_dc.replace(rec, at=at, frame_z=refs.get(gid),
                               base_y=_base_y(parts, lf)))
    stats["seconds"] = round(time.perf_counter() - t0, 2)
    stats["classes"] = class_counts(out)
    return tuple(out), stats


def _isolates(seed: bool, placed: bool, air: bool) -> bool:
    """I5: a ``building`` body no seed carries stands as it is when it
    stands mostly on routed airside pavement (``air``) or in self-placed
    families (``placed``); a SEED -- a floor of its own -- only when both
    hold (riders review ``beta12-riders-review-20261208`` §5, objective C).
    MEASURED (lane lb12r2d): pavement alone isolated KATL terminal F (6,108
    parts, a wall door line of 2,232 stations) and seated it 5.4 m off its
    door estimate with its riders; the parked airliners with a floor read
    are self-placed AND on the apron."""
    return (placed and air) if seed else (placed or air)


def _self_placed(part: _t.Any, box: _t.Mapping[int, tuple], to_xy: _t.Callable,
                 members_of: _t.Mapping[int, list], u_of: _t.Mapping[int, int],
                 law: _t.Any) -> frozenset:
    """The groups whose every part stands in a SELF-PLACED family
    (``group_frame.self_placed``: anchor within ``rigid_reach_m`` of its
    own geometry, lowest geometry within the ground bar of its ground
    line), seeds included (:func:`_isolates` reads both)."""
    from .group_frame import self_placed
    pl = law.tables.structures.placement
    units = self_placed(part.units, box, to_xy, reach_m=float(pl.rigid_reach_m),
                        bar_m=GROUND_BAR_M)
    return frozenset(g for g, mems in members_of.items()
                     if all(u_of.get(int(q)) in units for _m, ps in mems for q in ps))


def _airside_test(airport: _t.Any) -> _t.Callable[[tuple], bool]:
    """I5: ``on(contacts) -> bool`` -- most of a record's contact samples
    ``(lat, lon, y)`` stand on routed airside pavement
    (``unit_underside._routed_pavement``; none: never)."""
    import shapely

    from .unit_underside import _routed_pavement
    air = _routed_pavement(airport)
    if air is None:
        return lambda contacts: False
    shapely.prepare(air)
    to_xy = airport.frame.transformers()[0]

    def on(contacts: tuple) -> bool:
        if not contacts:
            return False
        xy = [to_xy(float(c[1]), float(c[0])) for c in contacts]
        got = shapely.contains_xy(air, np.array([p[0] for p in xy]), np.array([p[1] for p in xy]))
        return bool(got.mean() > 0.5)
    return on


def _seeds(members_of: _t.Mapping[int, list], cls: _t.Mapping[int, str],
           reads: _t.Mapping[int, tuple], kw: _t.Mapping) -> set[int]:
    """The ``building`` groups with a floor of their own (a root read
    over ``level_min_m2``, or read on their own ground)."""
    min_m2 = float(kw["level_min_m2"])
    seeds: set[int] = set()
    for gid in members_of:
        rd = reads.get(gid)
        if cls[gid] != "building" or rd is None:
            continue
        c, g, r, how = rd[0], rd[1], rd[2], rd[3]
        taken = np.zeros(len(c.h), bool)
        for lv in r.levels:
            taken[lv.cells] = True
        root = np.nonzero(~taken & (np.abs(c.h - r.root) <= float(kw["split_m"])))[0]
        if how == "own" or len(root) * g.s * g.s >= min_m2:
            seeds.add(gid)
    return seeds


def _families(members_of: _t.Mapping[int, list], reads: _t.Mapping[int, tuple],
              p_of: _t.Mapping[int, float], u_of: _t.Mapping[int, int],
              refs: _t.Mapping[int, float]) -> dict:
    """``gid -> {families, spread, ref, door}`` of every group whose parts
    stand on several anchor families (I1; the S0 census): their ``P`` by
    unit, its spread, the reference ``P`` and the door line's cells by
    family (unit -> cells)."""
    out = {}
    for gid, mems in members_of.items():
        us = {u_of[q]: p_of[q] for _m, ps in mems for q in ps if q in u_of}
        if len(us) < 2:
            continue
        rd = reads.get(gid)
        door = {}
        if rd is not None and rd[5] is not None and getattr(rd[0], "fam", None) is not None:
            door = {int(k): int(v) for k, v in Counter(rd[0].fam[rd[9]].tolist()).items()}
        out[gid] = {"families": {int(u): round(z, 3) for u, z in sorted(us.items())},
                    "spread": round(max(us.values()) - min(us.values()), 3),
                    "ref": refs.get(gid), "door": door}
    return out


def _author_of(author: _t.Any, c: _t.Any, over: float) -> "_t.Callable | None":
    """``(cells, y) -> bool``: the author's ground (``airport/author_ground``)
    witnesses a level ``y`` of the group's frame over ``c``'s ``cells``;
    ``over`` the frame's zero over the pack's ground.  ``None`` without a
    terrain model."""
    if not author:
        return None
    from .level_witness import AGREE_M
    return lambda cells, y: author.agrees(c.e[cells], c.n[cells], y + over, AGREE_M)


def _with_levels(rec: GroupRecord, got: tuple, ends: _t.Sequence, storey: float, split: float,
                 band: float, to_ll: _t.Callable, judge: _t.Callable, min_m2: float = 0.0,
                 close_m: float = 0.0, author: "_t.Callable | None" = None,
                 pieces_kw: "_t.Mapping | None" = None) -> GroupRecord:
    """``rec`` with its levels, perimeter, door line, zero and samples; the
    levels' rings drop pieces under ``min_m2`` (:func:`_outline`); the
    root's rings are its pad footprint (:func:`_contact_footprint`, closed
    across ``close_m``); ``author`` the author's-ground witness
    (:func:`_author_of`); ``pieces_kw`` the piece table's law
    (``airport/group_pieces``; ``None``: none)."""
    c, g, rd, how, stretches, door, dem, air, z0, modal, meets = got
    airside = np.zeros(len(c.h), dtype=bool)
    airside[air] = True
    taken = np.zeros(len(c.h), dtype=bool)
    levels = []
    for lv in rd.levels:
        taken[lv.cells] = True
        wit, ok, why, move = judge(lv, z0, c, g, dem, airside, ends, storey, author)
        levels.append(_level(lv.kind, lv.y, lv.area_m2, lv.pieces, lv.cells, c, g, to_ll,
                             lift=lv.lift, standing=lv.standing, inside=lv.inside,
                             witness=wit, accepted=ok, why=why, move=move, min_m2=min_m2))
    root_cells = np.nonzero(~taken)[0]
    near_root = root_cells[np.abs(c.h[root_cells] - rd.root) <= split]
    root = _level("root", rd.root, len(near_root) * g.s * g.s, 1, root_cells, c, g, to_ll,
                  why=f"root:{how}", min_m2=min_m2)
    # the root's rings are its pad footprint: where the group comes down
    # to it (12-08q), never the whole plan
    root = _dc.replace(root, rings=_poly_rings(_contact_footprint(
        c, g, root_cells, meets, rd.root, split, storey, min_m2, close_m), to_ll))
    door_at = modal[::max(1, -(-len(modal) // DOOR_MAX))] if door is not None else ()
    post = _posts(c, g, rd, levels, band, close_m)
    pieces = ()
    if pieces_kw is not None:
        from .group_pieces import record_pieces
        pieces = record_pieces(
            c, g, rd.root, [(w, x) for w, x in zip(rd.levels, levels, strict=True)
                            if w.kind == "lower" and x.accepted], pieces_kw,
            lambda cells: _rings(cells, c, g, to_ll, min_m2),
            lambda cells: _centre(cells, c, to_ll))
    floors = near_root[c.surf[near_root]]
    return _dc.replace(rec, levels=(root, *levels), perimeter=stretches, door_line=door,
                       root_how=how, z0_est=z0, posts=_sample(post, c, c.h, to_ll),
                       floors=_sample(floors, c, c.u, to_ll),
                       door_xy=tuple((float(c.e[i]), float(c.n[i])) for i in door_at),
                       door_cells=tuple(p[:2] for p in _ll_of(modal, c, c.h, to_ll, CELLS_MAX)),
                       contacts=_root_contacts(c, meets, rd.root, to_ll), pieces=pieces)


def _posts(c: _t.Any, g: _t.Any, rd: _t.Any, levels: _t.Sequence, band: float,
           close_m: float) -> np.ndarray:
    """O5's posts: the uprights whose bottoms reach a floor the ground meets
    -- the root anywhere, an accepted level only ON ITS OWN PLAN (its cells,
    within ``close_m``; spec group-pads-respec §5: a height test with no plan
    test judged KATL g116142's uprights 104-779 m from its one 269 m2 upper
    level against the ground under them).  A fascia or an eave hanging in
    the air is no post; an upright at an upper level's height off that
    level's plan stands on the group's own deck and is not judged."""
    from scipy.spatial import cKDTree
    with np.errstate(invalid="ignore"):
        up = ~c.surf & np.isfinite(c.h)
        hit = up & (np.abs(c.h - rd.root) <= band)
        reach = max(float(close_m), float(g.s))
        for lv, x in zip(rd.levels, levels, strict=True):
            if not x.accepted or not len(lv.cells):
                continue
            at = np.nonzero(up & ~hit & (np.abs(c.h - lv.touch) <= band))[0]
            if not len(at):
                continue
            tree = cKDTree(np.c_[c.e[lv.cells], c.n[lv.cells]])
            d, _k = tree.query(np.c_[c.e[at], c.n[at]], distance_upper_bound=reach)
            hit[at[np.isfinite(d)]] = True
    return np.nonzero(hit)[0]


def _root_contacts(c: _t.Any, meets: np.ndarray, root: float, to_ll: _t.Callable) -> tuple:
    """:func:`_contact_level`'s cells as ``(lat, lon, y)`` samples."""
    from .underside_levels import LEVEL_DZ
    cells, y = _contact_level(c, meets, LEVEL_DZ, root)
    got = _ll_of(cells, c, c.h, to_ll, CELLS_MAX)
    return got if y is None else tuple((a, b, round(y, 3)) for a, b, _h in got)


def _lowest_feet(parts: _t.Sequence[_t.Any], law: _t.Any,
                 lift: _t.Callable[[int], float] = lambda q: 0.0) -> tuple:
    """An ``isolated`` group's lowest contact feet ``(lat, lon, y)`` in its
    frame (``placement_motion.lowest_contact_feet`` at the motion step);
    with no footed part, its lowest geometry (I4; MEASURED LDSP stairs)."""
    from .placement_motion import lowest_contact_feet
    feet = [(f[0], f[1], float(f[2]) + lift(int(p.pid))) for p in parts if not p.line
            for f in p.feet]
    if not feet:
        from .underside_levels import LEVEL_DZ
        return _part_feet(parts, LEVEL_DZ, lift)
    low = lowest_contact_feet(feet, float(law.tables.emit.cockpit.motion_step_m))
    return tuple((round(float(f[0]), 7), round(float(f[1]), 7), round(float(f[2]), 3))
                 for f in low)[:CELLS_MAX]


def _place_of(rec: GroupRecord, parts: _t.Sequence[_t.Any]) -> "tuple[float, float] | None":
    """The record's PLACE: its root's centre, else its door line's, else its
    contacts', else its parts' (module doc, step 9)."""
    root = next((lv.at for lv in rec.levels if lv.kind == "root"), None)
    if root is not None:
        return root
    if rec.door_line is not None:
        return rec.door_line.at
    pts = [p[:2] for p in rec.contacts] or [(float(p.lat), float(p.lon)) for p in parts]
    if not pts:
        return None
    return (round(float(np.mean([a for a, _b in pts])), 7),
            round(float(np.mean([b for _a, b in pts])), 7))


def with_planar(airport: _t.Any, planar: _t.Any, law: _t.Any) -> _t.Any:
    """``airport`` with its records' ADAPTED parts and underside maps read
    again with the planar stage's adapted parts (``group_routing.seat_plan``
    on ``planar``) -- what the pack stage could not hold -- and its excepted
    groups' maps left out.  The seat (``constraints/group_seat``) and the perimeter read
    the records so completed; nothing else changes."""
    from .group_routing import seat_plan
    from .underside_levels import map_groups
    recs = getattr(airport, "group_records", None)
    if not recs:
        return airport
    sp = seat_plan(planar, airport, law)
    # RULINGS 2026-12-07g: the record's class is the class -- an excepted
    # group holds no map, a building group every map it carries the vote of
    from ..model.group_record import EXCEPTED
    skip = frozenset(r.gid for r in recs if r.cls in EXCEPTED)
    ukeys = _keys_of(map_groups(airport, sp.groups, skip, sp.adapted))
    return _dc.replace(airport, group_records=tuple(
        _dc.replace(r, adapted_pids=tuple(p for p in r.pids if p in sp.adapted),
                    under_keys=ukeys.get(r.gid, ()))
        for r in recs))


def attach_group_records(airport: _t.Any, law: _t.Any) -> tuple[_t.Any, dict]:
    """``airport`` with :attr:`Airport.group_records` built (:func:`build`)."""
    recs, stats = build(airport, law)
    return _dc.replace(airport, group_records=recs), stats


def log_line(icao: str, records: _t.Sequence[GroupRecord], stats: _t.Mapping) -> str:
    """The build log's ``[groups]`` line: groups by class, levels by kind
    and verdict, door lines, seconds."""
    cc = stats.get("classes") or class_counts(records)
    lv = Counter((x.kind, x.accepted) for r in records for x in r.levels if x.kind != "root")
    return (f"[groups] {icao}: {len(records)} group record(s) ("
            + ", ".join(f"{k} {v}" for k, v in cc.items() if v)
            + f"); levels lower {lv[('lower', True)]}+{lv[('lower', False)]} unwitnessed, "
              f"upper {lv[('upper', True)]}+{lv[('upper', False)]} unwitnessed; door lines "
              f"{sum(1 for r in records if r.door_line is not None)}; "
              f"{stats.get('seconds', 0.0):.2f} s (reader {stats.get('reader_s', 0.0):.2f} s)")
