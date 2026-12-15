"""graded_faces.py — WHAT STANDS AT A STEP: a replay's ``ICAO.graded.json``
read by FACE CLASS (``tools/harness/roadstep.py --graded``; promoted from the
one-miss review of 2026-12-12 and lane lgfr8).

Four reads over a site: the classes of the faces at a point (a road step is
attributed to what it crosses), the metres of mapped road per class and on each
pad BANK (a mapped road on one is held by no road row), and the steps of the
GROUNDSIDE PAVEMENT off the roads (two faces' rims within ``REACH_M`` whose
levels differ by more than the bar) by the pair of classes that meet there.
Classes: ``airside``, ``pad``, ``ribbon`` (a mapped road of the base map),
``late road`` (one the last stage solves: the sidecar's
``late_stage.followers``), ``gap`` (a §53 pack-pavement piece), ``lot``,
``ground`` (zone bands, structures, the rest).  ``pad_air_steps``: the pad
rims against the airside (``roadstep.py --pad-air``)."""
from __future__ import annotations

import json
import math

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.strtree import STRtree

from auto_patch_v2.model.planar import is_bank_ref, is_car_lot_ref, is_gap_ref, is_osm_ribbon_ref

__all__ = ["GradedFaces", "REACH_M", "OFF_ROAD"]

#: two rims this near each other meet (the pad set-back and its snap margin)
REACH_M = 2.0
_M_PER_DEG = 111_320.0
_ROADS = ("service_road", "service_junction")
_LOTS = ("parking_lot", "groundside_pavement")
#: the classes of groundside pavement that is no road
OFF_ROAD = ("gap", "lot")


def _cyclic_runs(got: list) -> list[list]:
    """The runs of consecutive non-``None`` entries of the closed ring ``got``
    (a run across the ring's start is one)."""
    if not got:
        return []
    if all(g is not None for g in got):
        return [got]
    k = next(i for i, g in enumerate(got) if g is None)
    runs: list[list] = [[]]
    for g in got[k:] + got[:k]:
        if g is None:
            if runs[-1]:
                runs.append([])
        else:
            runs[-1].append(g)
    return [r for r in runs if r]


