"""THE CUT A BURIED STATION ASKS: ONE CUT ALONG THE WAYS THAT RUN TOGETHER
THROUGH IT (owner RULINGS 2026-12-16b as amended 05:52Z).

Owner 05:48Z: "we just want to cut enough so the train station is not
buried, the terrain then grades away just the width of the roads in either
direction ... The cut is the width of the two roads plus the rail in the
middle ... The width of the taxiway bridges are additional secondary guides
for how wide the cut can be"; 05:52Z: "it's just a single cut, and while they
run parallel they all follow the strictest grade law so it's a single cut
with embankments on either side.  There shouldn't be a need for any special
floor hold at the station because we already built a pad under it and the
road and rail are supposed to weld to the pad edge."

This is the deck carve's one-cut machinery (``planar/deck_carve``: its path
chaining, survey and knife; ``geom/carve_profile``) sized by the ways:

* A STATION (:func:`_stations`) is a group's LOWER level (``Airport.
  group_records``, ``Level.kind == "lower"``, accepted) more than a deck
  slab under its root that a mapped railway (no bridge, no tunnel) runs
  through: the pad the group's seat sets at ``z0 + y``, the level the ways
  weld to.  A pack trench shell is never read (16b (1)).
* ITS PATH: that railway, chained on both ways along the mapped roads and
  rails (straight on past the map's end, ``deck_carve._extended``).
* ITS STRETCHES: the station's own (floor ``z0 + y``), every mapped road
  bridge over the path whose slab an underside map witnesses
  (:func:`_deck_stretches`; floor its underside less the ways' clearance)
  and every taxiway bridge over it (:func:`_bridge_stretches`; floor stage
  1's pavement over it less the slab and the clearance) -- each next one
  outward from the station within two ramps' reach (``[tunnel]
  max_ramp_length_m``) of the last, up to the first taxiway bridge each
  way (:func:`_chain`).
* ITS BAND (:func:`_band`): at each station of the path the joint corridor
  of the mapped rails and road carriageways (tertiary and up) running with
  it (parallel, each within :data:`_GAP_M` of the next), with their
  shoulders -- nothing wider; under a taxiway bridge never wider than the
  bridge's span.
* ITS GRADE: the strictest law of the ways in it -- the rail's
  (``road_steep_law`` ``rail_cap``) where a rail runs, the roads' ramp cap
  past its end.
* ITS CELLS (:func:`_cells`): the floor and the banks out to the estimated
  daylight line (1V:1.5H, ``model/deck_bank``), ``graded_strip`` faces
  under the deck carve's ref, cut out of the groundside cells only (never
  airside pavement, a structure, a pad or a road ribbon:
  ``deck_carve._untouched``).

Stage 2 levels it (``constraints/station_cut``).  Nothing here names an
airport.  Build-time impact: per station a few thousand DEM samples, one
STRtree walk of the mapped ways per band station and one knife.
"""
from __future__ import annotations

import math
import typing as _t

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import substring, unary_union
from shapely.strtree import STRtree

from ..geom.carve_profile import PathFrame, floor_profile, smoothed
from ..model.deck_bank import deck_bank_slope
from ..model.deck_carve import CARVE_REF
from ..model.road_clearance import carriageway_width_m, design_clearance_m
from ..model.station_cut import BRIDGE, DECK, STATION, CutStretch, StationCut

__all__ = ["station_cuts", "STATION_REF"]

#: the ref prefix of a station cut's cells (the deck carve's own family)
STATION_REF = f"{CARVE_REF}:station"
#: the band is read this often along the path (m)
_BAND_STEP_M = 4.0
#: a way runs with the path when it heads within this of it (cosine) ...
_PARALLEL_COS = 0.9
#: ... and stands within this of the path (m)
_REACH_M = 45.0
#: a way joins the corridor when its edge stands within this of the
#: corridor's edge (m): the carriageways and the rail "practically touching"
_GAP_M = 20.0
#: the band is the widest within this of a station along the path (m)
_BAND_RUN_M = 12.0
#: the road classes whose carriageways make the corridor
_CORRIDOR_ROADS = ("motorway", "trunk", "primary", "secondary", "tertiary")
#: the path is read this far each way from the station before it is trimmed (m)
_SEARCH_M = 1800.0
#: a taxiway bridge's pavement is read this far either side of its way (m)
_BRIDGE_HALF_M = 30.0

