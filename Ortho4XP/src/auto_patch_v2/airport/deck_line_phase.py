"""A DECK'S LINES CONTINUE THE GROUND'S (#2442; owner 2026-12-16T13:45Z:
"the markings sometimes do not line up with the lines on the ground").

The region cut (``apt_edit``) splits every apt.dat ``120`` line a deck
crosses at the deck's ring and writes the ground's pieces as runs of
straight ``111`` nodes; the deck redraws the piece inside (``Dropped``)
from the SAME points, so its position is the ground's to the coordinate.
Its DASHES are not, unless the deck starts its texture where the ground
stops: X-Plane repeats a line page's art along a run from the run's first
node (``v`` = metres along / the page's ``SCALE`` along; ``MIRROR`` flips
every other repeat), and a run the cut starts at the deck's far end
starts its art there afresh.

So a dropped piece's art is phased by the ground on both sides
(:func:`phase`): it starts where the run ending at its entry left off,
and its repeat is stretched -- never by more than half a repeat over the
deck -- so that it ends on a whole repeat where the run leaving its exit
starts.  A piece with no ground run at an end is free there.
:class:`GroundEnds` finds those runs in the cut block.  Nothing here
names an airport.

Build-time impact: one parse of the cut airport block per object-stage
write, a linear scan of its lines per dropped piece.
"""
from __future__ import annotations

import math
import typing as _t

__all__ = ["GroundEnds", "phase"]

LonLat = tuple[float, float]
#: two cut points are one point within this (degrees; ~1 cm -- the cut
#: writes 8 decimals)
_SAME_DEG = 2e-7


def _metres(pts: _t.Sequence[LonLat]) -> float:
    """The length of the lon/lat polyline ``pts`` in metres (local plane)."""
    if len(pts) < 2:
        return 0.0
    k = math.cos(math.radians(pts[0][1]))
    return sum(math.hypot((b[0] - a[0]) * 111320.0 * k, (b[1] - a[1]) * 110540.0)
               for a, b in zip(pts[:-1], pts[1:], strict=True))


def _same(a: LonLat, b: LonLat) -> bool:
    return abs(a[0] - b[0]) <= _SAME_DEG and abs(a[1] - b[1]) <= _SAME_DEG


class GroundEnds:
    """The ground's ``120`` runs after the cut (``apt_dat.AptLine``s of the
    cut block): which run ends at a deck's entry, which starts at its exit."""

    def __init__(self, lines: _t.Sequence) -> None:
        self._runs = [(tuple(tuple(p) for p in ln.points), int(ln.line_type))
                      for ln in lines if len(ln.points) >= 2 and not ln.closed]

    @classmethod
    def of_block(cls, block: "_t.Sequence[str] | None") -> "GroundEnds":
        """From the cut airport block's lines; none when ``block`` is."""
        if not block:
            return cls(())
        from .apt_dat import parse_airport_block
        return cls(parse_airport_block(list(block)).lines)

    def _pick(self, found: list, line_type: int):
        same = [r for r in found if r[1] == line_type]
        return same[0] if same else (found[0] if len(found) == 1 else None)

    def before_m(self, p: LonLat, line_type: int) -> "float | None":
        """Metres along the ground run ENDING at ``p`` (where its art
        stands at ``p``), ``None`` when none does."""
        run = self._pick([r for r in self._runs if _same(r[0][-1], p)], line_type)
        return _metres(run[0]) if run is not None else None

    def starts_at(self, p: LonLat, line_type: int) -> bool:
        """Does a ground run START at ``p`` (its art from zero there)?"""
        return self._pick([r for r in self._runs if _same(r[0][0], p)], line_type) is not None


def phase(length_m: float, scale_m: float, mirror: bool, before_m: "float | None",
          bound_out: bool) -> tuple[float, float]:
    """``(v0, scale)``: the art's phase at a dropped piece's start (in
    repeats) and its stretched repeat (metres along) so the piece
    ``length_m`` long continues ``before_m`` metres of ground run at its
    entry and lands on a whole repeat (two when ``mirror``) where a run
    starts at its exit (``bound_out``; module doc)."""
    period = 2.0 if mirror else 1.0
    span = length_m / scale_m
    if before_m is None:
        t_in = (-span) % period if bound_out else 0.0
        return t_in, scale_m
    t_in = (before_m / scale_m) % period
    if not bound_out or length_m <= 0.0:
        return t_in, scale_m
    n = round((t_in + span) / period)
    if n * period - t_in <= 1e-6:
        n += 1
    return t_in, length_m / (n * period - t_in)
