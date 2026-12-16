"""THE RAMP LANDINGS OF A UNIT'S VIADUCT (owner RULINGS 2026-10-03e, #290).

"Whole viaduct at T3's level; grade the ground to the landings."  The
object stage seats a deck that belongs to a terminal unit — and every
piece of its viaduct — at the unit's level
(``airport/footprint_unit.seat_viaducts``).  Where the deck's ramps come
down to the ground the ground must come UP to them: each LANDING (the
deck's model footprint where its authored surface stands within
``BAND_M`` of its lowest ``y``) becomes a flat groundside pad face at
the block's datum + the deck's authored ``y`` there, inside a COLLAR the
1:3 bank grades the ground through (the platform collar's own rows,
``constraints/platform.platform_collar_rows``, keyed on the ``#collar``
ref spelling), and the level is held in STAGE 2 against the block's
datum column (``constraints/platform.landing_rows``) — a constant after
stage 1, so airside cannot move.

WHICH BLOCK: ONE DERIVATION.  The deck's unit is
``bridge_family.viaduct_units`` — the same function the object stage
asks (there with the §16g plan-wide seat as the unit key, here with the
held platform BLOCK a part's centre stands on): the plurality of the
parts of members sharing the deck's placement frame inside its model
footprint, where that block holds parts outside it too.  A deck no block
claims is free-standing and mints nothing.

THE GATE (spec §56 (10) R-L): a landing is minted only where its level
``y_land >= -BAND_M`` against its unit's pad — the band the law already
defines.  A foot lower than that is a PIER FOOTING under the ground, not a
ramp end (MEASURED: two bridge decks whose lowest authored y is -0.80 /
-2.34 dug the ground 1.7-1.9 m under a terminal and cost 27 relaxed hard
rows); it is counted ``landing_below_unit`` and nothing is minted.
The same band read upward (pads60, a deviation flagged for the spec
author): a deck whose lowest surface stands more than ``BAND_M`` ABOVE the
pad has no foot on it; counted ``landing_above_unit``, nothing minted.

THE PAD FILLS (owner RULINGS 2026-10-19ap, #712; Q33 2026-10-20, #1003;
``planar/pad_fill``): a level plate riding a block and a viaduct's ground
prints stand off the block at its zero, so the ground under them is a
landing too — minted after the deck landings (their refs unchanged), its
record's ``deck`` reading ``plate:<member>#<comp>`` / ``piers:<deck>``
and ``kind`` ``plate`` / ``piers`` (``deck`` for a ramp landing).  It
needs no deck; it never runs out (no ramp foot).

Called once, at the end of ``planar/platform.platform_split`` — after
every block is minted and registered in the held record (``Registries.held``)
and after the split's ref passes, so neither renames a landing.  The landing ref
``<unit>/landing<k>`` is not a block ref (``model.planar.block_of``)."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t
import weakref

from shapely.geometry import Polygon
from shapely.ops import unary_union

from ..geom.valid_area import minus
from ..model.planar import COLLAR_SUFFIX, STRIP_SUFFIX, pad_base_ref
from ..model.platform import LANDING_SEP
from ..model.registries import Registries

__all__ = ["BAND_M", "landing_regions", "landing_cut"]

#: the landing band: the deck surface within this of its lowest authored
#: ``y`` is a landing (the master's "y <= min + 0.5", lane viaduct290)
BAND_M = 0.5


def _parts(g) -> list[Polygon]:
    if g is None or g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    return [q for q in getattr(g, "geoms", ()) if isinstance(q, Polygon)
            and not q.is_empty]


#: issue #1706: ``id(partition) -> (weak reference, its prints)`` — one
#: build's prefix runs (the main map, the ribbon-free map, the last stage's
#: derives) read the SAME partition object, so its prints, and the memos
#: they carry (``deck_components``' pieces: 94 s of EDDF's 923 s planar
#: stage), are derived once per partition instead of once per run
_PRINTS: dict[int, tuple] = {}


def _prints(part) -> list:
    """The deck model footprints of the pack partition (``bridge_family.
    deck_prints`` over the partition, each deck parsed once), held for as
    long as the partition object lives (:data:`_PRINTS`)."""
    held = _PRINTS.get(id(part))
    if held is not None and held[0]() is part:
        return held[1]
    prints = _derive_prints(part)
    try:
        ref = weakref.ref(part, _forget)
    except TypeError:                         # not weakly referable: not held
        return prints
    _PRINTS[id(part)] = (ref, prints)
    return prints


def _forget(ref) -> None:
    """A held partition died: drop its prints (only its own entry)."""
    for k, held in list(_PRINTS.items()):
        if held[0] is ref:
            del _PRINTS[k]


def _derive_prints(part) -> list:
    from ..airport import bridge_family as _bf
    from ..airport.placement_cut import _LineCutter

    def _cutter(ui: int, _mi: int, m):
        u = part.units[ui]
        return _LineCutter(m, 0.0, 0, 0.0, 0.0, 0.0,
                           float(u.anchor[0]), float(u.anchor[1]))
    return _bf.deck_prints(part, _cutter)


def _free_pieces(g, taken, grid: float) -> list[Polygon]:
    """``g`` less what is ``taken``, simplified at half a cell, in pieces of
    at least one cell (and 1 m2) — a landing's platform pieces."""
    L = g.difference(taken)
    if grid > 0.0:
        s_ = L.simplify(0.5 * grid, preserve_topology=True)
        L = s_ if not s_.is_empty else L
    return [q for q in _parts(L) if q.area >= max(grid * grid, 1.0)]


