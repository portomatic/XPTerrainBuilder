"""THE PAD SLICED AT ITS GROUP'S UNDERSIDE LEVELS (owner RULINGS 2026-12-03e,
2026-12-04a (0)/(3), 12-04f, 12-04k (2); spec ``one-seat-b2b-20261204`` C3,
stage S1 of the staged B2b plan).

Owner 2026-12-04T15:29Z: "if we have the outline of the pad, we're simply
slicing it into several pads based on the underside we already read, and each
one is set at the flat elevation read from the underside map".

A SLICE IS AN ORDINARY LOWER LEVEL (``planar/low_level.LOW_KIND``, RULINGS
2026-10-19ai) of its ROOT pad: no new landing kind, registry or cutter.  Per
root pad (a pad key, ``#k`` surplus pieces with it; no landing, strip or
plane pad) of a group the one seat seats (``airport/group_routing.
seat_plan``: no routed group is sliced, seat before slice, 12-04a (0)):

1. its OWNER is the group with the most contact cells over the pad and its
   registered levels (``airport/underside_levels``); the slice's record
   carries that ``gid`` and ``constraints/group_pads`` honours it for the
   slice and its block (one owner derivation);
2. the owner's flat levels there (``underside_levels.flat_levels``) at or
   under ``-floor_split_m`` are its LOWER levels; a level above that is the
   root's own ground (no slice);
3. each lower level is cut with ``low_level.level_cut(grow=False,
   unit_min=LEVEL_MIN_M2, piece_min=LEVEL_MIN_M2)`` (a level's piece is
   kept from ~50 m2, 12-04a (3)) -- frontage closing, airside keep-off, the
   ``#strip`` riser -- minted ``<root>/p<k>`` and registered with
   ``source = "underside"``, ``y_lo`` its ``y`` less the root's own level
   (the block's level on the ground line, C1): block-relative, so the seat
   pins it at its block's level + ``y_lo``.

A SLICE STAYS IN ITS GROUP'S PAD (owner RULINGS 2026-12-15b: one pad per
group, roads only outside it; one-pad review 2026-12-15 row 33): a level is
read on the cells inside the pad and cut inside it.  A witnessed level
outside every pad is a LEVEL PIECE minted with the pad before any road
(``classify/level_pieces``); the slicer no longer reaches beyond the pad
for the group's free cells (the 12-04b/f reading, MEASURED KATL Terminal
F's decks at -8 and -11 m outside its layout pad, is the level pieces' now).

AN OUTLINE ADDITION STANDS AT ITS GROUP'S ROOT (spec ``group-pads-
architecture-review-20261215`` G3, the pit): an addition (``adds``,
``geom/outline_pads``) is cut at its owner's lower levels like a root, but
its own level is its group's root pad's (the level this cut reads on the
owner's root key with the most cells), else the group record's witnessed
root (``model/group_record.root_levels``), never the plurality of its own
cells: those are the group's lower floors where the addition takes the
footprint the root pad left (MEASURED KATL g124446: read on its own cells
the addition stood at -4 m, its -11 m pit 7 m under it; the control cut
the same pit 11 m under the root).  Every level more than the split under
that level is its pit.

THE READER IS THE ONLY LEVEL SOURCE (12-04k (2)/(3), stage S2): the old
lower-level sources are removed, so a level is read and cut wherever the
root's cells stand; a region a kept job registered on the block (a covered
cut, a ramp landing, an upper level) lies outside the root's own faces and
``level_cut`` keeps the slice a riser off it.

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

import numpy as np
from shapely.errors import GEOSException
from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

from ..geom.parts import nonempty_polygon_parts
from ..geom.valid_area import valid_area
from ..model.planar import STRIP_SUFFIX, plane_of, plane_ref
from ..model.planar import level_pad_ref as _root
from ..model.registries import Registries

from .sheet_cut import Sheets as _Sheets
from .sheet_cut import sheet_counts, sheet_register

__all__ = ["slice_pads"]
#: the least cells that read the root's own level (``group_pads.LEVEL_CELLS_MIN``,
#: the seat's own-level evidence)
ROOT_CELLS_MIN = 50
#: the least contact cells that give a pad an owner (``group_pads.OWN_CELLS_MIN``)
OWN_CELLS_MIN = 4


def _cells_over(polys: list, contacts: _t.Mapping[int, _t.Any]
                ) -> dict[int, dict[int, np.ndarray]]:
    """``poly index -> gid -> indices of the group's cells inside it``."""
    import shapely
    tree = STRtree(polys)
    out: dict[int, dict[int, np.ndarray]] = {}
    for gid, c in contacts.items():
        if not len(c.e):
            continue
        pi, ki = tree.query(shapely.points(c.e, c.n), predicate="within")
        order = np.argsort(ki, kind="stable")
        pi, ki = pi[order], ki[order]
        for k in np.unique(ki):
            out.setdefault(int(k), {})[gid] = pi[ki == k]
    return out


