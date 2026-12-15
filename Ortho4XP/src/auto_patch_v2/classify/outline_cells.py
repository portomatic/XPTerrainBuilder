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

After every road, lot and gap piece is minted, :func:`absorb_leftovers`
(spec ``group-pads-architecture-review-20261215`` G5): a groundside road,
lot or gap cell standing more than half inside a PADDED outline (a building
group with an addition) is that group's pad -- ``<addition ref>#<k>``, one
pad key with its addition, so it rides its level -- unless most of what lies
inside stands in a class the mint leaves on purpose, which is LISTED by
class with its area and kept: the airside keep-off band (``band``), the gap
to another group's pad (``between``), an apron-origin piece (``apron``: a
page past its road, an apron no aircraft reaches), the ground every pad
reader leaves out (``shade``: decks, sunken ramps, mouths, walls).  A cell
inside an excepted group's outline is listed ``excepted``; one that would
make the leftovers a group's addition absorbs outweigh :data:`HOST_SHARE` of
the addition itself is listed ``over_host``.  A ROAD OR A LOT KEEPS ITS
GRADE: a road cell is listed ``road`` and a lot cell ``lot``, never
absorbed -- each is graded in the one groundside network (owner
2026-12-12; the LGAV lot ruling 2026-12-15: pads on the buildings, then
the lot graded); a pavement piece over the least pad area
(``[building_pad] min_area_m2``) is ground of its own, listed
``through``.  MEASURED LGAV g4576 (an outline 2 km across): 64 road cells,
63,383 m2 absorbed flat held LGAV's stage 1 past 15 min against 31 s; the
36 under 250 m2 alone, spread over the same 2 km, still held it past 15
min, in the one-sided QP's pin-yield rounds. (the census reads a pad as its
cluster's by the share of its area the cluster minted,
``constraints/cluster_pad._face_map``: absorbed past it, the addition would
lose its group).

Roots are never cut: their cells are the OFF arm's by construction (R1)."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

from shapely.geometry import Polygon

from ..law import Law
from ..law.tables import is_value_role
from ..model.outline_pad import OUTLINE_PAD_KEY, cut_off, keep_off_cells, keep_off_m

__all__ = ["kept_off", "yield_to_gap_aprons", "is_addition_cell", "absorb_leftovers",
           "addition_refs",
           "LEFTOVER_ROLES", "LISTED"]

#: the groundside cells :func:`absorb_leftovers` reads (roads and lots; a
#: gap piece is one of them)
LEFTOVER_ROLES = ("service_road", "service_junction", "parking_lot", "groundside_pavement")
#: the classes a leftover inside a padded outline is LISTED by (module doc)
LISTED = ("band", "between", "apron", "shade", "excepted", "over_host", "through", "road",
          "lot")
#: the leftover roles that keep their grade, listed by these classes
_KEEPS = {"service_road": "road", "service_junction": "road", "parking_lot": "lot"}
#: the most an addition's absorbed leftovers may weigh against the addition
#: (under the census's half share, ``cluster_pad._OWN_FACE_SHARE``)
HOST_SHARE = 0.8
#: the evidence a groundside cell of apron origin carries (``classify/
#: open_default.ROAD_BEYOND_KEY``, ``reachability``'s judged passage)
_APRON_KEYS = ("road_beyond_page", "unreachable_by_aircraft_half_width_m")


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


def _outlines(airport: _t.Any) -> list[tuple[_t.Any, Polygon]]:
    """``[(GroupOutline, its polygon in the frame)]`` of the view groups."""
    from ..geom.outline_pads import outline_polygon
    from ..model.outline_pad import group_outlines
    to_xy = airport.frame.entry()
    got = [(g, outline_polygon(g.rings, to_xy)) for g in group_outlines(airport)]
    return [(g, q) for g, q in got if q is not None and not q.is_empty]


def _most(tree: _t.Any, polys: _t.Sequence[Polygon], p: Polygon) -> tuple["int | None", float]:
    """``(index, area)`` of the polygon of ``polys`` holding most of ``p``."""
    best: tuple["int | None", float] = (None, 0.0)
    for j in tree.query(p, predicate="intersects"):
        a = polys[int(j)].intersection(p).area
        if a > best[1]:
            best = (int(j), a)
    return best


def _near(tree: _t.Any, polys: _t.Sequence[Polygon], p: Polygon, d: float) -> list[Polygon]:
    return [polys[int(j)] for j in tree.query(p, predicate="dwithin", distance=d)]


def _why(inside: Polygon, c: _t.Any, air, k_m: float, others, apart: float, shade
         ) -> "str | None":
    """The class (module doc) most of ``inside`` stands in, ``None``: none."""
    from shapely.ops import unary_union
    if any((c.evidence or {}).get(k) for k in _APRON_KEYS):
        return "apron"
    half = 0.5 * inside.area
    for why, geoms, grow in (("band", air, k_m), ("between", others, apart),
                             ("shade", shade, 0.0)):
        if geoms:
            u = unary_union([g.buffer(grow, join_style="mitre", mitre_limit=2.0) if grow
                             else g for g in geoms])
            if inside.intersection(u).area >= half:
                return why
    return None


