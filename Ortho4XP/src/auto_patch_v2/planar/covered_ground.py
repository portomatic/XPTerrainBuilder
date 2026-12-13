"""THE GROUND OVER A COVERED ROAD IS THE GROUND BESIDE IT (issue #714).

A mapped bore (``tunnel=yes``, spec §26's admitted values) that passes
UNDER airside pavement is a road the airport stands on.  A bare-earth DEM
(lidar ground classes drop bridge decks and cut-and-cover lids) carries
that road's FLOOR along the covered stretch: at KATL the freeway (I-285,
ways -2193 / -2190, five lanes each, ``covered=yes layer=-1``) under
runway 10/28 reads 282 m against the 304-305 m field either side, and the
runway's target profile (``constraints/runway_chord``'s trend over the
ridge's ``dem_z``) and every per-vertex DEM pull over the cover sank the
runway 9.9 m into the road.  The pack's own portal objects there
(``tunel_A`` / ``tunel_B`` / ``tunel_C``: a deck plate at the object's
zero with walls 23.7-25.0 m under it) say the same thing: the deck is at
the field's level and the road 23-25 m below it.

THE RULE.  Every such bore's CUT is read off the DEM across its axis,
every 5 m along its covered chain: from the floor under the carriageway
(``structure_approach.carriageway_width_m``), each side's RIM is where
the DEM first climbs ``[tunnel] covered_rim_rise_frac`` of the way to the
highest ground within ``[tunnel] covered_rim_search_m`` (a dual
carriageway's median and its twin bore sit inside one cut and are
crossed), and the ground BESIDE the cover there is the highest DEM within
``[tunnel] covered_side_probe_m`` past the rim.  The sections span the
COVERED FOOTPRINT (rim to rim, the mapped covered stretch long: the open
cut beyond the mouths is never touched) and clipped to the airside
pavement over it (the deck ends where its pavement ends: a portal the
mapped bore overshoots by a few metres leaves the open cut and its road
at the DEM); a vertex inside takes the
ground beside the cover, interpolated along the bore and across it.  It
LIFTS only (``max(dem, beside)``), and a side whose DEM never climbs
the MOUTH DEPTH (``Tunnel.mouth_depth_m``, 7.5 m: the least a real road
floor stands under the surface over it) reads no cut: where the DEM already stands
over the cover (a DSM, a true bored tunnel, lidar that kept the lid)
nothing moves, so an airport whose DEM sees the cover reads as before.
A STATION THAT READS NO CUT IS NOT COVERED GROUND (#1996): the sections
are read in runs of consecutive stations (:func:`section_runs`), and
neither a footprint nor the ground beside it ever spans a gap of more than
one dropped station — at EFHK the Ring Rail bores (~7.7 km, layer −3) read
a cut at a few stations only, and the interpolation across 3.4 km of bore
between them had lifted runway 15/33 and the terminal up to 14.9 m.

ONE derivation site (RULINGS 2026-08-30l): ``planar/build`` writes the
lifted value into ``Vertex.dem_z`` beside the tunnel ramps' own targets
(``ramp_targets``, which win on their vertices), and every solve-side
reader — the runway trend, the per-vertex fit, the ground band, the
zones — reads ``dem_z``.  Readers that ask ``airport.dem`` directly (the
object readers, the structure stage, the emitter's outside mesh) keep the
real ground: the trench beyond the mouths and the object seats are
unchanged.  The consumer census is in ``docs/briefs/katl714-notes.md``
(issue #714).

THE MOUTH IS A DECLARED STEP WHERE PACK WALLS BOUND IT (owner RULINGS
2026-10-15a (1)/(2), #714 residual): where a pack object whose solid
reaches at least the mouth depth under its own zero (a portal: KATL
``tunel_A`` / ``_B`` / ``_C``, walls 23.7-25.9 m deep) stands over the
deck's edge at the pavement's end, that stretch of the edge is published
(:attr:`CoveredGround.mouth_walls`, ``PlanarMap.mouth_walls``) as a wall
that retains its height — ``airport/road_ramp`` reads it like a pack
retaining wall: the road past the mouth is released from the deck's level
and runs at its own floor, and the step across the edge is declared.
A PORTAL IN A CUT (``airport/cut_portal``, #2120 R2 P2: walls from the road
floor up to the cover, nothing under its zero) bounds a mouth the same way;
its depth is the cut's at the mouth's section -- the ground beside the cover
there less the DEM's floor at the section's foot -- capped by its own solid.

AN EDGE BRIDGE'S COVER IS COVERED GROUND (owner RULINGS 2026-10-27l / 27r,
2026-10-28d Q212 / Q213): where a pack models the bridge by its edges, the
one reading of where its cover ends is ``planar/bridge_span`` (computed
once in ``planar/build``).  Its cover — the span from the airside pavement
to the bridge's back — joins the pavement in the clip and is lifted like it
(inside the cut's ribbon or not), and its back is ONE walled mouth
(:func:`_bridge_piece`): the back line and the ground beyond it, the
object's whole plan, the object's depth tall."""
from __future__ import annotations

