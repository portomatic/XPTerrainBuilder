"""THE FLOORLESS RAMPS LEAVE THE PAD (owner RULINGS 2026-12-15f (2)).

A floorless (walled) ramp between pad levels -- a Law C wall corridor
(level, bay) or a garage ramp (``airport/wall_corridors``) -- is no piece
of a group's pad: its footprint (its walls and the trench between them,
the floor overlapping its closed end by ``cutout.floor_overlap_m``) is cut
out of every pad outline through ``geom/cluster_outline.pad_shade_extra``,
and the structure path (``planar/wall_corridor_ramps``) grades it as
before, beyond the outline too.  A floored ramp is the pad's own sheet
(15f (1), ``airport/group_pieces``).

Read ONCE at the pack stage (pads are minted at classify, before the
planar build reads the corridors under its classified FIELD): the reader
runs with no field (``wall_family.read_wall_corridors``: FIELD not read),
so a corridor the field later refuses still leaves the pad -- its walls
stand there either way.

Nothing here names a pack, an object or an airport (RULINGS 2026-10-05e)."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

__all__ = ["attach_ramp_shade"]


def attach_ramp_shade(airport: _t.Any, pack_objects: _t.Sequence, ocache: _t.Any,
                      law: _t.Any) -> tuple[_t.Any, int]:
    """``(airport with Airport.ramp_shade, corridors)``: the union of every
    wall corridor's footprint (module doc); ``None`` with none."""
    from shapely.ops import unary_union

    from ..airport.wall_family import read_wall_corridors
    from ..geom.valid_area import valid_area
    try:
        recs, _stats = read_wall_corridors(airport, list(pack_objects), ocache, law)
    except (ValueError, KeyError, AttributeError):
        return airport, 0
    feet = [valid_area(r.footprint) for r in recs if r.footprint is not None]
    feet = [f for f in feet if not f.is_empty]
    shade = valid_area(unary_union(feet)) if feet else None
    return _dc.replace(airport, ramp_shade=shade), len(feet)