def _to_road(f, held, airport, law, targets, collar_m: float, counts: dict, taken=None):
    """RULINGS 2026-10-20d R2 (``planar/fill_road``): the fill's extent, run
    to the road strips — and the lots between it and its road (RULINGS
    2026-10-27i) — within reach where its collar cannot bank down: the lens
    between the fill and the road, less what is ``taken``.  Returns
    ``(extent, level)``, ``level`` the fill's predicted level where it ran
    to a road, else ``None``."""
    reach = float(getattr(law.tables.structures.building_pad, "fill_road_reach_m", 0.0))
    datum = (held.get(f.block) or {}).get("datum_pred")
    if reach <= 0.0 or not targets or datum is None:
        return f.extent, None
    from .fill_road import cannot_bank, extend_to_roads
    slope = float(law.tables.emit.design.bank_slope)
    level = float(datum) + float(f.y)
    if not cannot_bank(f.extent, level, getattr(airport, "dem", None), collar_m, slope):
        return f.extent, None
    E = extend_to_roads(f.extent, targets, reach, taken)
    if E is None or E.area <= f.extent.area + 1.0:
        counts["pad_fill_no_road"] = counts.get("pad_fill_no_road", 0) + 1
        return f.extent, None
    counts["pad_fill_to_road"] = counts.get("pad_fill_to_road", 0) + 1
    counts["pad_fill_to_road_m2"] = round(
        counts.get("pad_fill_to_road_m2", 0.0) + E.area - f.extent.area, 1)
    return E, level


def _risers(Lu, level, roads, keep_out, airport, law, grid: float, counts: dict) -> list:
    """§2 (3) of spec ``fill-step-at-road-kerb-spec.md``: the fill's risers
    at the far kerb of the ``roads`` (and lots) its lens ``Lu`` reached
    (``planar/fill_riser``), less ``keep_out``."""
    from .fill_riser import fill_risers
    reach = float(law.tables.structures.building_pad.fill_road_reach_m)
    got = fill_risers(Lu, level, roads, keep_out, getattr(airport, "dem", None),
                      law, grid, reach)
    counts["fill_risers"] = counts.get("fill_risers", 0) + len(got)
    counts["fill_riser_m2"] = round(counts.get("fill_riser_m2", 0.0)
                                    + sum(r["polygon"].area for r in got), 1)
    return got