import dataclasses as _dc
import math
import typing as _t

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points, unary_union
from shapely.prepared import prep
from shapely.strtree import STRtree

from ..airport.dem import dem_z_many
from ..geom.station_runs import section_runs as _station_runs
from ..law import Law
from .structure_approach import Bore, carriageway_width_m, chains, is_tunnel
from .structure_service import airside_cover
from .whole_tunnel import bore_id

__all__ = ["CoveredGround", "covered_ground", "covered_cuts", "ground_beside",
           "section_runs"]

#: the across-axis sampling step of a cut's section (metres)
_STEP_M = 1.0
#: the spacing of the sections along a bore's covered chain (metres)
_STATION_M = 5.0
#: the airside pavement's union is grown by this before it clips a cut, so
#: a vertex ON the pavement's edge (the identity grid) is inside (metres)
_PAVEMENT_TOL_M = 0.5


@_dc.dataclass
class CoveredGround:
    """The covered footprint and what it lifted (the build's report line)."""

    #: the covered footprint's exterior rings, frame metres (JSON-able:
    #: the build report carries this record through ``dataclasses.asdict``)
    rings: list[list[tuple[float, float]]] = _dc.field(default_factory=list)
    bores: list[str] = _dc.field(default_factory=list)
    area_m2: float = 0.0
    vertices_in: int = 0
    vertices_lifted: int = 0
    max_lift_m: float = 0.0
    max_lift_xy: tuple[float, float] | None = None
    #: the deck edge where pack walls bound it (owner RULINGS 2026-10-15a):
    #: ``(strip ring, wall depth m, resource)`` per walled stretch
    mouth_walls: list[tuple[list[tuple[float, float]], float, str]] = \
        _dc.field(default_factory=list)
    #: #2120 R2: the mouths a portal in a cut walls -- ``(bore way ids,
    #: (x, y) where the bore's axis meets the walled edge, portal object
    #: id)`` per walled edge: the drawn cut face there is the mouth's FACE
    #: (``pipeline/publication.cut_portal_mouths``)
    portal_mouths: list[tuple[tuple[int, ...], tuple[float, float], str]] = \
        _dc.field(default_factory=list)

    def line(self) -> str:
        if not self.rings:
            return ("covered ground (#714): no mapped bore under airside pavement runs in a "
                    "cut the mouth depth deep")
        at = (f" at ({self.max_lift_xy[0]:.0f}, {self.max_lift_xy[1]:.0f})"
              if self.max_lift_xy else "")
        return (f"covered ground (#714): {len(self.bores)} bore(s) under airside pavement "
                f"[{', '.join(self.bores[:8])}], footprint {self.area_m2:,.0f} m2; "
                f"{self.vertices_lifted} of {self.vertices_in} vertex(es) inside take the "
                f"ground beside the cover, max lift {self.max_lift_m:.2f} m{at}; "
                f"{len(self.mouth_walls)} walled mouth edge(s)")