XY = tuple[float, float]


def _raised(t: _t.Mapping[str, str]) -> bool:
    return any(str(t.get(k, "no")) not in ("no", "") for k in ("bridge", "tunnel"))


def _is_rail(tags: _t.Mapping[str, str]) -> bool:
    t = tags or {}
    return bool(t.get("railway")) and not t.get("aeroway") and not _raised(t)


def _corridor_way(tags: _t.Mapping[str, str]) -> bool:
    """A way whose carriageway can make the corridor: a rail, or a road of
    :data:`_CORRIDOR_ROADS` (or its link), never a bridge."""
    t = tags or {}
    if t.get("aeroway") or str(t.get("bridge", "no")) not in ("no", ""):
        return False
    if t.get("railway"):
        return True
    return str(t.get("highway", "")).replace("_link", "") in _CORRIDOR_ROADS


def _stations(airport, law) -> list[tuple[int, float, _t.Any, str]]:
    """``(gid, y, polygon, label)`` of every buried station (module doc)."""
    to_xy = airport.frame.transformers()[0]
    slab = float(law.tables.structures.deck_gen.thickness_m)
    rails = [LineString(w.points) for w in getattr(airport, "osm_ways", ()) or ()
             if len(w.points) >= 2 and _is_rail(w.tags)]
    if not rails:
        return []
    tree = STRtree(rails)
    out = []
    for r in getattr(airport, "group_records", None) or ():
        for k, lv in enumerate(getattr(r, "levels", ()) or ()):
            if lv.kind != "lower" or not lv.accepted or float(lv.y) > -slab:
                continue
            polys = [Polygon([to_xy(lo, la) for la, lo in ring]).buffer(0.0)
                     for ring in lv.rings if len(ring) >= 3]
            poly = unary_union([p for p in polys if not p.is_empty])
            if poly.is_empty or not len(tree.query(poly, predicate="intersects")):
                continue
            out.append((int(r.gid), float(lv.y), poly, f"g{r.gid}/lower{k}"))
    return out


def _rail_through(poly, airport) -> "LineString | None":
    """The mapped railway with the longest run over the station."""
    best, run = None, 0.0
    for w in getattr(airport, "osm_ways", ()) or ():
        if len(w.points) < 2 or not _is_rail(w.tags):
            continue
        ln = LineString(w.points)
        got = ln.intersection(poly).length
        if got > run:
            best, run = ln, got
    return best


def _corridor_lines(airport, law) -> tuple[list, list, "STRtree | None"]:
    """``(lines, (rail, half width) per line, index)`` of every way that can
    make the corridor (:func:`_corridor_way`)."""
    sh = float(law.tables.structures.deck_gen.shoulder_m)
    lines, meta = [], []
    for w in getattr(airport, "osm_ways", ()) or ():
        if len(w.points) >= 2 and _corridor_way(w.tags):
            lines.append(LineString(w.points))
            meta.append((bool((w.tags or {}).get("railway")),
                         carriageway_width_m(w.tags, law) / 2.0 + sh))
    return lines, meta, (STRtree(lines) if lines else None)


