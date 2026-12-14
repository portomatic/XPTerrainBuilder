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

__all__ = ["OUTLINE_PAD_KEY", "armed", "outline_arm", "excepted_clusters", "fronting"]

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
                      skip=excepted_clusters(airport))


def fronting(cells: _t.Iterable[_t.Any], reg: _t.Any) -> int:
    """R8: the additions the block planner planned or held (must be 0)."""
    from .planar import BLOCK_SEP, pad_base_ref
    refs = {str(c.ref) for c in cells
            if c.role == "building" and (c.evidence or {}).get(OUTLINE_PAD_KEY)}
    if not refs:
        return 0
    seen = [str(k) for k in getattr(reg, "held", {}) or {}]
    seen += [str(getattr(p, "ref", "")) for p in getattr(reg, "platforms", ()) or ()]
    units = {pad_base_ref(s).split(BLOCK_SEP, 1)[0] for s in seen}
    return len(refs & units)