def _served(bores: list[Bore], airside: list[Polygon], min_m: float,
            decks: _t.Sequence = ()) -> list[Bore]:
    """The bores whose plan line runs at least ``min_m`` under airside
    pavement — never one under a HARD-DECK BRIDGE (``decks``,
    ``planar/deck_bridge``; owner RULINGS 2026-10-30a): its cover is the
    deck, not ground, and the road there is the deck's cut."""
    if not airside:
        return []
    from .deck_bridge import deck_polygon
    tree = STRtree(airside)
    out = []
    for b in bores:
        ln = b.line
        if any(ln.intersects(deck_polygon(d)) for d in decks):
            continue
        parts = [ln.intersection(airside[int(j)]) for j in tree.query(ln, predicate="intersects")]
        parts = [g for g in parts if not g.is_empty]
        if parts and unary_union(parts).length >= min_m:
            out.append(b)
    return out


@_dc.dataclass(frozen=True)
class _Section:
    """One across-axis reading of a bore's cut: the foot on the bore, the
    unit normal (+ = left), each rim's distance from the foot and the
    ground beside the cover there."""

    s: float
    foot: tuple[float, float]
    normal: tuple[float, float]
    dl: float
    dr: float
    zl: float
    zr: float


def _rim(d: np.ndarray, z: np.ndarray, floor: float, frac: float, probe: float, rise: float):
    """(rim distance, ground beside) on one side, or None where the DEM
    never climbs ``rise`` over the floor (the DEM already sees the cover)."""
    ok = np.isfinite(z)
    if not ok.any():
        return None
    top = float(np.nanmax(z))
    if top - floor < rise:
        return None
    target = floor + frac * (top - floor)
    k = int(np.argmax(np.where(ok, z, -np.inf) >= target))
    beyond = z[(d >= d[k]) & (d <= d[k] + probe) & ok]
    return float(d[k]), float(beyond.max())


def _sections(dem, bore: Bore, law: Law, rise: "float | None" = None) -> list[_Section]:
    """The bore's cut, read every ``_STATION_M`` along its covered chain.
    ``rise``: the least climb a side's DEM makes over the floor to read a
    cut there (``None``: the mouth depth; a GENERATED deck's own floor depth
    under it, spec 2123; a surveyed open cut beside a hard deck reads
    ``[channel] object_min_depth_m``, ``planar/survey_deck_cut``)."""
    tn = law.tables.structures.tunnel
    reach, probe = float(tn.covered_rim_search_m), float(tn.covered_side_probe_m)
    # a DEM that sees the road FLOOR under the cover stands at least the
    # mouth depth (clearance + equipment + roof + cover) under the ground
    # beside it; a shallower dip is not the floor and is not read
    frac = float(tn.covered_rim_rise_frac)
    rise = float(tn.mouth_depth_m) if rise is None else float(rise)
    half = 0.5 * max(carriageway_width_m(w.tags, law) for w in bore.ways)
    ln = bore.line
    d = np.arange(0.0, reach + probe + 1e-9, _STEP_M)
    out = []
    for s in np.append(np.arange(0.0, ln.length, _STATION_M), ln.length):
        a = ln.interpolate(max(0.0, s - 1.0))
        b = ln.interpolate(min(ln.length, s + 1.0))
        tx, ty = b.x - a.x, b.y - a.y
        n = math.hypot(tx, ty) or 1.0
        nx, ny = -ty / n, tx / n
        q = ln.interpolate(s)
        zl = dem_z_many(dem, q.x + nx * d, q.y + ny * d)
        zr = dem_z_many(dem, q.x - nx * d, q.y - ny * d)
        near = np.concatenate([zl[d <= half], zr[d <= half]])
        near = near[np.isfinite(near)]
        if near.size == 0:
            continue
        floor = float(near.min())
        inner = d <= reach
        left = _rim(d[inner], zl[inner], floor, frac, probe, rise)
        right = _rim(d[inner], zr[inner], floor, frac, probe, rise)
        if left is None and right is None:
            continue
        # a side whose DEM never climbs keeps the carriageway's own edge and
        # the other side's ground: the cover spans the cut it can see
        left = left or (half, right[1])
        right = right or (half, left[1])
        # the rim reading stops at the probe: the beside value is read
        # from the full probe window past the rim, not cut at ``reach``
        dl = max(left[0], half)
        dr = max(right[0], half)
        zl_b = float(np.nanmax(zl[(d >= dl) & (d <= dl + probe)]))
        zr_b = float(np.nanmax(zr[(d >= dr) & (d <= dr + probe)]))
        out.append(_Section(float(s), (q.x, q.y), (nx, ny), dl, dr,
                            max(left[1], zl_b), max(right[1], zr_b)))
    return out


