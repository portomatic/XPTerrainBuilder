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

Pure geometry; no law value lives here."""
from __future__ import annotations

import typing as _t

from shapely.ops import unary_union

from ..geom.parts import polygon_parts_with_area

__all__ = ["airport_part"]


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
