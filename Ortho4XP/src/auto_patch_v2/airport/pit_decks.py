"""A PIT'S CUT FOLLOWS ITS OPEN ROAD DECKS (owner RULINGS 2026-12-12l:
"There are tunnels and walled ramps provided by the scenery pack that should
be respected").

A walled pit (``airport/walled_pit``) is cut over its floor object's own plan.
A placement seated with it may carry a ROAD out of that plan on a hard deck
(OMDB ``hamduong.obj``: an upper road 7 m over the floor of ``hamnen.obj``,
leaving it between the pack's own walls to two tunnel portals): outside the
floor our ground stood over the deck.  Each such stretch is one more object
floor, its faces the deck's own:

* THE DECK -- the ``ATTR_hard`` / ``ATTR_hard_deck`` near-horizontal faces of a
  placement among the pit's ``seats``, at the pit's zero of it, under the
  pit's rim (the rule the pit's own floor is read by);
* OPEN -- what no near-horizontal solid of the authored frame stands
  ``[bridge] clearance_minimum_m`` or more over: under a roof it is the
  pack's tunnel, and the cut ends at that portal.  A roof is what the ground
  lies on: a solid standing more than ``cover_flush_m`` over the pit's rim (a
  railway viaduct crossing overhead) is none;
* BELOW GROUND -- the ground stands ``[tunnel.object] floor_sunken_min_m`` or
  more over it (the median over its plan), the pit's own bar;
* OUTSIDE EVERY FLOOR -- the pit's and every other floor's, less ONE void band
  (half a wall, ``planar/object_floor_cells``): the wall falls from the deck's
  cut straight to the floor.  With a band each, their common outline kept the
  ground's level and stood a crest through the deck.

It seats nothing (``seats`` empty: the pit's frame carries its object) and its
open edges are the pit's (``walled_pit._open_edges``).  Nothing here names a
pack, a resource or an airport."""
from __future__ import annotations

import types as _types
import typing as _t

import numpy as np
import shapely

from . import frame_entry as _frame_entry
from .below_grade_witness import placed_all
from .object_cut import _base, _face_normals_y, valid_polygon

__all__ = ["open_deck_floors"]


def _hard_faces(p, g, zero: float, law) -> np.ndarray:
    """The near-horizontal hard faces of ``p`` in the frame, absolute z."""
    ob = law.tables.structures.tunnel.object
    t = g.solid[np.asarray(g.hardness) > 0] if len(g.hardness) else g.solid[:0]
    if len(t):
        t = t[_face_normals_y(g.vertices, t) >= ob.plate_normal_y_min]
    return placed_all(p, _types.SimpleNamespace(vertices=g.vertices, solid=t), zero)


def _plan(faces: np.ndarray, what: str):
    tris = shapely.polygons(faces[:, :, :2]) if len(faces) else np.zeros(0, object)
    tris = tris[shapely.area(tris) > 1e-6] if len(tris) else tris
    return valid_polygon(_frame_entry.union(tris, what)) if len(tris) else None


def _roof(frame, faces: np.ndarray, plan, rim: float, cache, law):
    """What of ``plan`` (a deck's, ``faces`` its faces) lies under a
    near-horizontal solid of the ``frame`` (``(placement, zero)`` pairs)
    standing a road's clearance over it and no higher than the ``rim``'s
    ground (module doc), slivers under a wall's plan
    thickness left out (a parapet's or a beam's top is no roof)."""
    from ..geom.lowest_face import floor_z_at
    ob = law.tables.structures.tunnel.object
    over = float(law.tables.structures.bridge.clearance_minimum_m)
    low = float(faces[:, :, 2].min())
    got = []
    for p, zero in frame:
        g = cache.geometry(p.resolved) if p.resolved else None
        if g is None or not len(g.solid):
            continue
        F = placed_all(p, g, zero)
        F = F[(_face_normals_y(g.vertices, g.solid) >= ob.plate_normal_y_min)
              & (F[:, :, 2].min(axis=1) >= low + over)
              & (F[:, :, 2].min(axis=1) <= rim + float(ob.cover_flush_m))]
        if not len(F):
            continue
        P = shapely.polygons(F[:, :, :2])
        on = (shapely.area(P) > 1e-6) & shapely.intersects(P, plan)
        for t, f in zip(P[on], F[on], strict=True):
            if t.intersection(plan).area > 0.0:
                q = t.intersection(plan).representative_point()
                z = floor_z_at(faces, [q.x], [q.y], edge_m=1.0)[0]
                if z == z and float(f[:, 2].min()) >= z + over:
                    got.append(t)
    half = 0.5 * float(ob.wall_face_max_thickness_m)
    roof = shapely.union_all(got) if got else shapely.Polygon()
    return roof.buffer(-half).buffer(half, join_style="mitre")


