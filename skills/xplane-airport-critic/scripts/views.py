"""Rendered views for the reviewing session: plan views (photo witness and
an apt.dat/DSF overlay drawn over it) and shaded 3-D views of the drawn
terrain with the placed objects.  Every view records how an image box maps
back to lat/lon (``geo`` json for plan views, world-point npz for 3-D)."""

from __future__ import annotations

import json
import math
import os

import aptdat
import canvas as CV
import numpy as np
import raster

LINE_COL = {
    1: (255, 222, 0),
    2: (235, 200, 0),
    3: (255, 170, 0),
    4: (255, 50, 40),
    5: (255, 140, 0),
    6: (255, 0, 210),
    7: (200, 255, 0),
    8: (235, 200, 0),
    9: (235, 200, 0),
    20: (255, 255, 255),
    21: (255, 255, 255),
    22: (255, 255, 255),
}
LINE_W = {4: 4.0, 6: 4.0, 5: 3.0}
LIGHT_SPACING_M = 15.0
LIGHT_COL = {
    101: (0, 255, 90),
    102: (60, 120, 255),
    103: (255, 190, 0),
    104: (255, 190, 0),
    105: (160, 230, 0),
    106: (255, 30, 30),
    107: (0, 255, 90),
    108: (160, 230, 0),
}
OBJ_COL = {
    "ground": (120, 120, 120),
    "civil": (200, 200, 170),
    "structure": (215, 215, 222),
    "facade": (190, 190, 200),
    "small": (255, 125, 30),
    "jetway": (230, 90, 230),
    "frangible": (90, 230, 120),
    "agp": (215, 215, 222),
}
SEV_COL = {"critical": (255, 0, 0), "major": (255, 140, 0), "minor": (255, 255, 0)}


def plan(
    sc,
    name: str,
    centre,
    half_m: float,
    size: int,
    overlay: bool,
    findings=(),
    detail=True,
    lines_only=False,
):
    """A north-up plan view spanning 2 x ``half_m`` (a site of radius r is
    2r wide).  ``lines_only`` (the taxi-line view): the painted lines and light
    strings only, drawn thin over a lightly dimmed photo, no pavement fill,
    objects or findings, so the paint under each line stays visible."""
    cv = CV.Canvas(centre, half_m, size)
    P = cv.pixel_en()
    if sc.photo.available:
        rgb = sc.photo_en(P[:, 0], P[:, 1])
        cv.background(rgb, 0.75 if lines_only else 0.55 if overlay else 1.0)
    if lines_only:
        _lines(sc, cv, thin=True)
        return cv
    if overlay:
        _overlay(sc, cv, detail)
        for f in findings:
            p = np.array([f["e"], f["n"]])
            cv.circle(p, max(4 * cv.mpp, 6.0), SEV_COL[f["severity"]], 2.5)
            cv.text(p + np.array([6 * cv.mpp, 6 * cv.mpp]), f["id"], SEV_COL[f["severity"]])
    return cv


def _in_view(cv, pts, pad=0.0) -> bool:
    P = np.asarray(pts, float).reshape(-1, 2)
    lo, hi = cv.c - cv.half - pad, cv.c + cv.half + pad
    return bool(((P.max(0) >= lo) & (P.min(0) <= hi)).all())


