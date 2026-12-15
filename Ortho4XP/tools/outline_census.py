#!/usr/bin/env python3
"""THE OUTLINE-GROUP CENSUS (owner RULINGS 2026-12-13a/d; spec
``outline-groups-spec-20261213.md`` §5, the cheap gates): the engine's
outline groups (``auto_patch_v2/airport/outline_groups``) read on a pack
stage's airport and compared with the prototype maps the owner reviewed.

    venv/bin/python tools/group_census.py outline STAGE.pkl --proto DIR
        [--site NAME=LAT,LON ...] [--json OUT]
    venv/bin/python tools/outline_census.py STAGE.pkl --outlines OUT.json

``--outlines`` (spec ``group-pads-architecture-review-20261215`` G6) writes
every view group's outline per group id, read off the VIEW
(``model/outline_pad.group_outlines``, the reading the pad mint takes --
never off a cluster, whose key a cut re-numbers), with each group's record
class where the stage carries records: ``tools/harness/roadsin.py``'s
``OUTLINES``.  A capture drawn before the outline groups is drawn here as
``v2_solve_replay`` draws it.

``STAGE.pkl``: ``tools/pack_stage_profile.py ICAO --pickle`` (a capture's
``{"icao", "airport"}`` shape; a ``v2_solve_replay --capture`` reads too).
``DIR``: the prototype's ``<ICAO>.pkl`` / ``.npz`` (raw labels ``lab``,
0.25 m) / ``.groups.pkl`` (``out`` after the link test, 1 m; ``links``).

Each engine body's point is sampled in the prototype rasters, as the
prototype's ``export.py`` samples (the cell, else its 3 x 3 maximum), and
the two partitions are compared both ways: an engine group holding two
prototype groups is MERGED, a prototype group the engine holds in two is
PARTED.  The identity gates run with ``railing_links = true`` (the
prototype's reading); the default's difference is printed after.  Rows
G1-G9 of the spec; G10 is ``pack_stage_profile``'s.  Reads only."""
from __future__ import annotations

import os as _o4os  # noqa: E402
import sys as _o4sys  # noqa: E402

_o4sys.path.insert(0, _o4os.path.join(_o4os.path.dirname(_o4os.path.dirname(
    _o4os.path.abspath(__file__))), "src"))
import O4_Console_Encoding as _o4console  # noqa: E402

_o4console.configure_console_streams()

import collections  # noqa: E402
import dataclasses as _dc  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import os  # noqa: E402
import pickle  # noqa: E402
import time  # noqa: E402

import numpy as np  # noqa: E402

#: the prototype's metres per degree (``tools/drawn_site.K_LAT``; KX = K
#: cos(lat0)).  MEASURED on KATL: 111194.9 leaves 122,672 nodes unread in
#: its raster, this 621: its rasters are read in its own projection
K_LAT = 111320.0


def _law(airport, railing: bool):
    from auto_patch_v2.law import Law
    law = Law.for_airport(airport.icao)
    st = law.tables.structures
    return _dc.replace(law, tables=_dc.replace(law.tables, structures=_dc.replace(
        st, outline_groups=_dc.replace(st.outline_groups, railing_links=railing))))


def _cache(law):
    from auto_patch_v2.airport import frame_entry as _fe
    from auto_patch_v2.airport.obj8 import ResourceCache
    return ResourceCache(law.tables.structures.basin.min_solid_thickness_m, _fe.quantum(law))


