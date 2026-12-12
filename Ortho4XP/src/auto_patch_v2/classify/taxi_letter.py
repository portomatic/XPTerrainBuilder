"""THE TAXIWAY LETTER WHERE THE ROUTE STATES NONE (master 2026-10-16, lane
regL3 round 2; RULINGS 2026-10-15l (1), audit row 3).

A taxiway's letter is its apt.dat 1202 ``width_class``.  Where a taxi chain
carries none, the letter is a WITNESS question, never a default and never a
maximum (owner RULINGS 2026-12-12r/s):

* :func:`letter_chains` — an unlettered chain CONTINUES the letter of the
  lettered taxiway it connects to.  One that connects to none reads the
  pavement's own width through the one letter-by-width classifier
  (``law.reference_code.taxi_code_letter``), never above the airport's
  largest runway letter: a perpendicular every ``_STATION_M`` along it, the
  pavement piece under the centreline the cross-section, the chain's width
  the LOWER QUARTILE of those no wider than ``_MAX_SECTION_FACTOR`` × the
  widest lettered taxiway (a cross-section over an apron or a junction is
  not a taxiway width, and pavement beside the taxiway only ever widens a
  section — measured CYXY osm:-10: the median read F, the taxiway is 23 m).
  With no such cross-section the chain stays unlettered.  Measured KBTV:
  osm:-91, 33 m beside taxiway F (class B), read 80 m of pavement as F.
* :func:`strongest_letter` — a face takes the best witnessed letter of the
  chains that reach it, so a guess never overrides a stated class.
* :func:`letter_faces_by_neighbour` — a taxi-family FACE no lettered chain
  reaches takes the widest letter of the taxi faces it shares an edge with
  (the taxiways it joins).

The letter C default (``zones.toml`` / ``rulesets.toml``) is left for what
neither witness reaches.  Both functions count what they lettered.
"""
from __future__ import annotations

import dataclasses as _dc
import statistics
import typing as _t

import shapely.prepared

from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

from ..law import Law
from ..law.reference_code import taxi_code_letter
from .evidence import Chain

__all__ = ["letter_chains", "letter_faces_by_neighbour", "strongest_letter"]

_LETTERS = "ABCDEF"
#: the letter sources, best witness first (``Chain.letter_source``)
_SOURCES = ("1202", "continued", "width")
#: the spacing of the cross-sections along a chain (m)
_STATION_M = 10.0
#: a cross-section wider than this many times the widest taxiway width the
#: authority states is apron or junction, not a taxiway's width
_MAX_SECTION_FACTOR = 2.0