def _band_at(frame: PathFrame, s: float, lines, meta, tree, own: float
             ) -> tuple[float, float, bool]:
    """``(lo, hi, rail)``: the corridor at station ``s`` (module doc): the
    path's own carriageway (``own`` either side) grown by every corridor way
    heading with the path whose edge stands within :data:`_GAP_M` of it;
    ``rail``: a railway runs in it."""
    (x, y), (ux, uy) = frame.at(s)
    p = Point(x, y)
    found = []
    for j in tree.query(p.buffer(_REACH_M)) if tree is not None else ():
        ln = lines[int(j)]
        if ln.distance(p) > _REACH_M:
            continue
        t = ln.project(p)
        a, b = ln.interpolate(max(0.0, t - 2.0)), ln.interpolate(min(ln.length, t + 2.0))
        dx, dy = b.x - a.x, b.y - a.y
        n = math.hypot(dx, dy)
        if n < 1e-6 or abs(dx * ux + dy * uy) / n < _PARALLEL_COS:
            continue
        q = ln.interpolate(t)
        off = -(q.x - x) * uy + (q.y - y) * ux
        found.append((off, meta[int(j)][1], meta[int(j)][0]))
    lo, hi = -own, own
    grown = True
    while grown:
        grown = False
        for off, half, _r in found:
            if off - half > hi + _GAP_M or off + half < lo - _GAP_M:
                continue
            if off - half < lo - 1e-9 or off + half > hi + 1e-9:
                lo, hi, grown = min(lo, off - half), max(hi, off + half), True
    return lo, hi, any(r and lo <= o <= hi for o, _h, r in found)


def _band(frame: PathFrame, airport, law, caps: list) -> tuple[np.ndarray, ...]:
    """``(s, lo, hi, rail)`` along the path every :data:`_BAND_STEP_M`, the
    band widened to its widest within :data:`_BAND_RUN_M` (module doc);
    ``caps``: ``(s0, s1, lo, hi)`` a taxiway bridge's span bounds."""
    lines, meta, tree = _corridor_lines(airport, law)
    sh = float(law.tables.structures.deck_gen.shoulder_m)
    own = carriageway_width_m({"railway": "rail"}, law) / 2.0 + sh
    n = max(2, int(frame.length / _BAND_STEP_M) + 1)
    s = np.linspace(0.0, frame.length, n)
    lo, hi, rail = np.zeros(n), np.zeros(n), np.zeros(n, dtype=bool)
    for k, sk in enumerate(s):
        lo[k], hi[k], rail[k] = _band_at(frame, float(sk), lines, meta, tree, own)
    w = max(1, int(round(_BAND_RUN_M / _BAND_STEP_M)))
    view = np.lib.stride_tricks.sliding_window_view
    lo = view(np.pad(lo, w, mode="edge"), 2 * w + 1).min(axis=1)
    hi = view(np.pad(hi, w, mode="edge"), 2 * w + 1).max(axis=1)
    for s0, s1, blo, bhi in caps:
        m = (s >= s0) & (s <= s1)
        lo[m], hi[m] = np.maximum(lo[m], blo), np.minimum(hi[m], bhi)
    return s, lo, hi, rail


def _s_range(frame: PathFrame, geom) -> "tuple[float, float] | None":
    pts = [q for g in getattr(geom, "geoms", [geom]) if not g.is_empty
           for q in getattr(g, "coords", [])]
    if len(pts) < 2:
        return None
    s, _n = frame.project([p[0] for p in pts], [p[1] for p in pts])
    return float(s.min()), float(s.max())


def _cell(m, x: float, y: float, slab: float, most: float) -> "tuple[float, float] | None":
    """``(top, low)`` of map ``m``'s cell under ``(x, y)`` where it stands a
    deck's slab (``slab <= top - low <= most``); ``None`` off it, on a sheet
    (a decal laid on the ground) or on a solid deeper than the clearance a
    deck spans (a trench shell's wall or fill: never ground truth, 16b (1))."""
    g = m.layers
    j, i = int(math.floor((x - g.e0) / g.step)), int(math.floor((y - g.n0) / g.step))
    if not (0 <= i < g.low.shape[0] and 0 <= j < g.low.shape[1]):
        return None
    low, top = float(g.low[i, j]), float(g.top[i, j])
    ok = math.isfinite(low) and math.isfinite(top) and slab <= top - low <= most
    return (top, low) if ok else None