def _cell_area(c: _t.Any, ix: np.ndarray):
    """The plan of the cells ``ix``: squares on the coarsest step, their
    staircase simplified within one step (a diagonal edge is one edge,
    never a vertex per cell)."""
    import shapely
    s = float(np.max(c.step[ix]))
    keys = np.unique(np.column_stack([np.floor(c.e[ix] / s), np.floor(c.n[ix] / s)]), axis=0)
    boxes = shapely.box(keys[:, 0] * s, keys[:, 1] * s, (keys[:, 0] + 1) * s,
                        (keys[:, 1] + 1) * s)
    return valid_area(valid_area(shapely.coverage_union_all(boxes)).simplify(
        s, preserve_topology=True))


def _next_plane(key: str, refs: _t.Iterable[str]) -> int:
    """The first plane index past every ``<key>/p<k>`` already minted."""
    ks = [pl[1] for r in refs if (pl := plane_of(r)) is not None and pl[0] == key]
    return max([0, *ks]) + 1


def _root_level(c: _t.Any, ix: np.ndarray, H, storey: float,
                root: "float | None" = None) -> float:
    """The root's own level over its remaining block ``H``: the plurality
    floor of the owner's cells there on the ground line (as
    ``constraints/group_pads._level`` reads the block); ``root`` (an
    addition's record root) where it is given."""
    import shapely

    from ..airport.underside_levels import ground_line
    from ..geom.underside_map import _floor_plane
    inside = ix[shapely.contains_xy(H, c.e[ix], c.n[ix])] if len(ix) else ix
    if root is not None:
        return round(ground_line(root, storey), 3)
    if not len(inside):
        return 0.0
    return round(ground_line(round(_floor_plane(c.h[inside], 0.0), 3), storey), 3)


def _under_root(lows: list, c: _t.Any, ix: np.ndarray, P, split: float, storey: float,
                root: "float | None" = None) -> list:
    """The levels a slice under the root: more than ``split`` under the
    root's own level -- the plurality floor (on the ground line) of the
    owner's cells over ``P`` no lower level holds; with fewer than
    :data:`ROOT_CELLS_MIN` of those the largest lower level IS the root's;
    ``root`` (an addition's record root) where it is given."""
    import shapely

    from ..airport.underside_levels import ground_line
    from ..geom.underside_map import _floor_plane
    held = np.zeros(len(ix), dtype=bool)
    for lv in lows:
        held[lv.cells] = True
    rest = ix[~held]
    rest = rest[shapely.contains_xy(P, c.e[rest], c.n[rest])] if len(rest) else rest
    if root is not None:
        top = ground_line(root, storey)
    elif len(rest) >= ROOT_CELLS_MIN:
        top = ground_line(round(_floor_plane(c.h[rest], 0.0), 3), storey)
    else:
        top = max(lows, key=lambda lv: (lv.area_m2, lv.y)).y
    return [lv for lv in lows if lv.y < top - split]