def absorb_leftovers(cells: list, airport: _t.Any, law: Law, stats: dict,
                     shade: _t.Any = None) -> list:
    """G5 (module doc): ``cells`` with every leftover road, lot or gap cell
    inside a padded outline absorbed into its group's pad, the rest listed
    in ``stats["outline_leftovers"]`` (``{class: [count, m2]}``, ``absorbed``
    with them) and ``stats["outline_leftover_sites"]``.  ``shade``: the
    pad-shade ground (a geometry or ``None``)."""
    from shapely.strtree import STRtree

    from ..geom.parts import nonempty_polygon_parts
    from ..model.outline_pad import apart_m
    from ..model.planar import pad_base_ref
    if not any(is_addition_cell(c) for c in cells):
        return cells
    outs = _outlines(airport)
    if not outs:
        return cells
    opolys = [q for _g, q in outs]
    otree = STRtree(opolys)
    host: dict[int, str] = {}
    room: dict[str, float] = {}
    pads: list[tuple[Polygon, "int | None"]] = []
    for c in cells:
        if c.role != "building":
            continue
        P = Polygon(c.ring, c.holes)
        j, a = _most(otree, opolys, P)
        g = j if j is not None and a > 0.5 * P.area else None
        pads.append((P, g))
        if g is not None and is_addition_cell(c):
            host.setdefault(g, pad_base_ref(c.ref))
            room[pad_base_ref(c.ref)] = room.get(pad_base_ref(c.ref), 0.0) + HOST_SHARE * P.area
    air = [Polygon(c.ring, c.holes) for c in cells
           if c.side == "airside" and c.role != "building" and is_value_role(law, c.role)]
    atree = STRtree(air) if air else None
    ptree = STRtree([q for q, _g in pads])
    shades = nonempty_polygon_parts(shade) if shade is not None and not shade.is_empty else []
    stree = STRtree(shades) if shades else None
    k_m, apart = keep_off_m(law), apart_m(law)
    big = float(law.tables.structures.building_pad.min_area_m2)
    seq: dict[str, int] = {}
    for c in cells:
        if c.role == "building":
            b, _s, t = str(c.ref).partition("#")
            if t.isdigit():
                seq[b] = max(seq.get(b, 0), int(t))
    got = {k: [0, 0.0] for k in ("absorbed", *LISTED)}
    sites: list = []
    out: list = []
    for c in cells:
        if c.side != "groundside" or c.role not in LEFTOVER_ROLES:
            out.append(c)
            continue
        P = Polygon(c.ring, c.holes)
        j, a = _most(otree, opolys, P)
        if j is None or a <= 0.5 * P.area or (j not in host and not outs[j][0].excepted):
            out.append(c)
            continue
        inside = P.intersection(opolys[j])
        why = "excepted" if outs[j][0].excepted else _why(
            inside, c, _near(atree, air, inside, k_m) if atree is not None else [], k_m,
            [q for q, g in (pads[int(i)] for i in ptree.query(inside, predicate="dwithin",
                                                               distance=apart)) if g != j],
            apart, _near(stree, shades, inside, 0.0) if stree is not None else [])
        if why is None:
            why = _KEEPS.get(c.role, "through" if P.area > big else None)
        if why is None and j in host and room[host[j]] < P.area:
            why = "over_host"
        if why is not None:
            got[why][0] += 1
            got[why][1] += a
            sites.append((why, outs[j][0].gid, str(c.ref), round(a, 1)))
            out.append(c)
            continue
        seq[host[j]] = seq.get(host[j], 0) + 1
        room[host[j]] -= P.area
        got["absorbed"][0] += 1
        got["absorbed"][1] += a
        sites.append(("absorbed", outs[j][0].gid, str(c.ref), round(a, 1)))
        out.append(_dc.replace(c, role="building", ref=f"{host[j]}#{seq[host[j]]}",
                               kind="building",
                               evidence={OUTLINE_PAD_KEY: 1.0, "absorbed_from": str(c.ref)}))
    stats["outline_leftovers"] = {k: [n, round(m, 1)] for k, (n, m) in got.items()}
    stats["outline_leftover_sites"] = sorted(sites, key=lambda r: -r[3])[:40]
    print("  [pads] outline leftovers (G5, count / m2 by class): " + ", ".join(
        f"{k} {n} / {m:,.0f}" for k, (n, m) in stats["outline_leftovers"].items())
        + "; largest " + "; ".join(f"{w} g{g} {r} {m:,.0f}"
                                   for w, g, r, m in stats["outline_leftover_sites"][:12]))
    return [_dc.replace(c, id=i) for i, c in enumerate(out)]
