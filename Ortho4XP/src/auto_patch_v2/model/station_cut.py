"""THE CUT A STATION ASKS, AS A RECORD (owner RULINGS 2026-12-16b, amended
05:52Z: "the two roads and the rail are practically touching so it's just a
single cut, and while they run parallel they all follow the strictest grade
law so it's a single cut with embankments on either side ... the road and
rail are supposed to weld to the pad edge").

``planar/station_cut`` derives one :class:`StationCut` per buried station
(a group's lower level a mapped railway serves) on the full map and mints
its cells (``graded_strip`` faces under ``model/deck_carve.CARVE_REF``, the
deck carve's own); stage 2 (``constraints/station_cut``) levels them from
the seated groups' zeros and stage 1's airside.  Plain tuples, no geometry
library.  Nothing here names an airport.
"""
from __future__ import annotations

import dataclasses as _dc

__all__ = ["PARALLEL_COS", "cut_bank_slope", "CutStretch", "StationCut", "STATION", "DECK",
           "BRIDGE"]

#: the stretch kinds: the station's own level, a pack road deck's underside
#: (its underside map, ``Airport.undersides``) and a taxiway bridge's
STATION, DECK, BRIDGE = "station", "deck", "bridge"

#: a way runs with a station cut's path when it heads within this of it
#: (cosine): the corridor's ways (``planar/station_cut``) and the ribbons
#: that are the corridor's (``constraints/station_cut``)
PARALLEL_COS = 0.9

XY = tuple[float, float]


@_dc.dataclass(frozen=True)
class CutStretch:
    """A stretch of the cut's path whose floor one level states (module
    doc): ``s`` its stations, ``key`` what states it (the station's ref, the
    deck's map key, the taxiway bridge's way), ``gid`` the group whose zero
    the level hangs from (``-1``: a taxiway bridge, read off stage 1's
    airside inside ``ring``), ``y`` the level over that zero (the station's
    floor, a deck's underside), ``clearance_m`` under it, ``estimate`` the
    planar floor (it sizes the cells only)."""

    kind: str
    s: tuple[float, float]
    key: str
    gid: int
    y: float
    clearance_m: float
    estimate: float
    ring: tuple[XY, ...] = ()


@_dc.dataclass(frozen=True)
class StationCut:
    """One cut (module doc): its ``path`` (frame metres; the rail through
    the station chained on along the mapped ways), the survey along it
    ``terrain`` (``(s, z)``), the grade cap at each of those stations
    ``caps`` (the strictest law of the ways in the cut there: the rail's
    while a rail runs, the roads' past its end), the vertical curve's
    ``rate``, the floor ``band`` (``(s, lo, hi)``: signed offsets of the
    joint corridor of the ways running together, capped by a taxiway
    bridge's span) and its ``stretches``."""

    station: str
    path: tuple[XY, ...]
    terrain: tuple[tuple[float, float], ...]
    caps: tuple[float, ...]
    rate: float
    band: tuple[tuple[float, float, float], ...]
    stretches: tuple[CutStretch, ...]


def cut_bank_slope(law) -> float:
    """The station cut's bank (rise/run): an OPEN cut's bank where no wall
    states it -- the channel's (``[structures.channel] bank_slope``, spec
    §45 (5) "witness first, 1:2 default") at the design share the floor
    keeps (``0.95``), never the deck-hidden 1V:1.5H (``model/deck_bank``:
    "the deck hides it"; open ground steeper than 1:2 reads as a tear)."""
    return 0.95 * float(law.tables.structures.channel.bank_slope)