def _deck_stretches(frame: PathFrame, path: LineString, airport, law) -> list[CutStretch]:
    """A mapped road bridge over the path whose slab an underside map
    witnesses where it crosses the ways under it (``classify/pad_span_cut.
    spans``; a sheet laid on the ground -- top within a slab of its low --
    is no deck): its underside is the lowest such low, in the frame of the
    group owning the map (``airport/underside_levels.map_groups``)."""
    from ..airport.underside_levels import map_groups
    from ..classify.pad_span_cut import spans
    maps = getattr(airport, "undersides", None) or {}
    if not maps:
        return []
    slab = float(law.tables.structures.deck_gen.thickness_m)
    most = float(law.tables.structures.tunnel.clearance_m)
    groups = {int(p): int(r.gid) for r in getattr(airport, "group_records", None) or ()
              for p in getattr(r, "pids", ()) or ()}
    gid_of = map_groups(airport, groups, frozenset())
    by_id: dict[int, list] = {}
    for w in getattr(airport, "osm_ways", ()) or ():
        if len(w.points) >= 2:
            by_id.setdefault(int(getattr(w, "id", 0) or 0), []).append(w)
    out = []
    for sp in spans(airport, law):
        fp = sp.footprint
        if fp.is_empty or not fp.intersects(path):
            continue
        rng = _s_range(frame, path.intersection(fp))
        bridge = next((LineString(w.points) for w in by_id.get(sp.bridge, ())
                       if LineString(w.points).intersects(fp)), None)
        if rng is None or bridge is None:
            continue
        under = [(w, LineString(w.points)) for i in sp.under for w in by_id.get(i, ())]
        best = None
        for _w, ln in under:
            x = bridge.intersection(ln)
            for p in (q for q in getattr(x, "geoms", [x]) if q.geom_type == "Point"):
                for key, m in maps.items():
                    got = _cell(m, p.x, p.y, slab, most) if key in gid_of else None
                    if got is not None and (best is None or got[1] < best[0]):
                        best = (got[1], got[0], key, float(airport.dem.z(p.x, p.y)))
        if best is None:
            continue
        low, top, key, ground = best
        clear = max([design_clearance_m(w.tags or {}, law) for w, _l in under]
                    or [float(law.tables.structures.tunnel.clearance_m)])
        out.append(CutStretch(DECK, rng, str(key), int(gid_of[key]), low, clear,
                              ground - top + low - clear))
    return out


def _bridge_stretches(frame: PathFrame, path: LineString, airport, law, classification
                      ) -> tuple[list[CutStretch], list[tuple]]:
    """Every taxiway bridge over the path (``structure_underpass.
    aeroway_decks``): the stretch its airside pavement covers within
    :data:`_BRIDGE_HALF_M` of its way, floor stage 1's pavement there less the
    slab and the clearance (the estimate reads the survey); and its span
    bound ``(s0, s1, lo, hi)`` -- the band never wider than the bridge way's
    length about its middle (16b (3))."""
    from ..law.tables import airside_stage_roles
    from .structure_underpass import aeroway_decks
    air = set(airside_stage_roles(law))
    pav = [Polygon(c.ring, c.holes).buffer(0.0) for c in classification.cells
           if c.role in air and len(c.ring) >= 3]
    if not pav:
        return [], []
    ptree = STRtree(pav)
    slab = float(law.tables.structures.deck_gen.thickness_m)
    clear = float(law.tables.structures.tunnel.clearance_m)
    out, caps = [], []
    for w in aeroway_decks(airport, law):
        bl = LineString(w.points)
        if not bl.intersects(path):
            continue
        zone = bl.buffer(_BRIDGE_HALF_M)
        cover = unary_union([pav[int(j)] for j in ptree.query(zone, predicate="intersects")])
        ring = cover.intersection(zone)
        rng = _s_range(frame, path.intersection(ring))
        if rng is None or ring.is_empty:
            continue
        x = bl.intersection(path)
        p = x if x.geom_type == "Point" else x.centroid
        ring = max(getattr(ring, "geoms", [ring]), key=lambda g: g.area)
        out.append(CutStretch(BRIDGE, rng, str(w.id), -1, 0.0, clear,
                              float(airport.dem.z(p.x, p.y)) - slab - clear,
                              tuple(tuple(q) for q in ring.exterior.coords)[:-1]))
        mid = bl.interpolate(0.5, normalized=True)
        _s, c = frame.project_signed([mid.x], [mid.y])
        caps.append((rng[0], rng[1], float(c[0]) - 0.5 * bl.length,
                     float(c[0]) + 0.5 * bl.length))
    return out, caps


