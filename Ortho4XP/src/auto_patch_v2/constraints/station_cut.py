"""THE STATION'S CUT, LEVELLED BETWEEN THE STAGES (owner RULINGS 2026-12-16b
as amended 05:52Z; ``planar/station_cut`` derives the record and its cells).

After the group seats (``constraints/group_seat``: every group's zero
``z0``) and with stage 1's airside solved, each station cut's floor is
known along its path (``geom/carve_profile.floor_profile``, the deck carve's
own):

* over the STATION's stretch its pad's level ``z0 + y`` -- the level the
  ways weld to at the pad's edge (no hold of its own: the pad is the
  group's, pinned by its seat);
* under a PACK ROAD DECK ``z0 + low - clearance`` (its underside map's
  lowest slab low, in its group's frame);
* under a TAXIWAY BRIDGE stage 1's lowest pavement level over the stretch
  less the deck slab (``[deck_gen] thickness_m``) and the clearance;
* between them each ramp at the strictest law of the ways in the cut at
  that station (the rail's 1.25 % while a rail runs, the roads' cap past its
  end), rising toward the ground and sinking again where the next deck asks
  (owner 05:48Z: "the terrain rises and then falls to go under it"), and
  back to the ground past the last, with vertical curves; never over the
  survey (a cut, never a fill).

Across the path the floor fills the band (the joint corridor of the ways),
then the bank (``model/station_cut.cut_bank_slope``) to the ground.  Every
vertex the cut does not take stands as a KERB: the cut never comes nearer
it than the bank's slope from its level (the cone it throws down,
``constraints/deck_carve._kerb``'s, read over all of them) -- the airside
at stage 1's level, a pad its seat holds at its pin, a structure, a stage-1
or earlier stage-2 constant at its value, and a road off the band (a road
crossing the bank keeps its own rows) at its ground.  Every groundside
vertex the cut stands under takes its level as a stage-2 constant
(``stage2_fixed``).  Nothing outside the band and its banks moves.
Nothing here names an airport.
"""
from __future__ import annotations

import functools
import math
import typing as _t

import numpy as np

from ..geom.carve_profile import PathFrame, floor_profile, smoothed
from ..model.station_cut import BRIDGE, DECK, PARALLEL_COS, STATION, cut_bank_slope

__all__ = ["REPORT_KEY", "station_cut_levels"]

#: the rewrite's report key (``pipeline/build._stage2_rewrite``)
REPORT_KEY = "station_cut"

#: a vertex the cut stands this far under its ground is the cut's (m)
_UNDER_M = 0.01
#: a band-edge vertex stands this far off its line at most (the identity
#: lattice's snap, as ``constraints/deck_carve._SNAP_M``)
_SNAP_M = 0.5
#: the ramp is designed at this share of its cap (``deck_carve._CAP_SHARE``)
_CAP_SHARE = 0.95


def _seat_rows(cs: _t.Any) -> tuple[set[int], dict[int, float]]:
    """``(held, pinned)``: the vertices a group seat's rows hold
    (``group_seat:g<gid>``), and the level each one-vertex pin sets
    (``z0 + y_k``)."""
    held: set[int] = set()
    pins: dict[int, float] = {}
    for r in getattr(cs, "linears", ()) or ():
        ins = getattr(getattr(r, "source", None), "inputs", ()) or ()
        if not (ins and str(ins[0]).startswith("group_seat:")):
            continue
        held.update(int(v) for v, _c in r.terms)
        if len(r.terms) == 1 and r.hi is not None and float(r.terms[0][1]) > 0.0:
            pins[int(r.terms[0][0])] = float(r.hi) / float(r.terms[0][1])
    return held, pins


def _station_level(pm, ring, pins: _t.Mapping[int, float]) -> "float | None":
    """THE WELD (amended 05:52Z): the level the group's seat pins the
    station's own pad at -- the median pin of the pad vertices inside the
    station's footprint -- or ``None`` where no pin stands there."""
    from shapely.geometry import Point, Polygon
    from shapely.prepared import prep
    if len(ring) < 3:
        return None
    poly = prep(Polygon(ring).buffer(0.5))
    zs = [z for v, z in pins.items() if v in pm.vertices
          and poly.contains(Point(pm.vertices[v].xy))]
    return float(np.median(zs)) if zs else None