def section_runs(secs: _t.Sequence, station_m: float = _STATION_M) -> list[list]:
    """A bore's sections in RUNS OF CONSECUTIVE STATIONS (#1996,
    ``geom/station_runs``): a station that reads no cut is not covered
    ground, and neither a footprint (:func:`_ribbon`) nor the ground beside
    it (:func:`_ground_at`) ever spans more than one dropped station."""
    return _station_runs(secs, station_m)


def _ribbon(secs: list[_Section]):
    """The plan polygon a bore's sections span (rim to rim)."""
    if len(secs) < 2:
        return None
    left = [(c.foot[0] + c.normal[0] * c.dl, c.foot[1] + c.normal[1] * c.dl) for c in secs]
    right = [(c.foot[0] - c.normal[0] * c.dr, c.foot[1] - c.normal[1] * c.dr) for c in secs]
    poly = Polygon(left + right[::-1]).buffer(0)
    return poly if not poly.is_empty else None


def _ground_at(p: Point, ln: LineString, secs: list[_Section]) -> float | None:
    """The ground beside the cover at ``p``, interpolated along and across."""
    s = ln.project(p)
    ss = [c.s for c in secs]
    k = int(np.clip(np.searchsorted(ss, s), 1, len(ss) - 1))
    a, b = secs[k - 1], secs[k]
    w = 0.0 if b.s <= a.s else min(1.0, max(0.0, (s - a.s) / (b.s - a.s)))

    def lerp(u, v):
        return u + w * (v - u)
    q = ln.interpolate(s)
    nx, ny = lerp(a.normal[0], b.normal[0]), lerp(a.normal[1], b.normal[1])
    off = (p.x - q.x) * nx + (p.y - q.y) * ny
    dl, dr = lerp(a.dl, b.dl), lerp(a.dr, b.dr)
    t = min(1.0, max(0.0, (off + dr) / max(dl + dr, 1e-6)))
    zr, zl = lerp(a.zr, b.zr), lerp(a.zl, b.zl)
    return zr + t * (zl - zr)


def ground_beside(at, ln: LineString, secs: list[_Section]) -> float | None:
    """THE GROUND BESIDE THE COVER at ``at`` (a point or ``(x, y)``) over
    the bore ``ln`` read by ``secs`` (:func:`covered_cuts`) — the one
    reading every lift and the edge bridge's deck level
    (``planar/bridge_span``) take."""
    if not secs:
        return None
    if len(secs) == 1:
        return max(secs[0].zl, secs[0].zr)
    return _ground_at(at if isinstance(at, Point) else Point(at), ln, secs)


#: half the width of a walled mouth edge's strip (metres): the identity
#: grid's own tolerance, so a vertex ON the pavement's edge stands in it
_EDGE_HALF_M = _PAVEMENT_TOL_M