class Proto:
    """The prototype's maps of one airport (module doc)."""

    def __init__(self, folder: str, icao: str):
        self.m = pickle.load(open(os.path.join(folder, icao + ".pkl"), "rb"))
        self.lab = np.load(os.path.join(folder, icao + ".npz"))["lab"]
        g = pickle.load(open(os.path.join(folder, icao + ".groups.pkl"), "rb"))
        self.out, self.links = g["out"], g["links"]
        self.kx = K_LAT * math.cos(math.radians(self.m["lat"]))
        cell = self.m["cell"]
        self.area = np.bincount(self.lab.ravel()) * cell * cell
        self.area_out = np.bincount(self.out.ravel()).astype(float)

    def px(self, lat, lon):
        e = (np.asarray(lon) - self.m["lon"]) * self.kx
        n = (np.asarray(lat) - self.m["lat"]) * K_LAT
        c = self.m["cell"]
        return (e + self.m["he"]) / c, (self.m["hn"] - n) / c

    @staticmethod
    def read(a: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        xi = np.clip(np.floor(x).astype(np.int64), 1, a.shape[1] - 2)
        yi = np.clip(np.floor(y).astype(np.int64), 1, a.shape[0] - 2)
        v = a[yi, xi].astype(np.int64)
        z = np.flatnonzero(v == 0)
        for k in z:
            v[k] = a[yi[k] - 1:yi[k] + 2, xi[k] - 1:xi[k] + 2].max()
        return v


def compare(eng: np.ndarray, pro: np.ndarray, e_area: np.ndarray, p_area: np.ndarray,
            bar_m2: float) -> dict:
    """Both partitions over the nodes both read (module doc)."""
    ok = (eng > 0) & (pro > 0)
    e, p = eng[ok], pro[ok]
    pairs = collections.Counter(zip(e.tolist(), p.tolist(), strict=True))
    by_e: dict = collections.defaultdict(dict)
    by_p: dict = collections.defaultdict(dict)
    for (a, b), n in pairs.items():
        by_e[a][b] = n
        by_p[b][a] = n
    merged = {a: d for a, d in by_e.items() if len(d) > 1}
    parted = {b: d for b, d in by_p.items() if len(d) > 1}
    off = sum(sum(d.values()) - max(d.values()) for d in merged.values()) + \
        sum(sum(d.values()) - max(d.values()) for d in parted.values())
    big_m = [a for a, d in merged.items() if sorted(p_area[list(d)])[-2] >= bar_m2]
    big_p = [b for b, d in parted.items() if p_area[b] >= bar_m2
             and sorted(e_area[list(d)])[-2] >= bar_m2]
    return {"nodes": int(ok.sum()), "nodes_unread_engine": int(((eng == 0) & (pro > 0)).sum()),
            "nodes_unread_proto": int(((pro == 0) & (eng > 0)).sum()),
            "engine_groups": len(by_e), "proto_groups": len(by_p),
            "merged": len(merged), "parted": len(parted),
            "merged_big": len(big_m), "parted_big": len(big_p),
            "nodes_disagreeing": int(off),
            "share_disagreeing": round(off / max(1, int(ok.sum())), 5),
            "merged_list": sorted(merged.items(), key=lambda kv: -sum(kv[1].values()))[:12],
            "parted_list": sorted(parted.items(), key=lambda kv: -sum(kv[1].values()))[:12]}


def gaps(cmp: dict, pr: "Proto", d, top: int = 20) -> dict:
    """The plan gap (m) behind each of the ``top`` largest disagreements of
    20 m2 or more: a MERGED engine group's two largest prototype groups,
    measured in the prototype's raw raster (0.25 m); a PARTED prototype
    group's two largest engine groups, in the engine's 1 m cells.  A gap
    within a cell or two is a projection difference (spec §5 G3)."""
    from scipy import ndimage as ndi
    from scipy.spatial import cKDTree
    sl = ndi.find_objects(pr.lab)
    out: dict = {"merged": [], "parted": []}
    for a, dd in cmp["merged_list"][:top]:
        x, y = sorted(dd, key=lambda k: -dd[k])[:2]
        x, y = int(x), int(y)
        if pr.area[y] < 20.0 or sl[x - 1] is None or sl[y - 1] is None:
            continue
        s0 = tuple(slice(min(p.start, q.start), max(p.stop, q.stop))
                   for p, q in zip(sl[x - 1], sl[y - 1], strict=True))
        sub = pr.lab[s0]
        dist = ndi.distance_transform_edt(sub != x)
        out["merged"].append({"engine": int(a), "proto": [x, y],
                              "proto_m2": [round(float(pr.area[x])), round(float(pr.area[y]))],
                              "gap_m": round(float(dist[sub == y].min()) * pr.m["cell"], 2)})
    ras = d.raster
    lab = d.final[ras.lab]
    for b, dd in cmp["parted_list"][:top]:
        x, y = sorted(dd, key=lambda k: -dd[k])[:2]
        px = np.column_stack((ras.rows[lab == int(x)], ras.cols[lab == int(x)]))
        py = np.column_stack((ras.rows[lab == int(y)], ras.cols[lab == int(y)]))
        if not len(px) or not len(py):
            continue
        g = float(cKDTree(px).query(py, k=1)[0].min()) * d.grid.step
        out["parted"].append({"proto": int(b), "engine": [int(x), int(y)],
                              "engine_m2": [round(float(ras.area[int(x)])),
                                            round(float(ras.area[int(y)]))],
                              "gap_m_1m_cells": round(g, 1)})
    return out


def _classes(nd) -> dict:
    """G2 (components by class, placed) and G5 (rows with no shape)."""
    from auto_patch_v2.airport import outline_nodes as N
    cnt = collections.Counter()
    for fs in nd.shapes:
        if fs is not None:
            for k in fs.kind.tolist():
                cnt[{N.BODY: "body", N.SHEET: "sheet", N.FENCE: "fence",
                     N.RAILING: "railing"}[k]] += 1
    rows_with = collections.Counter()
    for k, fs in enumerate(nd.shapes):
        r = nd.rows.row[k]
        if fs is not None and len(fs.kind):
            rows_with[r] |= 1
    return dict(cnt), len(nd.rows.ids) - len(rows_with)


def _no_shape(airport, nd) -> dict:
    """G5: rows that draw no outline, by class (spec §2.4)."""
    out = collections.Counter()
    drawn = set(nd.rows.ids[r] for k, r in enumerate(nd.rows.row.tolist())
                if nd.shapes[k] is not None and len(nd.shapes[k].kind))
    seen = set(nd.rows.ids)
    for o in airport.dsf_objects:
        oid = str(o.id)
        if oid in drawn:
            continue
        res = getattr(o, "resolved_path", None)
        if not res:
            out["unresolved"] += 1
        elif oid not in seen:
            out["agp_no_placed_piece" if res.lower().endswith(".agp") else "other"] += 1
        else:
            ks = [k for k, r in enumerate(nd.rows.row.tolist()) if nd.rows.ids[r] == oid]
            fs = [nd.shapes[k] for k in ks]
            if all(f is None for f in fs):
                out["unreadable"] += 1
            elif any(f is not None and len(f.lights) for f in fs):
                out["light_only"] += 1
            else:
                out["no_solid (draped, hidden at rest or empty)"] += 1
    return dict(out)


def _sites(view, airport, sites) -> list[dict]:
    """G6/G7: the engine's group at each site (its outline mask)."""
    out = view.outline
    to_xy = airport.frame.transformers()[0]
    rows = []
    for name, (lat, lon) in sites:
        e, n = to_xy(lon, lat)
        r, c = out.grid.cells(np.array([e]), np.array([n]), out.grid.step)
        hit = []
        for g in out.masks:
            r0, c0, h, w, _b = out.masks[g]
            if r0 - 1 <= r[0] <= r0 + h and c0 - 1 <= c[0] <= c0 + w:
                _r0, _c0, m = out.mask(g)
                rr, cc = int(r[0]) - r0, int(c[0]) - c0
                win = m[max(0, rr - 1):rr + 2, max(0, cc - 1):cc + 2]
                if win.any():
                    hit.append(g)
        rows.append({"site": name, "lat": lat, "lon": lon,
                     "groups": [{"gid": int(g), "area_m2": round(out.area.get(g, 0.0)),
                                 "parts": int((view.gids == g).sum())} for g in hit]})
    return rows


def _probe(d, pr, frame, at, radius: float) -> list[dict]:
    """Every node within ``radius`` m of ``at`` (lat, lon): its file,
    component, class, engine raw/final group, prototype raw/after-link
    label."""
    from auto_patch_v2.airport import outline_nodes as N
    from auto_patch_v2.airport.unit_perimeter import projector
    nd = d.nodes
    to_xy, to_ll = projector(frame)
    x, y = to_xy(np.array([at[1]]), np.array([at[0]]))
    near = np.flatnonzero((nd.box[:, 0] <= x[0] + radius) & (nd.box[:, 2] >= x[0] - radius)
                          & (nd.box[:, 1] <= y[0] + radius) & (nd.box[:, 3] >= y[0] - radius))
    lon, lat = to_ll(nd.pick[near, 0], nd.pick[near, 1])
    px, py = pr.px(lat, lon)
    a, b = pr.read(pr.lab, px, py), pr.read(pr.out, px / 4.0, py / 4.0)
    out = []
    for j, k in enumerate(near.tolist()):
        r = nd.rows.row[nd.place[k]]
        fs = nd.shapes[nd.place[k]]
        out.append({"row": nd.rows.ids[r], "file": os.path.basename(nd.rows.path[nd.place[k]]),
                    "comp": int(nd.comp[k]),
                    "class": {N.BODY: "body", N.RAILING: "railing"}.get(
                        int(fs.kind[nd.comp[k]]), "?") if fs is not None else "?",
                    "raw": int(d.raster.node[k]), "final": int(d.final[d.raster.node[k]]),
                    "proto_raw": int(a[j]), "proto_out": int(b[j]),
                    "bottom": round(float(nd.bottom[k]), 2)})
    return out


def census(stage: str, proto_dir: str, sites=(), probes=(), radius: float = 15.0) -> dict:
    from auto_patch_v2.airport import outline_groups as OG
    with open(stage, "rb") as fh:
        cap = pickle.load(fh)
    airport = cap["airport"]
    icao = cap.get("icao") or airport.icao
    rep: dict = {"icao": icao}
    part = airport.partition
    view = part.footprint
    ground = set()
    pr = Proto(proto_dir, icao)
    for railing in (True, False):
        law = _law(airport, railing)
        t0 = time.perf_counter()
        d = OG.derive(airport, _cache(law), law, ground)
        nd = d.nodes
        from auto_patch_v2.airport.unit_perimeter import projector
        lon, lat = projector(airport.frame)[1](nd.pick[:, 0], nd.pick[:, 1])
        x, y = pr.px(np.asarray(lat), np.asarray(lon))
        raw = d.raster.node
        arm = {"seconds": round(time.perf_counter() - t0, 1)}
        if railing:
            arm["G1_rows"] = {"dsf_rows": len(airport.dsf_objects), "drawn_rows": len(nd.rows.ids),
                              "placements": len(nd.rows.path)}
            arm["G2_components"], _n = _classes(nd)
            arm["G3_raw_groups"] = {"groups": int((d.raster.area > 0).sum()),
                                    "over_20m2": int((d.raster.area > 20.0).sum())}
            arm["G3_partition"] = compare(raw, pr.read(pr.lab, x, y), d.raster.area, pr.area, 20.0)
            arm["G3_gaps"] = gaps(arm["G3_partition"], pr, d)
            # the link test on the raw groups (no loose-piece rule: the
            # prototype has none)
            masks = OG.masks_of(d.raster.rows, d.raster.cols, d.raster.lab)
            o = OG.Outline(d.grid, masks, {}, d.level.astype(np.float32), np.zeros((0, 2)))
            found = OG.split_masks(o, sorted(masks), airport, law)
            to_ll = airport.frame.transformers()[1]
            links = []
            sub = raw.copy() * 0
            nxt = int(raw.max()) + 1 if len(raw) else 1
            for g, (_lm, lk) in found.items():
                for q in lk:
                    e, n = d.grid.centre(np.array([q.at[0]]), np.array([q.at[1]]), d.grid.step)
                    la, lo = to_ll(float(e[0]), float(n[0]))
                    links.append({"group": int(g), "lat": round(la, 5), "lon": round(lo, 5),
                                  "gap_m": round(q.gap_m), "dz": None if q.dz is None
                                  else round(q.dz, 1), "split": q.split})
            after = raw.copy()
            pr_, pc_ = d.grid.cells(nd.pick[:, 0], nd.pick[:, 1], d.grid.step)
            for g, (lm, _lk) in found.items():
                if lm is None:
                    continue
                r0, c0, _h, _w, _b = masks[g]
                at = np.flatnonzero(raw == g)
                rr = np.clip(pr_[at] - r0, 0, lm.shape[0] - 1)
                cc = np.clip(pc_[at] - c0, 0, lm.shape[1] - 1)
                s = lm[rr, cc]
                for v in np.unique(s).tolist():
                    after[at[s == v]] = nxt
                    nxt += 1
            del sub
            arm["G4_links"] = {"found": len(links), "split": sum(q["split"] for q in links),
                               "list": links}
            ea = np.bincount(after, minlength=nxt).astype(float)
            arm["G4_partition_after_links"] = compare(
                after, pr.read(pr.out, x / 4.0, y / 4.0), ea, pr.area_out, 20.0)
            arm["G5_no_shape"] = _no_shape(airport, nd)
            # G8: files whose bodies end in more than one group
            row = nd.rows.row[nd.place]
            fin = d.final[raw]
            per = collections.defaultdict(set)
            for r_, g_ in zip(row.tolist(), fin.tolist(), strict=True):
                if g_:
                    per[r_].add(g_)
            multi = [r_ for r_, gs in per.items() if len(gs) > 1]
            rows_per = collections.Counter(g_ for gs in per.values() for g_ in gs)
            loose = [r_ for r_ in multi if any(rows_per[g_] == 1 for g_ in per[r_])]
            moved = int((d.final[np.arange(len(d.final))] != np.arange(len(d.final))).sum())
            arm["G8_loose_pieces"] = {
                "groups_joined_to_their_file": moved,
                "joined_area_m2_over_20": int(sum(1 for k in range(len(d.final))
                                                 if d.final[k] != k and d.raster.area[k] > 20)),
                "files_in_two_or_more_groups": len(multi),
                "of_which_a_group_of_that_file_alone": len(loose)}
        else:
            # the default (railings link nothing): groups that part from the
            # prototype's reading
            t = rep["arms"]["railing_links_true"]
            at = {k: i for i, k in enumerate(t["_key"])}
            both = [(i, at[k]) for i, k in enumerate(zip(nd.place.tolist(), nd.comp.tolist(), strict=True))
                    if k in at]
            mine = np.array([i for i, _j in both], dtype=np.int64)
            theirs = np.array([j for _i, j in both], dtype=np.int64)
            arm["railing_default_groups"] = int((d.raster.area > 0).sum())
            arm["vs_railing_links_true"] = compare(raw[mine], t["_raw"][theirs], d.raster.area,
                                                   t["_area"], 20.0)
        if railing and probes:
            rep["probes"] = {"%s=%s,%s" % (nm, la, lo): _probe(d, pr, airport.frame,
                                                               (la, lo), radius)
                             for nm, (la, lo) in probes}
        arm["_raw"], arm["_area"] = raw, d.raster.area
        arm["_key"] = list(zip(nd.place.tolist(), nd.comp.tolist(), strict=True))
        rep.setdefault("arms", {})["railing_links_%s" % str(railing).lower()] = arm
    for a in rep["arms"].values():
        a.pop("_raw", None)
        a.pop("_area", None)
        a.pop("_key", None)
    if view is not None and getattr(view, "outline", None) is not None:
        rep["view"] = {"parts": int(len(view.pids)),
                       "groups": int(len(set(view.gids.tolist()) - {-1})),
                       "riders": len(view.riders), "links": len(view.outline.links),
                       "verdicts": len(getattr(part, "connectors", ()) or ())}
        if sites:
            rep["G6_sites"] = _sites(view, airport, sites)
    return rep


def outline_dump(stage: str) -> dict:
    """:func:`outline_rows` of a stage pickle (``--outlines``, module doc);
    a capture drawn before the outline groups is drawn first."""
    with open(stage, "rb") as fh:
        cap = pickle.load(fh)
    airport = cap["airport"]
    icao = cap.get("icao") or airport.icao
    if getattr(getattr(airport.partition, "footprint", None), "outline", None) is None:
        from v2_solve_replay import _outline_groups
        airport = _outline_groups(airport, _law(airport, False), icao)
    return outline_rows(airport, icao)


def outline_rows(airport, icao: str = "") -> dict:
    """``{"icao", "lat0", "lon0", "groups": {gid: polygons}, "cls": {gid:
    class}}``: ``airport``'s view groups (``model/outline_pad.
    group_outlines``); the class reads ``unknown`` on an airport that
    carries no group records."""
    from auto_patch_v2.model.outline_pad import group_outlines
    gs = [g for g in group_outlines(airport) if g.rings]
    first = [q for g in gs[:50] for q in g.rings[0][0]]
    lat0 = sum(q[0] for q in first) / max(1, len(first))
    lon0 = sum(q[1] for q in first) / max(1, len(first))
    recs = getattr(airport, "group_records", None) is not None
    return {"icao": icao or getattr(airport, "icao", ""), "lat0": lat0, "lon0": lon0,
            "groups": {str(g.gid): [[list(map(list, r)) for r in p] for p in g.rings] for g in gs},
            "cls": {str(g.gid): (g.cls if recs else "unknown") for g in gs}}


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("stage")
    ap.add_argument("--proto", default="")
    ap.add_argument("--outlines", default="", help="OUT.json: the view groups' outlines "
                    "(roadsin's OUTLINES); no census without --proto")
    ap.add_argument("--site", action="append", default=[], help="NAME=LAT,LON")
    ap.add_argument("--probe", action="append", default=[], help="NAME=LAT,LON: list the nodes "
                    "near it (file, class, engine and prototype labels)")
    ap.add_argument("--radius", type=float, default=15.0)
    ap.add_argument("--json", default="")
    a = ap.parse_args(argv)
    import O4_Machine_Jobs as _jobs
    _jobs.admit_process("outline_census")
    if a.outlines:
        dump = outline_dump(a.stage)
        with open(a.outlines, "w", encoding="utf-8") as fh:
            json.dump(dump, fh)
        print(f"{a.outlines}: {len(dump['groups'])} group outline(s)")
        if not a.proto:
            return 0
    if not a.proto:
        ap.error("--proto is required for the census")
    sites = []
    for s in a.site:
        nm, ll = s.split("=", 1)
        la, lo = (float(v) for v in ll.split(","))
        sites.append((nm, (la, lo)))
    probes = []
    for s_ in a.probe:
        nm, ll = s_.split("=", 1)
        la, lo = (float(v) for v in ll.split(","))
        probes.append((nm, (la, lo)))
    rep = census(a.stage, a.proto, sites, probes, a.radius)
    txt = json.dumps(rep, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    print(txt)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            fh.write(txt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
