"""THE FLOOR UNDER A SPAN (pads review 2026-12-15 §4 stage 3; owner RULINGS
2026-12-15e (2)/(4) with 2026-12-12m (2)).

Owner 2026-12-15T15:26Z: the terminal's road decks over the road/rail need
"some way of recognizing when the pad should stop, keeping the object group
unchanged, but allowing terrain to fall way or be cut under it"; 12-12m
(2): a station tied to the airside group gets a pad at its bottom level and
roads and rails are graded from that pad back to the terrain, each within
its own grade, and that cut is the trench.

Two rules, both reading the ONE span detection (``classify/pad_span_cut.
spans``: a mapped road/rail bridge an at-grade road or rail crosses):

1. THE PAD STOPS AT THE ABUTMENTS (15e (2)), :func:`trim_span_pads`.  The
   classify trim takes the span's footprint off every pad part; what the
   planar stage grows or mints afterwards from a pad (a unit platform and
   its collar, a sliver its snap regrew) loses it again here, so no rigid
   pad region stands in a span.
2. THE RAIL LEAVES ITS LEVEL AT ITS OWN GRADE (12-12m (2)),
   :func:`span_floor_runouts`.  A mapped at-grade railway that leaves a
   group's LEVEL PIECE (``classify/level_pieces``: the cell's
   ``pad_stamp.LEVEL_KEY``) for good gets a run-out strip off the level's
   rim (``planar/cut_runout``'s ends and strip, on its rail corridors
   ``covered_cut.station_corridors``): its floor is the level at the lip,
   climbing at ``[tunnel] rail_ramp_grade`` (steepened toward
   ``rail_ramp_max_grade`` only as far as the run needs to meet its ground
   within ``cut_runout.MAX_RUN_M`` past the last span) until it meets the
   terrain.  Under each span the strip crosses the floor stays one
   clearance (``model/road_clearance.design_clearance_m``) under the deck's
   underside (the group's underside maps over the crossing, in the group's
   frame): the design profile is held under it, and
   ``constraints/road_bridge_ceiling`` states the hard ceiling relative to
   the level (the deck and the level are one rigid group, 15e (3): the deck
   never moves).  The record is a landing run-out
   (``Registries.landing_runouts``, ``from_level``): the strip is a base
   region (``planar/landing.landing_cut``) and its rows are
   ``constraints/ramp_runout.landing_runout_rows`` against the level's own
   vertex, along the record's ``design`` profile.

A run-out names itself as its ``landing`` and its level as ``level``: the
level piece stays pinned at its group's level by the seat (a ``landing``
a run-out names is left to stage 2 there).

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import dataclasses as _dc
import math
import typing as _t

import numpy as np
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from ..classify.pad_span_cut import spans
from ..geom.parts import nonempty_polygon_parts
from ..geom.valid_area import valid_area
from ..model.road_clearance import SPAN_FLOOR_KIND as KIND

__all__ = ["trim_span_pads", "span_floor_runouts", "KIND"]

#: the percentile of an underside's cells over a crossing read as its deck
#: (the low tail: a pier cell under the deck is no deck)
_DECK_Q = 10.0
#: the grade search's step between ``rail_ramp_grade`` and its cap
_DG = 0.0025


def trim_span_pads(pad_regions: list, airport: _t.Any, law: _t.Any, counts: dict,
                   grid: float = 0.0) -> list:
    """Rule 1 (module doc): every pad region less every span's footprint
    grown by one ``grid`` cell (the noding's snap moves an edge up to half
    a cell back into it); pieces under one square metre dropped."""
    sp = spans(airport, law) if law is not None else []
    if not sp:
        return pad_regions
    U = unary_union([s.footprint for s in sp])
    if grid > 0.0:
        U = U.buffer(float(grid), join_style="mitre", mitre_limit=2.0)
    out: list = []
    n, area = 0, 0.0
    for r in pad_regions:
        P = r.polygon
        if P is None or P.is_empty or not P.intersects(U):
            out.append(r)
            continue
        d = valid_area(P.difference(U))
        cut = float(P.area - d.area)
        if cut < 0.01:
            out.append(r)
            continue
        n += 1
        area += cut
        out.extend(_dc.replace(r, polygon=q) for q in nonempty_polygon_parts(d) if q.area >= 1.0)
    counts["span_pad_trim"] = [n, round(area, 1)]
    return out


def _floor_profile(z0: float, ground: _t.Callable[[float], float],
                  ceils: _t.Sequence[tuple[float, float, float]], g: float, cap: float,
                  bound: float, step: float = 1.0, meet: float = 0.05
                  ) -> tuple[list[tuple[float, float]], float, bool]:
    """``(profile [(s, z)], grade, met)``: the floor off a level at ``z0``
    climbing at a grade from ``g`` toward ``cap`` (the least that meets the
    ground ``ground(s)`` within ``bound`` past the last ceiling), never over
    ``z0 + grade·s`` nor a ceiling ``(s0, s1, z)`` (approached and left at
    the grade), never under ``z0``; it ends where it meets its ground past
    every ceiling.  ``met`` False: even ``cap`` did not meet it (the
    profile runs to the bound)."""
    last = max((b for _a, b, _c in ceils), default=0.0)
    n = max(1, int(math.ceil((cap - g) / _DG))) if cap > g else 0
    grades = [g + (cap - g) * k / n for k in range(n + 1)] if n else [g]
    prof: list[tuple[float, float]] = []
    for G in grades:
        prof = []
        s = 0.0
        while s <= last + bound:
            z = z0 + G * s
            for a, b, c in ceils:
                z = min(z, c + G * max(0.0, a - s, s - b))
            z = max(z0, z)
            prof.append((s, z))
            if s >= last and z >= float(ground(s)) - meet:
                return prof, G, True
            s += step
    return prof, grades[-1], False


def _levels(cells: _t.Sequence, pad_regions: _t.Sequence) -> dict[str, tuple]:
    """``{level ref: (polygon, gid, y)}``: every group LEVEL PIECE
    (``classify/level_pieces``) as the planar stage holds it."""
    from ..classify.pad_stamp import LEVEL_KEY, STAMP_KEY
    from ..model.planar import is_bank_ref, pad_base_ref
    lv = {pad_base_ref(c.ref): (int(c.evidence[STAMP_KEY]), float(c.evidence[LEVEL_KEY]))
          for c in cells if c.role == "building" and LEVEL_KEY in (c.evidence or {})
          and STAMP_KEY in (c.evidence or {})}
    polys: dict[str, list] = {}
    for r in pad_regions:
        b = pad_base_ref(r.ref)
        if (b in lv and not is_bank_ref(r.ref) and r.polygon is not None
                and not r.polygon.is_empty):
            polys.setdefault(b, []).append(r.polygon)
    return {b: (valid_area(unary_union(ps)), *lv[b]) for b, ps in sorted(polys.items())}


def _deck_y(airport: _t.Any, rec: _t.Any, region) -> "float | None":
    """The deck's underside over ``region`` (frame xy) in group ``rec``'s
    frame: the low tail (:data:`_DECK_Q`) of the lowest solid of every
    underside map of a member row, lifted by that row's ``offset_m``."""
    import shapely
    off = {str(m.row): float(m.offset_m) for m in getattr(rec, "members", ()) or ()}
    if not off or region.is_empty:
        return None
    x0, y0, x1, y1 = region.bounds
    got: list = []
    for key, m in (getattr(airport, "undersides", None) or {}).items():
        rows = [k for k in key if k in off]
        if not rows:
            continue
        L = m.layers
        j0, j1 = max(int((x0 - L.e0) // L.step), 0), min(int((x1 - L.e0) // L.step),
                                                          L.low.shape[1] - 1)
        i0, i1 = max(int((y0 - L.n0) // L.step), 0), min(int((y1 - L.n0) // L.step),
                                                          L.low.shape[0] - 1)
        if j1 < j0 or i1 < i0:
            continue
        ii, jj = np.mgrid[i0:i1 + 1, j0:j1 + 1]
        ii, jj = ii.ravel(), jj.ravel()
        e, n = L.centres(ii, jj)
        low = L.low[ii, jj]
        keep = shapely.contains_xy(region, e, n) & np.isfinite(low)
        if keep.any():
            got.append(low[keep] + off[rows[0]])
    if not got:
        return None
    return float(np.percentile(np.concatenate(got), _DECK_Q))


def _ceilings(lip, d, width: float, run: float, sp, rec, y: float, clear: float,
              airport, reach: float = 0.0) -> tuple[list, list, int]:
    """``(design ceilings [(s0, s1, z over the level)], row ceilings
    [(polygon, z over the level)], refused)`` of the spans a strip ``width``
    wide off ``lip`` along ``d`` crosses: ``clear`` under each deck, held
    ``reach`` (one station) beyond the deck's edges, so the strip's
    vertices either side of a deck narrower than a station hold its
    ceiling too; a deck with no underside read, or one standing less than
    ``clear`` over the level, is refused (counted)."""
    (lx, ly), (dx, dy) = lip, d
    axis = LineString([(lx, ly), (lx + dx * run, ly + dy * run)])
    band = axis.buffer(0.5 * width, cap_style="flat")
    design, rows, refused = [], [], 0
    for s in sp:
        R = valid_area(band.intersection(s.footprint))
        if R.is_empty:
            continue
        u = _deck_y(airport, rec, R)
        if u is None or u - clear < y:
            refused += 1
            continue
        c = round(u - y - clear, 3)
        ss = [axis.project(Point(p)) for q in nonempty_polygon_parts(R)
              for p in q.exterior.coords]
        a, b = max(0.0, min(ss) - reach), max(ss) + reach
        design.append((a, b, c))
        rows.append((valid_area(band.intersection(s.footprint.buffer(reach))) if reach > 0.0
                     else R, c))
    return design, rows, refused


def _rails(airport: _t.Any, law: _t.Any) -> list:
    """Every mapped at-grade railway: no bridge, no admitted bore."""
    from ..airport.deck_signature import is_bridge_way, is_tunnel_way
    adm = law.tables.structures.tunnel.admitted_values
    return [w for w in getattr(airport, "osm_ways", ()) or ()
            if len(w.points) >= 2 and "railway" in (w.tags or {})
            and not is_bridge_way(w.tags) and not is_tunnel_way(w.tags, adm)]


def span_floor_runouts(cells: _t.Sequence, pad_regions: _t.Sequence, base_regions: _t.Sequence,
                       airport: _t.Any, law: _t.Any, grid: float, reg: _t.Any,
                       counts: dict) -> dict[str, dict]:
    """Rule 2 (module doc): ``{run-out ref: record}``, also added to
    ``reg.landing_runouts``, for every railway end of every level piece."""
    from ..airport.road_ways import mapped_width_m
    from ..law.tables import role_side
    from ..model.road_clearance import design_clearance_m
    from .covered_cut import station_corridors
    from .cut_runout import MAX_RUN_M, _end, _next_ref, exit_ends, exits
    if getattr(airport, "frame", None) is None or getattr(airport, "dem", None) is None:
        return {}
    levels = _levels(cells, pad_regions) if law is not None else {}
    rails = _rails(airport, law) if levels else []
    corr = station_corridors(airport, law, widen=0.5, open_only=True) if rails else None
    if corr is None:
        return {}
    dem, frame = airport.dem, airport.frame
    recs = {int(r.gid): r for r in getattr(airport, "group_records", None) or ()}
    tn = law.tables.structures.tunnel
    lines = [LineString(w.points) for w in rails]
    width = max(mapped_width_m(w.tags, tn.lane_width_m, tn.default_lanes) for w in rails)
    clear = max(design_clearance_m(w.tags, law) for w in rails)
    sp = spans(airport, law)
    g, cap = float(tn.rail_ramp_grade), float(tn.rail_ramp_max_grade)
    band = float(law.tables.emit.cockpit.visual_m)
    step = float(law.tables.emit.chords.station_spacing_m)
    riser = max(float(law.tables.emit.identity.min_distinct_spacing_m), 2.0 * float(grid))
    taken = unary_union([r.polygon for r in pad_regions if r.polygon is not None]
                        + [r.polygon for r in base_regions if r.polygon is not None
                           and role_side(law, r.role) == "airside"])
    stat = {"ends": 0, "no_record": 0, "at_grade": 0, "taken": 0, "unmet": 0,
            "under_deck": 0, "decks_refused": 0}
    out: dict[str, dict] = {}
    for ref, (L, gid, y) in levels.items():
        rec = recs.get(gid)
        z00 = getattr(rec, "z0_est", None) if rec is not None else None
        for (lx, ly), (dx, dy), pts in exit_ends(exits(L, taken, lines)):
            stat["ends"] += 1
            if z00 is None:
                stat["no_record"] += 1
                continue
            z0 = float(z00) + float(y)

            def ground(s: float, _x=lx, _y=ly, _dx=dx, _dy=dy) -> float:
                return float(dem.z(_x + _dx * s, _y + _dy * s))
            if ground(0.0) <= z0 + band:
                stat["at_grade"] += 1
                continue
            d_ce, r_ce, nref = _ceilings((lx, ly), (dx, dy), 3.0 * width, 2.0 * MAX_RUN_M, sp,
                                         rec, float(y), clear, airport, step)
            stat["decks_refused"] += nref
            prof, G, met = _floor_profile(z0, ground, [(a, b, z0 + c) for a, b, c in d_ce],
                                         g, cap, MAX_RUN_M)
            got = _end(L, (lx, ly), (dx, dy), pts, prof, ground, width, corr, taken, step,
                       riser, grid, frame)
            if got is None:
                stat["taken"] += 1
                continue
            stat["unmet"] += not met
            stat["under_deck"] += bool(d_ce)
            rref = _next_ref(out, ref)
            out[rref] = {**got, "landing": rref, "level": ref, "block": ref, "y": 0.0,
                         "sign": -1.0, "from_level": True, "kind": KIND, "gid": int(gid),
                         "z0_pred": round(z0, 3), "reach_m": 0.0, "g": G, "cap": max(cap, G),
                         "design": [(float(s_), round(z - z0, 3)) for s_, z in prof],
                         "ceil": r_ce}
            taken = unary_union([taken, *got["polys"]])
    counts["span_floor_runouts"] = len(out)
    counts["span_floor_ends"] = stat
    if out:
        counts["span_floor_list"] = "; ".join(
            f"{r} lip {v['at'][0]},{v['at'][1]} from {v['z0_pred']:.2f} dem {v['dem0']:.2f} "
            f"run {v['run_m']:.0f} m x {v['width_m']:.0f} m at {100.0 * v['g']:.2f} %, "
            f"deck ceilings " + (", ".join(f"+{c:.2f}" for _q, c in v["ceil"]) or "none")
            for r, v in sorted(out.items()))
    reg.landing_runouts.update(out)
    return out
