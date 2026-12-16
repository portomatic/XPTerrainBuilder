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
then the bank at 1V:1.5H (``model/deck_bank``) to the ground; a bank never
undercuts the airside (the cone the stage-1 pavement throws down at the
bank's slope, ``constraints/deck_carve._kerb``).  Every groundside vertex
the cut stands under takes that level as a stage-2 constant
(``stage2_fixed``) -- never an airside vertex, a stage-1 constant, a pad's
vertex its seat holds, or a road vertex on a bank (a road crossing the
bank keeps its own rows).  Nothing outside the band and its banks moves.
Nothing here names an airport.
"""
from __future__ import annotations

import math
import typing as _t

import numpy as np

from ..geom.carve_profile import PathFrame, floor_profile, smoothed
from ..model.deck_bank import deck_bank_slope
from ..model.station_cut import BRIDGE, DECK, STATION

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


def _vertex_kinds(pm, law, vids) -> tuple[np.ndarray, np.ndarray]:
    """``(road, building)`` per vertex of ``vids``: it stands on a road
    ribbon; on a pad and on nothing but pads (a riser strip ``#strip`` is
    not a pad here: it is the ground between two levels)."""
    from ..law.tables import family
    from ..model.planar import STRIP_SUFFIX
    roads = set(family(law, "road_cross_section").roles)
    road, bld = np.zeros(len(vids), bool), np.zeros(len(vids), bool)
    for k, v in enumerate(vids):
        fs = [pm.faces[f] for f in pm.vertices[v].incident_faces if f in pm.faces]
        road[k] = any(f.role in roads for f in fs)
        bld[k] = any(f.role == "building" and not str(f.ref).endswith(STRIP_SUFFIX)
                     for f in fs)
    return road, bld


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
    from .deck_carve import _kerb
    cuts = tuple(getattr(pm, "station_cuts", ()) or ())
    rep: dict[str, _t.Any] = {"cuts": []}
    if not cuts:
        return {}, rep
    z0 = {int(s["gid"]): float(s["z0"]) for s in seats if s.get("z0") is not None}
    bank = deck_bank_slope(law)
    air_roles = set(airside_stage_roles(law))
    air = {v for f in pm.faces.values() if f.role in air_roles
           for v in _face_vs(pm, f)}
    kerb = _kerb(pm, air, levels)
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
        reach = float(max(np.max(-blo), np.max(bhi))) + 40.0
        vids = [v for v in pm.vertices if v not in skip]
        xs = np.array([pm.vertices[v].xy[0] for v in vids])
        ys = np.array([pm.vertices[v].xy[1] for v in vids])
        ends = np.vstack([frame.a, frame.a + frame.d])
        (x0, y0), (x1, y1) = np.min(ends, axis=0) - reach, np.max(ends, axis=0) + reach
        m = (xs >= x0) & (xs <= x1) & (ys >= y0) & (ys <= y1)
        idx = np.nonzero(m)[0]
        if not len(idx):
            continue
        sv, nv = frame.project_signed(xs[idx], ys[idx])
        fz = np.interp(sv, s, z)
        lo, hi = np.interp(sv, bs, blo) - _SNAP_M, np.interp(sv, bs, bhi) + _SNAP_M
        lev = fz + bank * np.maximum(0.0, np.maximum(nv - hi, lo - nv))
        on_band = (nv >= lo) & (nv <= hi)
        road, bld = _vertex_kinds(pm, law, [vids[int(i)] for i in idx])
        n_floor = n_bank = n_kerb = 0
        deepest = 0.0
        for k, i in enumerate(idx):
            v = vids[int(i)]
            if bld[k] or (road[k] and not on_band[k]):
                continue
            g = pm.vertices[v].dem_z
            g = math.inf if g is None else float(g)
            cut_z = min(g, float(lev[k]))
            if not cut_z < g - _UNDER_M:
                continue
            if kerb is not None and not on_band[k]:
                tree, kz = kerb
                d, j = tree.query(pm.vertices[v].xy, k=min(24, len(kz)))
                lo_k = float(np.max(np.atleast_1d(kz[j]) - bank * np.atleast_1d(d)))
                if lo_k > cut_z:
                    n_kerb += 1
                    cut_z = min(g, lo_k)
                    if not cut_z < g - _UNDER_M:
                        continue
            out[v] = round(cut_z, 4)
            deepest = max(deepest, g - cut_z)
            n_floor += int(on_band[k])
            n_bank += int(not on_band[k])
        g_ = np.abs(np.diff(z)) / np.maximum(np.diff(s), 1e-9)
        row.update(floor_vertices=n_floor, bank_vertices=n_bank, kerb_raised=n_kerb,
                   deepest_m=round(deepest, 2), max_grade=round(float(g_.max()), 4),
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
