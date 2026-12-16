"""A PACK ROAD DECK OVER AN OPEN CUTTING IS CARVED LIKE A GENERATED DECK
(owner RULINGS 2026-12-16a (1), option A; with 2026-12-15e, 12-12m).

Owner 2026-12-16T03:49Z: the ground under a deck is "handled by existing
code in the phase after the buildings and pads are set ... we would detect
bridges and grade under them to ensure clearance".  The existing code is
the generated deck's cut (``planar/deck_carve`` here, ``constraints/
deck_carve`` in stage 2); this module hands it the pack's road decks.

A PACK SPAN (:func:`span_decks`) is a 12-15e span (``classify/pad_span_cut.
spans``: a mapped road or rail bridge way an at-grade road or rail
crosses) WITNESSED by the underside maps (``Airport.undersides``): at a
crossing point of the bridge's line with a way under it, a map reads a
surface (its ``low``, authored ``y``).  Its underside is the lowest such
``low`` over the crossings, in the frame of the group owning that map --
``z0 + low`` once stage 2 knows ``z0`` (``constraints/span_carve``).  It is
published as a :class:`~..model.structures.DeckBridge` with the
:data:`~..model.structures.PACK_SPAN_WITNESS`: its ring the span's
footprint (abutment to abutment), its end lines across the bridge's ends,
``covered`` the ways under it, ``members`` the witnessing map's key and
``bottom_y`` that lowest ``low``.  ``deck_z`` is the planar ESTIMATE
(the survey at the crossings less the map's ``top`` there, plus ``low``
and the generated slab), read only to size the cut's cells.

Never a span a pack hard deck or a generated deck stands over (the pack's
hard decks keep their own floor, 16a (1); a generated deck owns its cut).
The group is untouched (15e (3)): nothing here moves a placement; the
pad already stops at the span's footprint (``classify/pad_span_cut``).

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import math
import typing as _t

import numpy as np
from shapely.geometry import LineString, Point

from ..model.structures import PACK_SPAN_WITNESS, DeckBridge

__all__ = ["span_decks", "SPAN_PREFIX"]

#: the ``object_id`` prefix of a pack span's record
SPAN_PREFIX = "span:"
#: a way under the bridge is clipped to the footprint grown this far (m):
#: the cut's path chains on along the map past it (``planar/deck_carve``)
_CLIP_M = 50.0
#: a deck already over this share of the footprint owns it
_OWNED_SHARE = 0.1


def _cell(m: _t.Any, x: float, y: float, slab: float) -> "tuple[float, float] | None":
    """``(top, low)`` of map ``m``'s cell under ``(x, y)``; ``None`` off it
    and where the cell stands no deck's slab (``slab``: the law's deck
    thickness, ``[deck_gen] thickness_m``) -- a sheet laid on the ground
    (its low at or near its top) is never a deck with an underside."""
    g = m.layers
    j, i = int(math.floor((x - g.e0) / g.step)), int(math.floor((y - g.n0) / g.step))
    if not (0 <= i < g.low.shape[0] and 0 <= j < g.low.shape[1]):
        return None
    low, top = float(g.low[i, j]), float(g.top[i, j])
    return (top, low) if math.isfinite(low) and math.isfinite(top) and top - low >= slab else None


def _crossings(bridge: LineString, under: _t.Sequence[LineString]) -> list[Point]:
    out = []
    for ln in under:
        x = bridge.intersection(ln)
        out += [p for p in getattr(x, "geoms", [x]) if p.geom_type == "Point"]
    return out


def _witness(maps: _t.Mapping, pts: _t.Sequence[Point], dem: _t.Any, slab: float
             ) -> "tuple[tuple, str, float, float] | None":
    """``(map key, unit, lowest low, z0 estimate)`` of the underside the
    crossing points ``pts`` read; ``None`` where no map stands over one."""
    best, zeros = None, []
    for p in pts:
        for key, m in maps.items():
            got = _cell(m, p.x, p.y, slab)
            if got is None:
                continue
            top, low = got
            try:
                z = float(dem.z(p.x, p.y))
            except Exception:      # noqa: BLE001 -- off the DEM: no estimate here
                z = math.nan
            if z == z:
                zeros.append(z - top)
            if best is None or low < best[2]:
                best = (tuple(key), str(m.unit), low)
    if best is None or not zeros:
        return None
    return (*best, float(np.median(zeros)))


def _clipped(line: LineString, near: _t.Any) -> "LineString | None":
    """The longest piece of ``line`` inside ``near``."""
    x = line.intersection(near)
    parts = [q for q in getattr(x, "geoms", [x]) if q.geom_type == "LineString"]
    return max(parts, key=lambda q: q.length) if parts else None


def _end_line(a: tuple, b: tuple, half: float) -> tuple:
    """The end line at ``a`` across the direction ``a -> b``, ``half`` each side."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / n * half, dx / n * half
    return ((a[0] + nx, a[1] + ny), (a[0] - nx, a[1] - ny))