def _bridge_top(pm, ring, levels: _t.Mapping[int, float]) -> "float | None":
    """Stage 1's lowest pavement level inside the bridge's ``ring``."""
    from shapely.geometry import Point, Polygon
    from shapely.prepared import prep
    if len(ring) < 3:
        return None
    poly = prep(Polygon(ring).buffer(0.5))
    zs = [float(z) for v, z in levels.items()
          if v in pm.vertices and poly.contains(Point(pm.vertices[v].xy))]
    return min(zs) if zs else None


def _floors(cut, pm, law, z0: _t.Mapping[int, float], levels,
            pins: _t.Mapping[int, float]) -> tuple[list, list]:
    """``([(s0, s1, floor)], report rows)`` of the cut's stretches; a
    stretch whose level is unread is left out (reported)."""
    slab = float(law.tables.structures.deck_gen.thickness_m)
    out, rows = [], []
    for st in cut.stretches:
        weld = _station_level(pm, st.ring, pins) if st.kind == STATION else None
        if weld is not None:
            f, src = weld, {"pad": round(weld, 3)}
        elif st.kind in (STATION, DECK):
            if st.gid not in z0:
                rows.append({"kind": st.kind, "key": st.key, "status": "unseated"})
                continue
            f = z0[st.gid] + st.y - st.clearance_m
            src = {"z0": round(z0[st.gid], 3), "y": st.y}
        elif st.kind == BRIDGE:
            top = _bridge_top(pm, st.ring, levels)
            if top is None:
                rows.append({"kind": st.kind, "key": st.key, "status": "no pavement read"})
                continue
            f = top - slab - st.clearance_m
            src = {"top": round(top, 3)}
        else:
            continue
        out.append((st.s[0], st.s[1], f))
        rows.append({"kind": st.kind, "key": st.key, "s": [round(st.s[0], 1), round(st.s[1], 1)],
                     "floor": round(f, 3), "clearance": st.clearance_m, **src})
    return out, rows


def _vertex_kinds(pm, law, vids, frame=None, in_band=None) -> tuple[np.ndarray, np.ndarray]:
    """``(corridor, kept)`` per vertex of ``vids``.  ``corridor``: it stands
    on road ribbons only of the corridor's ways -- a ribbon heading with the
    path (``frame``) that the band touches (``in_band(xy)``) is the
    corridor's WHOLE, its every vertex on the floor (a ribbon never splits
    at the band's edge).  ``kept``: it stands on a face the cut never takes
    -- a pad (a riser strip ``#strip`` is not a pad here: it is the ground
    between two levels), a structure, or a road ribbon that is not the
    corridor's (one crossing the path, or one running beside the band: it
    keeps its ground and the cut yields to it)."""
    from ..law.tables import family, is_structure_role
    from ..model.planar import STRIP_SUFFIX
    roads = set(family(law, "road_cross_section").roles)
    corridor, kept = np.zeros(len(vids), bool), np.zeros(len(vids), bool)
    mine: dict[int, bool] = {}

    def _corridor(i, f) -> bool:
        if i not in mine:
            vs = [pm.vertices[v].xy for v in pm.ring_vertices(f.ring)]
            mine[i] = (frame is None or _runs_with(vs, frame)) and (
                in_band is None or any(in_band(xy) for xy in vs))
        return mine[i]

    for k, v in enumerate(vids):
        fs = [(f, pm.faces[f]) for f in pm.vertices[v].incident_faces if f in pm.faces]
        rs = [(i, f) for i, f in fs if f.role in roads]
        hard = any((f.role == "building" and not str(f.ref).endswith(STRIP_SUFFIX))
                   or (f.role in law.tables.precedence.roles and is_structure_role(law, f.role))
                   for _i, f in fs)
        ours = bool(rs) and all(_corridor(i, f) for i, f in rs)
        corridor[k] = ours and not hard
        kept[k] = hard or (bool(rs) and not ours)
    return corridor, kept


def _runs_with(xy, frame) -> bool:
    """Whether the ribbon ring ``xy`` heads with the path where it stands
    (its long side within :data:`PARALLEL_COS` of the path's tangent
    there)."""
    from shapely.geometry import Polygon
    if len(xy) < 3:
        return True
    box = Polygon(xy).minimum_rotated_rectangle
    c = list(getattr(box, "exterior", box).coords)
    if len(c) < 4:
        return True
    e = [(c[i + 1][0] - c[i][0], c[i + 1][1] - c[i][1]) for i in range(2)]
    dx, dy = max(e, key=lambda q: math.hypot(*q))
    n = math.hypot(dx, dy)
    if n < 1e-6:
        return True
    p = box.centroid
    sv, _n = frame.project_signed(np.array([p.x]), np.array([p.y]))
    _xy, (ux, uy) = frame.at(float(sv[0]))
    return abs(dx * ux + dy * uy) / n >= PARALLEL_COS