def _bridge_piece(br, ribs, covers):
    """An EDGE BRIDGE's walled mouth (owner RULINGS 2026-10-27r, 2026-10-28d
    Q213 / Q214; ``planar/bridge_span``): its BACK (a strip the identity
    tolerance wide) and the open cut beyond it — the object's whole plan
    (the back long, where no highway runs beneath too) and the cut its
    bores' ribbons read past the back (both carriageways and the median) —
    off the cover.  One piece per back.  Never further: a road bridge over
    the trench beyond the object is a deck, not the ground below the
    wall."""
    back = br.back_line
    ux, uy = br.toward
    reach = max((-(x - back.coords[0][0]) * ux - (y - back.coords[0][1]) * uy
                 for x, y in br.plan), default=0.0) + 1.0
    far = max([g.length for g in ribs.values()] or [0.0]) + reach
    ext = Polygon(list(back.coords) + [(x - ux * far, y - uy * far)
                                       for x, y in reversed(back.coords)]).buffer(0)
    cut = unary_union([rib for bid, rib in ribs.items() if bid in br.bores]
                      or [Polygon()]).intersection(ext)
    beyond = unary_union([Polygon(br.plan), cut]).difference(covers)
    piece = unary_union([back.buffer(_EDGE_HALF_M), beyond])
    parts = [g for g in getattr(piece, "geoms", [piece])
             if g.geom_type == "Polygon" and g.area > 0.0 and g.intersects(back)]
    return [([(round(x, 2), round(y, 2)) for x, y in g.exterior.coords],
             round(br.depth_m, 2), br.resource) for g in parts]


def _mouth_walls(cuts, pav, objects, depth_min: float, bridges=(), covers=None, ribs=None,
                 portals=(), dem=None, claimed=None):
    """The walled mouths: per mouth (the deck's edge where the pavement and
    the edge bridges' cover end) where a pack object reaching ``depth_min``
    under its own zero (a portal) stands within the cut, ONE piece — that
    edge (a strip the identity tolerance wide: the deck's last vertices
    stand in it) and the OPEN CUT beyond it off the cover, as wide as the
    cut's own section there (rim to rim, :class:`_Section`): the road in it
    runs at its floor.  An edge bridge's back is ONE piece of its own
    (:func:`_bridge_piece`).  ``portals`` (``airport/cut_portal``) wall a
    mouth they stand at with the cut's depth there (:func:`_portal_depth`),
    and each such mouth is appended to ``claimed`` (:func:`_claimed_mouth`).
    ``[(ring, depth, resource)]``."""
    covered = pav if covers is None or covers.is_empty else unary_union([pav, covers])
    # ``cuts`` are clipped to the PAVEMENT (the deck): a mouth is where the
    # pavement ends and no edge bridge's cover carries the deck on
    out = []
    backs = []
    for br in bridges:
        out.extend(_bridge_piece(br, ribs or {}, covered))
        backs.append(br.back_line.buffer(1.0))
    backs_u = unary_union(backs) if backs else None
    deep = []
    for o in objects or ():
        box = getattr(o, "plan_bbox", None)
        lo = getattr(o, "solid_min_z", None)
        if box is None or lo is None or getattr(o, "anchor_z", None) is None:
            continue
        depth = float(o.anchor_z) + float(getattr(o, "agl_m", 0.0) or 0.0) - float(lo)
        if depth >= depth_min:
            deep.append((box, depth, str(o.path)))
    if not deep and not portals:
        return out
    end = covered.boundary.buffer(0.1)
    for b, secs, rib, _pr in cuts:
        mouth = rib.boundary.intersection(end)
        for seg in getattr(mouth, "geoms", [mouth]):
            if seg.is_empty or seg.length < 1.0:
                continue
            if backs_u is not None and seg.difference(backs_u).length < 1.0:
                continue                    # an edge bridge's back: its own piece
            sec = min(secs, key=lambda c: seg.distance(Point(c.foot))) if secs else None
            reach = max(sec.dl, sec.dr) if sec is not None else 0.0
            cut = seg.buffer(reach).difference(covered) if reach > 0.0 else None
            walls = [(d, p) for box, d, p in deep
                     if box.intersects(seg) or (cut is not None and box.intersects(cut))]
            mine = [cp for cp in portals if sec is not None and (cp.plan.intersects(seg) or (
                cut is not None and cp.plan.intersects(cut)))]
            walls += [(_portal_depth(cp, sec, dem), cp.resource) for cp in mine]
            if mine and claimed is not None:
                claimed.append(_claimed_mouth(b, seg, mine[0]))
            if not walls:
                continue
            depth, path = max(walls)
            piece = unary_union([seg.buffer(_EDGE_HALF_M)] + ([cut] if cut is not None else []))
            for g in getattr(piece, "geoms", [piece]):
                if g.geom_type == "Polygon" and g.area > 0.0 and g.intersects(seg):
                    out.append(([(round(x, 2), round(y, 2)) for x, y in g.exterior.coords],
                                round(depth, 2), path))
    return out