def _chain(stretches: list[CutStretch], law) -> list[CutStretch]:
    """The station's stretches and each next one outward within two ramps'
    reach of the last -- the floor may rise between them and sink again
    (owner 05:48Z) -- up to and including the first taxiway bridge each way:
    past it the cut returns to grade following the roads (owner 05:48Z,
    "sink to clear the taxiway bridge then return to grade")."""
    gap = 2.0 * float(law.tables.structures.tunnel.max_ramp_length_m)
    own = [st for st in stretches if st.kind == STATION]
    if not own:
        return []
    lo, hi = min(st.s[0] for st in own), max(st.s[1] for st in own)
    rest = [st for st in stretches if st.kind != STATION]
    for st in sorted(rest, key=lambda q: q.s[0]):
        if not hi <= st.s[0] <= hi + gap:
            continue
        hi = max(hi, st.s[1])
        if st.kind == BRIDGE:
            break
    for st in sorted(rest, key=lambda q: -q.s[1]):
        if not lo - gap <= st.s[1] <= lo:
            continue
        lo = min(lo, st.s[0])
        if st.kind == BRIDGE:
            break
    return sorted(own + [st for st in rest if st.s[1] >= lo and st.s[0] <= hi],
                  key=lambda q: q.s[0])


def _one(station, airport, law, classification, lines, tree) -> "StationCut | None":
    """The cut one station asks (module doc), or ``None``."""
    from .deck_carve import _carve_law, _extended, _terrain
    gid, y, poly, label = station
    rail = _rail_through(poly, airport)
    if rail is None:
        return None
    long_path = _extended(rail, _SEARCH_M, lines, tree)
    frame = PathFrame(list(long_path.coords))
    rng = _s_range(frame, long_path.intersection(poly))
    if rng is None:
        return None
    ground = [float(airport.dem.z(*q)) for q in poly.representative_point().coords]
    shell = max(getattr(poly, "geoms", [poly]), key=lambda g: g.area)
    own = CutStretch(STATION, rng, label, gid, y, 0.0, float(np.median(ground)) + y,
                     tuple(tuple(q) for q in poly.convex_hull.exterior.coords)[:-1]
                     if shell.geom_type == "Polygon" else ())
    decks = _deck_stretches(frame, long_path, airport, law)
    bridges, spans = _bridge_stretches(frame, long_path, airport, law, classification)
    kept = _chain([own, *decks, *bridges], law)
    reach = float(law.tables.structures.tunnel.max_ramp_length_m)
    a = max(0.0, min(st.s[0] for st in kept) - reach)
    b = min(frame.length, max(st.s[1] for st in kept) + reach)
    path = substring(long_path, a, b)
    frame = PathFrame(list(path.coords))
    stretches = tuple(CutStretch(st.kind, (round(st.s[0] - a, 2), round(st.s[1] - a, 2)),
                                 st.key, st.gid, st.y, st.clearance_m, round(st.estimate, 3),
                                 st.ring) for st in kept)
    spans = [(s0 - a, s1 - a, lo, hi) for s0, s1, lo, hi in spans
             if any(st.kind == BRIDGE and abs(st.s[0] - s0) < 1e-6 for st in kept)]
    sb, lo, hi, rail_at = _band(frame, airport, law, spans)
    terrain = _terrain(frame, airport.dem)
    rail_cap, rail_rate = _carve_law(law, "rail")
    road_cap, road_rate = _carve_law(law, "road")
    ts = np.array([t[0] for t in terrain])
    on_rail = np.interp(ts, sb, rail_at.astype(float)) > 0.0
    band = tuple((round(float(s_), 2), round(float(l_), 2), round(float(h_), 2))
                 for s_, l_, h_ in zip(sb, lo, hi, strict=True))
    return StationCut(label, tuple((round(x, 3), round(y_, 3)) for x, y_ in path.coords),
                      terrain, tuple(float(rail_cap if r else road_cap) for r in on_rail),
                      min(rail_rate, road_rate), band, stretches)


