"""A PAD STOPS AT A SPAN'S ABUTMENTS (owner RULINGS 2026-12-15e, amending
2026-12-14a (1) for bridges).

Owner 2026-12-15T15:26Z: a group's road deck that bridges a road or rail
is not padded; "recognizing when the pad should stop, keeping the object
group unchanged, but allowing terrain to fall way or be cut under it".

A SPAN is a mapped road or rail bridge (``deck_signature.is_bridge_way``:
never an aeroway's) that a mapped road or rail at grade -- no bridge of
its own -- passes UNDER (its line crosses the bridge's).  The map's bridge
segment runs from abutment to abutment, so its carriageway
(``model/road_clearance.mapped_width_m`` at the ``[tunnel]`` lane law, the
reading the cuttings and the bores use) is the span's footprint: every pad
part loses it here, at the pad's ONE derivation site
(``classify/evidence``, beside the cutting trim ``pad_cut_corridor``), so
every pad consumer inherits it and the pad's edge stands at each abutment.

Nothing re-seats: the cut takes plan area off the pad, never a part off
its group (RULINGS 2026-12-15e (3)); the ground left under the span is
unpadded ground, read as any (the way below is minted on it, 15b (2)).  A
raised part with nothing passing under it -- a canopy, a people-mover
stub, a jetway -- is no span and keeps its pad (14a (1)).

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

from shapely.geometry import LineString
from shapely.ops import unary_union
from shapely.strtree import STRtree

from ..airport.deck_signature import is_bridge_way
from ..model.road_clearance import mapped_width_m

__all__ = ["spans", "span_footprints", "trim_spans", "SPAN_TRIMMED"]

#: the last run's count of pad parts the spans cut (diagnostics)
SPAN_TRIMMED: dict[str, float] = {}


def _carries(tags: _t.Mapping[str, str]) -> bool:
    """A road or a railway, never an aeroway."""
    return ("highway" in tags or "railway" in tags) and not tags.get("aeroway")


@_dc.dataclass(frozen=True)
class _Span:
    """One SPAN (module doc): its ``footprint`` (the bridge's carriageway,
    abutment to abutment), the bridge way's ``bridge`` id and the ids of the
    at-grade ways crossing ``under`` it."""

    footprint: _t.Any
    bridge: int
    under: tuple[int, ...]


def _id(w: _t.Any) -> int:
    return int(getattr(w, "id", 0) or 0)


def spans(airport: _t.Any, law: _t.Any) -> list[_Span]:
    """Every SPAN (module doc): each mapped bridge way a mapped at-grade road
    or rail crosses, with its footprint and the ways under it -- the ONE
    detection the pad trim and the floor under the span
    (``planar/station_cut``) read."""
    tn = law.tables.structures.tunnel
    bridges, under = [], []
    for w in getattr(airport, "osm_ways", ()) or ():
        tags = getattr(w, "tags", None) or {}
        if len(w.points) < 2 or not _carries(tags):
            continue
        (bridges if is_bridge_way(tags) else under).append((LineString(w.points), w))
    if not bridges or not under:
        return []
    tree = STRtree([ln for ln, _w in under])
    out = []
    for ln, w in bridges:
        ids = tuple(_id(under[int(k)][1]) for k in tree.query(ln, predicate="intersects")
                    if under[int(k)][0].crosses(ln))
        if not ids:
            continue
        half = 0.5 * mapped_width_m(w.tags, tn.lane_width_m, tn.default_lanes)
        out.append(_Span(ln.buffer(half, cap_style="flat", join_style="mitre", mitre_limit=2.0),
                        _id(w), ids))
    return out


def span_footprints(airport: _t.Any, law: _t.Any) -> list:
    """Every SPAN's footprint (module doc): the carriageway of each mapped
    bridge way a mapped at-grade road or rail crosses."""
    return [s.footprint for s in spans(airport, law)]


def trim_spans(parts: list, airport: _t.Any, law: _t.Any) -> list:
    """Every pad part less every span's footprint (geometry only; the
    caller splits the parts and mints the refs)."""
    SPAN_TRIMMED.clear()
    spans = span_footprints(airport, law) if law is not None else []
    if not spans:
        return parts
    from .pad_cut_corridor import less_parts
    out, n, area = less_parts(parts, unary_union(spans))
    SPAN_TRIMMED.update(spans=len(spans), parts=n, area_m2=round(area, 1))
    return out
