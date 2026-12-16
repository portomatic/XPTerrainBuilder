"""ONE PIECE PER ACCEPTED LOWER LEVEL, MINTED WITH THE GROUP'S PAD (one-pad
architecture review 2026-12-15 §2 (3), §3; owner RULINGS 2026-12-15b and
addenda 1-2).

Owner 2026-12-15T05:13Z: the underside map "cuts each group's pad into the
MINIMUM number of pieces, one per underside level the group actually sits
on"; 05:18Z (the LGAV station): "a slice that sits at the bottom of the
train station extending under its connected ground pieces like the station
platforms carving the lower ground there.  Then the road and rail grading
smooths that out and away in both directions following their own grading
rules."

A group's pad is decided before any road, lot or channel.  Where a building
group's ACCEPTED lower level (``model/group_record.Level``: ``kind`` lower,
``accepted``) lies outside every pad the evidence named -- a mapped cutting
took it (#1179: a pad never FILLS a cutting; a level piece is the cutting's
floor, it fills nothing), or the outline additions never reached it -- the
level's own footprint is minted here as a pad piece of the group, beside
its outline additions (``classify/evidence``): so it is laid before the
channel and the roads, which stand back from its rim (``planar/structures``
#1903; ``classify/roles._cut_back_groundside``), and the slicer cuts it at
the level (``planar/low_slices``: an addition stands at its group's root,
its lower floors are its pit).  Each level is ONE piece set: its rings
unioned, less every pad already named and every level minted before it,
pieces under ``[building_pad] level_min_m2`` dropped.

Only a WITNESSED level (``Level.witness`` not ``none``: a level beyond one
storey the ground, the airside, a connector or the author's own ground
carries, ``airport/level_witness``) is minted: a level within a storey,
accepted on the model alone, stays the slicer's (``planar/low_slices``
cuts it inside its pad and beyond it).  MEASURED LGAV: the within-storey
levels minted as pieces at the trench mouth (g4576 -3.39 m) carried the
runway strip beside the motorway 3.30 m off the control.

A PIECE STANDS AT ITS LEVEL'S GROUND LINE (C1, owner RULINGS 2026-12-04i,
read per level): a level's ``y`` is its floor SURFACE and its ``lift`` that
surface over its own parts' base (``underside_levels``: ``u - ubase``); a
floor raised less than a storey over its base stands on the ground at the
base, as the root's raised at-grade floor stands over the ground line ``0``.
MEASURED LGAV (lane lonepad2): the station level's platform floor -7.293
lifts 0.673 over its base -7.966, where the group's posts stand (-7.97) and
0.21 m from the author's trench floor (-7.76): pinned at the floor surface
the piece stood 0.67 m over the posts.

Armed with the outline additions (``[outline_groups] pad_outline``).

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import typing as _t

from shapely.geometry import Polygon
from shapely.ops import unary_union

from ..airport.group_pieces import level_ground
from ..geom.parts import nonempty_polygon_parts

__all__ = ["level_ground", "level_pieces"]


def _level_polygon(rings: _t.Sequence, to_xy: _t.Callable) -> "Polygon | None":
    """A level's footprint (``Level.rings``: one exterior per piece, lat/lon)
    in the planar frame, its pieces unioned; ``None`` for none."""
    ps = []
    for ring in rings or ():
        if len(ring) < 3:
            continue
        g = Polygon([to_xy(lo, la) for la, lo in ring])
        ps.extend(nonempty_polygon_parts(g if g.is_valid else g.buffer(0.0)))
    return unary_union(ps) if ps else None


def _piece_rings(rec: _t.Any, y: float) -> "tuple | None":
    """The rings of the record's level piece at ground ``y`` (its piece
    table, ``airport/group_pieces``: the level and what rides it), ``None``
    with no such piece."""
    got = [p.rings for p in getattr(rec, "pieces", ()) or ()
           if p.kind == "level" and abs(float(p.y) - y) <= 1e-6]
    return tuple(r for rs in got for r in rs) if got else None


def level_pieces(airport: _t.Any, law: _t.Any, held: _t.Sequence[Polygon],
                 log: "list | None" = None) -> list[tuple[Polygon, int, float]]:
    """The accepted lower levels' footprints no pad of ``held`` holds
    (module doc), as ``(polygon, record gid, level y)``: the seat stands
    each at its level's ground (:func:`level_ground`; ``constraints/
    group_pads``), never at the group's root; ``[]`` when the outline
    additions are off.  ``log`` takes ``(gid, y, read m2, free m2, minted m2)``
    per level."""
    from ..law.tables import storey_m
    from ..model.outline_pad import armed
    if law is None or not armed(law):
        return []
    storey = storey_m(law)
    to_xy = airport.frame.entry()
    min_m2 = float(law.tables.structures.building_pad.level_min_m2)
    taken = unary_union(list(held)) if held else None
    out: list[tuple[Polygon, int, float]] = []
    for rec in getattr(airport, "group_records", None) or ():
        if rec.cls != "building":
            continue
        for lv in rec.levels:
            if lv.kind != "lower" or not lv.accepted or lv.witness == "none":
                continue
            y = round(level_ground(lv.y, lv.lift, storey), 3)
            # its PIECE (rides rule): the level and what stands in its storey
            rings = _piece_rings(rec, y)
            g = _level_polygon(lv.rings if rings is None else rings, to_xy)
            if g is None:
                continue
            read = round(float(g.area), 1)
            if taken is not None and g.intersects(taken):
                g = g.difference(taken)
            got = [q for q in nonempty_polygon_parts(g if g.is_valid else g.buffer(0.0))
                   if q.area >= min_m2]
            if log is not None:
                log.append((int(rec.gid), y, read, round(float(g.area), 1),
                            round(float(sum(q.area for q in got)), 1)))
            if got:
                out.extend((q, int(rec.gid), y) for q in got)
                taken = unary_union([taken, *got]) if taken is not None else unary_union(got)
    return out