def _cells(cut: StationCut, law, dem) -> tuple:
    """``(floor, bank)``: the cut's planar estimate -- the floor band and the
    banks out to the daylight line plus a metre -- over the stations where
    the estimated floor stands under the ground."""
    bank = deck_bank_slope(law)
    frame = PathFrame(cut.path)
    s = np.array([t[0] for t in cut.terrain])
    if len(s) < 2:
        return None, None
    r = smoothed([t[1] for t in cut.terrain])
    z = floor_profile(s, r, [(st.s[0], st.s[1], st.estimate) for st in cut.stretches],
                      np.asarray(cut.caps), cut.rate)
    bs = np.array([b[0] for b in cut.band])
    blo = np.interp(s, bs, [b[1] for b in cut.band])
    bhi = np.interp(s, bs, [b[2] for b in cut.band])
    left, right, fl, fr, idx = [], [], [], [], []
    for k, sk in enumerate(s):
        (x, y), (ux, uy) = frame.at(float(sk))
        nx, ny = -uy, ux
        side = [r[k]]
        for off in (bhi[k] + 4.0, blo[k] - 4.0):
            try:
                side.append(float(dem.z(x + nx * off, y + ny * off)))
            except Exception:    # noqa: BLE001 -- off the DEM
                pass
        depth = max(0.0, max(side) - float(z[k]))
        if depth > 0.05:
            idx.append(k)
        w = depth / bank + 1.0
        left.append((x + nx * (bhi[k] + w), y + ny * (bhi[k] + w)))
        right.append((x + nx * (blo[k] - w), y + ny * (blo[k] - w)))
        fl.append((x + nx * bhi[k], y + ny * bhi[k]))
        fr.append((x + nx * blo[k], y + ny * blo[k]))
    runs, start = [], idx[0] if idx else 0
    for p_, q_ in zip(idx, idx[1:], strict=False):
        if q_ - p_ > 2:
            runs.append((start, p_))
            start = q_
    if idx:
        runs.append((start, idx[-1]))
    floors, bands = [], []
    for k0, k1 in runs:
        k0, k1 = max(0, k0 - 2), min(len(s) - 1, k1 + 2)
        floors.append(Polygon(fl[k0:k1 + 1] + list(reversed(fr[k0:k1 + 1]))).buffer(0.0))
        bands.append(Polygon(left[k0:k1 + 1] + list(reversed(right[k0:k1 + 1]))).buffer(0.0))
    if not floors:
        return None, None
    floor = unary_union(floors)
    return floor, unary_union(bands).difference(floor)