class _Cut:
    """The cutting of one root pad at its lower levels (module doc, 3.):
    inside the root by ``low_level.level_cut``, beyond it by
    :func:`_beyond`; every region, the airside and the base regions read
    once for the whole pass (``ext`` the pieces cut beyond so far)."""

    def __init__(self, law, grid: float, airport, regs: list, tree, air: list, air_tree,
                 ground: list, ground_tree) -> None:
        from ..law.tables import design as design_law
        self.law, self.grid, self.airport = law, float(grid), airport
        self.regs, self.tree, self.air, self.air_tree = regs, tree, air, air_tree
        self.ground, self.ground_tree = ground, ground_tree
        self.pmin = float(law.tables.structures.building_pad.min_area_m2)
        self.near = float(design_law(law).pad_frontage_m)
        self.w = max(float(law.tables.emit.identity.min_distinct_spacing_m), 2.0 * self.grid)
        ws = getattr(airport, "wall_shade", None)
        self.shade = valid_area(ws) if ws is not None and not ws.is_empty else Polygon()
        self.ext: list = []

    def _near(self, G, own: set, pad: "_t.Any | None" = None) -> list:
        """The regions (not ``own``) and the base regions (less ``pad``) near ``G``."""
        out = [self.regs[int(j)].polygon for j in self.tree.query(G, predicate="intersects")
               if id(self.regs[int(j)]) not in own]
        if self.ground_tree is not None:
            out += [q for j in self.ground_tree.query(G, predicate="intersects")
                    for q in [valid_area(self.ground[int(j)].difference(pad)) if pad is not None
                              else self.ground[int(j)]] if not q.is_empty]
        return out + [q for q in self.ext if q.intersects(G)]

    def _air(self, G):
        if self.air_tree is None:
            return Polygon()
        return unary_union([self.air[int(j)] for j in self.air_tree.query(
            G, predicate="intersects")]) or Polygon()

    def root(self, key: str, regs: list, P, lows: list, area0: dict, refused: list,
             H0=None, prior: _t.Sequence = (), air_off: "float | None" = None
             ) -> tuple[_t.Any, list]:
        """``(H, [(level, L, S, E, SE)])``: the root ``P``'s block left and
        each lower level's slice inside it (``L`` / strip ``S``) and beyond
        it (``E`` / strip ``SE``), largest level first.  ``H0``: the block a
        cut before this one left (default ``P``), ``prior`` its pieces;
        ``air_off`` the airside keep-off (``low_level.level_cut``)."""
        from ..airport.underside_levels import LEVEL_MIN_M2
        from .low_level import level_cut
        own = {id(r) for r in regs}
        others = self._near(P.buffer(1.0), own, P)
        air = self._air(P.buffer(50.0))
        H, pieces, mine = (P if H0 is None else H0), list(prior), []
        for lv in sorted(lows, key=lambda lv: -lv.area_m2):
            L0 = area0[id(lv)]
            try:
                got = level_cut(H, L0, air, unary_union([*others, *pieces]), self.law,
                                self.grid, self.pmin, self.airport, grow=False,
                                unit_min=LEVEL_MIN_M2, piece_min=LEVEL_MIN_M2,
                                air_off=air_off)
                if got is not None:
                    H, L, S = got
                else:
                    L = S = Polygon()
                # one-pad review 2026-12-15 row 33 (RULINGS 2026-12-15b): a
                # slice takes no ground outside its group's pad -- a level
                # beyond it is a level piece minted with the pad
                # (``classify/level_pieces``), never a slice reaching out
                E = SE = Polygon()
            except GEOSException as exc:
                refused.append(f"{key} y {lv.y:+.2f} {lv.area_m2:g} m2: {exc}")
                continue
            if L.is_empty and E.is_empty:
                refused.append(f"{key} y {lv.y:+.2f} {lv.area_m2:g} m2: no level past the cut")
                continue
            pieces += [L, S, E, SE]
            self.ext += [g for g in (E, SE) if not g.is_empty]
            mine.append((lv, L, S, E, SE))
        return H, mine