def _reached_part(target, Lu, law):
    """The part of a road or lot ``target`` that the fill lens ``Lu`` ran to
    and no collar may take: ``target`` within the fill's own road reach
    (``fill_road_reach_m``, the span its riser is read in) of the lens.  The
    rest of a large lot is no business of this fill: whole, a lot a fill
    touched at one end barred every landing and run-out collar along it
    (HECA ``dsf:pol10``, 67,581 m2: the run-out ``building5/landing4`` 500 m
    from the fill lost its side bank and the lot stood 5 m over the gap
    beside it, road ``-3979`` stepping 4.45 m, lane lheca3979)."""
    reach = float(law.tables.structures.building_pad.fill_road_reach_m)
    return target.intersection(Lu.buffer(reach, join_style=2))


def _cut_back(plats, f, law, blocks):
    """Round 3 D2: the ground within ``[design] bank_min_width_m`` of every
    EARLIER landing of ``f``'s block whose level differs from ``f``'s by
    more than ``[materiality] elevation_m`` — and of the BLOCK itself (its
    level is ``y = 0``) — so a fill never shares a vertex with a platform at
    another level (two hard level rows on one vertex; MEASURED HECA l1088:
    deck landings 2/3 shared vertices with the fill ``landing11``, the T3
    block fell 0.30 m; lane l1088c: with the landings cut back, 159 of the
    block's own rim vertices still stood at the fill's ``y = -0.30``)."""
    keep = float(law.tables.emit.design.bank_min_width_m)
    tol = float(law.tables.emit.materiality.elevation_m)
    near = [Lu for _r, _Ls, Lu, y, _k, bref, *_ in plats
            if bref == f.block and abs(float(y) - float(f.y)) > tol]
    if abs(float(f.y)) > tol:
        near += [q for ref, q in blocks if ref == f.block]
    if not near or keep <= 0.0:
        return Polygon()
    return unary_union(near).buffer(keep, join_style=2)


def _wet(airport, g, grow_m: float = 0.0):
    """THE WATER a fill or a collar never takes (issue #2036): the
    production frame's water witness (``dem.water_geometry``, the flat
    site's own cut) over ``g``'s box; ``None`` where there is none, or
    no reader (an authored ``DemSampler``, a test double).

    A FILL is ground raised under a plate's or a viaduct print's OUTLINE
    and a COLLAR is a bank around it: neither has an object standing on
    it, so neither may stand in the water (owner 2026-11-13: "no pad or
    flatten may stand in water where there's no object/building
    footprint on it").  MEASURED, SBRJ (-22.9171, -43.1634, the
    runway 02 end): the pack's wet-pavement shine ``Piso Molhado/
    sbrj_molhado_a.obj`` is a 0.23 m plate whose outline reads 772,171
    m2 against 386,086 m2 of faces; its fill ``building6/landing0`` and
    the collars stood 4.41 m over the bay on 17,879 m2 of water
    (4,192 landing + 13,687 collar), none of it under a face of the
    plate — the slabs with cliff walls the owner saw at both runway
    ends.  A deck's own landing is its ramp's footprint and keeps its
    ground."""
    fn = getattr(getattr(airport, "dem", None), "water_geometry", None)
    if not callable(fn) or g is None or g.is_empty:
        return None
    try:
        w = fn(g.buffer(grow_m).bounds if grow_m > 0.0 else g.bounds)
    except Exception:                           # pragma: no cover
        return None
    return None if w is None or w.is_empty else w


def _dry(held, airport, g, counts: dict, key: str, grow_m: float = 0.0):
    """``held`` with the water over ``g`` (its box grown by ``grow_m``)
    added (:func:`_wet`), the wet area ``g`` loses counted under ``key``."""
    w = _wet(airport, g, grow_m)
    if w is None:
        return held
    lost = minus(g, held).intersection(w).area
    if lost > 0.0:
        counts[key] = round(counts.get(key, 0.0) + lost, 1)
    return unary_union([held, w])


def _fills(part, to_xy, law, blocks, vias, collar_m: float) -> list:
    """The pad fills of ``planar/pad_fill`` over this mint's blocks and
    viaducts: prints within two bank widths are one fill."""
    from ..airport.slab_faces import witness_faces
    from ..law.tables import base_slab_law
    from .pad_fill import pier_fills, plate_fills
    lw = base_slab_law(law)
    return (plate_fills(part, to_xy, lw, witness_faces(lw), blocks)
            + pier_fills(vias, part, to_xy, blocks, BAND_M, 2.0 * collar_m))