def _in_band(frame, bs, blo, bhi, xy) -> bool:
    """Whether ``xy`` stands on the band ``(bs, blo, bhi)`` along ``frame``."""
    sq, nq = frame.project_signed(np.array([xy[0]]), np.array([xy[1]]))
    return bool(np.interp(sq[0], bs, blo) - _SNAP_M <= nq[0]
                <= np.interp(sq[0], bs, bhi) + _SNAP_M)


def _from_floor(xs, ys, on, fz, bank: float) -> np.ndarray:
    """Per vertex the level the floor's cone allows it (``fz + bank * d`` to
    the nearest floor vertices ``on``), ``inf`` off every cone."""
    from scipy.spatial import cKDTree
    out = np.full(len(xs), math.inf)
    if not on.any():
        return out
    pts = np.column_stack([xs, ys])
    tree = cKDTree(pts[on])
    d, j = tree.query(pts, k=min(16, int(on.sum())))
    d, j = np.atleast_2d(d.T).T if d.ndim == 1 else d, np.atleast_2d(j.T).T if j.ndim == 1 else j
    return np.min(fz[on][j] + bank * d, axis=1)


def _kerbs(pm, pts: _t.Mapping[int, float]):
    """``(KD tree, z)`` over ``pts`` (vertex -> the level it stands at), or
    ``None``."""
    from scipy.spatial import cKDTree
    if not pts:
        return None
    vs = list(pts)
    return (cKDTree(np.asarray([pm.vertices[v].xy for v in vs], dtype=np.float64)),
            np.asarray([pts[v] for v in vs], dtype=np.float64))


def _cone(kerb, xy, bank: float, reach: float) -> float:
    """The lowest level the kerbs' cones allow at ``xy`` (``-inf`` clear)."""
    if kerb is None:
        return -math.inf
    tree, kz = kerb
    d, j = tree.query(xy, k=min(48, len(kz)), distance_upper_bound=reach)
    d, j = np.atleast_1d(d), np.atleast_1d(j)
    ok = np.isfinite(d)
    if not ok.any():
        return -math.inf
    return float(np.max(kz[j[ok]] - bank * d[ok]))


