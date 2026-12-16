"""THE SLICER READS THE PIECE TABLE (pads architecture review 2026-12-15 §4
stage 2 (6); owner RULINGS 2026-12-15b addenda, 2026-12-14d, 2026-12-15f (1)).

The slicer (``planar/low_slices``) reads a root pad's own flat levels
(``underside_levels.flat_levels``) on the contact cells over it.  The
group record's PIECE TABLE (``airport/group_pieces``, ``GroupRecord.
pieces``) holds the same group's levels read once, with what RIDES each
(a platform in the level's storey, a skirt under it) and the floored
RAMPS between two levels (sheets).  Over each root pad:

* a LEVEL PIECE of the owner (its plan inside the pad, from
  ``LEVEL_MIN_M2``) is one lower level of the pad: every own level whose
  cells lie mostly on it is that level (a platform slab read as its own
  level a storey over the station floor is the station's), its footprint
  the piece's plan with theirs.  Its height is the own read where one of
  them agrees with the piece's floor within ``split_m`` (the slicer's
  number, unchanged), else the piece's ground (``group_pieces.
  level_ground``): ONE number with the level piece and its ``y_k``;
* a SHEET PIECE whose lower level is such a level is cut WITH it -- one
  footprint, one ``#strip`` round the two -- and split from it after the
  cut (:func:`split_sheets`): the ramp meets its landing and its upper
  level with no riser and no band of root between (15f (1));
* an own level no piece holds stays as read.

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

import numpy as np

__all__ = ["TableLow", "table_lows", "split_sheets"]


@_dc.dataclass(frozen=True, eq=False)
class TableLow:
    """One lower level of a root pad read from the piece table: ``y`` in
    the slicer's frame, ``area_m2`` (its footprint's), ``cells`` (none of
    its own) and the plans of the sheets cut with it."""

    y: float
    area_m2: float
    cells: np.ndarray
    #: its height over the pad's level (the piece's ground); ``None``: the own read's
    rel: "float | None" = None
    #: ``(plan, upper, lower)`` of each sheet cut with it, heights over the pad's level
    sheets: tuple = ()
    #: its own plan (the level's, without its sheets)
    plan: _t.Any = None


def _plan(rings: _t.Sequence, to_xy: _t.Callable):
    """The pieces' rings (lat/lon) as one planar-frame region."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    from ..geom.valid_area import valid_area
    ps = [Polygon([to_xy(lo, la) for la, lo in r]) for r in rings if len(r) >= 3]
    return valid_area(unary_union([valid_area(p) for p in ps])) if ps else Polygon()


def _surface(rec: _t.Any, y: float, storey: float) -> float:
    """The floor of the record's accepted lower level whose ground is ``y``."""
    from ..airport.group_pieces import level_ground
    for lv in rec.levels:
        if lv.kind == "lower" and abs(level_ground(lv.y, lv.lift, storey) - y) <= 1e-3:
            return float(lv.y)
    return float(y)


def table_lows(rec: _t.Any, P, to_xy: _t.Callable, lows: list, c: _t.Any, y0: float,
               cell_area: _t.Callable, *, split: float, storey: float, min_m2: float
               ) -> tuple[list, dict]:
    """``(lows, area0)``: the root pad ``P``'s lower levels (module doc) --
    ``lows`` its own (cells into ``c``, ``y`` in its frame over the pad's
    level ``y0``), ``cell_area(cells)`` their footprints -- with the owner
    record ``rec``'s level and sheet pieces read in."""
    import shapely

    from ..geom.underside_map import ground_line
    from ..geom.valid_area import valid_area
    area0 = {id(lv): cell_area(lv.cells) for lv in lows}
    pieces = getattr(rec, "pieces", ()) or ()
    if not pieces or rec.root_y is None:
        return lows, area0
    top = ground_line(float(rec.root_y), storey)
    held: dict[int, list] = {}
    out: list = []
    taken: set = set()
    levels = [(k, p, valid_area(_plan(p.rings, to_xy).intersection(P)))
              for k, p in enumerate(pieces) if p.kind == "level"]
    levels = [(k, p, Q) for k, p, Q in levels
              if Q.area >= min_m2 and p.y - top < -split - 1e-9]
    for lv in lows:
        e, n = c.e[lv.cells], c.n[lv.cells]
        best = max(((float(shapely.contains_xy(Q, e, n).mean()), k) for k, _p, Q in levels),
                   default=(0.0, -1))
        if best[0] >= 0.5:
            held.setdefault(best[1], []).append(lv)
            taken.add(id(lv))
    for k, p, Q in levels:
        mine = held.get(k, [])
        floor = _surface(rec, p.y, storey) - top
        agree = [lv for lv in mine if abs((lv.y - y0) - floor) <= split]
        rel = None if agree else round(p.y - top, 3)
        y = max(agree, key=lambda lv: lv.area_m2).y if agree else y0 + rel
        sheets = tuple((S, round(q.y - top, 3), round(q.y_floor - top, 3))
                       for q in pieces if q.kind == "sheet" and abs(q.y_floor - p.y) <= 1e-6
                       for S in [valid_area(_plan(q.rings, to_xy).intersection(P))]
                       if S.area >= min_m2)
        own = valid_area(shapely.union_all([Q, *(area0[id(lv)] for lv in mine)]))
        foot = valid_area(shapely.union_all([own, *(sh[0] for sh in sheets)]))
        low = TableLow(round(float(y), 3), round(float(foot.area), 1),
                       np.zeros(0, dtype=np.int64), rel, sheets, own)
        area0[id(low)] = foot
        out.append(low)
    out += [lv for lv in lows if id(lv) not in taken]
    return sorted(out, key=lambda lv: lv.y), area0