class GradedFaces:
    """The faces of a graded map, their classes and their vertices' levels."""

    def __init__(self, path: str, side: dict | None = None) -> None:
        with open(path, encoding="utf-8") as fh:
            g = json.load(fh)
        late = {str(r) for r in ((side or {}).get("late_stage") or {}).get("followers") or ()}
        v0 = g["vertices"][0]
        self.lat0, self.lon0 = float(v0[1]), float(v0[2])
        self.kx = _M_PER_DEG * math.cos(math.radians(self.lat0))
        self.xy = {v[0]: self.local(v[1], v[2]) for v in g["vertices"]}
        self.z = {v[0]: float(v[3]) for v in g["vertices"]}
        self.faces = g["faces"]
        self.cls = [self._class(f, late) for f in self.faces]
        self.polys = []
        for f in self.faces:
            p = Polygon([self.xy[i] for i in f["ring"]],
                        [[self.xy[i] for i in h] for h in f["holes"] if len(h) >= 3])
            self.polys.append(p if p.is_valid else p.buffer(0))
        self.tree = STRtree(self.polys)

    def local(self, lat: float, lon: float) -> tuple[float, float]:
        return ((lon - self.lon0) * self.kx, (lat - self.lat0) * _M_PER_DEG)

    def ll(self, xy) -> tuple[float, float]:
        return (round(self.lat0 + xy[1] / _M_PER_DEG, 6), round(self.lon0 + xy[0] / self.kx, 6))

    @staticmethod
    def _class(f: dict, late: set) -> str:
        ref, role = str(f["ref"]), f["role"]
        if f.get("side") == "airside" and role != "building":
            return "airside"
        if role == "building":
            return "pad"
        if is_gap_ref(ref):
            return "gap"
        if role in _ROADS:
            return "late road" if ref in late and is_osm_ribbon_ref(ref) else "ribbon"
        return "lot" if role in _LOTS or is_car_lot_ref(ref) else "ground"

    def at(self, lat: float, lon: float, reach_m: float = 3.0) -> dict[str, list[str]]:
        """``{class: refs}`` of the faces within ``reach_m`` of the point."""
        p = Point(self.local(lat, lon))
        out: dict[str, set] = {}
        for j in self.tree.query(p, predicate="dwithin", distance=reach_m).tolist():
            out.setdefault(self.cls[j], set()).add(str(self.faces[j]["ref"]))
        return {k: sorted(v) for k, v in sorted(out.items())}

    def _roads(self, sites, osm_root: str, tunnels: bool = True):
        """``(way number, its line inside the sites' circles)``, each way once."""
        from drawn_roads import _way_number, road_lines
        from shapely.ops import unary_union
        zone = unary_union([Point(self.local(la, lo)).buffer(r) for _n, la, lo, r in sites])
        ways = {w: pts for _n, la, lo, r in sites for w, _h, pts, t in
                road_lines(osm_root, la, lo, r) if tunnels or not t}
        for w, pts in ways.items():
            yield _way_number(w), LineString([self.local(*p) for p in pts]).intersection(zone)

    def roads_on_banks(self, sites, osm_root: str) -> dict[str, dict[int, float]]:
        """``{bank ref: {way: metres}}`` of mapped at-grade road whose line lies
        on a BANK face (``model.planar.is_bank_ref``), worst bank first.  A
        bank is graded to its own platform: a road on it is held by no road
        row.  The map alone answers it, whatever its levels."""
        out: dict[str, dict[int, float]] = {}
        banks = [j for j, f in enumerate(self.faces) if is_bank_ref(f["ref"])]
        tree = STRtree([self.polys[j] for j in banks])
        for w, ln in self._roads(sites, osm_root, tunnels=False):
            for k in tree.query(ln, predicate="intersects").tolist():
                m = ln.intersection(self.polys[banks[k]]).length
                if m > 0.5:
                    on = out.setdefault(str(self.faces[banks[k]]["ref"]), {})
                    on[w] = round(on.get(w, 0.0) + m, 1)
        return dict(sorted(out.items(), key=lambda kv: -sum(kv[1].values())))

    def road_metres(self, sites, osm_root: str) -> dict[str, float]:
        """Metres of mapped road inside the sites' circles (each once) by the
        class of the face under it; ``none`` where no face stands."""
        out: dict[str, float] = {}
        for _w, ln in self._roads(sites, osm_root):
            for seg in getattr(ln, "geoms", [ln]):
                n = max(1, round(seg.length))
                for k in range(n):
                    p = seg.interpolate((k + 0.5) / n, normalized=True)
                    hit = self.tree.query(p, predicate="intersects").tolist()
                    c = self.cls[hit[0]] if hit else "none"
                    out[c] = out.get(c, 0.0) + seg.length / n
        return {k: round(v) for k, v in sorted(out.items(), key=lambda kv: -kv[1])}

    def off_road_steps(self, site, bar_m: float = 1.0) -> list[dict]:
        """THE STEPS OF THE PAVEMENT THAT IS NO ROAD inside ``site``: per
        pair of faces, one of them :data:`OFF_ROAD`, whose rims come within
        :data:`REACH_M`, the worst level difference over ``bar_m`` there."""
        _n, la, lo, r = site
        zone = Point(self.local(la, lo)).buffer(r)
        near = self.tree.query(zone, predicate="intersects").tolist()
        best: dict[tuple, dict] = {}
        for i in (i for i in near if self.cls[i] in OFF_ROAD):
            for j in self.tree.query(self.polys[i], predicate="dwithin",
                                     distance=REACH_M).tolist():
                if j == i or self.cls[j] == "ground" or (self.cls[j] in OFF_ROAD and j < i):
                    continue
                got = self._worst(i, j, zone)
                if got is None or got[0] <= bar_m:
                    continue
                key = (str(self.faces[i]["ref"]), str(self.faces[j]["ref"]))
                if key not in best or got[0] > best[key]["step_m"]:
                    best[key] = {"step_m": round(got[0], 2), "run_m": round(got[1], 2),
                                 "at": self.ll(got[2]), "z": [round(got[3], 2), round(got[4], 2)],
                                 "between": sorted((self.cls[i], self.cls[j])), "refs": key}
        return sorted(best.values(), key=lambda s: -s["step_m"])

    def pad_air_steps(self, site=None, weld_m: float = 0.05, weld_bar: float = 0.05,
                      band_m: float = 6.0, band_bar: float = 0.5, step_m: float = 5.0,
                      refs=None) -> list[dict]:
        """THE PAD-TO-AIRSIDE STEPS (spec ``group-pads-respec-20261214`` §6;
        RULINGS 2026-12-14b (3)): along every pad face's rim (``refs``: only
        those base refs), every vertex and a sample each ``step_m``, against
        the nearest airside rim.  Within ``weld_m`` (a shared vertex or edge)
        a level difference over ``weld_bar`` is a ``weld`` step; out to
        ``band_m`` (the keep-off band) one over ``band_bar`` is a ``band``
        rise.  ``site``: ``(name, lat, lon, r)`` or ``None`` (the whole map)."""
        zone = None if site is None else Point(self.local(site[1], site[2])).buffer(site[3])
        air = [j for j, c in enumerate(self.cls) if c == "airside"]
        if not air:
            return []
        atree = STRtree([self.polys[j] for j in air])
        out: list[dict] = []
        for i, c in enumerate(self.cls):
            ref = str(self.faces[i]["ref"]).split("#", 1)[0]
            if c != "pad" or (refs is not None and ref not in refs):
                continue
            if zone is not None and not zone.intersects(self.polys[i]):
                continue
            near = [air[int(k)] for k in atree.query(self.polys[i], predicate="dwithin",
                                                     distance=band_m)]
            if not near:
                continue
            row = self._pad_air(i, near, zone, weld_m, weld_bar, band_m, band_bar, step_m)
            if row is not None:
                out.append(row)
        return sorted(out, key=lambda r: -r["step_m"])

    def _edges(self, j: int):
        """Face ``j``'s rim edges: ``(a, d, za, dz)`` arrays."""
        ring = [v for h in (self.faces[j]["ring"], *self.faces[j]["holes"]) for v in
                zip(h, [*h[1:], h[0]], strict=True)]
        a = np.array([self.xy[u] for u, _w in ring])
        za = np.array([self.z[u] for u, _w in ring])
        return (a, np.array([self.xy[w] for _u, w in ring]) - a, za,
                np.array([self.z[w] for _u, w in ring]) - za)

    def _pad_air(self, i, near, zone, weld_m, weld_bar, band_m, band_bar, step_m):
        """The worst weld step or band rise of pad face ``i`` (``None``: none)."""
        a, d, za, dz = self._edges(i)
        pts, zs = [], []
        for k in range(len(a)):
            n = max(1, int(math.hypot(*d[k]) // step_m))
            for t in np.arange(n) / n:
                pts.append(a[k] + t * d[k])
                zs.append(za[k] + t * dz[k])
        P, Z = np.array(pts), np.array(zs)
        E = [self._edges(j) for j in near]
        A = np.concatenate([e[0] for e in E])
        D = np.concatenate([e[1] for e in E])
        ZA = np.concatenate([e[2] for e in E])
        DZ = np.concatenate([e[3] for e in E])
        l2 = np.maximum((D * D).sum(axis=1), 1e-12)
        worst = None
        for p, z in zip(P, Z, strict=True):
            if zone is not None and not zone.contains(Point(p)):
                continue
            t = np.clip(((p - A) * D).sum(axis=1) / l2, 0.0, 1.0)
            run = np.hypot(*(A + t[:, None] * D - p).T)
            k = int(run.argmin())
            if run[k] > band_m:
                continue
            step = abs(z - float(ZA[k] + t[k] * DZ[k]))
            kind = "weld" if run[k] <= weld_m else "band"
            if step <= (weld_bar if kind == "weld" else band_bar):
                continue
            if worst is None or step > worst["step_m"]:
                worst = {"step_m": round(step, 2), "kind": kind, "run_m": round(float(run[k]), 2),
                         "at": self.ll(p), "ref": str(self.faces[i]["ref"])}
        return worst

    def band_runs(self, refs, weld_m: float = 0.05, band_m: float = 6.0,
                  step_m: float = 1.0) -> list[dict]:
        """THE STAND-OFF RUNS (spec ``group-pads-architecture-review-20261215``
        Q2): each pad face of ``refs`` (base refs) sampled along its rim every
        ``step_m``; a sample whose nearest airside rim lies past ``weld_m`` and
        within ``band_m`` stands in the keep-off band, and consecutive such
        samples are one run: ``{ref, at, length_m, step_m, worst_m, role,
        shoulder}`` -- its midpoint, its length, the median and the worst
        level difference pad - airside across the band, the role of the
        airside face most of it faces and whether it faces a shoulder (a
        face whose role, ref or kind names one).
        Longest first."""
        air = [j for j, c in enumerate(self.cls) if c == "airside"]
        if not air:
            return []
        atree = STRtree([self.polys[j] for j in air])
        out: list[dict] = []
        for i, c in enumerate(self.cls):
            ref = str(self.faces[i]["ref"]).split("#", 1)[0]
            if c != "pad" or ref not in refs:
                continue
            near = [air[int(k)] for k in atree.query(self.polys[i], predicate="dwithin",
                                                     distance=band_m)]
            if near:
                out += self._band(i, near, weld_m, band_m, step_m)
        return sorted(out, key=lambda r: -r["length_m"])

    def _band(self, i, near, weld_m, band_m, step_m) -> list[dict]:
        """Face ``i``'s runs in the band against the airside faces ``near``."""
        E = [self._edges(j) for j in near]
        A = np.concatenate([e[0] for e in E])
        D = np.concatenate([e[1] for e in E])
        ZA = np.concatenate([e[2] for e in E])
        DZ = np.concatenate([e[3] for e in E])
        owner = np.concatenate([np.full(len(e[0]), j) for e, j in zip(E, near, strict=True)])
        l2 = np.maximum((D * D).sum(axis=1), 1e-12)
        out = []
        for h in (self.faces[i]["ring"], *self.faces[i]["holes"]):
            got = []                    # per rim sample: its band row or None
            for u, w in zip(h, [*h[1:], h[0]], strict=True):
                a, b = np.array(self.xy[u]), np.array(self.xy[w])
                n = max(1, int(math.hypot(*(b - a)) // step_m))
                for t in np.arange(n) / n:
                    p = a + t * (b - a)
                    s = np.clip(((p - A) * D).sum(axis=1) / l2, 0.0, 1.0)
                    dist = np.hypot(*(A + s[:, None] * D - p).T)
                    k = int(dist.argmin())
                    z = self.z[u] + t * (self.z[w] - self.z[u])
                    got.append((p, z - float(ZA[k] + s[k] * DZ[k]), math.hypot(*(b - a)) / n,
                                int(owner[k])) if weld_m < dist[k] <= band_m else None)
            out += _cyclic_runs(got)
        return [self._run_row(i, r) for r in out]

    def _run_row(self, i: int, run: list) -> dict:
        steps = np.array([s for _p, s, _d, _o in run])
        roles: dict[str, float] = {}
        for _p, _s, d, o in run:
            roles[self.faces[o]["role"]] = roles.get(self.faces[o]["role"], 0.0) + d
        role = max(roles, key=roles.get)
        sh = any("shoulder" in " ".join(str(self.faces[o].get(k) or "") for k in
                                        ("role", "ref", "kind")) for _p, _s, _d, o in run)
        return {"ref": str(self.faces[i]["ref"]).split("#", 1)[0],
                "at": self.ll(run[len(run) // 2][0]),
                "length_m": round(float(sum(d for _p, _s, d, _o in run)), 1),
                "step_m": round(float(np.median(steps)), 2),
                "worst_m": round(float(steps[np.abs(steps).argmax()]), 2),
                "role": role, "shoulder": sh}

    def _worst(self, i: int, j: int, zone):
        """``(step, run, xy, z_i, z_j)``: the worst of face ``i``'s rim
        vertices inside ``zone`` against face ``j``'s rim at its foot."""
        ring = [v for h in (self.faces[j]["ring"], *self.faces[j]["holes"]) for v in
                zip(h, [*h[1:], h[0]], strict=True)]
        a = np.array([self.xy[u] for u, _w in ring])
        d = np.array([self.xy[w] for _u, w in ring]) - a
        za = np.array([self.z[u] for u, _w in ring])
        dz = np.array([self.z[w] for _u, w in ring]) - za
        l2 = np.maximum((d * d).sum(axis=1), 1e-12)
        worst = None
        for v in {v for h in (self.faces[i]["ring"], *self.faces[i]["holes"]) for v in h}:
            p = np.array(self.xy[v])
            t = np.clip(((p - a) * d).sum(axis=1) / l2, 0.0, 1.0)
            run = np.hypot(*(a + t[:, None] * d - p).T)
            k = int(run.argmin())
            if run[k] > REACH_M or not zone.contains(Point(p)):
                continue
            z_j = float(za[k] + t[k] * dz[k])
            step = abs(self.z[v] - z_j)
            if worst is None or step > worst[0]:
                worst = (step, float(run[k]), (float(p[0]), float(p[1])), self.z[v], z_j)
        return worst
