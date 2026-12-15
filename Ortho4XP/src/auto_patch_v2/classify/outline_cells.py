"""THE OUTLINE ADDITIONS AT CLASSIFY (spec group-pads-respec-20261214 R2/R3,
14a "aprons and taxiways win under an outline").  The evidence mints each
group's outline beyond its roots K off the apt.dat airside
(``geom/outline_pads``); two airside faces exist only at classify, and an
addition yields to both here:

* :func:`kept_off` -- before the pad cells are laid, every airside cell
  standing (an OSM taxiway's width, a strip) grown by K;
* :func:`yield_to_gap_aprons` -- after the gap mint (which reads the
  additions as NOT standing, ``gap_mint.mint_gap_pieces(yields=)``), every
  gap piece the mint made an APRON grown by K; and a groundside gap piece
  is cut back off the additions by the mint's own stand-off (the pad wins
  a lot, 14b).

Nothing is absorbed after the fact (owner RULINGS 2026-12-15b (2)): a
road or lot is minted only on ground no pad holds; the roads left inside an
unpadded outline are a census (``tools/harness/roadsin.py``).

Roots are never cut: their cells are the OFF arm's by construction (R1)."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

from shapely.geometry import Polygon

from ..law import Law
from ..law.tables import is_value_role
from ..model.outline_pad import OUTLINE_PAD_KEY, cut_off, keep_off_cells, keep_off_m

__all__ = ["kept_off", "yield_to_gap_aprons", "is_addition_cell", "addition_refs",
           "ROAD_LOT_ROLES", "roads_in_pads", "roads_off_pads"]

#: the roles a road or a lot is minted as (RULINGS 2026-12-15b (2): only
#: outside pads)
ROAD_LOT_ROLES = ("service_road", "service_junction", "parking_lot")

def is_addition_cell(c: _t.Any) -> bool:
    """A pad cell laid from an outline addition."""
    return c.role == "building" and bool((c.evidence or {}).get(OUTLINE_PAD_KEY))


def addition_refs(cells: _t.Iterable[_t.Any]) -> frozenset:
    """The pad refs (base refs) of the outline additions' cells."""
    from ..model.planar import pad_base_ref
    return frozenset(pad_base_ref(c.ref) for c in cells if is_addition_cell(c))


def kept_off(pads: _t.Sequence[tuple], refs: _t.Collection[str], cells: _t.Sequence[_t.Any],
             law: Law, stats: dict, runways: _t.Sequence = ()) -> list:
    """``pads`` (the evidence's ``(ref, polygon)``) with each addition
    (``refs``) K off every airside value cell of ``cells`` and off the
    runway / taxi family's zone-2 GROUND (``ribbon_mint.ribbon_extent``:
    the bands ``planar/zones`` draws later, at their un-trimmed extent --
    the envelope the gap mint stands off for the same reason, airside is
    king; measured KATL: an addition 6 m under the ground beside a taxi
    strip carried the strip's end down 5.70 m)."""
    if not refs:
        return list(pads)
    from .ribbon_mint import ribbon_extent   # lazy: it imports roles
    from ..geom.parts import nonempty_polygon_parts
    air = [Polygon(c.ring, c.holes) for c in cells
           if c.side == "airside" and is_value_role(law, c.role) and c.role != "building"]
    air += nonempty_polygon_parts(ribbon_extent(cells, law, Polygon(), runways))
    got, stats["outline_pads_dropped_off_air"] = keep_off_cells(
        pads, refs, air, keep_off_m(law),
        float(law.tables.structures.building_pad.level_min_m2))
    return got