def _overlay(sc, cv, detail=True):
    for rings in sc.pavement:
        if not _in_view(cv, rings[0]):
            continue
        cv.fill(rings, (0, 200, 255), 0.12)
        for r in rings:
            cv.polyline(r, (0, 200, 255), 1.5, closed=True)
    for _n, rings in sc.drapes:
        if not _in_view(cv, rings[0]):
            continue
        for r in rings:
            cv.polyline(r, (0, 255, 200), 1.0, closed=True, dash=(6, 4))
    for _n, rings in sc.forests:
        if not _in_view(cv, rings[0]):
            continue
        for ring in rings:
            cv.polyline(ring, (40, 170, 40), 1.5, closed=True)
    for g in sc.runways:
        cv.fill([g["rect"]], (255, 255, 255), 0.10)
        cv.polyline(g["rect"], (255, 255, 255), 2.0, closed=True)
        cv.polyline(np.array([g["a"], g["b"]]), (255, 255, 255), 1.0, dash=(10, 8))
        for i, end in enumerate(g["rwy"].ends):
            cv.dots(g["thr"][i][None], (255, 255, 255), 4)
            cv.text(g["thr"][i], end.name)
    _lines(sc, cv, lights=detail)
    for name, line in sc.dsf_lines:
        if not detail or not _in_view(cv, line):
            continue
        if name.lower().endswith(".for"):
            cv.polyline(line, (40, 170, 40), 1.2, dash=(3, 3))
        elif name.lower().endswith(".str"):
            col = next(
                (
                    c
                    for code, c in LIGHT_COL.items()
                    if f"/{code}_" in name or name.startswith(f"{code}_")
                ),
                (255, 255, 160),
            )
            cv.polyline(line, col, 1.0, dash=(2, 6))
        else:
            cv.polyline(line, (255, 235, 120), 1.0)
    for o in sc.objects:
        if not _in_view(cv, o.ring) or (
            not detail and o.kind not in ("structure", "facade", "jetway")
        ):
            continue
        if np.ptp(o.ring, axis=0).max() > 3 * cv.half and o.kind != "facade":
            continue  # a km-long mesh outline only clutters the view
        col = OBJ_COL.get(o.kind, (200, 200, 200))
        if not o.resolved:
            cv.dots(np.array([[o.e, o.n]]), (150, 150, 150), 2)
        else:
            cv.polyline(o.ring, col, 1.2, closed=True)
    for s in sc.ap.stands:
        p = sc.frame.en(s.lat, s.lon)
        span = aptdat.wingspan_m(s.width_class, s.equipment)
        cv.circle(p, span / 2, (120, 200, 255), 1.0, dash=(4, 4))
        h = math.radians(s.heading)
        cv.polyline(
            np.array([p, p + 0.4 * span * np.array([math.sin(h), math.cos(h)])]),
            (120, 200, 255),
            2.0,
        )
        if detail:
            cv.text(p, s.name[:10], (150, 210, 255))
    for j in sc.ap.jetways:
        p = sc.frame.en(j.lat, j.lon)
        cv.dots(p[None], OBJ_COL["jetway"], 4)
    for s in sc.ap.signs:
        p = sc.frame.en(s.lat, s.lon)
        t = s.text
        col = (
            (255, 40, 40)
            if "{@R}" in t
            else (255, 230, 0)
            if "{@Y}" in t
            else (30, 30, 30)
            if "{@L}" in t
            else (240, 240, 240)
        )
        cv.dots(p[None], (255, 230, 0), 4.5)
        cv.dots(p[None], col, 3.0)
    for lo in sc.ap.light_objects:
        p = sc.frame.en(lo.lat, lo.lon)
        cv.dots(p[None], (255, 255, 255), 5)
        cv.dots(p[None], (255, 0, 0), 3)
    for w in sc.ap.windsocks:
        p = sc.frame.en(w.lat, w.lon)
        cv.dots(p[None], (255, 120, 0), 4)


