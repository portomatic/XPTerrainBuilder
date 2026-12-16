"""WHICH GROUP A PAD IS, AND AT WHAT LEVEL OF IT (spec ``one-seat-b1b-
20261204`` R1/R2; owner RULINGS 2026-12-04a (3), 2026-12-04b (1)).

OWNERSHIP BY PROVENANCE (R1).  A pad (its base ref, ``cluster_pad.
_base_ref``) belongs to the group holding most parts of the cluster(s) it
was minted for (``cluster_pad._face_map``'s pad -> clusters reading, the
clusters' part ids, the groups).  Only a pad no cluster minted goes to the
group most contact cells over it belong to.  A registered level
(``registries.landings``) belongs to its block's group.

A pad the slicer cut (``planar/low_slices``: a low level of ``source``
``underside``) and its block are the group's the slicer read them for (its
``gid``): the slicer and the seat derive one owner (spec one-seat-b2b C4).

ITS LEVEL (R2).  ``y_k`` is the plurality floor (``underside_map.
_floor_plane``) of the group's contact cells over the pad, on the GROUND
LINE (C1, RULINGS 2026-12-04i: a raised at-grade floor ``0 < y < one
storey`` reads ``0``, ``geom/underside_map.ground_line``); it is the pad's
OWN level only with :data:`LEVEL_CELLS_MIN` cells within :data:`LEVEL_DZ`
of the floor read (~50 m2: a floored level under that joins its neighbour, 12-04a (3)).
An unwitnessed pad takes the level of the group's nearest witnessed pad;
with none witnessed every pad of the group takes the plurality floor of all
the group's cells over them.  AN OUTLINE ADDITION (``geom/outline_pads``,
spec ``group-pads-architecture-review-20261215`` G2) never reads a
neighbour: unwitnessed, it stands at its group's ROOT level (the record's
``root`` level on the ground line, ``root``) -- the rule the last-stage
group pad has (``classify/group_pad_mint``), never the tread plurality of
cells a storey up nor the level of a pad across the group.  Two pads of one
group sharing a vertex are ONE level (the one with more evidence; listed
``no_riser``): a riser between them is B2's.  A registered level reads its ``y`` as
``platform.landing_rows`` holds it: a lower level its block's ``y_k`` +
``y_lo``; an upper level or a ramp landing its block's ``y_k`` + ``y``."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t
from collections import Counter

import numpy as np

from ..model.planar import level_pad_ref

__all__ = ["LEVEL_DZ", "LEVEL_CELLS_MIN", "FEET_M", "owned_pads"]

#: contact cells this close to a level stand on it (m)
LEVEL_DZ = 0.25
#: the least contact cells within LEVEL_DZ that make a pad's level its own
LEVEL_CELLS_MIN = 50
#: a contact cell this close to its pad's level stands on it (m)
FEET_M = 0.05
#: the least contact cells that give a pad no cluster minted to a group
OWN_CELLS_MIN = 4


@_dc.dataclass(frozen=True)
class _Pad:
    """One pad of a group: its key, faces ``(face id, ref)``, level ``yk``,
    contact cells over it and those within LEVEL_DZ of ``yk``, how the level
    was read (``own`` | ``nearest`` | ``group`` | ``root`` | ``no_riser`` |
    ``registered``) and, for a registered level, its block's key."""

    key: str
    faces: tuple[tuple[int, str], ...]
    yk: float
    cells: int
    evidence: int
    how: str
    block: "str | None" = None
    #: contact cells within FEET_M of ``yk``
    feet: int = 0
    #: an outline addition (``geom/outline_pads``)
    addition: bool = False


#: THE PAD IS ITS BASE REF (``model.planar.level_pad_ref``): a surplus piece
#: ``ref#k`` is its pad; a strip, collar, bank or kerb is no flat level (a
#: riser between levels) and is never pinned (``None``)
_pad_key = level_pad_ref


