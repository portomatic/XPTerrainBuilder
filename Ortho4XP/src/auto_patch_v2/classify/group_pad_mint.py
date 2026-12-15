"""PADS FOR THE GROUPS THAT HAVE NONE (spec ``beta12-seating-core-20261207``
§4.2 G3b; owner RULINGS 2026-12-08o/p/q).

A seated group (``Airport.group_records``: class ``building``, a floor of
its own read) that no pad of the cluster or footprint mint covers gets one
pad: its ROOT's pad footprint (``Level.rings`` of the root,
``airport/group_record._contact_footprint``: where the group comes down to
its root, closed across ``[building_pad] contact_close_m``, never past its
own plan -- no eave, balcony or canopy past its feet, 12-08q).  Its lower
levels are the slicer's (``planar/low_slices.slice_pads`` cuts every root
pad at its owner's lower levels); its level is the root's
own ``y`` (``constraints/group_pads``: a pad no cluster minted that lies in
one group's root footprint is that group's, at that root's ``y``;
``group_seat.pin_pads``: ``z0 + y_k``) -- never the tread plurality of the
seat cells over it, which reads the floor a storey above walls that come
down a slope (CYYZ g12013: root -6.36, tread 0.0, the seat dropped 4.9 m).

Each piece is minted ONLY:

* for a group most of whose parts are in no cluster the cluster mint
  REFUSED by an admission gate (``building_evidence``, the tall-base fill, a
  taxi route over it: the gate says its ground is no building's -- CYYZ's
  underground taxiway bridges and tunnel pieces, roots 7-8 m down; owner
  RULINGS 2026-12-08x seats those by their deck, never a pad; listed
  ``refused``);

* off the airside by ``[design] pad_frontage_m`` (§4.1: a new footprint pad
  never fronts the airside, so stage 1 never holds it; the airside is the
  evidence's own -- the runways and every apt.dat pavement page), for the
  whole group: one root piece fronting it leaves the group unpadded;
* on ground no other pad holds (the cluster/footprint pads and an earlier
  group's: no two shapes on one ground), off the ground every pad reader
  leaves out (the one shade path: decks, slabs, sunken ramps, retaining
  walls, tunnel mouths, deck stacks -- a footprint left under the minimum
  by it is listed ``shaded``) and off every mapped open cutting (#1179);
* from ``[building_pad] level_min_m2`` (the one minimum floor area, 12-07a
  (6)) -- a column foot under it is LISTED, never padded (``feet``);
* for a group whose authored base is not one sloped plane (11-19o: listed
  ``sloped``).

Returns ``(gid, polygon)`` per piece in frame metres.  :func:`late_group_pads`
gates them like every pad (runway, patch boundary, skirt) and names them
``gpad:<gid>:<k>``: LAST-STAGE cells (spec ``beta12-g3-review-20261208`` §4
R1: in no base map, cut against the solved map and laid at the group's own
seat after the car lots, ``pipeline/group_pad_stage``).  The counters are
:data:`GROUP_PADS`, printed once per classify (the real pad pass; the slope
witness pass mints none).

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import typing as _t

from shapely.geometry import Polygon
from shapely.ops import unary_union

__all__ = ["GROUP_PADS", "group_pad_pieces", "late_group_pads", "pad_shade"]

#: the last mint's counters (``evidence.PAD_REFUSED["group_pads"]``)
GROUP_PADS: dict[str, _t.Any] = {}
#: a group already "has a pad" when the existing pads cover this much of it (m2)
HAS_PAD_M2 = 1.0
#: sites listed per counter
SITES = 12


def _root_footprint(rec: _t.Any, enter: _t.Callable) -> _t.Any:
    """The root level's footprint in frame metres (even-odd over its rings:
    exteriors and holes are separate rings)."""
    root = next((lv for lv in rec.levels if lv.kind == "root"), None)
    out = Polygon()
    for ring in (root.rings if root is not None else ()):
        if len(ring) < 4:
            continue
        p = Polygon([enter(float(lo), float(la)) for la, lo in ring])
        out = out.symmetric_difference(p if p.is_valid else p.buffer(0.0))
    return out


def pad_shade(airport: _t.Any, law: _t.Any, enter: _t.Callable) -> _t.Any:
    """The ground no pad takes, read as every pad reader reads it: the
    one shade path (``geom.base_slab.pad_shades`` with the airport's own
    ``pad_shade_extra``: decks, slabs, sunken ramps, retaining walls,
    tunnel mouths, deck stacks) and the mapped open cuttings (#1179,
    ``pad_cut_corridor``); ``None`` where there is none."""
    from ..airport.slab_faces import witness_faces
    from ..geom.base_slab import pad_shades
    from ..geom.cluster_outline import pad_shade_extra, with_shade
    from ..law.tables import base_slab_law
    from .pad_cut_corridor import cutting_corridors
    lw = base_slab_law(law)
    got = pad_shades(getattr(airport, "partition", None), enter, lw,
                     pad_shade_extra(airport), witness_faces(lw))
    got = with_shade(got, cutting_corridors(airport, law, covered=False))
    return None if got is None or got.is_empty else got


def _site(rec: _t.Any) -> tuple:
    at = rec.at or (None, None)
    return (rec.gid, at[0], at[1])


def group_pad_pieces(airport: _t.Any, law: _t.Any, taken: _t.Sequence[_t.Any],
                     airside: _t.Any, refused: _t.Collection[int] = ()
                     ) -> list[tuple[int, Polygon]]:
    """The G3b pad pieces (module doc): ``(gid, polygon)`` in frame metres,
    ``taken`` the pads already minted, ``airside`` the evidence's runway and
    pavement union (or ``None``), ``refused`` the part ids of the clusters
    the cluster mint refused by an admission gate."""
    from ..geom.parts import nonempty_polygon_parts
    from ..model.group_record import EXCEPTED
    GROUP_PADS.clear()
    recs = getattr(airport, "group_records", None) or ()
    if law is None or not recs:
        return []
    front = float(law.tables.emit.design.pad_frontage_m)
    least = float(law.tables.structures.building_pad.level_min_m2)
    enter = airport.frame.entry()
    held = unary_union([p for p in taken if p is not None and not p.is_empty])
    shade = pad_shade(airport, law, enter)
    keep_off = (airside.buffer(front) if airside is not None and not airside.is_empty
                else None)
    n: dict[str, _t.Any] = {k: 0 for k in ("groups", "refused", "has_pad", "sloped",
                                          "no_root", "shaded", "fronting", "small",
                                          "minted")}
    n["minted_m2"] = 0.0
    sites: dict[str, list] = {}
    out: list[tuple[int, Polygon]] = []
    for rec in recs:
        if rec.cls in EXCEPTED or not rec.levels:
            continue
        n["groups"] += 1
        if refused and 2 * sum(int(p) in refused for p in rec.pids) >= len(rec.pids):
            n["refused"] += 1       # its cluster is no building's (the mint's gate): listed
            sites.setdefault("refused", []).append(_site(rec))
            continue
        foot = _root_footprint(rec, enter)
        if foot.is_empty:
            n["no_root"] += 1       # feet only (each under level_min_m2): listed
            sites.setdefault("no_root", []).append(_site(rec))
            continue
        if not held.is_empty and foot.intersection(held).area >= HAS_PAD_M2:
            n["has_pad"] += 1
            continue
        if rec.sloped_base:
            n["sloped"] += 1
            sites.setdefault("sloped", []).append(_site(rec))
            continue
        if shade is not None and foot.intersects(shade):
            foot = foot.difference(shade)
            if foot.area < least:
                n["shaded"] += 1    # a mouth's, ramp's, wall's or deck's ground: listed
                sites.setdefault("shaded", []).append(_site(rec))
                continue
        pieces = nonempty_polygon_parts(foot.difference(held) if not held.is_empty else foot)
        front = [p for p in pieces if keep_off is not None and p.intersects(keep_off)]
        if front:
            # the group's pad is all of its root or none: one piece fronting
            # the airside leaves the group unpadded, never half on a pad and
            # half buried in the slope beside it (KATL g111208: -0.88 m)
            n["fronting"] += 1
            sites.setdefault("fronting", []).append(
                (*_site(rec), round(sum(p.area for p in front), 1)))
            continue
        for p in pieces:
            if p.area < least:
                n["small"] += 1
                continue
            out.append((int(rec.gid), p))
            n["minted"] += 1
            n["minted_m2"] += p.area
            held = held.union(p)
    n["minted_m2"] = round(n["minted_m2"], 1)
    GROUP_PADS.update(n)
    GROUP_PADS["sites"] = {k: v[:SITES] for k, v in sites.items()}
    return out


def late_group_pads(airport: _t.Any, law: _t.Any, taken: _t.Sequence[_t.Any], airside: _t.Any,
                    refused: _t.Collection[int], clip: _t.Callable, inside: _t.Callable,
                    skirt: _t.Callable) -> list[tuple[str, Polygon]]:
    """The G3b pads as named LAST-STAGE pieces (module doc): every
    :func:`group_pad_pieces` piece ``clip``-ped (the runway difference),
    each part from ``[building_pad] level_min_m2`` and ``inside`` the
    patch gate, named ``gpad:<gid>:<k>``, then the ``skirt`` drop.
    ``[(ref, polygon)]`` in frame metres, south to north."""
    from ..geom.parts import nonempty_polygon_parts
    from ..model.planar import GROUP_PAD_PREFIX
    got = sorted(group_pad_pieces(airport, law, taken, airside, refused),
                 key=lambda gp: (round(gp[1].bounds[1]), round(gp[1].bounds[0])))
    least = float(law.tables.structures.building_pad.level_min_m2) if law is not None else 0.0
    named: list[tuple[str, Polygon]] = []
    k_of: dict[int, int] = {}
    gated = 0
    for gid, piece in got:
        for part in nonempty_polygon_parts(clip(piece)):
            if part.area < least or not inside(part):
                gated += 1
                continue
            k = k_of.get(gid, 0)
            k_of[gid] = k + 1
            named.append((f"{GROUP_PAD_PREFIX}:{gid}:{k}", part))
    kept = list(skirt(named)) if named else []
    GROUP_PADS.update(gated=gated, skirted=len(named) - len(kept), named=len(kept),
                      named_m2=round(sum(p.area for _r, p in kept), 1))
    if GROUP_PADS.get("groups"):
        print("  [pads] group pads (G3b, last-stage cells): " + ", ".join(
            f"{k} {v}" for k, v in GROUP_PADS.items() if k != "sites"))
    return kept
