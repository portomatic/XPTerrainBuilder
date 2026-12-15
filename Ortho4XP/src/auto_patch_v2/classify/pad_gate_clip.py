"""A PAD PIECE STRADDLING THE AIRPORT KEEPS ITS PART IN THE AIRPORT
(lane ``lgroups``; the outline groups, RULINGS 2026-12-13a, under "airside
is king").

``evidence._inside_gate`` admits a pad piece by the share of its area inside
the airport (the ``130`` boundary, or the airport's own pavement) and drops
the rest WHOLE.  The outline groups draw one group around everything one
line can be drawn around, so a terminal and the road / rail tunnel running
from it into the city are ONE group and ONE pad piece.  MEASURED at OMDB:
Concourse D with Terminal 1 and its tunnel system made a 1.50 km2 piece
8 % inside the gate; the whole terminal pad was dropped, and the apron its
frontage hold had held at 3.47 m rose 1.64 m (25.25066, 55.35026).  Read as
the airport's, such a piece is its LARGEST part in the airport -- the rule
``evidence._dsf_pavements`` already keeps for a pavement crossing the gate --
kept where it is itself a cluster pad (``[placement] cluster_pad_min_m2``); a
sliver of a city block crossing the line is not.  MEASURED: keeping EVERY
part in the airport gave Terminal 1's 15,380 m2 forecourt corner a pad no
arm had, and a junction 17 m from it moved 1.18 m.

THE REST OF A PACK PIECE IS ITS GROUP'S BODY (owner RULINGS 2026-12-15c,
in 15b's order: airside solved first and held, pads seat on it): what
:func:`body_beyond` returns -- the piece less its airport part, within a
building group's outline (:func:`building_outlines`) -- is named with the
outline additions (``evidence._pads``), never a door piece: stage 1 never
sees it and it is kept off the airside.  MEASURED OMDB (lane lonepad2): the
whole pack piece as a door piece moved 1,652 solve-owned airside vertices,
worst 23.41 m; unclipped by the outlines, the same piece's 5 km tunnel run
(three long connectors) took no seat and a road welded to it carried a
taxiway strip 7.97 m.

Pure geometry; no law value lives here."""
from __future__ import annotations

import typing as _t

from shapely.ops import unary_union

from ..geom.parts import polygon_parts_with_area

__all__ = ["airport_part", "body_beyond", "building_outlines"]


def airport_part(piece: _t.Any, gate: _t.Any, pavement: _t.Any,
                 min_m2: float) -> list:
    """The largest piece of ``piece`` inside ``gate`` or on ``pavement`` (the
    two readings of "in the airport" ``_inside_gate`` asks), as a one-item
    list when it is over ``min_m2``; ``[]`` when ``min_m2 <= 0`` (disarmed)
    or it is not."""
    if min_m2 <= 0.0 or gate is None or gate.is_empty:
        return []
    inside = gate if pavement is None or pavement.is_empty else unary_union(
        [gate, pavement])
    if not inside.intersects(piece):
        return []
    cut = piece.intersection(inside)
    if not cut.is_valid:
        cut = cut.buffer(0.0)
    parts = polygon_parts_with_area(cut, min_m2)
    return [max(parts, key=lambda g: g.area)] if parts else []


def building_outlines(airport: _t.Any) -> _t.Any:
    """The union of the building groups' outlines (the view groups whose
    class takes a pad, ``model/outline_pad.group_outlines``) in the planar
    frame; ``None`` where none is drawn."""
    from ..geom.outline_pads import outline_polygon
    from ..model.outline_pad import group_outlines
    outs = [o for o in group_outlines(airport) if not o.excepted]
    if not outs:
        return None
    to_xy = airport.frame.entry()
    ps = [q for q in (outline_polygon(o.rings, to_xy) for o in outs)
          if q is not None and not q.is_empty]
    return unary_union(ps) if ps else None


def body_beyond(piece: _t.Any, kept: list, held_by: _t.Any, min_m2: float) -> list:
    """The part of a pack ``piece`` outside the airport that a building
    group's outline ``held_by`` holds: ``piece`` less its door part ``kept``
    (:func:`airport_part`), within ``held_by``, its parts of at least
    ``min_m2`` (module doc)."""
    rest = piece.difference(unary_union(kept)) if kept else piece
    rest = rest.intersection(held_by)
    rest = rest if rest.is_valid else rest.buffer(0.0)
    return polygon_parts_with_area(rest, min_m2)