def _note(cut: StationCut, floor, bank) -> str:
    widths = [b[2] - b[1] for b in cut.band]
    return (f"station cut {cut.station} (RULINGS 2026-12-16b): path "
            f"{PathFrame(cut.path).length:.0f} m from {cut.path[0][0]:.0f},{cut.path[0][1]:.0f} to "
            f"{cut.path[-1][0]:.0f},{cut.path[-1][1]:.0f}, stretches "
            + ", ".join(f"{q.kind} {q.key} s {q.s[0]:.0f}..{q.s[1]:.0f} est {q.estimate:.2f}"
                        for q in cut.stretches)
            + f"; band {min(widths):.1f}..{max(widths):.1f} m; "
            + (f"cells floor {floor.area:.0f} m2, banks {bank.area:.0f} m2"
               if floor is not None else "no cell (the floor stands on the ground)"))


def station_cuts(classification, airport, law) -> tuple[_t.Any, tuple, list[str]]:
    """``(classification with every station cut's cells, the cuts, notes)``
    (module doc).  Unchanged with no buried station."""
    import dataclasses as _dc

    from ..classify.roles import Cell
    from ..geom.fixed_overlay import is_hairline
    from ..geom.parts import densified_parts, polygon_parts_with_area
    from ..law.tables import airside_stage_roles, role_side
    from .cell_knife import knife_cells
    from .deck_carve import _HAIR_M, NODE_M, _road_lines, _untouched
    if classification is None or getattr(airport, "dem", None) is None:
        return classification, (), []
    stations = _stations(airport, law)
    if not stations:
        return classification, (), []
    lines, tree = _road_lines(airport)
    cuts, notes, regions = [], [], []
    for st in stations:
        cut = _one(st, airport, law, classification, lines, tree)
        if cut is None:
            notes.append(f"station cut {st[3]}: no railway runs through it")
            continue
        floor, bank = _cells(cut, law, airport.dem)
        cuts.append(cut)
        regions += [(cut.station, "floor", floor), (cut.station, "bank", bank)]
        notes.append(_note(cut, floor, bank))
    polys = []
    for c in classification.cells:
        p = Polygon(c.ring, c.holes) if len(c.ring) >= 3 else Polygon()
        polys.append(p if p.is_valid else p.buffer(0.0))
    # the cut stands ``deck_gen.edge_margin_m`` off airside pavement: a cell
    # touching it would split the pavement's own edges, minting airside
    # vertices stage 1 solves (16b: no airside surface moves)
    margin = float(law.tables.structures.deck_gen.edge_margin_m)
    air = set(airside_stage_roles(law))
    taken = unary_union([p.buffer(margin) if c.role in air else p
                         for c, p in zip(classification.cells, polys, strict=True)
                         if _untouched(c, law) and not p.is_empty])
    spacing = float(law.tables.emit.identity.min_distinct_spacing_m)
    new = []
    for key, part, geom in regions:
        if geom is None or geom.is_empty:
            continue
        free = geom.difference(taken)
        for k, q in enumerate(d for g in polygon_parts_with_area(free)
                              if g.area > 0.5 and not is_hairline(g, max(spacing, _HAIR_M))
                              for d in densified_parts(g, NODE_M)):
            new.append(Cell(0, "graded_strip",
                            f"{STATION_REF}:{key}:{part}" + (f"#{k}" if k else ""),
                            tuple(q.exterior.coords)[:-1],
                            tuple(tuple(h.coords)[:-1] for h in q.interiors),
                            None, None, role_side(law, "graded_strip"), "structure",
                            {CARVE_REF: 1.0, "area_m2": q.area}))
        taken = taken.union(free)
    if not new:
        return classification, tuple(cuts), notes
    knife = unary_union([Polygon(c.ring, c.holes).buffer(0.0) for c in new])
    cells, n = knife_cells(classification.cells, polys, knife, law, (), cut_pads=False,
                           mark=STATION_REF, new_cells=new,
                           cuts=lambda c: not _untouched(c, law))
    cells = [_dc.replace(c, id=i) for i, c in enumerate(cells)]
    notes.append(f"station cuts: {len(new)} cell(s) minted, {n} groundside cell(s) cut")
    return _dc.replace(classification, cells=tuple(cells)), tuple(cuts), notes