def _lines(sc, cv, lights=True, thin=False):
    """apt.dat painted lines (and light strings) in view."""
    A, B, LN, LT, _FI = sc.segs
    lo, hi = cv.c - cv.half, cv.c + cv.half
    vis = (
        ((np.maximum(A, B) >= lo) & (np.minimum(A, B) <= hi)).all(1)
        if len(A)
        else np.zeros(0, bool)
    )
    acc = 0.0  # metres along the light string since its last dot (finely noded lines too)
    for a, b, ln, lt in zip(A[vis], B[vis], LN[vis], LT[vis], strict=False):
        bl = aptdat.base_line(int(ln))
        if bl in LINE_COL:
            dash = (6, 5) if bl in (2, 8, 9, 22) else None
            w = LINE_W.get(bl, 2.0)
            cv.polyline(np.array([a, b]), LINE_COL[bl], w * 0.6 if thin else w, dash=dash)
        if lt in LIGHT_COL and lights:
            L = float(np.linalg.norm(b - a))
            if acc <= 0.0 or acc >= LIGHT_SPACING_M:
                acc = LIGHT_SPACING_M
            t = np.arange(LIGHT_SPACING_M - acc, L, LIGHT_SPACING_M) / max(L, 1e-9)
            if len(t):
                cv.dots(
                    a[None] + (b - a)[None] * t[:, None], LIGHT_COL[int(lt)], 1.5 if thin else 2.0
                )
                acc = L - t[-1] * L
            else:
                acc += L
        else:
            acc = 0.0


def save_plan(cv, path: str, meta: dict) -> dict:
    cv.save(path)
    return {
        "kind": "plan",
        "centre": [float(cv.c[0]), float(cv.c[1])],
        "half_m": cv.half,
        "size": cv.size,
        **meta,
    }


# --- 3-D -------------------------------------------------------------------


def site_tris(sc, centre, radius: float):
    """Ground + object triangles about ``centre`` (site frame), colours, ground mask."""
    c3 = np.array([centre[0], centre[1], 0.0])
    T = sc.tris
    if not len(T):
        return None
    cc = T[:, :, :2].mean(1)
    g = T[(np.abs(cc - centre) <= 3.0 * radius).all(1)]
    if not len(g):
        return None
    z0 = float(np.nanmedian(sc.ground_z(np.array([centre[0]]), np.array([centre[1]]))))
    if not math.isfinite(z0):
        z0 = float(np.median(g[..., 2]))
    c3[2] = z0
    parts, cols = [g - c3], [np.tile((150, 150, 140), (len(g), 1))]
    for o in sc.objects:
        if o.kind == "ground" or np.abs(np.array([o.e, o.n]) - centre).max() > 1.6 * radius:
            continue
        dat = o.datum or (o.e, o.n)
        zg = float(sc.ground_z(np.array([dat[0]]), np.array([dat[1]]))[0])
        if not math.isfinite(zg):
            continue
        za = o.msl if math.isfinite(o.msl) else zg
        if o.tris is not None and len(o.tris):
            t = o.tris + np.array([o.e, o.n, za])
        elif o.kind == "facade":
            t = _prism(o.ring, o.ymax) + np.array([0.0, 0.0, za])
        else:
            continue
        parts.append(t - c3)
        cols.append(np.tile(OBJ_COL.get(o.kind, (200, 200, 200)), (len(t), 1)))
    tris = np.concatenate(parts)
    ground = np.zeros(len(tris), bool)
    ground[: len(g)] = True
    return tris, np.concatenate(cols).astype(np.uint8), ground, c3


def _prism(ring, h):
    r = np.asarray(ring)
    k = len(r)
    out = []
    for i in range(k):
        a, b = r[i], r[(i + 1) % k]
        A0, B0 = np.r_[a, 0.0], np.r_[b, 0.0]
        A1, B1 = np.r_[a, h], np.r_[b, h]
        out += [[A0, B0, B1], [A0, B1, A1]]
    c = np.r_[r.mean(0), h]
    for i in range(k):
        out.append([c, np.r_[r[i], h], np.r_[r[(i + 1) % k], h]])
    return np.array(out)


COMPASS = {"n": 0, "ne": 45, "e": 90, "se": 135, "s": 180, "sw": 225, "w": 270, "nw": 315}