def span_decks(airport: _t.Any, law: _t.Any, decks: _t.Sequence = ()
               ) -> tuple[tuple[DeckBridge, ...], list[str]]:
    """``(pack span records, notes)`` (module doc); ``decks``: the map's
    decks, pack and generated -- a span one of them stands over is theirs."""
    from ..classify.pad_span_cut import spans
    from ..geom.walled_trench import deck_polygon
    from ..model.road_clearance import design_clearance_m, mapped_width_m
    maps = getattr(airport, "undersides", None) or {}
    dem = getattr(airport, "dem", None)
    if not maps or dem is None:
        return (), []
    ways = {int(getattr(w, "id", 0) or 0): w for w in getattr(airport, "osm_ways", ()) or ()}
    rings = [deck_polygon(d) for d in decks]
    slab = float(law.tables.structures.deck_gen.thickness_m)
    tn = law.tables.structures.tunnel
    out: list[DeckBridge] = []
    notes: list[str] = []
    for sp in spans(airport, law):
        fp, bw = sp.footprint, ways.get(sp.bridge)
        if bw is None or fp.is_empty or fp.geom_type != "Polygon":
            continue
        if any(r.intersection(fp).area > _OWNED_SHARE * fp.area for r in rings):
            notes.append(f"span {sp.bridge}: a deck of the map stands over it -- its own floor")
            continue
        bridge = LineString(bw.points)
        unders = [(w, LineString(w.points)) for i in sp.under if (w := ways.get(i)) is not None]
        got = _witness(maps, _crossings(bridge, [ln for _w, ln in unders]), dem, slab)
        if got is None:
            continue
        key, unit, low, z0 = got
        near = fp.buffer(_CLIP_M)
        covered = tuple((str(w.id), tuple(sorted((w.tags or {}).items())), tuple(c.coords))
                        for w, ln in unders if (c := _clipped(ln, near)) is not None)
        clear = max([design_clearance_m(w.tags or {}, law) for w, _l in unders]
                    or [float(tn.clearance_m)])
        half = 0.5 * mapped_width_m(bw.tags or {}, tn.lane_width_m, tn.default_lanes)
        pts = [tuple(q) for q in bridge.coords]
        top = z0 + low + slab
        ring = tuple(tuple(q) for q in fp.exterior.coords)[:-1]
        out.append(DeckBridge(
            f"{SPAN_PREFIX}{sp.bridge}", unit, tuple(str(k) for k in key), ring,
            _end_line(pts[0], pts[1], half), _end_line(pts[-1], pts[-2], half),
            top, top, low, top, floor_min_m=slab + clear, witness=PACK_SPAN_WITNESS,
            family="road", route=tuple(pts), covered=covered))
        notes.append(f"span {sp.bridge}: a pack road deck over an open cutting (RULINGS "
                     f"2026-12-16a): underside y {low:.2f} of {unit}, {len(covered)} way(s) "
                     f"under it -- carved like a generated deck")
    return tuple(out), notes