def open_deck_floors(floors: _t.Sequence, objects: _t.Sequence, cache, law,
                     ground: "_t.Callable | None", notes: list[str]) -> list:
    """The open road decks (module doc) of every walled pit of ``floors``, one
    ``object_floor.ObjectFloor`` per placement; ``ground(xs, ys)`` the design
    ground.  Refusals and readings are noted."""
    from ..geom.lowest_face import floor_z_at
    from .object_floor import FLOOR_REF, SHELL, ObjectFloor
    from .walled_pit import _open_edges
    ob = law.tables.structures.tunnel.object
    pits = [f for f in floors if f.authored and f.rim_z is not None and f.kind != SHELL
            and not f.hidden]
    if not pits or ground is None:
        return []
    by_id = {o.id: o for o in objects}
    band = 0.5 * float(ob.wall_face_max_thickness_m)     # one void band
    taken = [f.footprint.buffer(band, join_style="mitre") for f in floors
             if f.footprint is not None and not f.footprint.is_empty and not f.hidden]
    out: list = []
    for f in pits:
        frame = [(by_id[i], z + f.lift) for i, z in f.authored if i in by_id]
        for pid, res, zero in f.seats:
            p = by_id.get(pid)
            g = cache.geometry(p.resolved) if p is not None and p.resolved else None
            if pid in (f.object_id, *f.covers) or g is None or not len(g.solid):
                continue
            F = _hard_faces(p, g, zero, law)
            F = F[F[:, :, 2].min(axis=1) < f.rim_z - float(ob.cover_flush_m)]
            plan = _plan(F, "pit_decks.plan")
            if plan is None:
                continue
            rest = plan.difference(shapely.union_all(taken))
            parts = [q for q in getattr(rest, "geoms", [rest])
                     if q.geom_type == "Polygon" and q.buffer(-0.5 * band).area > 0.0]
            if not parts:
                continue
            rest = shapely.union_all(parts)
            roof = _roof(frame, F, rest, float(f.rim_z), cache, law)
            kept = []
            for q in getattr(rest.difference(roof), "geoms", [rest.difference(roof)]):
                if q.is_empty or not q.buffer(-0.5 * band).area > 0.0:
                    continue                  # narrower than half a wall: a sliver
                xy = shapely.get_coordinates(shapely.segmentize(q, float(ob.wall_sample_m)))
                z = floor_z_at(F, xy[:, 0], xy[:, 1], edge_m=1.0)
                deep = float(np.nanmedian(np.asarray(ground(xy[:, 0], xy[:, 1]), float) - z))
                c = q.representative_point()
                said = (f"{q.area:.0f} m2 of hard deck of {pid} {_base(res)} outside {f.id} at "
                        f"({c.x:.0f}, {c.y:.0f}), {deep:.2f} m under the ground")
                if not deep >= float(ob.floor_sunken_min_m):
                    notes.append(f"{said}: not cut (under {ob.floor_sunken_min_m:g} m)")
                    continue
                notes.append(f"object floor open deck: {said}, no roof over it: the cut follows "
                             f"it (RULINGS 2026-12-12l)")
                kept.append(q)
            if not kept:
                continue
            foot = shapely.union_all(kept)
            tris = shapely.polygons(F[:, :, :2])
            faces = F[shapely.intersects(tris, foot)]
            fz = float(faces[:, :, 2].min())
            tops = _open_edges(foot, [q_ for q_, _z in frame], cache, law,
                               dict(f.authored), zero - f.lift, f.rim_z - f.lift,
                               f.lift, ground, faces, fz) if f.rim_banks else ()
            out.append(ObjectFloor(
                f"{FLOOR_REF}{_base(res)}@deck{len(out)}", pid, res, (), zero, fz, foot, faces,
                (notes[-1],), (), rim_z=f.rim_z, lift=f.lift, rim_tops=tops,
                rim_banks=bool(tops)))
            taken.append(foot.buffer(band, join_style="mitre"))
    return out