def _claimed_mouth(b: Bore, seg, cp) -> tuple[tuple[int, ...], tuple[float, float], str]:
    """``(bore way ids, mouth point, portal object id)``: the point of the
    walled edge ``seg`` nearest the bore's axis (where the axis crosses it)."""
    p = nearest_points(seg, b.line)[0]
    return (tuple(int(w.id) for w in b.ways), (round(p.x, 2), round(p.y, 2)),
            str(cp.object_id))


def _wall_line_mouths(claimed: list, classification, law: Law, portals, bores) -> list:
    """R3 (spec katl-portal-foot-review-20261209): a bore of a portal in a
    cut is claimed where it leaves the deck onto the portal's foot, in the
    middle of the stand-off gap (``planar/portal_foot.foot_mouths``); that
    claim replaces the footprint edge's (:func:`_claimed_mouth`) for the
    same bore and portal unless the two lie within the identity spacing."""
    from ..law.tables import snap_margin_m
    from .portal_foot import foot_cells, foot_mouths
    from .structure_approach import standing_cover
    cells, _gap, polys = standing_cover(classification)
    feet = foot_mouths(portals, foot_cells(cells, polys), bores,
                       float(law.tables.zones.adjacent_ground.groundside_cutback_m)
                       + snap_margin_m(law), float(law.tables.emit.design.edge_grid_m))
    tol = float(law.tables.emit.identity.min_distinct_spacing_m)

    def same(m, f) -> bool:
        return (m[0], m[2]) == (f[0], f[2])

    out = []
    for m in claimed:           # a foot claim of its bore elsewhere replaces it
        if not any(same(m, f) for f in feet) or any(
                same(m, f) and math.dist(m[1], f[1]) <= tol for f in feet):
            out.append(m)
    return out + [f for f in feet
                  if not any(same(m, f) and math.dist(m[1], f[1]) <= tol for m in out)]


def _portal_depth(cp, sec: _Section, dem) -> float:
    """A portal in a cut's depth at the mouth read by ``sec``: the ground
    beside the cover there less the DEM's floor at the section's foot,
    capped by the portal's own solid (#2120 R2 P2)."""
    solid = float(cp.top_y - cp.bottom_y)
    floor = float(dem_z_many(dem, np.array([sec.foot[0]]), np.array([sec.foot[1]]))[0]) \
        if dem is not None else math.nan
    if not math.isfinite(floor):
        return round(min(float(cp.depth_m), solid), 2)
    return round(max(0.0, min(max(sec.zl, sec.zr) - floor, solid)), 2)


