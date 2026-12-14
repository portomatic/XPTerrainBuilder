"""THE GROUP OUTLINE'S ADDITIONS (spec ``group-pads-respec-20261214`` §2
R2-R6; owner RULINGS 2026-12-13b, 2026-12-14a (1)/(2), 2026-12-14b).

A group's pad is its whole plan outline (13b).  The cluster mint's ROOT pad
(the closed member rings, ``cluster_outlines``) is left exactly as it is
(R1): stage 1 reads a pad only through the rows that need a pad vertex
within ``pad_frontage_m`` (or the near-miss horizon) of an airside face, so
a root that does not change cannot move airside.  What the outline holds
beyond every root is minted HERE as extra pieces of the same cluster, after
all roots of all clusters (R4), less:

* every root pad of every cluster and every earlier addition;
* the airside KEEP-OFF (R3): every airside pavement and runway grown by
  ``pad_frontage_m + frontage_near_miss_m`` -- strictly beyond both stage-1
  proximity tests, so an addition can never front, be planned, be held or
  share a vertex with an airside face (14a (2): the apron or taxiway wins);
* the pad shades that are not the group's own deck (rule 8 of the mint;
  14a (1): there is no hole in a group's pad under its own raised decks,
  ``aloft``).

Pieces under ``min_m2`` (``[building_pad] level_min_m2``) are dropped and
counted.  A cluster in ``skip`` (its group is of an EXCEPTED class, B4:
bridge, long connector, soft, pit, isolated) takes no addition.

Ids are ``<cluster id>/+<k>`` (:data:`TAG`), so every reader that maps a
``/``-suffixed piece back to its cluster (``rsplit("/", 1)``) reads an
addition as its cluster's.  Pure geometry in the caller's planar metres;
nothing here names a pack, an object or an airport."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

from .parts import nonempty_polygon_parts

__all__ = ["TAG", "OutlineArm", "is_addition", "outline_additions", "outline_polygon"]

#: the id infix of an addition piece (``<cluster id>/+<k>``)
TAG = "/+"


@_dc.dataclass(frozen=True)
class OutlineArm:
    """What the additions are cut by (module doc): ``keep_off`` the airside
    grown by K (a geometry or a list of them; ``None``: none), ``aloft``
    the welded decks' raw shades (the group's own decks keep their ground),
    ``min_m2`` the least piece, ``skip`` the cluster ids of excepted
    groups, ``apart_m`` the gap an addition keeps from ANOTHER group's pad
    (a root or an addition): two pads welded at a shared rim are one level
    (``constraints/group_pads``), so an addition touching a neighbour's
    root would carry that root to its own group's level (R5: one height
    per group, never one height for two)."""

    keep_off: _t.Any = None
    aloft: _t.Any = None
    min_m2: float = 0.0
    skip: frozenset = frozenset()
    apart_m: float = 0.0


def is_addition(pid: str) -> bool:
    """Is ``pid`` (a ``cluster_outlines`` piece id) an outline addition?"""
    return TAG in str(pid)


def outline_polygon(c: _t.Any, to_xy: _t.Callable[[float, float], tuple[float, float]]):
    """Cluster ``c``'s group outline (``outline``: polygons of ``(lat, lon)``
    rings, the first of each its exterior) in the planar frame, holes kept;
    ``None`` where it carries none."""
    ps: list[Polygon] = []
    for poly in (getattr(c, "outline", ()) or ()):
        if not poly or len(poly[0]) < 4:
            continue
        g = Polygon([to_xy(lo, la) for la, lo in poly[0]],
                    [[to_xy(lo, la) for la, lo in h] for h in poly[1:] if len(h) >= 4])
        ps.extend(nonempty_polygon_parts(g if g.is_valid else g.buffer(0.0)))
    return unary_union(ps) if ps else None


class _Cut:
    """A cutter as its polygon parts in one tree: ``less(u)`` takes from
    ``u`` only the parts it meets (a whole-airport union is never
    differenced whole)."""

    def __init__(self, geom) -> None:
        gs = geom if isinstance(geom, (list, tuple)) else [geom]
        self.parts = [q for g in gs if g is not None for q in nonempty_polygon_parts(g)]
        self.tree = STRtree(self.parts) if self.parts else None

    def hits(self, u) -> list:
        if self.tree is None or u.is_empty:
            return []
        return [self.parts[int(k)] for k in self.tree.query(u, predicate="intersects")]

    def less(self, u):
        hit = self.hits(u)
        if not hit:
            return u
        u = u.difference(unary_union(hit))
        return u if u.is_valid else u.buffer(0.0)


def _less_shades(u, drawn, shades: _Cut, aloft: _Cut, n: dict):
    """``u`` less the shades that are not the group's own decks (``aloft``
    inside its outline ``drawn``)."""
    hit = shades.hits(u)
    if not hit:
        return u
    shade = unary_union(hit)
    own = aloft.hits(drawn)
    if own:
        own = unary_union(own).intersection(drawn)
        n["aloft_kept_m2"] += u.intersection(own).area
        shade = shade.difference(own)
    u = u.difference(shade)
    return u if u.is_valid else u.buffer(0.0)


def _apart(u, cid: str, roots: _t.Sequence[tuple[str, Polygon]], tree, apart_m: float):
    """``u`` less every root of a cluster other than ``cid`` grown by
    ``apart_m`` (:class:`OutlineArm`)."""
    if tree is None or apart_m <= 0.0 or u.is_empty:
        return u
    hit = [roots[int(k)][1] for k in tree.query(u, predicate="dwithin", distance=apart_m)
           if roots[int(k)][0] != cid]
    if not hit:
        return u
    u = u.difference(unary_union([g.buffer(apart_m, join_style="mitre", mitre_limit=2.0)
                                  for g in hit]))
    return u if u.is_valid else u.buffer(0.0)


def outline_additions(clusters: _t.Sequence[_t.Any], order: _t.Sequence[int],
                      roots: _t.Sequence[Polygon], to_xy: _t.Callable,
                      arm: OutlineArm, shades=None,
                      counts: "dict | None" = None,
                      owners: _t.Sequence[str] = ()) -> list[tuple[str, _t.Any, Polygon]]:
    """``[(id, cluster, polygon), ...]``: each cluster's outline beyond every
    root and earlier addition (module doc), in ``order`` (the mint's own
    cluster order).  ``owners``: the cluster id of each of ``roots`` (a
    root of another cluster is kept ``arm.apart_m`` off).  ``counts`` gains
    ``outline_pads``, ``outline_pad_m2``, ``outline_dropped``,
    ``outline_excepted`` and ``aloft_kept_m2``."""
    n = counts if counts is not None else {}
    n.update(outline_pads=0, outline_dropped=0, outline_excepted=0,
             outline_pad_m2=0.0, aloft_kept_m2=0.0)
    root_cut = _Cut([g for g in roots if g is not None and not g.is_empty])
    owned = [(str(o), g) for o, g in zip(owners, roots, strict=False)
             if g is not None and not g.is_empty]
    owned_tree = STRtree([g for _o, g in owned]) if owned and arm.apart_m > 0.0 else None
    keep_off, shade_cut, aloft = _Cut(arm.keep_off), _Cut(shades), _Cut(arm.aloft)
    cand: list[tuple[str, _t.Any, _t.Any]] = []
    for i in order:
        c = clusters[i]
        drawn = outline_polygon(c, to_xy)
        if drawn is None or drawn.is_empty:
            continue
        cid = str(getattr(c, "id", i))
        if cid in arm.skip:
            n["outline_excepted"] += 1
            continue
        u = _less_shades(keep_off.less(root_cut.less(drawn)), drawn, shade_cut, aloft, n)
        u = _apart(u, cid, owned, owned_tree, arm.apart_m)
        if not u.is_empty:
            cand.append((cid, c, u))
    # every earlier addition (outlines of two groups never overlap; their
    # simplified rings may)
    tree = STRtree([u for _i, _c, u in cand]) if cand else None
    final: list = []
    out: list[tuple[str, _t.Any, Polygon]] = []
    for j, (cid, c, u) in enumerate(cand):
        prior = [final[int(k)] for k in (
            tree.query(u, predicate="dwithin", distance=arm.apart_m) if arm.apart_m > 0.0
            else tree.query(u, predicate="intersects")) if int(k) < j]
        prior = [g for g in prior if g is not None and not g.is_empty]
        if prior:
            u = u.difference(unary_union([g.buffer(arm.apart_m, join_style="mitre",
                                                   mitre_limit=2.0) if arm.apart_m > 0.0
                                          else g for g in prior]))
            u = u if u.is_valid else u.buffer(0.0)
        final.append(u)
        pieces = nonempty_polygon_parts(u)
        keep = sorted((g for g in pieces if g.area >= arm.min_m2),
                      key=lambda g: (round(g.bounds[1], 3), round(g.bounds[0], 3)))
        n["outline_dropped"] += len(pieces) - len(keep)
        for k, piece in enumerate(keep):
            out.append((f"{cid}{TAG}{k}", c, piece))
            n["outline_pads"] += 1
            n["outline_pad_m2"] += piece.area
    n["outline_pad_m2"] = round(n["outline_pad_m2"], 1)
    n["aloft_kept_m2"] = round(n["aloft_kept_m2"], 1)
    return out