def split_sheets(mine: list) -> tuple[list, list]:
    """``(mine, sheets)``: each cut ``(level, L, S, E, SE)`` with its
    sheets' plans taken out of ``L``, and those as ``(part, upper, lower)``
    (heights over the pad's level) -- the ramp between its two levels, cut
    with its lower one."""
    from shapely.ops import unary_union

    from ..airport.underside_levels import LEVEL_MIN_M2
    from ..geom.parts import nonempty_polygon_parts
    from ..geom.valid_area import valid_area
    out, got = [], []
    for lv, L, S, E, SE in mine:
        for sh, up, lo in getattr(lv, "sheets", ()):
            part = valid_area(L.intersection(sh))
            if part.is_empty:
                continue
            L = valid_area(L.difference(part))
            # what the cut left of the level off the level's own plan (its
            # closing round the sheet's top) and a sliver beside the sheet
            # are the sheet's
            own = getattr(lv, "plan", None)
            off = L if own is None else valid_area(L.difference(own))
            crumbs = [q for q in nonempty_polygon_parts(off) if q.distance(part) <= 1e-6]
            if own is None:
                crumbs = [q for q in crumbs if q.area < LEVEL_MIN_M2]
            crumbs += [q for q in nonempty_polygon_parts(valid_area(L.difference(
                unary_union([part, *crumbs])))) if q.area < LEVEL_MIN_M2
                and q.distance(part) <= 1e-6]
            if crumbs:
                part = valid_area(unary_union([part, *crumbs]))
                L = valid_area(L.difference(part))
            got.append((part, up, lo))
        out.append((lv, L, S, E, SE))
    return out, got


def level_members(keys: _t.Sequence[str], polys: _t.Sequence, owners: _t.Sequence,
                  recs: dict, to_xy: _t.Callable, min_m2: float) -> dict[str, str]:
    """``{member key: the group's pad key}``: ONE PAD, CUT PER LEVEL (owner
    2026-12-16T02:04Z on the pads review stage 2: "we start with one pad
    from the group outline, then make cuts to serve each level").  A group
    whose record holds a LEVEL PIECE is one pad: a member object's own pad
    cell (``keys[i]``, plan ``polys[i]``, owner ``owners[i]``) lying
    mostly in one of its level pieces is part of the group's pad -- its
    largest root pad's key -- so the level is cut ONCE from that pad, one
    region and one height per level, never one per member ref."""
    if to_xy is None:
        return {}
    by_gid: dict[int, list[int]] = {}
    for i, g in enumerate(owners):
        if g is not None and getattr(recs.get(g), "pieces", ()):
            by_gid.setdefault(g, []).append(i)
    out: dict[str, str] = {}
    for g, ix in by_gid.items():
        if len(ix) < 2:
            continue
        plans = [_plan(p.rings, to_xy) for p in recs[g].pieces if p.kind == "level"]
        plans = [Q for Q in plans if Q.area >= min_m2]
        if not plans:
            continue
        main = max(ix, key=lambda i: (polys[i].area, keys[i]))
        for i in ix:
            if i != main and polys[i].area > 0.0 and max(
                    polys[i].intersection(Q).area for Q in plans) >= 0.5 * polys[i].area:
                out[keys[i]] = keys[main]
    return out