def station_cut_levels(pm, law, cs, levels: _t.Mapping[int, float],
                       seats: _t.Iterable[_t.Mapping[str, _t.Any]],
                       fixed: _t.Mapping[int, float] = _t.cast(_t.Mapping[int, float], {}),
                       free: _t.Collection[int] = ()
                       ) -> tuple[dict[int, float], dict[str, _t.Any]]:
    """``(vertex -> stage-2 constant, report)`` (module doc).  ``levels``:
    stage 1's levels (the airside and the join's; a vertex of them not in
    ``free`` is a stage-2 constant already); ``seats``: the group seats'
    records; ``fixed``: the stage-2 constants a rewrite before this one
    set."""
    from ..law.tables import airside_stage_roles
    cuts = tuple(getattr(pm, "station_cuts", ()) or ())
    rep: dict[str, _t.Any] = {"cuts": []}
    if not cuts:
        return {}, rep
    z0 = {int(s["gid"]): float(s["z0"]) for s in seats if s.get("z0") is not None}
    bank = cut_bank_slope(law)
    air_roles = set(airside_stage_roles(law))
    air = {v for f in pm.faces.values() if f.role in air_roles
           for v in _face_vs(pm, f)}
    held, pins = _seat_rows(cs)
    skip = air | (set(levels) - set(free)) | set(fixed) | held
    out: dict[int, float] = {}
    for cut in cuts:
        st, rows = _floors(cut, pm, law, z0, levels, pins)
        row: dict[str, _t.Any] = {"station": cut.station, "stretches": rows}
        rep["cuts"].append(row)
        if not any(r.get("kind") == STATION and "floor" in r for r in rows):
            row["status"] = "station unseated: no cut"
            continue
        frame = PathFrame(cut.path)
        s = np.array([t[0] for t in cut.terrain])
        r = smoothed([t[1] for t in cut.terrain])
        z = floor_profile(s, r, st, np.asarray(cut.caps) * _CAP_SHARE, cut.rate)
        bs = np.array([b[0] for b in cut.band])
        blo, bhi = np.array([b[1] for b in cut.band]), np.array([b[2] for b in cut.band])
        depth = float(np.max(r - z)) if len(z) else 0.0
        reach = float(max(np.max(-blo), np.max(bhi))) + max(depth, 0.0) / bank + 2.0
        vids = list(pm.vertices)
        xs = np.array([pm.vertices[v].xy[0] for v in vids])
        ys = np.array([pm.vertices[v].xy[1] for v in vids])
        ends = np.vstack([frame.a, frame.a + frame.d])
        (x0, y0), (x1, y1) = np.min(ends, axis=0) - reach, np.max(ends, axis=0) + reach
        idx = np.nonzero((xs >= x0) & (xs <= x1) & (ys >= y0) & (ys <= y1))[0]
        if not len(idx):
            continue
        near = [vids[int(i)] for i in idx]
        sv, nv = frame.project_signed(xs[idx], ys[idx])
        fz = np.interp(sv, s, z)
        lo, hi = np.interp(sv, bs, blo) - _SNAP_M, np.interp(sv, bs, bhi) + _SNAP_M
        corridor, kept = _vertex_kinds(pm, law, near, frame,
                                       functools.partial(_in_band, frame, bs, blo, bhi))
        on_band = ((nv >= lo) & (nv <= hi)) | corridor
        # the bank rises from the floor's own edge (a corridor ribbon past the
        # band line is floor): the lowest the floor's cones allow
        lev = np.where(on_band, fz, _from_floor(xs[idx], ys[idx], on_band, fz, bank))
        dem = np.array([math.inf if pm.vertices[v].dem_z is None else float(pm.vertices[v].dem_z)
                        for v in near])
        take = np.array([v not in skip for v in near]) & ~kept \
            & (np.minimum(dem, lev) < dem - _UNDER_M)
        # the kerbs: every vertex near the cut it does not take, at the level
        # it stands at (module doc)
        kerb = _kerbs(pm, {v: (levels.get(v) if v in levels else fixed.get(v, pins.get(v, dem[k])))
                           for k, v in enumerate(near) if not take[k] and math.isfinite(dem[k])})
        n_floor = n_bank = n_kerb = 0
        deepest = 0.0
        for k in np.nonzero(take)[0]:
            v, g = near[int(k)], float(dem[k])
            cut_z = min(g, float(lev[k]))
            # a corridor ribbon is the floor's own: the ways weld to it whole
            lo_k = -math.inf if corridor[k] else _cone(kerb, pm.vertices[v].xy, bank,
                                                       (g - cut_z) / bank + 1e-6)
            if lo_k > cut_z:
                n_kerb += 1
                cut_z = min(g, lo_k)
                if not cut_z < g - _UNDER_M:
                    continue
            out[v] = round(cut_z, 4)
            deepest = max(deepest, g - cut_z)
            n_floor += int(on_band[k])
            n_bank += int(not on_band[k])
        under = r - z > 0.05
        g_ = np.abs(np.diff(z)) / np.maximum(np.diff(s), 1e-9)
        g_ = g_[under[:-1] & under[1:]]
        row.update(floor_vertices=n_floor, bank_vertices=n_bank, kerb_raised=n_kerb,
                   deepest_m=round(deepest, 2),
                   max_grade=round(float(g_.max()), 4) if len(g_) else 0.0,
                   floor_min=round(float(z.min()), 3))
    rep["moved"] = len(out)
    return out, rep


def _face_vs(pm, f) -> set[int]:
    from ..model.planar import face_vertex_set
    return face_vertex_set(pm, f)


def log_line(icao: str, rep: _t.Mapping[str, _t.Any]) -> str:
    """One line per cut for the build log ('' with none)."""
    parts = []
    for c in rep.get("cuts", ()):
        st = "; ".join(f"{r['kind']} {r['key']} " + (f"floor {r['floor']}" if "floor" in r
                                                      else r.get("status", ""))
                       for r in c["stretches"])
        parts.append(f"[{icao}] station cut {c['station']} (RULINGS 2026-12-16b): {st}; "
                     f"{c.get('floor_vertices', 0)} floor / {c.get('bank_vertices', 0)} bank "
                     f"vertices, deepest {c.get('deepest_m', 0)} m, max grade "
                     f"{c.get('max_grade', 0)} {c.get('status', '')}")
    return "\n".join(parts)