def _portal_deck(classification, law: Law, pav, portals):
    """THE TUNNEL'S DECK beside the airside (owner RULINGS 2026-12-09g): the
    deck pages (``classify/portal_deck.deck_pages``) off the portals' plans,
    grown by the identity tolerance like ``pav``; empty where none."""
    from ..classify.portal_deck import deck_pages
    from ..law.tables import road_family_roles
    from .structure_approach import standing_cover
    plans = [cp.plan for cp in portals or ()]
    if not plans:
        return Polygon()
    cells, _gap, polys = standing_cover(classification)
    reach = float(law.tables.structures.tunnel.covered_rim_search_m)
    got = deck_pages(cells, polys, pav, plans, frozenset(road_family_roles(law)),
                     reach, _PAVEMENT_TOL_M)
    if not got:
        return Polygon()
    deck = unary_union([polys[i] for i in got]).difference(unary_union(plans))
    return deck.buffer(_PAVEMENT_TOL_M)


def _cover_runs(br, cuts) -> set[int]:
    """The runs (indices into ``cuts``) an edge bridge's cover joins: its
    bores' runs whose ribbon meets the cover, else the nearest one — never
    a run of the same bore a kilometre down the line (#1996)."""
    mine = [k for k, (b, _s, _r) in enumerate(cuts) if bore_id(b) in br.bores]
    hit = {k for k in mine if cuts[k][2].intersects(br.cover)}
    if hit or not mine:
        return hit
    return {min(mine, key=lambda k: cuts[k][2].distance(br.cover))}


def _generated_bores(decks, mapped: set[str]) -> list[tuple[Bore, float]]:
    """``(bore, least cut)`` of every road a GENERATED deck covers that no
    mapped tunnel way already is, the cut read down to the deck's floor
    depth (``DeckBridge.covered``, spec 2123)."""
    from ..model.airport import OsmWay
    out = []
    for d in decks:
        if getattr(d, "witness", "") != "generated":
            continue
        for rid, tags, pts in getattr(d, "covered", ()) or ():
            if str(rid) in mapped or len(pts) < 2:
                continue
            w = OsmWay(rid, "highway", tuple(pts), False, dict(tags))
            out += [(b, float(d.floor_min_m) or None) for b in chains([w])]
    return out


def covered_cuts(airport, classification, law: Law, decks: _t.Sequence = ()):
    """``(cuts, pav)``: every mapped bore under airside pavement whose DEM
    reads a cut the mouth depth deep — ``(bore, sections, ribbon)`` PER RUN
    of consecutive stations (:func:`section_runs`, #1996: a bore may give
    several), the ribbon rim to rim and NOT yet clipped — and the airside pavement union
    (grown by the identity tolerance) they are clipped to; ``([], None)``
    where there is none.  The edge bridges (``planar/bridge_span``) and
    :func:`covered_ground` read the same cuts."""
    dem = getattr(airport, "dem", None)
    tn = law.tables.structures.tunnel
    ways = [w for w in getattr(airport, "osm_ways", ())
            if is_tunnel(w, tn.admitted_values) and len(w.points) >= 2]
    # spec 2123 A3: a GENERATED deck's covered roads are covered ground --
    # its cover is ours, never a pack's, and the DEM carries their floor
    gen = _generated_bores(decks, {str(w.id) for w in ways})
    if dem is None or not (ways or gen) or not classification.cells:
        return [], None
    airside = airside_cover(classification, law)
    pack_decks = [d for d in decks if getattr(d, "witness", "") != "generated"]
    served = [(b, None) for b in (_served(chains(ways), airside,
                                          float(tn.terrain_cover_min_m), pack_decks)
                                  if ways else [])] + gen
    cuts = []
    for b, rise in served:
        for run in section_runs(_sections(dem, b, law, rise)):
            rib = _ribbon(run)
            if rib is not None:
                cuts.append((b, run, rib))
    if not cuts:
        return [], None
    return cuts, unary_union(airside).buffer(_PAVEMENT_TOL_M)