def _stamp_of(stamp: _t.Mapping[str, int], ref: str) -> "int | None":
    """The group stamped on the pad ``ref`` was cut from (its base ref, its
    platform unit's)."""
    from ..model.planar import pad_base_ref, unit_ref_of
    g = stamp.get(pad_base_ref(ref))
    return g if g is not None else stamp.get(pad_base_ref(unit_ref_of(ref)))


def _provenance(planar, law, airport, groups: _t.Mapping[int, int],
                skip: _t.Container[int], refs: _t.Iterable[str] = (),
                voted: "dict[str, _t.Any] | None" = None) -> tuple[dict[str, int], frozenset[str]]:
    """``(cluster_pad._base_ref -> gid, the outline additions' base refs)``:
    the group STAMPED on each pad at its mint (``classify/pad_stamp``;
    one-pad review 2026-12-15 rows 21, 38).  A pad of ``refs`` with no
    stamp is VOTED: the group holding most parts of the clusters it was
    minted for (``cluster_pad._face_map``), a pad minted only as outline
    additions (``<cid>/+<k>``) an addition; the voted pads are counted in
    ``voted`` (target 0), the caller's dict (no module state: a stage
    cache would serve it stale)."""
    from .cluster_pad import _base_ref
    stamp = dict(getattr(planar, "pad_groups", None) or {})
    out: dict[str, int] = {}
    unstamped: set[str] = set()
    for r in refs:
        g = _stamp_of(stamp, r)
        if g is None:
            unstamped.add(_base_ref(r))
        elif g not in skip:
            out[_base_ref(r)] = int(g)
    adds = frozenset(getattr(planar, "pad_additions", None) or ())
    tally = {} if voted is None else voted
    tally.clear()
    tally.update(stamped=len(out), voted=0, refs=[])
    if stamp and not unstamped:
        return out, adds
    from ..geom.outline_pads import is_addition
    from .cluster_pad import _face_map
    _got, by_ref, _y = _face_map(planar, law, airport, 0.0)
    if not stamp:
        adds = frozenset(b for b, cids in by_ref.items()
                         if cids and all(map(is_addition, cids)))
    pids_of = {str(c.id): tuple(getattr(c, "pids", ()) or ())
               for c in getattr(airport, "clusters", None) or ()}
    for base, cids in by_ref.items():
        if base in out or (stamp and base not in unstamped):
            continue
        votes: Counter = Counter()
        for cid in cids:
            pids = pids_of.get(cid) or pids_of.get(cid.rsplit("/", 1)[0], ())
            votes.update(groups[p] for p in pids if p in groups and groups[p] not in skip)
        if votes:
            out[base] = min(votes.items(), key=lambda kv: (-kv[1], kv[0]))[0]
            tally["voted"] += 1
            tally["refs"].append(base)
    return out, adds


def _cells_over(tree, keys: list, cells: _t.Mapping[int, list]
                ) -> dict[str, dict[int, np.ndarray]]:
    """``pad key -> gid -> contact heights`` of each group's cells over it."""
    from .group_seat import _faces_at
    out: dict[str, dict[int, list]] = {}
    for gid, cs in cells.items():
        e, n, h = (np.concatenate(a) for a in zip(*cs, strict=True))
        f = _faces_at(tree, e, n)
        for k in np.unique(f[f >= 0]):
            out.setdefault(keys[int(k)], {}).setdefault(gid, []).append(h[f == k])
    return {k: {g: np.concatenate(v) for g, v in by.items()} for k, by in out.items()}


def _ground_line(y: float, storey: float) -> float:
    """A record's level on the ground line (C1), as :func:`_level` reads one."""
    from ..geom.underside_map import ground_line
    return round(ground_line(float(y), storey), 3)


def _level(hs: np.ndarray, storey: float = 0.0) -> tuple[float, int]:
    """``(y_k, evidence)``: the evidence counted at the floor read, then the
    ground line applied (C1)."""
    from ..geom.underside_map import root_level
    return root_level(hs, storey, LEVEL_DZ)


