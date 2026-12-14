"""Load one airport's review scene: apt.dat, the pack's DSF overlay, the
base-mesh terrain and the orthophoto, all in one local metre frame."""

from __future__ import annotations

import dataclasses as dc
import math
import os

import aptdat
import assets as A
import dsf
import geo
import numpy as np
import photo as PH
import raster

MARGIN_M = 400.0
HEIGHT_MPP = 2.0


@dc.dataclass
class Obj:
    name: str
    kind: str  # structure | small | jetway | frangible | facade | agp
    e: float
    n: float
    heading: float
    msl: float  # NaN = placed on the ground
    ring: np.ndarray  # plan footprint, local metres (absolute)
    ymin: float = 0.0
    ymax: float = 0.0
    tris: np.ndarray | None = None  # placed (e, n, up) about the anchor
    resolved: bool = True
    source: str = "dsf"
    datum: tuple | None = None  # where X-Plane reads the ground height (AGP group point)


@dc.dataclass
class Scene:
    ap: aptdat.Airport
    frame: geo.Frame
    extent: tuple  # (e0, n0, e1, n1)
    runways: list
    pavement: list  # [rings] from apt.dat 110
    drapes: list  # [(name, rings)] DSF .pol
    segs: tuple  # aptdat.line_segments
    objects: list
    forests: list  # [(name, rings)] outer + holes
    dsf_lines: list  # [(name, (k,2))] .lin / .str
    tris: np.ndarray  # terrain (m, 3, 3) local
    zgrid: np.ndarray | None
    photo: PH.Photo
    notes: list
    cifp: dict

    def ground_z(self, e, n) -> np.ndarray:
        e, n = np.asarray(e, float), np.asarray(n, float)
        if self.zgrid is None:
            return np.full(np.shape(e), np.nan)
        e0, n0, e1, n1 = self.extent
        H, W = self.zgrid.shape
        j = np.clip(((e - e0) / HEIGHT_MPP).astype(int), 0, W - 1)
        i = np.clip(((n1 - n) / HEIGHT_MPP).astype(int), 0, H - 1)
        inside = (e >= e0) & (e <= e1) & (n >= n0) & (n <= n1)
        return np.where(inside, self.zgrid[i, j], np.nan)

    def photo_en(self, e, n, prefer=None) -> np.ndarray:
        lat, lon = self.frame.ll(e, n)
        return self.photo.sample(lat, lon, prefer)

    def grid_mask(self, ring_sets: list) -> np.ndarray:
        """Boolean raster (the ``zgrid`` grid) of the union of ring sets."""
        e0, n0, e1, n1 = self.extent
        W = int(math.ceil((e1 - e0) / HEIGHT_MPP))
        H = int(math.ceil((n1 - n0) / HEIGHT_MPP))
        m = np.zeros((H, W), bool)
        ys = n1 - (np.arange(H) + 0.5) * HEIGHT_MPP
        for rings in ring_sets:
            rs = [r for r in rings if len(r) >= 3]
            if not rs:
                continue
            A = np.vstack(rs)
            B = np.vstack([np.roll(r, -1, 0) for r in rs])
            lo, hi = A[:, 1].min(), A[:, 1].max()
            rows = np.flatnonzero((ys >= lo) & (ys <= hi))
            if not len(rows):
                continue
            y = ys[rows][:, None]
            cond = (A[None, :, 1] > y) != (B[None, :, 1] > y)
            with np.errstate(divide="ignore", invalid="ignore"):
                xi = A[None, :, 0] + (y - A[None, :, 1]) * (B[None, :, 0] - A[None, :, 0]) / (
                    B[None, :, 1] - A[None, :, 1]
                )
            for k, i in enumerate(rows):
                xs = np.sort(xi[k][cond[k]])
                for a, b in zip(xs[0::2], xs[1::2], strict=False):
                    j0 = int(max(0, math.ceil((a - e0) / HEIGHT_MPP - 0.5)))
                    j1 = int(min(W, math.floor((b - e0) / HEIGHT_MPP - 0.5) + 1))
                    if j1 > j0:
                        m[i, j0:j1] ^= True
        return m

    def paved_mask(self) -> np.ndarray:
        if getattr(self, "_paved", None) is None:
            m = None
            for rings in self.all_paved():
                g = self.grid_mask([rings])
                m = g if m is None else (m | g)
            self._paved = m if m is not None else self.grid_mask([])
        return self._paved

    def all_paved(self) -> list:
        """Every paved ring set: apt.dat pavements + DSF .pol drapes + runway rectangles."""
        return self.pavement + [r for _n, r in self.drapes] + [[r["rect"]] for r in self.runways]

    def on_pavement(self, pts) -> np.ndarray:
        pts = np.asarray(pts, float).reshape(-1, 2)
        out = np.zeros(len(pts), bool)
        for rings in self.all_paved():
            todo = ~out
            if todo.any():
                out[todo] = geo.in_rings(pts[todo], rings)
        return out