def landing_regions(out: list, split_units: _t.Mapping[str, list],
                    air_polys: _t.Sequence[Polygon], airport, law,
                    grid: float, collar_m: float,
                    counts: dict, *, reg: Registries, strips: _t.Sequence = (),
                    lots: _t.Sequence = (), structures: _t.Sequence = ()) -> list:
    """The landing + collar regions to add to the pad regions ``out``
    (module docstring), registering each in ``reg.landings`` (and its
    run-outs in ``reg.landing_runouts``).  ``strips``: the ROAD STRIPS a
    fill that cannot bank down runs to (``planar/fill_road``); ``lots``:
    the lots it runs to as well, which keep lot law (RULINGS 2026-10-27i).
    Such a fill mints its RISERS at the far kerb (``planar/fill_riser``).
    ``structures``: the STRUCTURE faces (a tunnel ramp and its walls, a
    trench) -- never a landing's nor its collar's to take (#1938: a pinned
    ramp cuts the pad it stands in, and the collar of a landing on that pad
    spread into the hole, a 4 m island on the EGLL south ramp)."""
    held, landings, runouts = reg.held, reg.landings, reg.landing_runouts
    landings.clear()
    runouts.clear()
    part = getattr(airport, "partition", None)
    frame = getattr(airport, "frame", None)
    if part is None or frame is None or not held or collar_m <= 0.0:
        return []
    has_deck = any(getattr(m, "deck_kind", "") in ("flag", "signature")
                   for u in part.units for m in u.members)
    from shapely.geometry import Point
    from shapely.strtree import STRtree

    from ..airport import bridge_family as _bf
    from ..model.planar import block_ref
    to_xy = frame.entry()
    # the held BLOCKS in plan: a cut unit's block polygons, a one-block
    # held unit's own pad region(s)
    blocks: list[tuple[str, Polygon]] = []
    for unit, polys in sorted(split_units.items()):
        for k, q in enumerate(polys):
            if block_ref(unit, k) in held:
                blocks.append((block_ref(unit, k), q))
    for r in out:
        ref = str(r.ref)
        if (ref in held and held[ref].get("blocks", 1) == 1
                and ref not in split_units and r.polygon is not None):
            blocks.append((ref, r.polygon))
    if not blocks:
        return []
    tree = STRtree([q for _r, q in blocks])

    def _key(q) -> str:
        b = q.box
        x, y = to_xy(0.5 * (b[1] + b[3]), 0.5 * (b[0] + b[2]))
        pt = Point(x, y)
        for j in tree.query(pt, predicate="intersects"):
            return blocks[int(j)][0]
        return ""

    prints = _prints(part) if has_deck else []
    vias = _bf.viaduct_units(prints, part, _key, counts) if prints else {}
    added: list = []
    recs: list = []
    template = {str(r.ref): r for r in out}
    n_by_unit: dict[str, int] = {}
    # the landing reaches the deck's end edge: its footprint widened by the
    # object stage's own FOOT BAND (``[basin] contact_band_m``) so the
    # ramp's end vertices stand ON the pad, never on its collar's first
    # metre (MEASURED, HECA replay: three end vertices 0.11-0.23 m off the
    # snapped landing read the collar 1.5-5.2 m low)
    reach = float(law.tables.structures.basin.contact_band_m)
    for key, (bref, voters, _fr, p) in sorted(vias.items()):
        pieces = []
        for ring, y in _bf.landing_pieces(p, BAND_M):
            q = Polygon([to_xy(lo, la) for la, lo in ring])
            if not q.is_valid:
                q = q.buffer(0)
            if not q.is_empty and q.area > 0.0:
                pieces.append((q, y))
        if not pieces:
            continue
        unit = str(held[bref].get("unit", bref))
        tmpl = template.get(bref) or next(
            (r for r in out if str(r.ref).startswith(bref)), None)
        if tmpl is None:
            continue
        recs.append((key, bref, voters, unit, tmpl, pieces))
    # PASS 1: every landing PLATFORM, before any collar — a landing's bank
    # may never take another landing's footprint (MEASURED, HECA replay:
    # one east landing lost whole to its neighbour's collar)
    # the AIRSIDE and a bank's minimum width around it are never the
    # landing's to take (a welded rim is a stage-1 contact; MEASURED, HECA
    # replay, matched no-landing control: cutting 8 welded vertices off
    # moved stage 1 — taxi 294 nodes <= 0.08 m, apron 46 <= 0.10 m)
    _keep = float(law.tables.emit.design.bank_min_width_m)
    air_u = unary_union(list(air_polys))
    # A LANDING NEVER FILLS A MAPPED CUTTING (#1179 at its second mint,
    # #1333): a plate over the corridor #1183 cut out of its pad filled it
    # back up (MEASURED LFLL: 16 fills at 239.3-239.8 m over the 229.5 m TGV
    # trench under the station), so the corridor is taken like a pad
    from ..classify.pad_cut_corridor import cutting_corridors
    _cut = cutting_corridors(airport, law)
    # #2120 R2 (master ruling): NO PAD OF ANY KIND on a retaining wall's
    # footprint, a sunken ramp, a mouth or a deck stack -- the one shade
    # every pad reader takes (``geom.cluster_outline.pad_shade_extra``)
    from ..geom.cluster_outline import pad_shade_extra
    _shade = pad_shade_extra(airport)
    # lane ``lk1fix``: NOR THE GROUND OF A CLUSTER K1 READS AS LYING UNDER
    # ITS GRADE (a road bed, a fake trench) — it mints no pad, and a landing
    # over it lifts the tunnel ramp inside it to the deck's foot (MEASURED
    # KJFK: a refused fake trench's ground took a landing at +3.76 that
    # pulled the ramp's end 5.08 m out of the trench)
    from ..geom.sunk_cluster import sunk_ground
    from ..law.tables import pad_admission
    _sunk = sunk_ground(getattr(airport, "clusters", ()) or (), to_xy,
                        pad_admission(law),
                        float(law.tables.structures.placement.footprint_touch_m))
    base_hard = unary_union([r.polygon for r in out if r.polygon is not None]
                            + [air_u.buffer(_keep) if _keep > 0.0 else air_u]
                            + ([_cut] if _cut is not None else [])
                            + ([_shade] if _shade is not None else [])
                            + _sunk
                            + [q for q in structures if q is not None and not q.is_empty])
    taken = base_hard
    plats: list = []
    for key, bref, voters, unit, tmpl, pieces in recs:
        for comp in _parts(unary_union([q for q, _y in pieces])
                           .buffer(reach, join_style=2)):
            # the level: the deck's FOOT here — the lowest authored y of
            # the pieces in it (the ramp's end lip meets the ground at 0;
            # the rest of the band stands <= ``BAND_M`` over its pad)
            ys = [y for q, y in pieces if q.intersects(comp)]
            if not ys:
                continue
            y_land = min(ys)
            if y_land < -BAND_M:
                # spec §56 (10) R-L: a foot more than the band BELOW its
                # unit's pad is a pier footing under the ground, not a ramp
                # end — a descent is the structure pass's (§39 / §47),
                # never a landing; nothing is minted
                counts["landing_below_unit"] = \
                    counts.get("landing_below_unit", 0) + 1
                continue
            if y_land > BAND_M:
                # pads60 (DEVIATION from §56 (10) R-L, for the spec author):
                # a deck whose LOWEST surface stands more than the band
                # ABOVE its unit's pad never comes down to it — an elevated
                # road end that joins another object, not a ramp foot.  The
                # ground is not graded UP a storey to it (MEASURED: a
                # terminal road deck at y +10.75 / +10.94 m asked the
                # ground for 14.7 m on a 3.96 m pad; the solve relaxed 30
                # hard rows, ten of them 9-10 m).  Counted, nothing minted.
                counts["landing_above_unit"] = \
                    counts.get("landing_above_unit", 0) + 1
                continue
            Ls = _free_pieces(comp, taken, grid)
            if not Ls:
                counts["landing_taken"] = counts.get("landing_taken", 0) + 1
                continue
            k = n_by_unit.get(unit, 0)
            n_by_unit[unit] = k + 1
            Lu = unary_union(Ls)
            taken = unary_union([taken, Lu])
            plats.append((f"{unit}{LANDING_SEP}{k}", Ls, Lu, y_land, key,
                          bref, voters, unit, tmpl))
    # PASS 1a (owner RULINGS 2026-10-19ap #712, Q33 #1003): THE PAD FILLS —
    # a plate riding a block and a viaduct's ground prints, off the block,
    # are landings at the block's datum + their y (``planar/pad_fill``)
    n_deck = len(plats)
    kinds: dict[str, str] = {}
    risers: dict[str, list] = {}
    strip_polys = [r.polygon for r in strips if getattr(r, "polygon", None) is not None]
    targets = strip_polys + [r.polygon for r in lots if getattr(r, "polygon", None) is not None]
    reached: list = []          # the roads and lots a fill ran to: no collar over them
    for f in _fills(part, to_xy, law, blocks, vias, collar_m):
        if not -BAND_M <= f.y <= BAND_M:
            counts["pad_fill_out_of_band"] = counts.get("pad_fill_out_of_band", 0) + 1
            continue
        tmpl = template.get(f.block) or next(
            (r for r in out if str(r.ref).startswith(f.block)), None)
        held_f = unary_union([taken, _cut_back(plats, f, law, blocks)])
        held_f = _dry(held_f, airport, f.extent, counts, "pad_fill_water_m2",
                      float(getattr(law.tables.structures.building_pad,
                                    "fill_road_reach_m", 0.0)))
        E, level = _to_road(f, held, airport, law, targets, collar_m, counts, held_f)
        Ls = _free_pieces(E, held_f, grid)
        if tmpl is None or not Ls:
            counts["pad_fill_taken"] = counts.get("pad_fill_taken", 0) + 1
            continue
        unit = str(held[f.block].get("unit", f.block))
        k = n_by_unit.get(unit, 0)
        n_by_unit[unit] = k + 1
        Lu = unary_union(Ls)
        taken = unary_union([taken, Lu])
        ref = f"{unit}{LANDING_SEP}{k}"
        kinds[ref] = f.kind
        if level is not None:
            # the riser stands off every road strip and the roads and lots
            # this fill reached; a lot beyond the far kerb is cut under it
            # (``landing_cut``)
            mine = [t for t in targets if t.distance(Lu) <= grid]
            reached.extend(_reached_part(t, Lu, law) for t in mine)
            got = _risers(Lu, level, mine, unary_union([taken, *mine, *strip_polys]),
                          airport, law, grid, counts)
            if got:
                risers[ref] = got
                taken = unary_union([taken, *(r["polygon"] for r in got)])
        plats.append((ref, Ls, Lu, f.y, f"{f.kind}:{f.source}", f.block,
                      f.voters, unit, tmpl))
    if not plats:
        counts["landings"] = 0
        return []
    # PASS 1b (#711, RULINGS 2026-10-14c (5) at a landing): every ramp
    # foot's RUN-OUT ahead of its landing, before any collar — the collar
    # banks the strip's sides, never its course (``planar/landing_runout``)
    from .landing_runout import landing_runouts, lip_carriageways
    runouts.update(landing_runouts(plats[:n_deck], held, airport, law, taken,
                                           reach + grid, grid, counts))
    for rec in runouts.values():
        taken = unary_union([taken, *rec["polys"]])
    # PASS 2: the collars, over what no platform, pad or airside holds — nor
    # a ROAD STRIP (round 3 D2): no collar goes over or along the road; the
    # kerb is the fill's edge (MEASURED HECA l1088: collars minted over the
    # strip, plane_gradient 5.76 m at ``building5/landing9#collar``) — nor
    # the carriageway AHEAD of a ramp foot's lip of a mapped road that
    # leaves it (RULINGS 2026-10-14i: that road is the run-out; MEASURED
    # HECA, lrampsarch probeA: with the strip alone gone the landing's bank
    # took -1149 / -3963 and the road fell 10 m over 15-18 m of it)
    lips = lip_carriageways(plats[:n_deck], airport, law, reach + grid, collar_m)
    counts["landing_lip_road_m2"] = round(unary_union(lips).area, 1) if lips else 0.0
    held_c = unary_union([taken, *(r.polygon for r in strips
                                   if getattr(r, "polygon", None) is not None), *reached,
                          *lips])
    tmpls: dict[str, _t.Any] = {}
    for ref, Ls, Lu, y_land, key, bref, voters, _unit, tmpl in plats:
        C = Lu.buffer(collar_m, join_style=2)
        C = minus(C, _dry(held_c, airport, C, counts, "collar_water_m2"))
        cparts = [q for q in _parts(C) if q.area >= max(grid * grid, 1.0)]
        held_c = unary_union([held_c, *cparts])
        tmpls[ref] = tmpl
        added.extend(_dc.replace(tmpl, ref=ref, polygon=q) for q in Ls)
        added.extend(_dc.replace(tmpl, ref=ref + COLLAR_SUFFIX, polygon=q)
                     for q in cparts)
        added.extend(_dc.replace(tmpl, ref=ref + STRIP_SUFFIX, polygon=r["polygon"])
                     for r in risers.get(ref, ()))
        landings[ref] = {"block": bref, "y": round(y_land, 4), "deck": key,
                         "voters": voters, "area_m2": round(Lu.area, 1),
                         "collar_m2": round(sum(q.area for q in cparts), 1),
                         "kind": kinds.get(ref, "deck")}
        if ref in risers:
            # §2 (4): the declared step's geometry, read into one
            # ``road_terrace['wall']`` record per riser (``airport/riser_wall``)
            landings[ref]["risers"] = [
                {"ring": [tuple(c) for c in r["polygon"].exterior.coords],
                 "upper": [[tuple(c) for c in ln.coords] for ln in
                           getattr(r["upper"], "geoms", [r["upper"]])],
                 "height_m": r["height_m"]} for r in risers[ref]]
    # PASS 3 (#711): the RUN-OUT's own 1:3 bank along its SIDES (flat caps:
    # its end meets what lies ahead), ``runout:<landing>#collar`` — NOT the
    # landing's collar: the object stage seats a body over a landing's
    # collar at the landing's level (``placement_read._banks_as_platform``),
    # and a bank of a ref with no pad face is no pad there (MEASURED, HECA:
    # named as the landing's, Hangar_Tower bodies 60 m down the strip were
    # seated on the landing at 101.78 m, +10.91 m)
    for rref, rec in sorted(runouts.items()):
        band = rec["axis"].buffer(0.5 * rec["width_m"] + collar_m, cap_style=2, join_style=2)
        cparts = [q for q in _parts(minus(band, held_c)) if q.area >= max(grid * grid, 1.0)]
        held_c = unary_union([held_c, *cparts])
        tmpl = tmpls[rec["landing"]]
        added.extend(_dc.replace(tmpl, ref=rref + COLLAR_SUFFIX, polygon=q) for q in cparts)
        rec["bank_m2"] = round(sum(q.area for q in cparts), 1)
    counts["landings"] = len(landings)
    if landings:
        counts["landing_list"] = "; ".join(
            f"{r} on {v['block']} y {v['y']:+.2f} {v['area_m2']:g} m2"
            for r, v in sorted(landings.items()))
    return added