def _sections(line: LineString, pavement, half_m: float, runway=None) -> list[float]:
    """The pavement cross-section under the centreline at each station (a
    station on a runway is the runway's section, not the taxiway's)."""
    out: list[float] = []
    n = max(1, int(line.length // _STATION_M))
    for k in range(n):
        s = (k + 0.5) * line.length / n
        p = line.interpolate(s)
        if runway is not None and runway.contains(p):
            continue
        a, b = line.interpolate(max(0.0, s - 0.5)), line.interpolate(min(line.length, s + 0.5))
        dx, dy = b.x - a.x, b.y - a.y
        norm = (dx * dx + dy * dy) ** 0.5
        if norm <= 0.0:
            continue
        nx, ny = -dy / norm * half_m, dx / norm * half_m
        cut = LineString([(p.x - nx, p.y - ny), (p.x + nx, p.y + ny)]).intersection(pavement)
        for g in getattr(cut, "geoms", [cut]):
            if g.length > 0.0 and g.distance(Point(p.x, p.y)) < 1e-6:
                out.append(float(g.length))
                break
    return out


def _lower_quartile(values: list[float]) -> float:
    """The lower quartile of ``values`` (one value: itself)."""
    if len(values) < 4:
        return min(values)
    return float(statistics.quantiles(values, n=4)[0])


def strongest_letter(chains: _t.Iterable[Chain]) -> str | None:
    """The letter of a face several chains reach: the widest among the best
    witnessed ones — a stated 1202 class before a continued one, a continued
    one before a width guess (owner RULINGS 2026-12-12r)."""
    best = max(((-_SOURCES.index(c.letter_source), _LETTERS.find(c.letter), c.letter)
                for c in chains if c.letter), default=None)
    return best[2] if best else None


def _continued(chains: list[Chain], join_m: float) -> list[Chain]:
    """Every unlettered chain within ``join_m`` of a lettered one takes its
    letter, the widest where several join it, repeated outward so a size
    continues along a run of unlettered chains (owner RULINGS 2026-12-12s)."""
    out = list(chains)
    front = [i for i, c in enumerate(out) if c.letter]
    tree = STRtree([c.line for c in out]) if front else None
    while front:
        got: dict[int, str] = {}
        for i in front:
            for j in tree.query(out[i].line, predicate="dwithin", distance=join_m):
                j = int(j)
                if not out[j].letter:
                    got[j] = max(got.get(j, "A"), out[i].letter)
        for j, letter in got.items():
            out[j] = _dc.replace(out[j], letters=(letter,) * max(1, len(out[j].letters)),
                                 letter_source="continued")
        front = list(got)
    return out


def letter_chains(chains: _t.Sequence[Chain], pavement, law: Law | None,
                  runway=None, *, join_m: float = 0.0, largest: str | None = None
                  ) -> tuple[list[Chain], dict[str, int]]:
    """``chains`` with every unlettered one lettered by the taxiway it
    connects to, else by its pavement width and never above ``largest``
    (the airport's largest runway letter); and the count of chains per
    letter source (``1202`` / ``continued`` / ``width`` / ``default``)."""
    counts = {"1202": 0, "continued": 0, "width": 0, "default": 0}
    tbl = law.ruleset.taxi.width_m if law is not None else None
    widest = max((tbl.by_letter or {}).values(), default=0.0) if tbl is not None else 0.0
    out: list[Chain] = []
    rw = shapely.prepared.prep(runway) if runway is not None and not runway.is_empty else None
    for c in _continued(list(chains), join_m):
        if c.letter:
            counts[c.letter_source] += 1
            out.append(c)
            continue
        cap = _MAX_SECTION_FACTOR * float(widest)
        secs = _sections(c.line, pavement, cap, rw) if cap > 0.0 \
            and pavement is not None and not pavement.is_empty else []
        secs = [w for w in secs if w < cap]
        letter = taxi_code_letter(law, _lower_quartile(secs)) if secs else None
        if letter:
            counts["width"] += 1
            letter = min(letter, largest) if largest else letter
            c = _dc.replace(c, letters=(letter,) * max(1, len(c.letters)),
                            letter_source="width")
        else:
            counts["default"] += 1
        out.append(c)
    return out, counts


def letter_faces_by_neighbour(final: list[list], taxi_roles: _t.Collection[str]
                              ) -> dict[str, int]:
    """Fill the letter (slot 3) of every unlettered taxi-family entry of
    ``final`` (``[role, ref, face, letter, evid, kind]``, edited in place)
    from the lettered taxi faces it shares an edge with; the counts of
    faces lettered by a chain, by a neighbour, and left to the default."""
    taxi = [e for e in final if e[0] in taxi_roles]
    lettered = [e for e in taxi if e[3]]
    counts = {"chain": len(lettered), "neighbour": 0, "default": 0}
    tree = STRtree([e[2] for e in lettered]) if lettered else None
    filled: list[tuple[list, str]] = []
    for e in taxi:
        if e[3]:
            continue
        near = []
        if tree is not None:
            for i in tree.query(e[2], predicate="intersects"):
                other = lettered[int(i)]
                if e[2].intersection(other[2]).length > 0.0:
                    near.append(other[3])
        if near:
            filled.append((e, max(near, key=_LETTERS.find)))
        else:
            counts["default"] += 1
    for e, letter in filled:
        e[3] = letter
        e[4] = dict(e[4], letter_source="neighbour")
        counts["neighbour"] += 1
    return counts
