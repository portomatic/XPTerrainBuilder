"""THE OUTLINE ADDITIONS' ARM AND THEIR READING (spec
``group-pads-respec-20261214`` §2 R2-R8; owner RULINGS 2026-12-13b,
2026-12-14a/b).

``[outline_groups] pad_outline`` (R7, an experiment knob removed once
adjudicated) arms ``geom/outline_pads``: what a group's outline holds
beyond every root pad becomes extra pad pieces of the same cluster.  This
module builds the one :class:`~auto_patch_v2.geom.outline_pads.OutlineArm`
both readers hand ``geom.cluster_outlines`` -- the mint
(``classify/evidence.cluster_pad_pieces``) and the census
(``constraints/cluster_pad._face_map``, whose pad -> cluster reading is the
pads' ownership, ``constraints/group_pads``) -- so the two cut one
population:

* the keep-off K = ``[design] pad_frontage_m`` + ``[building_pad]
  frontage_near_miss_m`` around the airside it is handed (R3; no new
  number);
* the welded decks' raw shades (``aloft``: the group's own decks keep
  their ground, 14a (1));
* ``[building_pad] level_min_m2`` (the least piece);
* the clusters of the EXCEPTED groups (B4, ``model.group_record``).

:data:`OUTLINE_PAD_KEY` marks an addition's pad cell (``classify/roles``):
a road touching it is never hillside-held (B2, the 10-13a (3) form), and
:func:`fronting` counts the additions the block planner held (R8: 0)."""
from __future__ import annotations

import typing as _t
from collections import Counter

__all__ = ["OUTLINE_PAD_KEY", "armed", "outline_arm", "excepted_clusters", "fronting",
           "keep_off_cells", "cut_off", "keep_off_m", "apart_m"]

#: the cell evidence key of an outline addition's pad cell
OUTLINE_PAD_KEY = "outline_pad"


def armed(law: _t.Any) -> bool:
    """Is ``[outline_groups] pad_outline`` on?"""
    og = getattr(getattr(getattr(law, "tables", None), "structures", None),
                 "outline_groups", None)
    return bool(getattr(og, "pad_outline", False))


def keep_off_m(law: _t.Any) -> float:
    """K (R3): the design frontage plus the near-miss horizon."""
    return (float(law.tables.emit.design.pad_frontage_m)
            + float(law.tables.structures.building_pad.frontage_near_miss_m))


def apart_m(law: _t.Any) -> float:
    """The gap an addition keeps from another group's pad: the pad
    set-back knife (``[building_pad] groundside_cutback_m`` + the snap
    margin), the same gap at which classify's knife stops a pad and a
    groundside cell from sharing a vertex."""
    from ..law.tables import snap_margin_m
    return (float(law.tables.structures.building_pad.groundside_cutback_m)
            + float(snap_margin_m(law)))


def excepted_clusters(airport: _t.Any) -> frozenset:
    """The ids of the clusters whose parts mostly belong to a group of an
    EXCEPTED class (B4: they take no pad and keep their roads)."""
    from .group_record import EXCEPTED
    cls_of: dict[int, str] = {}
    for rec in getattr(airport, "group_records", None) or ():
        for p in rec.pids:
            cls_of[int(p)] = rec.cls
    out: set[str] = set()
    for c in getattr(airport, "clusters", None) or ():
        votes = Counter(cls_of[int(p)] for p in (getattr(c, "pids", ()) or ())
                        if int(p) in cls_of)
        if votes and min(votes.items(), key=lambda kv: (-kv[1], kv[0]))[0] in EXCEPTED:
            out.add(str(c.id))
    return frozenset(out)


def outline_arm(airport: _t.Any, law: _t.Any, airside: _t.Any, to_xy: _t.Callable):
    """The arm (module doc) around ``airside`` (a geometry or ``None``), or
    ``None`` when ``pad_outline`` is off."""
    if law is None or not armed(law):
        return None
    from ..geom.cluster_outline import deck_shades
    from ..geom.outline_pads import OutlineArm
    k = keep_off_m(law)
    keep = (None if airside is None or airside.is_empty
            else airside.buffer(k, join_style="mitre", mitre_limit=2.0))
    return OutlineArm(keep_off=keep,
                      aloft=deck_shades(getattr(airport, "partition", None), to_xy),
                      min_m2=float(law.tables.structures.building_pad.level_min_m2),
                      skip=excepted_clusters(airport),
                      apart_m=apart_m(law))


def cut_off(poly: _t.Any, tree: _t.Any, air: _t.Sequence, k_m: float,
            min_m2: float) -> list:
    """``poly`` less every ``air`` polygon (indexed by ``tree``) within
    ``k_m``, grown by ``k_m``: its parts of ``min_m2`` or more, largest
    ground kept as drawn when nothing is near."""
    from shapely.ops import unary_union

    from ..geom.parts import nonempty_polygon_parts
    hit = [air[int(j)] for j in tree.query(poly, predicate="dwithin", distance=k_m)]
    if not hit:
        return [poly]
    g = poly.difference(unary_union([h.buffer(k_m, join_style="mitre", mitre_limit=2.0)
                                     for h in hit]))
    return [q for q in nonempty_polygon_parts(g if g.is_valid else g.buffer(0.0))
            if q.area >= min_m2]


def keep_off_cells(pads: _t.Sequence[tuple], refs: _t.Collection[str], air: _t.Sequence,
                   k_m: float, min_m2: float) -> tuple[list[tuple], int]:
    """R3 on the CLASSIFIED airside (``classify/outline_cells``): each
    addition (``refs``) of ``pads`` less every airside polygon of ``air``
    grown by ``k_m`` (:func:`cut_off`) -- the evidence's apt.dat pages are
    not every face the block planner reads (an OSM taxiway's width, a gap
    apron).  A piece under ``min_m2`` is dropped; the rest keep the ref, a
    second piece as ``ref#j``.  Returns ``(pads, additions dropped)``."""
    from shapely.strtree import STRtree
    if not refs or not air:
        return list(pads), 0
    tree = STRtree(list(air))
    out: list[tuple] = []
    dropped = 0
    for ref, poly in pads:
        keep = cut_off(poly, tree, air, k_m, min_m2) if ref in refs else [poly]
        dropped += 1 if not keep else 0
        out.extend((ref if j == 0 else f"{ref}#{j}", q) for j, q in enumerate(keep))
    return out, dropped


def fronting(cells: _t.Iterable[_t.Any], reg: _t.Any) -> list[str]:
    """R8: the refs of the additions the block planner planned or held
    (must be none)."""
    from .planar import BLOCK_SEP, pad_base_ref
    refs = {str(c.ref) for c in cells
            if c.role == "building" and (c.evidence or {}).get(OUTLINE_PAD_KEY)}
    if not refs:
        return []
    seen = [str(k) for k in getattr(reg, "held", {}) or {}]
    seen += [str(getattr(p, "ref", "")) for p in getattr(reg, "platforms", ()) or ()]
    units = {pad_base_ref(s).split(BLOCK_SEP, 1)[0] for s in seen}
    return sorted(refs & units)