def render_3d(sc, centre, radius, view: str, size=(1100, 760)):
    """``view`` like ``top``, ``ne``, ``lo_sw``, ``bare_ne``."""
    st = site_tris(sc, np.asarray(centre, float), radius)
    if st is None:
        return None
    tris, col, ground, c3 = st
    bare = view.startswith("bare_")
    v = view[5:] if bare else view
    low = v.startswith("lo_")
    v = v[3:] if low else v
    if bare:
        tris, col, ground = tris[ground], col[ground], ground[ground]

    def photo(e, n):
        return (
            sc.photo_en(e + c3[0], n + c3[1])
            if sc.photo.available
            else np.full((len(e), 3), np.nan)
        )

    if v == "top":
        cam = raster.top_camera(radius, size[1])
    else:
        cam = raster.orbit_camera(
            radius, COMPASS.get(v, 45), 12.0 if low else 35.0, size[0], size[1], 0.0
        )
    shadow = raster.ShadowMap(tris, radius, 1000)
    vw = raster.render(view, cam, tris, col, ground, photo, shadow)
    world = vw.world.copy()
    world[..., 0] += c3[0]
    world[..., 1] += c3[1]
    world[..., 2] += c3[2]
    return vw.rgb, world


def save_3d(rgb, world, path: str, meta: dict) -> dict:
    CV.write_png(path, rgb)
    wpath = path[:-4] + ".world.npz"
    np.savez_compressed(wpath, world=world[::4, ::4].astype(np.float32))
    return {
        "kind": "3d",
        "world": os.path.basename(wpath),
        "stride": 4,
        "size": [int(rgb.shape[1]), int(rgb.shape[0])],
        **meta,
    }


def box_to_en(view_meta: dict, box, img_dir: str):
    """Local ``(e, n)`` a 0..1000 image box points at (``None`` over sky)."""
    x0, y0, x1, y1 = [float(v) / 1000.0 for v in box]
    if view_meta["kind"] == "plan":
        c, half = np.array(view_meta["centre"]), view_meta["half_m"]
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        return np.array([c[0] - half + 2 * half * x, c[1] + half - 2 * half * y])
    w = np.load(os.path.join(img_dir, view_meta["world"]))["world"]
    H, W = w.shape[:2]
    i0, i1 = sorted((int(np.clip(y0 * H, 0, H - 1)), int(np.clip(y1 * H, 0, H - 1))))
    j0, j1 = sorted((int(np.clip(x0 * W, 0, W - 1)), int(np.clip(x1 * W, 0, W - 1))))
    pts = w[i0 : i1 + 1, j0 : j1 + 1].reshape(-1, 3)
    pts = pts[np.isfinite(pts).all(1)]
    return np.median(pts[:, :2], axis=0) if len(pts) else None


def box_extent_en(view_meta: dict, box, img_dir: str):
    """``(e0, n0, e1, n1)`` the ground a 0..1000 image box covers (``None`` when
    it shows no ground), so boxes drawn on different views of a site compare."""
    x0, y0, x1, y1 = [float(v) / 1000.0 for v in box]
    if view_meta["kind"] == "plan":
        c, half = np.array(view_meta["centre"]), view_meta["half_m"]
        e = c[0] - half + 2 * half * np.array([x0, x1])
        n = c[1] + half - 2 * half * np.array([y0, y1])
        return (float(e.min()), float(n.min()), float(e.max()), float(n.max()))
    w = np.load(os.path.join(img_dir, view_meta["world"]))["world"]
    H, W = w.shape[:2]
    i0, i1 = sorted((int(np.clip(y0 * H, 0, H - 1)), int(np.clip(y1 * H, 0, H - 1))))
    j0, j1 = sorted((int(np.clip(x0 * W, 0, W - 1)), int(np.clip(x1 * W, 0, W - 1))))
    pts = w[i0 : i1 + 1, j0 : j1 + 1].reshape(-1, 3)
    pts = pts[np.isfinite(pts).all(1)]
    if not len(pts):
        return None
    lo, hi = np.percentile(pts[:, :2], 5, axis=0), np.percentile(pts[:, :2], 95, axis=0)
    return (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))


def dump(path, obj):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1)