def _levels(own: dict[str, tuple], geom: _t.Mapping[str, _t.Any],
            over: _t.Mapping[str, np.ndarray], storey: float = 0.0,
            adds: _t.Container[str] = (), root: "float | None" = None
            ) -> dict[str, tuple[float, int, str]]:
    """``key -> (y_k, evidence, how)`` over one group's pads (module doc,
    ITS LEVEL); ``own``: key -> (y_k, evidence) read on its own cells;
    ``adds`` the outline additions: each stands at the level of the
    group's root pad with the most evidence, else at the record's ``root``
    (MEASURED LGAV g4576: the record's root reads 5.95 m, an upper floor;
    its root pads stand at 0) -- witnessed or not: the floors its own cells
    read under that level are its pit, cut as its slices at that level
    (``planar/low_slices`` G3; MEASURED KATL g124446: read on its own
    cells it stood at -5.07, its slices 5 m under the cut's)."""
    wit = {k: v for k, v in own.items() if v[1] >= LEVEL_CELLS_MIN}
    pads = [v for k, v in wit.items() if k not in adds]
    at = max(pads, key=lambda v: (v[1], -v[0]))[0] if pads else root
    if at is not None:
        wit = {k: v for k, v in wit.items() if k not in adds}
    out: dict[str, tuple[float, int, str]] = {k: (y, c, "own") for k, (y, c) in wit.items()}
    if at is not None:
        out.update({k: (at, own.get(k, (0.0, 0))[1], "root") for k in geom if k in adds})
    rest = [k for k in geom if k not in out]
    if not rest:
        return out
    if wit:
        for k in rest:
            near = min(wit, key=lambda w: (geom[k].distance(geom[w]), w))
            out[k] = (wit[near][0], own.get(k, (0.0, 0))[1], "nearest")
        return out
    hs = [over[k] for k in rest if k in over and len(over[k])]
    if not hs:
        return out
    yk, _c = _level(np.concatenate(hs), storey)
    for k in rest:
        out[k] = (yk, own.get(k, (0.0, 0))[1], "group")
    return out


def _no_riser(levels: dict[str, tuple[float, int, str]], verts: _t.Mapping[str, set]
              ) -> dict[str, tuple[float, int, str]]:
    """Pads of one group sharing a vertex are one level: each joined set
    takes the level of its pad with the most evidence (module doc)."""
    keys = sorted(levels)
    root = {k: k for k in keys}

    def find(k):
        while root[k] != k:
            root[k] = root[root[k]]
            k = root[k]
        return k
    owner: dict[int, str] = {}
    for k in keys:
        for v in verts.get(k, ()):
            if v in owner:
                root[find(k)] = find(owner[v])
            else:
                owner[v] = k
    comp: dict[str, list[str]] = {}
    for k in keys:
        comp.setdefault(find(k), []).append(k)
    out = dict(levels)
    for ks in comp.values():
        best = max(ks, key=lambda k: (levels[k][1], k))
        for k in ks:
            if abs(levels[k][0] - levels[best][0]) > 1e-6:
                out[k] = (levels[best][0], levels[k][1], "no_riser")
    return out


def _registered(lands: _t.Mapping[str, dict], rec: dict, block_yk: "float | None"
                ) -> "float | None":
    """A registered level's ``y_k`` (module doc), ``None`` unread."""
    if block_yk is None:
        return None
    y = rec.get("y_lo") if rec.get("kind") == "low_level" else rec.get("y")
    return None if y is None else round(block_yk + float(y), 3)