def load(
    packs: list[str],
    icao: str | None,
    mesh_dirs: list[str],
    ortho: str | None,
    xplane: str | None,
    cifp: str | None,
    work: str,
    apt_override: dict | None = None,
) -> list[Scene]:
    aps = []
    for pack in packs:
        p = (apt_override or {}).get(pack) or os.path.join(pack, "Earth nav data", "apt.dat")
        if os.path.isfile(p):
            for a in aptdat.read(p, icao).values():
                aps.append((pack, a))
    if not aps:
        raise SystemExit(f"no airport {icao or ''} in {packs}")
    lib = A.Library(xplane, os.path.join(work, "cache", "library_index.json") if xplane else None)
    ast = A.Assets(lib)
    ph = PH.Photo(ortho)
    out = []
    for pack, ap in aps:
        out.append(_scene(pack, packs, ap, mesh_dirs, ph, ast, cifp))
    return out


def _scene(pack, packs, ap, mesh_dirs, ph, ast, cifp_path) -> Scene:
    notes = []
    lat0, lon0 = ap.centre()
    fr = geo.Frame(lat0, lon0)
    runways = []
    for r in ap.runways:
        g = aptdat.runway_geometry(r, fr)
        g["rwy"] = r
        runways.append(g)
    pavement = []
    for rings in ap.paved_rings():
        pavement.append([fr.en(x[:, 0], x[:, 1]) for x in rings])
    pts = [g[k] for g in runways for k in ("a", "b")]
    pts += [r for rs in pavement for r in rs]
    pts += [fr.en(s.lat, s.lon) for s in ap.stands]
    P = np.vstack([np.asarray(p).reshape(-1, 2) for p in pts]) if pts else np.zeros((1, 2))
    e0, n0 = P.min(0) - MARGIN_M
    e1, n1 = P.max(0) + MARGIN_M
    extent = (float(e0), float(n0), float(e1), float(n1))
    la_s, lo_w = fr.ll(e0, n0)
    la_n, lo_e = fr.ll(e1, n1)
    box_ll = (float(lo_w), float(la_s), float(lo_e), float(la_n))
    tiles = {dsf.tile_of(la, lo) for la in (la_s, la_n) for lo in (lo_w, lo_e)}

    objects, drapes, forests, dsf_lines = [], [], [], []
    for pk in packs:
        for path in dsf.find_dsfs(pk, tiles):
            try:
                d = dsf.read(path)
            except dsf.DsfError as ex:
                notes.append(str(ex))
                continue
            # a linked DSF (a review copy of a pack) names its art relative to the
            # pack it really lives in
            real = os.path.realpath(path)
            home = os.path.dirname(os.path.dirname(os.path.dirname(real)))
            res_pack = pk if real == os.path.abspath(path) else home
            _overlay(d, res_pack, fr, box_ll, ast, objects, drapes, forests, dsf_lines)
    tris = np.zeros((0, 3, 3))
    for md in mesh_dirs:
        for path in dsf.find_dsfs(md, tiles) if os.path.isdir(md) else [md]:
            try:
                t, _uv, _d, _defs = dsf.mesh_triangles(path, box_ll)
            except dsf.DsfError as ex:
                notes.append(str(ex))
                continue
            if len(t) and (t[..., 2] < -30000).all():
                notes.append(
                    f"{path}: elevations come from a raster DEM (not read): terrain skipped"
                )
                continue
            en = fr.en(t[..., 1], t[..., 0])
            tris = np.concatenate([tris, np.concatenate([en, t[..., 2:3]], -1)])
    zgrid = None
    if len(tris):
        W = int(math.ceil((e1 - e0) / HEIGHT_MPP))
        H = int(math.ceil((n1 - n0) / HEIGHT_MPP))
        zgrid = raster.heightmap(tris, (e0, n0), (W, H), HEIGHT_MPP)
    else:
        notes.append("no base-mesh terrain given/found: terrain and float/bury checks skipped")
    if not ph.available:
        notes.append(f"orthophoto: {ph.note}")
    cif = read_cifp(cifp_path, ap.icao) if cifp_path else {}
    sc = Scene(
        ap,
        fr,
        extent,
        runways,
        pavement,
        drapes,
        aptdat.line_segments(ap, fr),
        objects,
        forests,
        dsf_lines,
        tris,
        zgrid,
        ph,
        notes,
        cif,
    )
    return sc