def _recut(cells: list, pick: _t.Callable[[_t.Any], bool], cutters: list, k_m: float,
           min_m2: float) -> tuple[list, int]:
    """``cells`` with each cell ``pick`` selects cut ``k_m`` off ``cutters``
    (``model/outline_pad.cut_off``); a second piece is ``ref#j``; returns
    ``(cells, cells dropped whole)``, ids positional."""
    from shapely.strtree import STRtree
    if not cutters or not any(pick(c) for c in cells):
        return cells, 0
    tree = STRtree(cutters)
    out: list = []
    dropped = 0
    for c in cells:
        if not pick(c):
            out.append(c)
            continue
        keep = cut_off(Polygon(c.ring, c.holes), tree, cutters, k_m, min_m2)
        dropped += 1 if not keep else 0
        out.extend(_dc.replace(c, ref=c.ref if j == 0 else f"{c.ref}#{j}",
                               ring=tuple(q.exterior.coords)[:-1],
                               holes=tuple(tuple(h.coords)[:-1] for h in q.interiors))
                   for j, q in enumerate(keep))
    return [_dc.replace(c, id=i) for i, c in enumerate(out)], dropped


def yield_to_gap_aprons(cells: list, law: Law, stand_m: float, min_m2: float,
                        stats: dict) -> list:
    """After the gap mint: each addition K off every gap APRON piece, then
    each groundside gap piece ``stand_m`` (the mint's own stand-off) off
    every addition; a gap piece under ``min_m2`` is dropped."""
    if not any(is_addition_cell(c) for c in cells):
        return cells
    aprons = [Polygon(c.ring, c.holes) for c in cells
              if c.role == "apron" and (c.evidence or {}).get("gap_apron")]
    cells, stats["outline_pads_dropped_off_gap_apron"] = _recut(
        cells, is_addition_cell, aprons, keep_off_m(law),
        float(law.tables.structures.building_pad.level_min_m2))
    adds = [Polygon(c.ring, c.holes) for c in cells if is_addition_cell(c)]
    cells, stats["gap_pieces_dropped_in_outline"] = _recut(
        cells, lambda c: c.role != "apron" and bool((c.evidence or {}).get("gap_piece")),
        adds, stand_m, min_m2)
    return cells


def roads_off_pads(cells: list, min_m2: float, tol_m2: float = 1.0) -> tuple[list, int]:
    """RULINGS 2026-12-15b (2) BY CONSTRUCTION: every road and lot cell
    standing on a pad by more than ``tol_m2`` (:func:`roads_in_pads`) cut
    off it -- the pad was decided first; a piece under ``min_m2`` goes, a
    second piece is ``ref#j``.  MEASURED (one-pad lane): OMDB 7 pack
    pavement lots (``dsf:pol``) 115.8 m2 and KATL 1.6 m2 on pads, which no
    road mint's own cut reaches.  Returns ``(cells, cells dropped whole)``."""
    on = {r for r, _a in roads_in_pads(cells, tol_m2, every=True)[2]}
    if not on:
        return cells, 0
    pads = [Polygon(c.ring, c.holes) for c in cells if c.role == "building"]
    pads = [p if p.is_valid else p.buffer(0.0) for p in pads]
    return _recut(cells, lambda c: c.role in ROAD_LOT_ROLES and str(c.ref) in on, pads,
                  0.0, min_m2)


def roads_in_pads(cells: _t.Sequence[_t.Any], tol_m2: float = 1.0, every: bool = False
                  ) -> tuple[int, float, list]:
    """RULINGS 2026-12-15b (2) BY CONSTRUCTION: ``(count, m2, sites)`` of
    the road and lot cells (:data:`ROAD_LOT_ROLES`) overlapping a pad cell
    (role ``building``) by more than ``tol_m2`` -- the classification's
    own check that no road or lot was minted on a pad (expected 0)."""
    from shapely.strtree import STRtree
    pads = [Polygon(c.ring, c.holes) for c in cells if c.role == "building"]
    if not pads:
        return 0, 0.0, []
    pads = [p if p.is_valid else p.buffer(0.0) for p in pads]
    tree = STRtree(pads)
    n, m2, sites = 0, 0.0, []
    for c in cells:
        if c.role not in ROAD_LOT_ROLES:
            continue
        P = Polygon(c.ring, c.holes)
        P = P if P.is_valid else P.buffer(0.0)
        a = sum(P.intersection(pads[int(j)]).area for j in tree.query(P, predicate="intersects"))
        if a > tol_m2:
            n += 1
            m2 += a
            sites.append((str(c.ref), round(a, 1)))
    return n, round(m2, 1), sorted(sites, key=lambda r: -r[1])[:None if every else 12]
