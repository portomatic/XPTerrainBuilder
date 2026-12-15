"""THE PACK'S GROUND UNDER NO PAD: every structure floor's shade, read at
the pack stage (spec ``pack-pads-beyond-gate-20261215`` R4; owner RULINGS
2026-12-15b/c, #1903 "a trench object's own floor is the cut").

A structure floor -- an object floor, a concave shell, a walled pit, a
roofed portal's own floor, and a tunnel corridor's trench between its walls
(``airport/tunnel_objects``) -- owns its ground (``model/floor_ground.
owns_ground``): the planar build cuts it into the map as the floor's cells
and wall band (``planar/object_floor_cells``) and banks its open edges
(``planar/pit_bank``).  A group's body (``geom/outline_pads``) is minted at
classify time, before the planar build, so it would lay a flat pad over
that cut.  :func:`attach_floor_shade` reads the same floors ONCE here,
through the planar stage's own held read (``pack_reads.held_read``, the
key ``object_floor_cells.object_floor_stage`` asks with no shells), and
leaves on the airport:

* ``Airport.floor_shade``: each floor's (and corridor's) footprint and wall band
  (``wall_face_max_thickness_m`` / 2, the cells' own band), a banked floor
  grown by the bank its largest rise takes (``bank_cut.bank_width``; no new
  number) -- the body's ``ground`` cutter (``OutlineArm.ground``);
* ``Airport.floor_frame_ids``: the placements of every such floor's frame
  (the floor, its covers, its seats) -- a group made of them alone IS the
  structure, class ``pit`` (``airport/group_record``).

The roots are untouched (R5).  Nothing here names a pack, an object or an
airport (RULINGS 2026-10-05e)."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

import numpy as np
from shapely.ops import unary_union

__all__ = ["attach_floor_shade", "floor_shade"]


def _floors(airport, objects, cache, law) -> tuple[list, list]:
    """``(floors, corridors)``: the object floors under the planar stage's
    own key (its corridor shells, ``object_floor_cells.object_floor_stage``)
    and the roofed portals' own floors; the tunnel corridors no floor
    supersedes (their trench and walls are the pack's ground too)."""
    from ..airport.dem import dem_z_many
    from ..airport.object_floor import read_object_floors
    from ..airport.portal_floor import read_portal_floors
    from ..airport.tunnel_objects import read_corridors
    from .object_floor_cells import _between_walls, _bores
    from .pack_reads import held_read
    msl = {o.id: o.y_offset_m for o in airport.dsf_objects if o.kind == "OBJECT_MSL"}

    def ground(xs, ys):
        return dem_z_many(airport.dem, xs, ys)
    corridors, tstats = held_read(airport, objects, cache, law, ("floor_shade_corridors",),
                                  lambda: read_corridors(airport, objects, cache, law))
    cover_of = dict(getattr(tstats, "shell_covers", ()) or ())
    shells = {o: (cover_of[c.id], _between_walls(c, law)) for c in corridors
              if c.id.startswith("object-cut:") and c.id in cover_of for o in c.objects}
    key = tuple(sorted((o, cid, None if region is None else region.wkb)
                       for o, (cid, region) in shells.items()))
    floors, _n = held_read(airport, objects, cache, law, ("object_floors", key),
                           lambda: read_object_floors(objects, cache, law, msl, shells=shells,
                                                      ground=ground,
                                                      bores=_bores(airport, law)))
    more, _p = read_portal_floors(getattr(tstats, "portals", ()) or (), objects, cache, law,
                                  ground=ground,
                                  taken={pid for f in floors for pid, _r, _z in f.seats})
    floors = list(floors) + list(more)
    ids = {i for f in floors for i in (f.object_id, *f.covers)}
    return floors, [c for c in corridors if not set(c.objects) & ids]


def _rise(f, airport) -> float:
    """The largest rise of the ground over a banked floor's rim crest."""
    from ..airport.dem import dem_z_many
    T = np.asarray(f.rim_tops, float)
    g = dem_z_many(airport.dem, T[:, 0], T[:, 1])
    r = g - (f.zero_z + T[:, 2])
    return float(np.nanmax(r)) if np.isfinite(r).any() else 0.0


def floor_shade(airport, floors: _t.Sequence, law, corridors: _t.Sequence = ()
                ) -> tuple[_t.Any, frozenset]:
    """``(shade, frame ids)`` of ``floors`` and the tunnel ``corridors``'
    plans (module doc); ``(None, frozenset())`` with no ground owned."""
    from ..model.floor_ground import owns_ground
    from .bank_cut import bank_width
    band = 0.5 * float(law.tables.structures.tunnel.object.wall_face_max_thickness_m)
    polys: list = []
    ids: set[str] = set()
    for f in floors:
        if not owns_ground(f):
            continue
        ids.update((str(f.object_id), *map(str, f.covers)))
        ids.update(str(pid) for pid, _r, _z in f.seats)
        grow = band
        if getattr(f, "rim_banks", False) and f.rim_tops:
            grow = max(band, bank_width(max(0.0, _rise(f, airport)), law))
        polys.append(f.footprint.buffer(grow, join_style="mitre", mitre_limit=2.0))
    polys.extend(c.footprint.buffer(band, join_style="mitre", mitre_limit=2.0)
                 for c in corridors if getattr(c, "footprint", None) is not None
                 and not c.footprint.is_empty)
    if not polys:
        return None, frozenset()
    got = unary_union(polys)
    got = got if got.is_valid else got.buffer(0.0)
    return (None if got.is_empty else got), frozenset(ids)


def attach_floor_shade(airport, pack_objects: _t.Sequence, ocache, law):
    """``airport`` with ``floor_shade`` and ``floor_frame_ids`` derived --
    called once beside ``entrance_shade.attach_entrance_shade``
    (``pipeline/build``, the replay)."""
    if law is None or ocache is None or not pack_objects \
            or getattr(airport, "frame", None) is None or getattr(airport, "dem", None) is None:
        return airport
    floors, corridors = _floors(airport, pack_objects, ocache, law)
    shade, ids = floor_shade(airport, floors, law, corridors)
    return _dc.replace(airport, floor_shade=shade, floor_frame_ids=ids)
