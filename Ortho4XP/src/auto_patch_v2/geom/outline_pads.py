"""THE GROUP OUTLINE'S ADDITIONS (spec ``group-pads-respec-20261214`` §2
R2-R6, keyed by group per ``group-pads-architecture-review-20261215`` G1;
owner RULINGS 2026-12-13b, 2026-12-14a (1)/(2), 2026-12-14b).

A group's pad is its whole plan outline (13b).  The cluster mint's ROOT pad
(the closed member rings, ``cluster_outlines``) is left exactly as it is
(R1): stage 1 reads a pad only through the rows that need a pad vertex
within ``pad_frontage_m`` (or the near-miss horizon) of an airside face, so
a root that does not change cannot move airside.  What the outline holds
beyond every root is minted HERE, after all roots of all clusters (R4),
ONCE PER VIEW GROUP (:class:`GroupOutline`, G1): a group a deck or
connector cut parted into many clusters (``airport/footprint_view.
cut_groups`` gives the pieces new ids) is still one outline, read off the
view, never off a cluster's key.  Less:

* every root pad of every cluster and every earlier addition;
* the airside KEEP-OFF (R3): every airside pavement and runway grown by
  ``pad_frontage_m + frontage_near_miss_m`` -- strictly beyond both stage-1
  proximity tests, so an addition can never front, be planned, be held or
  share a vertex with an airside face (14a (2): the apron or taxiway wins);
* the pad shades that are not the group's own deck (rule 8 of the mint;
  14a (1): there is no hole in a group's pad under its own raised decks,
  ``aloft``);
* every other group's pad grown by ``apart_m``;
* the pack's ground (``ground``: every structure floor's footprint, wall
  band and bank, ``planar/floor_shade``; spec
  ``pack-pads-beyond-gate-20261215`` R4).

The roots cut the outline as the airport gate KEEPS them (``door``, R2/R3):
a root's part the gate drops is no root, so the group's body covers it
(RULINGS 2026-12-15c: the pad extent is the pack's groups, not the gate).

Pieces under ``min_m2`` (``[building_pad] level_min_m2``) are dropped and
counted.  A group of an EXCEPTED class (B4: bridge, long connector, soft,
pit, isolated) takes no addition.

Ids are ``<cluster id>/+<k>`` (:data:`TAG`) on the group's cluster with the
largest root, else its largest cluster, so every reader that maps a
``/``-suffixed piece back to its cluster (``rsplit("/", 1)``) reads an
addition as that cluster's.  THE COVERAGE (G1 coverage row): every outline
area is either minted (a root of the group's own, an addition) or listed by
the reason it is not (:data:`COVER`), and the two sum to the outline's
area.  Pure geometry in the caller's planar metres; nothing here names a
pack, an object or an airport."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t
from collections import defaultdict

from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

from .parts import nonempty_polygon_parts

__all__ = ["TAG", "COVER", "GroupOutline", "OutlineArm", "is_addition", "outline_additions",
           "outline_polygon"]

#: the id infix of an addition piece (``<cluster id>/+<k>``)
TAG = "/+"


#: the coverage classes of an outline's area (module doc): minted
#: (``root_own``, ``added``) or listed by why not
COVER = ("root_own", "added", "root_other", "airside", "ground", "shade", "apart",
         "other_group", "under_min", "excepted", "no_cluster")


@_dc.dataclass(frozen=True)
class GroupOutline:
    """One view group as the mint reads it: ``gid`` the view's group id,
    ``rings`` its outline (``outline_groups.Outline.rings_ll``: polygons of
    ``(lat, lon)`` rings, the first of each its exterior), ``cids`` the ids
    of the clusters its parts form (several where a cut parted it), ``cls``
    its record class and ``excepted`` whether that class takes no pad (B4)."""

    gid: int
    rings: tuple
    cids: tuple = ()
    cls: str = ""
    excepted: bool = False


@_dc.dataclass(frozen=True)
class OutlineArm:
    """What the additions are cut by (module doc): ``keep_off`` the airside
    grown by K (a geometry or a list of them; ``None``: none), ``aloft``
    the welded decks' raw shades (the group's own decks keep their ground),
    ``min_m2`` the least piece, ``groups`` the view groups
    (:class:`GroupOutline`), ``apart_m`` the gap an addition keeps from
    ANOTHER group's pad (a root or an addition): two pads welded at a
    shared rim are one level (``constraints/group_pads``), so an addition
    touching a neighbour's root would carry that root to its own group's
    level (R5: one height per group, never one height for two).  ``door``
    (a root piece -> the parts of it the airport gate keeps; ``None``: the
    whole) is the pad mint's own gate verdict, so a root's dropped part is
    the group's body; ``ground`` the structure floors' shade (module doc)."""

    keep_off: _t.Any = None
    aloft: _t.Any = None
    min_m2: float = 0.0
    groups: tuple = ()
    apart_m: float = 0.0
    door: "_t.Callable[[Polygon], list] | None" = None
    ground: _t.Any = None


def is_addition(pid: str) -> bool:
    """Is ``pid`` (a ``cluster_outlines`` piece id) an outline addition?"""
    return TAG in str(pid)


def outline_polygon(rings: _t.Any, to_xy: _t.Callable[[float, float], tuple[float, float]]):
    """A group outline ``rings`` (polygons of ``(lat, lon)`` rings, the
    first of each its exterior) in the planar frame, holes kept; ``None``
    where it holds none."""
    ps: list[Polygon] = []
    for poly in (rings or ()):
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


def _apart(u, mine: _t.AbstractSet[str], roots: _t.Sequence[tuple[str, Polygon]], tree,
           apart_m: float):
    """``u`` less every root of a cluster not in ``mine`` (the group's own)
    grown by ``apart_m`` (:class:`OutlineArm`)."""
    if tree is None or apart_m <= 0.0 or u.is_empty:
        return u
    hit = [roots[int(k)][1] for k in tree.query(u, predicate="dwithin", distance=apart_m)
           if roots[int(k)][0] not in mine]
    if not hit:
        return u
    u = u.difference(unary_union([g.buffer(apart_m, join_style="mitre", mitre_limit=2.0)
                                  for g in hit]))
    return u if u.is_valid else u.buffer(0.0)


def _hosted(groups: _t.Sequence[GroupOutline], clusters: _t.Sequence[_t.Any],
            order: _t.Sequence[int], root_m2: _t.Mapping[str, float]
            ) -> list[tuple[GroupOutline, "int | None"]]:
    """Each group with the index of the cluster its additions are named on
    (the largest root, else the largest cluster; ``None``: it forms no
    cluster), in the mint's own cluster order."""
    at = {str(getattr(clusters[i], "id", i)): i for i in range(len(clusters))}
    rank = {i: r for r, i in enumerate(order)}
    out = []
    for g in groups:
        mine = [at[c] for c in g.cids if c in at]
        host = max(mine, key=lambda i: (root_m2.get(str(getattr(clusters[i], "id", i)), 0.0),
                                        float(getattr(clusters[i], "area_m2", 0.0)),
                                        -rank.get(i, i))) if mine else None
        out.append((g, host))
    return sorted(out, key=lambda gh: (rank.get(gh[1], len(rank)) if gh[1] is not None
                                       else len(rank), gh[0].gid))


def outline_additions(clusters: _t.Sequence[_t.Any], order: _t.Sequence[int],
                      roots: _t.Sequence[Polygon], to_xy: _t.Callable,
                      arm: OutlineArm, shades=None,
                      counts: "dict | None" = None,
                      owners: _t.Sequence[str] = ()) -> list[tuple[str, _t.Any, Polygon]]:
    """``[(id, cluster, polygon), ...]``: each of ``arm.groups``' outline
    beyond every root and earlier addition (module doc), named on its host
    cluster, the groups in the mint's own cluster ``order``.  ``owners``:
    the cluster id of each of ``roots``.  ``counts`` gains
    ``outline_pads``, ``outline_pad_m2``, ``outline_dropped``,
    ``outline_excepted``, ``aloft_kept_m2``, ``outline_cover_m2`` (m² per
    :data:`COVER` class, ``total`` their sum) and ``outline_listed`` (each
    building group with nothing minted: gid, its largest reason, m²)."""
    n = counts if counts is not None else {}
    n.update(outline_pads=0, outline_dropped=0, outline_excepted=0,
             outline_pad_m2=0.0, aloft_kept_m2=0.0)
    roots, owners = _kept(roots, owners, arm.door)
    cover = dict.fromkeys(COVER, 0.0)
    listed: list[dict] = []
    root_cut = _Cut([g for g in roots if g is not None and not g.is_empty])
    owned = [(str(o), g) for o, g in zip(owners, roots, strict=False)
             if o is not None and g is not None and not g.is_empty]
    root_m2: dict[str, float] = defaultdict(float)
    for o, g in owned:
        root_m2[o] += g.area
    owned_tree = STRtree([g for _o, g in owned]) if owned else None
    keep_off, shade_cut, aloft = _Cut(arm.keep_off), _Cut(shades), _Cut(arm.aloft)
    ground = _Cut(arm.ground)
    cand: list[tuple] = []
    for g, host in _hosted(arm.groups, clusters, order, root_m2):
        drawn = outline_polygon(g.rings, to_xy)
        if drawn is None or drawn.is_empty:
            continue
        if g.excepted:
            n["outline_excepted"] += 1
            cover["excepted"] += drawn.area
            continue
        if host is None:
            cover["no_cluster"] += drawn.area
            listed.append({"gid": g.gid, "reason": "no_cluster", "m2": round(drawn.area, 1)})
            continue
        mine = frozenset(g.cids)
        why = dict.fromkeys(COVER, 0.0)
        u = root_cut.less(drawn)
        own = [r for o, r in owned if o in mine and r.intersects(drawn)]
        why["root_own"] = drawn.intersection(unary_union(own)).area if own else 0.0
        why["root_other"] = drawn.area - u.area - why["root_own"]
        u = _step(why, "airside", keep_off.less, u)
        u = _step(why, "ground", ground.less, u)
        u = _step(why, "shade", _less_shades, u, drawn, shade_cut, aloft, n)
        u = _step(why, "apart", _apart, u, mine, owned, owned_tree, arm.apart_m)
        cand.append((str(getattr(clusters[host], "id", host)), clusters[host], u, g, why))
    # every earlier addition (outlines of two groups never overlap; their
    # simplified rings may)
    tree = STRtree([u for _i, _c, u, _g, _w in cand]) if cand else None
    final: list = []
    out: list[tuple[str, _t.Any, Polygon]] = []
    for j, (cid, c, u, g, why) in enumerate(cand):
        u = _step(why, "other_group", _less_prior, u, j, final, tree, arm.apart_m)
        final.append(u)
        pieces = nonempty_polygon_parts(u)
        keep = sorted((q for q in pieces if q.area >= arm.min_m2),
                      key=lambda q: (round(q.bounds[1], 3), round(q.bounds[0], 3)))
        n["outline_dropped"] += len(pieces) - len(keep)
        why["added"] = sum(q.area for q in keep)
        why["under_min"] = u.area - why["added"]
        for k, piece in enumerate(keep):
            out.append((f"{cid}{TAG}{k}", c, piece))
            n["outline_pads"] += 1
            n["outline_pad_m2"] += piece.area
        for k in COVER:
            cover[k] += why[k]
        if not keep and why["root_own"] <= 0.0:
            worst = max((k for k in COVER if k not in ("root_own", "added")), key=why.get)
            listed.append({"gid": g.gid, "reason": worst,
                           "m2": round(sum(why.values()), 1)})
    n["outline_pad_m2"] = round(n["outline_pad_m2"], 1)
    n["aloft_kept_m2"] = round(n["aloft_kept_m2"], 1)
    n["outline_cover_m2"] = {k: round(v, 1) for k, v in cover.items()}
    n["outline_cover_m2"]["total"] = round(sum(cover.values()), 1)
    n["outline_listed"] = sorted(listed, key=lambda r: -r["m2"])
    return out


def _kept(roots: _t.Sequence[Polygon], owners: _t.Sequence[str],
          door: "_t.Callable | None") -> tuple[list, list]:
    """``(roots, owners)`` as the airport gate keeps them (``door``,
    :class:`OutlineArm`): each root's kept parts, each with its owner."""
    if door is None:
        return list(roots), list(owners)
    rs: list = []
    os_: list = []
    for j, g in enumerate(roots):
        if g is None or g.is_empty:
            continue
        for q in door(g):
            rs.append(q)
            os_.append(owners[j] if j < len(owners) else None)
    return rs, os_


def _step(why: dict, key: str, cut: _t.Callable, u, *args):
    """``cut(u, *args)``, the area it took booked to ``why[key]``."""
    v = cut(u, *args)
    why[key] += u.area - v.area
    return v


def _less_prior(u, j: int, final: _t.Sequence, tree, apart_m: float):
    """``u`` less every addition minted before candidate ``j`` (grown by
    ``apart_m``)."""
    if tree is None or u.is_empty:
        return u
    prior = [final[int(k)] for k in (
        tree.query(u, predicate="dwithin", distance=apart_m) if apart_m > 0.0
        else tree.query(u, predicate="intersects")) if int(k) < j]
    prior = [q for q in prior if q is not None and not q.is_empty]
    if not prior:
        return u
    u = u.difference(unary_union([q.buffer(apart_m, join_style="mitre", mitre_limit=2.0)
                                  if apart_m > 0.0 else q for q in prior]))
    return u if u.is_valid else u.buffer(0.0)


def cut_off(poly: _t.Any, tree: _t.Any, air: _t.Sequence, k_m: float,
            min_m2: float) -> list:
    """``poly`` less every ``air`` polygon (indexed by ``tree``) within
    ``k_m``, grown by ``k_m``: its parts of ``min_m2`` or more, largest
    ground kept as drawn when nothing is near."""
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