def owned_pads(planar, law, airport, groups: _t.Mapping[int, int], skip: _t.Container[int],
               cells: _t.Mapping[int, list],
               roots: _t.Mapping[int, float] = _t.cast(_t.Mapping[int, float], {}),
               voted: "dict[str, _t.Any] | None" = None) -> dict[int, list[_Pad]]:
    """``gid -> its pads`` with their levels (module doc); ``roots``: each
    group's root level (its record's), the level of its unwitnessed outline
    additions; ``voted``, when given, receives the stamped/voted counts."""
    from shapely.ops import unary_union
    from shapely.strtree import STRtree

    from ..law.tables import storey_m
    from ..model.planar import face_vertex_set
    from .cluster_pad import _base_ref
    from .pads import _pad_polys
    polys = [p for p in _pad_polys(planar, law) if _pad_key(p[1]) is not None]
    if not polys:
        return {}
    keys = [str(_pad_key(p[1])) for p in polys]
    over = _cells_over(STRtree([p[3] for p in polys]), keys, cells)
    prov, adds = _provenance(planar, law, airport, groups, skip, [str(p[1]) for p in polys],
                              voted)
    lands = getattr(getattr(planar, "registries", None), "landings", None) or {}
    piece_y = dict(getattr(planar, "pad_levels", None) or {})
    storey = storey_m(law)
    owner: dict[str, int] = {}
    for p, k in zip(polys, keys, strict=True):
        if k in owner or k in lands:
            continue
        g = prov.get(_base_ref(p[1]))
        if g is None and k in over:
            g, hs = max(over[k].items(), key=lambda r: (len(r[1]), -r[0]))
            g = g if len(hs) >= OWN_CELLS_MIN else None
        if g is not None:
            owner[k] = g
    for rec in lands.values():
        g = rec.get("gid")          # only the slicer's levels name their group
        blk = str(_pad_key(rec.get("block")) or "")
        if g is not None and int(g) not in skip and blk in keys and blk not in lands:
            owner[blk] = int(g)
    for k in lands:
        g = owner.get(str(_pad_key(lands[k].get("block")) or ""))
        if g is not None and k in keys:
            owner[k] = g
    faces: dict[str, list] = {}
    shapes: dict[str, list] = {}
    verts: dict[str, set] = {}
    for p, k in zip(polys, keys, strict=True):
        if k in owner:
            faces.setdefault(k, []).append((int(p[0]), str(p[1])))
            shapes.setdefault(k, []).append(p[3])
            verts.setdefault(k, set()).update(face_vertex_set(planar, planar.faces[p[0]]))
    by_gid: dict[int, list[str]] = {}
    for k, g in owner.items():
        by_gid.setdefault(g, []).append(k)
    out: dict[int, list[_Pad]] = {}
    for g, ks in sorted(by_gid.items()):
        plain = [k for k in ks if k not in lands]
        mine = {k: over[k][g] for k in plain if g in over.get(k, {})}
        own = {k: _level(hs, storey) for k, hs in mine.items()}
        root = roots.get(g)
        lv = _no_riser(_levels(own, {k: unary_union(shapes[k]) for k in plain}, mine, storey,
                               adds, None if root is None else _ground_line(root, storey)),
                       {k: verts[k] for k in plain})
        # a level piece stands at its level (``classify/level_pieces``), never
        # at the root its outline neighbours join it to
        lv.update({k: (round(float(piece_y[k]), 3), lv.get(k, (0.0, 0))[1], "level")
                   for k in plain if k in piece_y})
        pads = [_Pad(k, tuple(faces[k]), y, len(mine.get(k, ())), c, how, None,
                    int(np.sum(np.abs(mine[k] - y) <= FEET_M)) if k in mine else 0,
                    k in adds)
                for k, (y, c, how) in sorted(lv.items())]
        for k in sorted(set(ks) - set(plain)):
            blk = str(_pad_key(lands[k].get("block")) or "")
            yk = _registered(lands, lands[k], lv[blk][0] if blk in lv else None)
            if yk is not None:
                pads.append(_Pad(k, tuple(faces[k]), yk, len(over.get(k, {}).get(g, ())),
                                0, "registered", blk))
        if pads:
            out[g] = pads
    return out