def covered_ground(airport, classification, law: Law, xs: np.ndarray, ys: np.ndarray,
                   zs: np.ndarray, objects=(), bridges=(), decks=(), portals=()
                   ) -> tuple[np.ndarray, CoveredGround]:
    """``zs`` with every vertex inside the covered footprint lifted to the
    ground beside the cover (never lowered), and the report (with the
    walled mouth edges, :func:`_mouth_walls`, read off ``objects`` —
    ``planar/basins.read_objects`` — and the edge ``bridges``,
    ``planar/bridge_span.edge_bridges``, whose cover is covered ground
    too, and the ``portals`` in a cut, ``airport/cut_portal``)."""
    rep = CoveredGround()
    tn = law.tables.structures.tunnel
    cuts, pav = covered_cuts(airport, classification, law, decks)
    if not cuts:
        return zs, rep
    # RULINGS 2026-12-09g: the groundside pages between the airside and a
    # portal in a cut are the tunnel's deck -- covered ground to the
    # portal's back face (``classify/portal_deck``)
    pav = unary_union([pav, _portal_deck(classification, law, pav, portals)])
    # THE COVER ENDS WHERE ITS PAVEMENT ENDS: the cut's ribbon is clipped to
    # the airside pavement over it (grown by the identity grid), so the open
    # cut beyond the deck's edge — the road at its floor, the bank — keeps
    # the DEM even where the mapped bore ends a few metres past the portal.
    # ...AND WHERE AN EDGE BRIDGE'S SPAN ENDS: its cover (the ground between
    # the pavement and the bridge's back, owner RULINGS 2026-10-27l / 27r,
    # 2026-10-28d Q212) is covered ground over every bore it edges, inside
    # the ribbon or not
    covers = unary_union([br.cover for br in bridges]) if bridges else None
    ribs: dict[str, _t.Any] = {}
    for b, _secs, rib in cuts:
        bid = bore_id(b)
        ribs[bid] = rib if bid not in ribs else unary_union([ribs[bid], rib])
    region = []
    paved = []
    for k, (b, secs, rib) in enumerate(cuts):
        own = [br.cover for br in bridges if k in _cover_runs(br, cuts)]
        under = rib.intersection(pav)
        region.append((b, secs, unary_union([under, *own])))
        if not under.is_empty:
            paved.append((b, secs, under, None))
    cuts = [(b, secs, r, prep(r)) for b, secs, r in region if not r.is_empty]
    if not cuts:
        return zs, rep
    fp = unary_union([c[2] for c in cuts])
    rep.area_m2 = float(fp.area)
    rep.rings = [[(round(x, 2), round(y, 2)) for x, y in g.exterior.coords]
                 for g in getattr(fp, "geoms", [fp]) if g.geom_type == "Polygon"]
    rep.bores = list(dict.fromkeys(bore_id(b) for b, *_r in cuts))
    rep.mouth_walls = _mouth_walls(paved, pav, objects, float(tn.mouth_depth_m), bridges,
                                   covers, ribs, portals, getattr(airport, "dem", None),
                                   claimed=rep.portal_mouths)
    if portals:
        rep.portal_mouths[:] = _wall_line_mouths(rep.portal_mouths, classification, law,
                                                 portals, [c[0] for c in cuts])
    out = np.array(zs, dtype=float, copy=True)
    minx, miny, maxx, maxy = fp.bounds
    box = (xs >= minx) & (xs <= maxx) & (ys >= miny) & (ys <= maxy)
    for v in np.nonzero(box)[0]:
        p = Point(float(xs[v]), float(ys[v]))
        zs_in = [ground_beside(p, b.line, secs) for b, secs, _rib, pr in cuts
                 if pr.contains(p)]
        zs_in = [z for z in zs_in if z is not None]
        if not zs_in:
            continue
        rep.vertices_in += 1
        z = max(zs_in)
        here = float(out[v])
        if math.isnan(here) or z > here:
            lift = z - (0.0 if math.isnan(here) else here)
            out[v] = z
            rep.vertices_lifted += 1
            if lift > rep.max_lift_m:
                rep.max_lift_m, rep.max_lift_xy = lift, (p.x, p.y)
    return out, rep