def _root_pieces(R, H) -> tuple[list, int]:
    """``(pieces, crumbs)``: the pieces of the root region ``R`` the cut's
    high block ``H`` keeps, and how many it left to the ground:
    a crumb the cut leaves under a level's floor (``LEVEL_MIN_M2``) is no
    pad of its own -- it is the ground's, never the root's level welded to
    the road or ground the cut ran along (lg3bfix, HECA building5: 0.2 m2
    crumbs along a mapped road held it 9 m up at the root's datum).  A piece
    the root already had at that size stays."""
    from ..airport.underside_levels import LEVEL_MIN_M2
    had = [q for q in nonempty_polygon_parts(R) if q.area < LEVEL_MIN_M2]
    parts = nonempty_polygon_parts(valid_area(R.intersection(H)))
    kept = [q for q in parts if q.area >= LEVEL_MIN_M2
            or any(abs(q.area - o.area) <= 1e-6 * max(o.area, 1.0) and q.intersects(o)
                   for o in had)]
    return kept, len(parts) - len(kept)


def _ramps(ramps: list, c: _t.Any, y0: float, kw: _t.Mapping, shade: _t.Any) -> list:
    """The piece table's ramps cut with their lower levels
    (``piece_lows.split_sheets``: ``(plan, upper, lower)`` over the pad's
    level ``y0``) as graded levels ``(piece, L, S, E, SE)`` on the owner's
    plan cells ``c`` (``sheet_level.plan_cells``)."""
    import shapely

    from ..airport.sheet_level import ramp_piece
    out: list = []
    if c is None:
        return out
    for part, up, lo in ramps:
        ix = np.nonzero(shapely.contains_xy(part, c.e, c.n))[0]
        p = ramp_piece(c, ix, y0 + up, y0 + lo, kw, shade)
        if p is not None:
            out.append((p, part, Polygon(), Polygon(), Polygon()))
    return out


