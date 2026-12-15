"""A PAD STOPS AT A SPAN'S ABUTMENTS (owner RULINGS 2026-12-15e, amending
2026-12-14a (1) for bridges).

Owner 2026-12-15T15:26Z: a group's road deck that bridges a road or rail
is not padded; "recognizing when the pad should stop, keeping the object
group unchanged, but allowing terrain to fall way or be cut under it".

A SPAN is a group's RAISED PART read on its UNDERSIDE (water) map
(``geom/water_line``; RULINGS 2026-12-15e (1)): the cells whose first touch
is a near-horizontal surface LIFTED off its own part's base (``under -
ubase`` over the contact band: a deck on posts, open beneath), 8-connected,
that a mapped road or rail at grade -- no bridge or tunnel of its own,
never an aeroway -- passes UNDER (its carriageway, ``model/road_clearance
.mapped_width_m`` at the ``[tunnel]`` lane law, holds :data:`THROUGH_CELLS`
or more of them).  The lifted component runs from abutment to abutment --
where the structure reaches down again the cells stop being lifted -- so it
is the span's footprint: every pad part loses it here, at the pad's ONE
derivation site (``classify/evidence``, beside the cutting trim
``pad_cut_corridor``), so every pad consumer inherits it and the pad's edge
stands at each abutment.  The raised part must CARRY a mapped road (a bridge
way's carriageway on it: the ROAD deck 15e names; MEASURED LGAV, lane
lonepad5: the lifted cells alone, a road passing under, were 202 "spans",
244,331 m2 -- every canopy over a forecourt drive); the map's bridge
names the deck, the underside map draws its footprint: the lifted cells
under the carried road's carriageway (MEASURED LGAV: the whole lifted
component was 54,638 m2 -- the terminal's upper level the deck lands on;
lane lonepad4 cut the bridge way's whole carriageway, which runs beyond
the group's deck onto the ground).

Nothing re-seats: the cut takes plan area off the pad, never a part off
its group (RULINGS 2026-12-15e (3)); the ground left under the span is
unpadded ground, read as any (the way below is minted on it, 15b (2)).  A
raised part with nothing passing under it -- a canopy, a people-mover
stub, a jetway -- is no span and keeps its pad (14a (1)).

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import typing as _t

import numpy as np
from shapely.geometry import LineString
from shapely.ops import unary_union
from shapely.strtree import STRtree

from ..airport.deck_signature import is_bridge_way
from ..airport.underside_levels import LEVEL_DZ

__all__ = ["span_footprints", "trim_spans", "SPAN_TRIMMED", "THROUGH_CELLS"]

#: the last run's count of pad parts the spans cut (diagnostics)
SPAN_TRIMMED: dict[str, float] = {}


def _carries(tags: _t.Mapping[str, str]) -> bool:
    """A road or a railway, never an aeroway."""
    return ("highway" in tags or "railway" in tags) and not tags.get("aeroway")


#: carriageway cells of a lifted component a way must cover to pass under it
THROUGH_CELLS = 3


def _ways(airport: _t.Any) -> tuple[list, list]:
    """``(at-grade [(line, tags)], bridge [(line, tags)])``: the mapped
    roads and rails."""
    under, bridges = [], []
    for w in getattr(airport, "osm_ways", ()) or ():
        tags = getattr(w, "tags", None) or {}
        if len(w.points) < 2 or not _carries(tags):
            continue
        ln = LineString(w.points)
        if is_bridge_way(tags):
            bridges.append((ln, tags))
        elif str(tags.get("tunnel", "no")) in ("", "no"):
            under.append((ln, tags))
    return under, bridges


def _lanes(ways: list, law: _t.Any) -> "STRtree | None":
    from ..model.road_clearance import mapped_width_m
    tn = law.tables.structures.tunnel
    return STRtree([ln.buffer(0.5 * mapped_width_m(t, tn.lane_width_m, tn.default_lanes),
                              cap_style="flat") for ln, t in ways]) if ways else None


def _on(tree: "STRtree | None", pts: _t.Any, lab: np.ndarray, k: int
        ) -> tuple[np.ndarray, np.ndarray]:
    """``(per component 0..k: whether THROUGH_CELLS of its cells lie on
    one of tree's carriageways, per cell: whether it does)`` for the cells
    ``pts`` labelled ``lab``."""
    on = np.zeros(len(lab), bool)
    if tree is None:
        return np.zeros(k + 1, bool), on
    pi, _li = tree.query(pts, predicate="within")
    on[np.unique(pi)] = True
    out = np.bincount(lab[on], minlength=k + 1) >= THROUGH_CELLS
    out[0] = False
    return out, on


def _lifted(w: _t.Any, band: float) -> "tuple[np.ndarray, int] | None":
    """``(component labels, count)`` of a water map's LIFTED cells (module
    doc), 8-connected on its grid."""
    from scipy import ndimage
    u, ed, ub = (np.asarray(a, float) for a in (w.under, w.edge, w.ubase))
    with np.errstate(invalid="ignore"):
        lift = np.isfinite(u) & ~(ed < u - LEVEL_DZ) & (u - ub > band)
    if not lift.any():
        return None
    return ndimage.label(lift, np.ones((3, 3), bool))


def span_footprints(airport: _t.Any, law: _t.Any) -> list:
    """Every SPAN's footprint (module doc): each lifted component of a
    group's underside map that carries a mapped road deck (a bridge way's
    carriageway on it) and that a mapped at-grade road or rail passes
    under."""
    import shapely
    band = float(law.tables.structures.basin.contact_band_m)
    maps = getattr(airport, "water", None) or {}
    under, bridges = _ways(airport)
    if not maps or not under or not bridges:
        return []
    below, deck = _lanes(under, law), _lanes(bridges, law)
    out = []
    for key in sorted(maps, key=str):
        w = maps[key]
        got = _lifted(w, band)
        if got is None:
            continue
        lab, k = got
        ii, jj = np.nonzero(lab)
        e, n = (np.asarray(a, float) for a in w.centres(ii, jj))
        pts = shapely.points(e, n)
        own = lab[ii, jj]
        (pass_under, _u), (carried, road) = _on(below, pts, own, k), _on(deck, pts, own, k)
        h = 0.5 * float(w.step)
        for c in np.flatnonzero(pass_under & carried).tolist():
            # the deck: the component's cells under its carried road (a
            # terminal's upper level the deck lands on is no span)
            at = (own == c) & road
            # the cells' staircase smoothed to the deck's edge (MEASURED
            # LGAV: the raw cell union left 1 m risers on the cut pad's rim,
            # census within_shape building 75 -> 341)
            got = unary_union(shapely.box(e[at] - h, n[at] - h, e[at] + h, n[at] + h))
            out.append(got.simplify(2.0 * h, preserve_topology=True))
    return out


def trim_spans(parts: list, airport: _t.Any, law: _t.Any) -> list:
    """Every pad part less every span's footprint (geometry only; the
    caller splits the parts and mints the refs)."""
    SPAN_TRIMMED.clear()
    spans = span_footprints(airport, law) if law is not None else []
    if not spans:
        return parts
    from .pad_cut_corridor import less_parts
    out, n, area = less_parts(parts, unary_union(spans))
    SPAN_TRIMMED.update(spans=len(spans), parts=n, area_m2=round(area, 1),
                        span_m2=round(sum(g.area for g in spans), 1))
    return out