def _overlay(d, pack, fr, box_ll, ast, objects, drapes, forests, dsf_lines):
    w, s, e, n = box_ll
    objs = d.objects
    if len(objs):
        keep = (objs[:, 1] >= w) & (objs[:, 1] <= e) & (objs[:, 2] >= s) & (objs[:, 2] <= n)
        for row in objs[keep]:
            di = int(row[0])
            name = d.object_defs[di] if di < len(d.object_defs) else f"#{di}"
            en = fr.en(row[2], row[1])
            _add_object(
                objects,
                ast,
                pack,
                name,
                float(en[0]),
                float(en[1]),
                float(row[3]),
                float(row[4]),
                "dsf",
            )
    for poly in d.polygons:
        di = poly["def"]
        name = d.polygon_defs[di] if di < len(d.polygon_defs) else f"#{di}"
        wind = [x for x in poly["windings"] if x is not None and len(x)]
        if not wind:
            continue
        c = wind[0][:, :2].mean(0)
        if not (w <= c[0] <= e and s <= c[1] <= n):
            continue
        rings = [fr.en(x[:, 1], x[:, 0]) for x in wind]
        ext = os.path.splitext(name)[1].lower()
        if ext == ".pol":
            drapes.append((name, rings))
        elif ext == ".for":
            if poly["param"] < 256:  # fill mode 0 = area; 1/2 = trees along a line / at points
                forests.append((name, rings))
            else:
                dsf_lines.append((name, rings[0]))
        elif ext in (".lin", ".str"):
            dsf_lines.append((name, rings[0]))
        elif ext == ".fac":
            h = float(poly["param"]) if poly["param"] < 65535 else 10.0
            objects.append(
                Obj(
                    name,
                    "facade",
                    float(rings[0][:, 0].mean()),
                    float(rings[0][:, 1].mean()),
                    0.0,
                    math.nan,
                    rings[0],
                    0.0,
                    h,
                    None,
                    True,
                    "dsf",
                )
            )
        elif ext == ".agp":
            _add_agp(objects, ast, pack, name, rings[0][0], float(poly["param"]))


def _add_object(objects, ast, pack, name, e, n, heading, msl, source):
    path = ast.resolve(pack, name)
    mesh = ast.obj(path)
    if mesh is None:
        kind = A.classify(name, None)
        ring = geo.rect((e, n), np.array([0, 1.0]), 1.0, 1.0)
        objects.append(Obj(name, kind, e, n, heading, msl, ring, 0, 0, None, False, source))
        return
    ring = A.footprint(mesh, heading) + np.array([e, n])
    objects.append(
        Obj(
            name,
            A.classify(name, mesh.reach, mesh),
            e,
            n,
            heading,
            msl,
            ring,
            mesh.ymin,
            mesh.ymax,
            A.placed_tris(mesh, heading),
            True,
            source,
        )
    )


def _add_agp(objects, ast, pack, name, en, heading):
    path = ast.resolve(pack, name)
    agp = ast.agp(path)
    e, n = float(en[0]), float(en[1])
    if agp is None:
        objects.append(
            Obj(
                name,
                "agp",
                e,
                n,
                heading,
                math.nan,
                geo.rect((e, n), np.array([0, 1.0]), 2.0, 2.0),
                resolved=False,
                source="agp",
            )
        )
        return
    for pe, pn, rot, h, i, _draped in agp.pieces:
        if not 0 <= i < len(agp.objects):
            continue
        de, dn = geo.rotate_cw(pe, pn, heading)
        before = len(objects)
        _add_object(
            objects,
            ast,
            pack,
            agp.objects[i],
            e + float(de),
            n + float(dn),
            heading + rot,
            math.nan,
            f"agp:{os.path.basename(name)}",
        )
        if len(objects) > before:
            objects[-1].datum = (e, n)
        if len(objects) > before and h:
            objects[-1].ymin += h
            objects[-1].ymax += h
            if objects[-1].tris is not None:
                objects[-1].tris = objects[-1].tris + np.array([0, 0, h])


def read_cifp(path: str, icao: str) -> dict:
    """X-Plane CIFP ``RWY:`` records of one airport: ``{"RW09L": (lat, lon)}``
    plus ``"_approaches"``: ``{runway: set(kinds)}`` from ``APPCH:`` rows."""
    import re

    if os.path.isdir(path):
        path = os.path.join(path, f"{icao}.dat")
    if not os.path.isfile(path):
        return {}
    out: dict = {"_approaches": {}}
    coord = re.compile(r"([NS])(\d{2})(\d{2})(\d{4}),([EW])(\d{3})(\d{2})(\d{4})")
    with open(path, encoding="latin-1") as fh:
        for ln in fh:
            if ln.startswith("RWY:"):
                rid = ln[4:].split(",")[0].strip()
                m = coord.search(ln)
                if m:
                    la = int(m.group(2)) + int(m.group(3)) / 60 + int(m.group(4)) / 360000
                    lo = int(m.group(6)) + int(m.group(7)) / 60 + int(m.group(8)) / 360000
                    out[rid] = (
                        la * (-1 if m.group(1) == "S" else 1),
                        lo * (-1 if m.group(5) == "W" else 1),
                    )
            elif ln.startswith("APPCH:"):
                f = ln[6:].split(",")
                if len(f) > 2:
                    proc = f[2].strip()
                    kind = proc[:1]
                    rw = re.match(r"[A-Z](\d{2}[LRC]?)", proc)
                    if rw:
                        out["_approaches"].setdefault("RW" + rw.group(1), set()).add(kind)
    return out