def slice_pads(out: list, air_polys: _t.Sequence, airport: _t.Any, law: _t.Any,
               grid: float, counts: dict, *, reg: Registries, seat: _t.Any,
               ground: _t.Sequence = (), adds: _t.Collection[str] = ()) -> list:
    """The pad regions ``out`` with every root pad cut at its owner's lower
    underside levels (module doc); each slice registered in
    ``reg.landings``.  ``ground``: the base regions' polygons -- a slice
    keeps a riser's width off them as off another pad, so the ground beside
    the pad keeps its own level and the riser stays inside the pad.
    ``adds``: the outline additions' pad refs (G3)."""
    from ..airport.airside_group_seat import storey_m
    from ..airport.underside_levels import (
        SOURCE,
        flat_levels,
        group_contacts,
        map_groups,
    )
    from ..airport.sheet_level import plan_cells, shade_cells, sheet_law
    from .low_level import LOW_KIND
    if seat is None or not getattr(airport, "undersides", None) or not out:
        return out
    by_map = map_groups(airport, seat.groups, seat.skip, seat.adapted)
    contacts = group_contacts(airport, by_map)
    if not contacts:
        return out
    lands = reg.landings
    roots: dict[str, list] = {}
    for r in out:
        k = _root(str(r.ref))
        if (k is not None and r.role == "building" and r.polygon is not None
                and k not in lands and plane_of(k) is None):
            roots.setdefault(k, []).append(r)
    if not roots:
        return out
    by_block: dict[str, list] = {}
    for r in out:
        rec = lands.get(str(r.ref).split("#", 1)[0])
        if rec is not None and r.polygon is not None:
            by_block.setdefault(str(_root(str(rec.get("block"))) or ""), []).append(r)
    keys = sorted(roots)
    full = [valid_area(unary_union([r.polygon for r in roots[k]]
                                   + [r.polygon for r in by_block.get(k, ())])) for k in keys]
    over = _cells_over(full, contacts)
    from ..model.group_record import root_levels
    rooty = root_levels(getattr(airport, "group_records", None) or ()) if adds else {}
    pl = law.tables.structures.placement
    split = float(pl.floor_split_m)
    slope = float(law.tables.emit.within_shape.pad_slope_max)
    storey = storey_m(law)
    air_tree = STRtree(list(air_polys)) if air_polys else None
    all_regs = [r for r in out if r.polygon is not None]
    all_tree = STRtree([r.polygon for r in all_regs])
    ground = [g for g in ground if g is not None and not g.is_empty]
    ground_tree = STRtree(ground) if ground else None
    owners = [None if not over.get(i) else
              (lambda g, ix: g if len(ix) >= OWN_CELLS_MIN else None)(
                  *max(over[i].items(), key=lambda kv: (len(kv[1]), -kv[0])))
              for i in range(len(keys))]
    # ONE PAD, CUT PER LEVEL (``piece_lows.level_members``): a member's own
    # pad cell lying in its group's level piece is the group pad's
    from ..airport.underside_levels import LEVEL_MIN_M2
    from .piece_lows import level_members
    recs = {int(r.gid): r for r in getattr(airport, "group_records", None) or ()}
    to_xy = (airport.frame.entry()
             if any(getattr(r, "pieces", ()) for r in recs.values()) else None)
    merged = level_members(keys, full, owners, recs, to_xy, LEVEL_MIN_M2)
    if merged:
        for k, m in merged.items():
            roots[m] += roots.pop(k)
            by_block.setdefault(m, []).extend(by_block.pop(k, []))
        counts["level_member_pads"] = counts.get("level_member_pads", 0) + len(merged)
        keys = sorted(roots)
        full = [valid_area(unary_union([r.polygon for r in roots[k]]
                                       + [r.polygon for r in by_block.get(k, ())]))
                for k in keys]
        over = _cells_over(full, contacts)
        owners = [None if not over.get(i) else
                  (lambda g, ix: g if len(ix) >= OWN_CELLS_MIN else None)(
                      *max(over[i].items(), key=lambda kv: (len(kv[1]), -kv[0])))
                  for i in range(len(keys))]
    cut = _Cut(law, float(grid), airport, all_regs, all_tree, list(air_polys), air_tree,
               ground, ground_tree)
    # graded levels only for a group holding a wall-enclosed pocket
    # (``sheet_cut.walled_gids``; HECA: a terminal's curb drive read as
    # its sloped ground lifted the roads beside it 5-9 m, lane lhecabis)
    from .sheet_cut import walled_gids
    _walled = walled_gids(airport, law)
    every = plan_cells(airport, by_map)
    plan = {g: c for g, c in every.items() if g in set(owners) and g in _walled}
    sheets = _Sheets(plan, full, [*(r.polygon for r in all_regs), *air_polys, *ground], owners,
                     sheet_law(law),
                     {g: s for g, s in shade_cells(airport, by_map).items() if g in plan})
    # the PIECE TABLE (``planar/piece_lows``): the owner record's levels,
    # what rides them and the ramps between them
    from .piece_lows import split_sheets, table_lows
    skw = sheet_law(law)
    shades = shade_cells(airport, by_map)
    done: dict[str, list] = {}
    made, refused, log = [], [], []
    pad_y: dict[int, tuple[int, float]] = {}       # gid -> (cells, root key's y0)
    for i, key in sorted(enumerate(keys), key=lambda t: (t[1] in adds, t[0])):
        gid = owners[i]
        if gid is None:
            continue
        c = contacts[gid]
        ix = np.unique(over[i][gid])
        lows = [lv for lv in flat_levels(c.take(ix), slope_max=slope, split_m=split, log=log)
                if lv.y <= -split + 1e-9]
        P = valid_area(unary_union([r.polygon for r in roots[key]]))
        alone = None if key not in adds else \
            pad_y[gid][1] if gid in pad_y else rooty.get(gid)    # G3: an addition
        lows = _under_root(lows, c, ix, P, split, storey, alone) if lows else []
        cx = c.take(ix)
        lows, area0 = table_lows(recs.get(gid), P, to_xy, lows, cx,
                                 _root_level(c, ix, P, storey, alone),
                                 lambda cells, cx=cx: _cell_area(cx, cells), split=split,
                                 storey=storey, min_m2=LEVEL_MIN_M2)
        H, mine = P, []
        if lows:
            H, mine = cut.root(key, roots[key], P, lows, area0, refused)
        mine, ramps = split_sheets(mine)
        y0 = _root_level(c, ix, H, storey, alone)
        if key not in adds and len(ix) > pad_y.get(gid, (-1, 0.0))[0]:
            pad_y[gid] = (len(ix), y0)
        H, graded = sheets.cut(cut, i, key, roots[key], P, H, mine, gid, y0, refused)
        graded = _ramps(ramps, every.get(gid), y0, skw, shades.get(gid)) + graded
        if not mine and not graded:
            continue
        made += mine
        k0 = _next_plane(key, [*lands, *(str(r.ref) for r in out)])
        tmpl = roots[key][0]
        regs = []
        for r in roots[key]:
            kept, crumbs = _root_pieces(r.polygon, H)
            regs += [_dc.replace(r, polygon=q) for q in kept]
            if crumbs:
                counts["low_level_root_crumbs"] = counts.get("low_level_root_crumbs", 0) + crumbs
        for n, (lv, L, S, E, SE) in enumerate(mine):
            ref = plane_ref(key, k0 + n)
            rel = getattr(lv, "rel", None)
            y_lo = round(lv.y - y0, 3) if rel is None else rel
            regs += [_dc.replace(tmpl, ref=ref, polygon=q) for g in (L, E)
                     for q in nonempty_polygon_parts(g)]
            regs += [_dc.replace(tmpl, ref=ref + STRIP_SUFFIX, polygon=q) for g in (S, SE)
                     for q in nonempty_polygon_parts(g)]
            lands[ref] = {"block": key, "y": y_lo, "deck": None, "kind": LOW_KIND,
                          "y_lo": y_lo, "y_hi": y_lo, "top_y": 0.0,
                          "area_m2": round(float(L.area + E.area), 1),
                          "beyond_m2": round(float(E.area), 1), "source": SOURCE,
                          "gid": int(gid), "y_level": lv.y, "y_root": y0,
                          "witness": SOURCE}
        regs += sheet_register(lands, graded, key, tmpl, k0 + len(mine), gid, y0,
                               float(law.tables.emit.cockpit.visual_m))
        done[key] = regs
    if not done and not refused:
        return out
    cut = {id(r): k for k in done for r in roots[k]}
    res: list = []
    for r in out:
        k = cut.get(id(r))
        if k is not None:
            if done[k] is not None:
                res.extend(done[k])
                done[k] = None
            continue
        res.append(r)
    counts["low_level_underside"] = sum(1 for v in lands.values() if v.get("source") == SOURCE)
    counts["low_level_underside_list"] = "; ".join(
        f"{k} on {v['block']} g{v['gid']} y {v['y_level']:+.2f} (y_lo {v['y_lo']:+.2f}) "
        f"{v['area_m2']:g} m2" + (f" ({v['beyond_m2']:g} beyond the pad)"
                                  if v.get("beyond_m2") else "")
        for k, v in sorted(lands.items()) if v.get("source") == SOURCE)
    counts["low_level_underside_refused"] = "; ".join(refused)
    counts.update(sheet_counts(lands))
    if log:
        counts["low_level_underside_many"] = len(log)
    return res