#: the groundside roles a landing (and its collar) is cut out of: the LOT
#: a ramp lands on.  A ROAD is never cut — since the road terrace (RULINGS
#: 2026-10-03b) a road bordering airside is a stage-1 participant, and
#: cutting one moved stage 1 (MEASURED, HECA replay vs the matched
#: no-landing control: taxi 294 nodes <= 0.08 m, apron 46 <= 0.10 m with
#: ``service_road`` / ``groundside_pavement`` cut); a road meeting the
#: landing keeps its face and follows by its own frontage rule.
LOT_ROLES = frozenset({"parking_lot"})


def landing_cut(base_regions: list, pad_regions: _t.Sequence, law,
                counts: "dict | None" = None, *, reg: Registries) -> list:
    """The GROUNDSIDE base regions with every landing — its platform AND
    its collar — cut out (owner RULINGS 2026-10-03e: the ground is graded
    up to the landing).  A ramp lands on a lot or a road, and a groundside
    face is senior to a pad at the face claim, so without the cut the lot
    keeps the landing (MEASURED, HECA capture at f9aa1d5d: ``landing0``
    216.7 m2 and ``landing1`` 20.4 m2 wholly ``parking_lot|dsf:pol10``);
    with the platform alone cut, the lot's own hard rows around a 3-6 m
    step made the landing's level rows infeasible and the §5a relaxation
    dropped them (the two landings on ``dsf:pol10`` solved at 96.3 m, not
    99.2).  The collar is the 1:3 bank between them, so it is the lot's
    no longer; the lot meets the bank's toe.  Airside regions are never
    cut (the landing was minted outside them).  ``reg``: the arrangement's
    registries (its ``landings`` and ``landing_runouts`` are read)."""
    landings, runouts = reg.landings, reg.landing_runouts
    if not landings and not runouts:
        return base_regions
    from ..law.tables import role_side
    from .fill_road import road_strips
    strips = unary_union([q for rec in runouts.values() for q in rec["polys"]])
    L = unary_union([r.polygon for r in pad_regions
                     if (pad_base_ref(r.ref) in landings
                         or pad_base_ref(r.ref) in runouts)
                     and r.polygon is not None] + [strips])
    if L.is_empty:
        return base_regions
    # RULINGS 2026-10-20d R1 (``planar/fill_road``, census row 5): a ROAD
    # STRIP a viaduct lands on is cut under its DECK landings and their
    # banks — the landing stands on the road, which meets it at its edge and
    # carries the descent itself (§37 (6)); a run-out
    # yields to it as to any road (``_runout_regions``), and a plate / piers
    # fill runs TO it and stops at its kerb
    deck = {ref for ref, rec in landings.items() if rec.get("kind", "deck") == "deck"}
    L_road = unary_union([r.polygon for r in pad_regions
                          if pad_base_ref(r.ref) in deck and r.polygon is not None])
    air = [r.polygon for r in base_regions if r.polygon is not None
           and role_side(law, r.role) == "airside"]
    road_ids = {id(r) for r in road_strips(base_regions, air, law)}
    out: list = []
    n = 0
    for r in base_regions:
        P = r.polygon
        cut = L_road if id(r) in road_ids else L
        if (P is None or P.is_empty or not P.intersects(cut)
                or role_side(law, r.role) != "groundside"
                or (r.role not in LOT_ROLES and id(r) not in road_ids)):
            out.append(r)
            continue
        n += 1
        for q in _parts(P.difference(cut)):
            out.append(_dc.replace(r, polygon=q))
    if counts is not None:
        counts["landing_cut_regions"] = n
    return out + _runout_regions(out, law, counts, runouts)


def _runout_regions(base: list, law, counts: "dict | None",
                    runouts: _t.Mapping[str, dict]) -> list:
    """THE RUN-OUT STRIPS as base regions (#711, ``planar/landing_runout``):
    a ``service_road`` region per strip, less every base region left
    standing after the lot cut — a road, the airside, a zone keeps its
    ground and the strip yields to it."""
    if not runouts or not base:
        return []
    from ..law.tables import role_side
    from ..model.planar import is_late_ref
    from .overlay import Region
    # the LATE cells (ribbons, gap pieces) join the finished map in pass C
    # and claim their own footprint there: the strip never reads them, so
    # the base map and the last stage's map mint the one strip
    standing = unary_union([r.polygon for r in base if r.polygon is not None
                            and not is_late_ref(r.ref)])
    side = role_side(law, "service_road")
    got: list = []
    for ref, rec in sorted(runouts.items()):
        for q in rec["polys"]:
            for p in _parts(q.difference(standing)):
                if p.area >= 1.0:
                    got.append(Region("service_road", ref, p, None, None, side, "cell"))
    if counts is not None:
        counts["landing_runout_regions"] = len(got)
    return got
