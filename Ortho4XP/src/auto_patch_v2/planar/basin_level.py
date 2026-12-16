"""A PIT STANDS UNDER THE LEVEL IT LIES IN (pads review 2026-12-15 stage 2;
owner RULINGS 2026-12-15b addenda: a group's lower level is a piece of its
ONE pad, ``airport/group_pieces``).

Basin rule 1 reads a region's floor under the local ground -- the DEM
along its ring, the group's ROOT ground.  Where the region lies in a
LEVEL PIECE of a group (a station floor a storey or more under the root),
the ground around the pit is that level's pad, not the root: a floor
standing above it (a mezzanine or stair landing inside a sunken station)
is no pit there -- cut as one, its rim takes the level pad where the two
share vertices and the floor follows the rim down a level's depth under
the platform.  The region is refused, naming both heights; the level pad
carries the floor.

The level's height is the root ground along the ring (``rest``) plus the
piece's ``y``: no new law number; nothing here names a pack or an airport.
"""
from __future__ import annotations

import typing as _t

__all__ = ["level_refusal"]

#: the share of the ring a level piece must hold for its level to be the
#: ground around the pit (a majority, the slicer's own "lies mostly on it")
_HELD = 0.5


def level_refusal(bid: str, ring, floor: float, rest: float, airport: _t.Any, law: _t.Any,
                  site: str) -> "str | None":
    """The refusal of region ``bid`` (``ring``, planar frame; deepest
    floor ``floor``; root ground along its ring ``rest``) when it lies
    mostly in a group's level piece whose height stands less than
    ``admission_depth_m`` over the floor, else ``None``."""
    recs = [r for r in getattr(airport, "group_records", None) or () if getattr(r, "pieces", ())]
    if not recs or ring.area <= 0.0:
        return None
    from .piece_lows import _plan
    to_xy = airport.frame.entry()
    depth = float(law.tables.structures.basin.admission_depth_m)
    for rec in recs:
        for p in rec.pieces:
            if p.kind != "level" or p.y >= 0.0:
                continue
            plan = _plan(p.rings, to_xy)
            if plan.is_empty or ring.intersection(plan).area < _HELD * ring.area:
                continue
            level = rest + float(p.y)
            if floor <= level - depth:
                return None
            return (f"{bid}: {ring.area:.0f} m2 — its floor {floor:.2f} stands "
                    f"{floor - level:+.2f} m over the level piece y {p.y:+.3f} of group "
                    f"g{rec.gid} it lies in ({level:.2f} = root ground {rest:.2f} "
                    f"{p.y:+.3f}; < admission_depth_m {depth}): no pit in that level, its pad "
                    f"carries the floor (pads review 2026-12-15 stage 2) at {site}")
    return None
