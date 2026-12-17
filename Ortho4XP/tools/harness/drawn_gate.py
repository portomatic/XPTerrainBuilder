"""THE DRAWN GATE (#1903): the harness's verdict on what X-Plane DRAWS.

Lane rounds on tunnels, decks and levels passed their bars and looked
unchanged in the sim (LOWS, LGAV, KIAH, KLAX) because every bar read an
engine record -- the replay's solver surface, the census's patch, the
pre-write placement plan -- and none read the products X-Plane loads.
This gate reads only those products, in three layers, and a lane's PASS
means all three passed:

1. MESH -- WHICH ground is drawn.  The tile's base-mesh DSF (a harness
   build's own ``build_dir`` DSF; the owner's products: the load order's,
   ``O4_Mesh_Order.drawn_mesh_dsf``).  FAIL when a pack above our tile in
   ``scenery_packs.ini`` draws its own base mesh there (``hidden by``,
   ``O4_Mesh_Order.tile_mesh_order``: nothing we build is seen) or when
   the DSF is older than the patch (the drawn mesh cannot carry it).
2. PATCH -> DRAWN -- does the drawn mesh carry the patch?  Every node of
   the airport's patch with an ``alt_abs`` inside the tile, sampled on the
   drawn mesh: a node of a pavement role (``law.tables.pavement_roles``)
   off by more than the pavement bar (0.05 m), any other node off by more
   than the ground bar (0.5 m), after ``XY_TOL_M`` of horizontal slack
   (the drawn heights within 0.15 m bound the node: a near-vertical step
   read at a fixed (x, y) is off by metres no eye sees) -- the owner's
   visibility bars, the ones
   ``tools/drawn_site.py`` judges by -- is a place where the sim shows
   something other than the patch: the class a census of the patch can
   never see.  Failing nodes within ``CLUSTER_M`` fold into one site.
3. OBJECTS -- ``tools/drawn_check.py``'s claimed cut / deck / trench /
   split-level sites, each written row placed the way X-Plane places it
   on the same drawn mesh.  Measured only when the written pack IS this
   product's (the owner's install, or a harness build's ``--pack-copy``);
   a harness build without a copy stood its pack writes down, so the pack
   on disk is the owner's old one and the layer is NOT MEASURED.

4. ROADS (#2072) -- with ``--site``: every mapped vehicle road within a
   site's radius sampled on the drawn mesh each metre; a step between two
   consecutive samples over ``--road-step`` (default 0.5 m, the ground bar)
   FAILs the site (``tools/harness/drawn_roads.py``).

Verdict: FAIL when any layer fails; INCOMPLETE when nothing failed but a
layer was not measured (a patch-only build has no drawn product; a tile
build without ``--pack-copy`` has no written objects); PASS otherwise.
Exit 0 only on PASS.  A round is judged where it worked and against its
control: ``--site NAME=LAT,LON[,R]`` (repeat; R 150 m) judges only the
sites within R (the rest are counted as ``elsewhere``), and ``--against
BASE.json`` (the control's ``--json``) fails any site new or worse by more
than ``MOVED_M``, joined by PLACE (a patch site by lat/lon, an object site
by role + lat/lon at 6 dp; a row with no way id -- stack, split_level, join,
mouth, probe -- by name): way and node ids are minted per emit and shift
when a pass re-rings one way.  Several rows on one place compare worst
|delta| and FAIL count; a FAIL at a place the control lacks is new only
when no control FAIL of its role, claiming its object row, within
``CLUSTER_M`` was as bad.

5. SCORECARD (V0, RULINGS 2026-12-05g): ``drawn_observer``'s observer
   card per object group, read from the plans beside the patch on the
   drawn mesh; with ``--against`` a group worse than the control's by
   more than its visibility bar is MOVED.  ``--replay DIR`` reads the card
   alone off a replay's products on the design surface (the lane gate:
   no tile, no other layer).

``--site`` also reads the WALL FACES of the site's cuts (#2356,
``drawn_walls.py``: ground standing in front of a pack's wall face); a site
with no walled cut adds no layer.

``--predict PATCH`` (#2396 G1) reads the ROADS and OBJECTS layers on a
replay's emitted patch instead of a drawn tile -- the road layer through
``roadstep.site_row``, the objects through ``drawn_check.run_predict``
(deck stacks and deck trenches, ``drawn_deck_trench``; members from
``--plan``, a written pack's plan, else the sidecar's frame): a
PREDICTION, never a pass (``tools/v2_solve_replay.py --verify --site``
runs it after the verify families).

``build_airport.py --tile`` runs it on its own products after every tile
build (``<tag>.drawn.json``, ``result["drawn_gate"]``, a ``DRAWN`` line in
the progress log); ``--no-drawn-gate`` skips it.

Usage (from Ortho4XP/):
    venv/bin/python tools/harness/drawn_gate.py LGAV --tag T [--out DIR]
    venv/bin/python tools/harness/drawn_gate.py LGAV --tile +37+023 \\
        [--patches ROOT] [--custom-scenery DIR]
    venv/bin/python tools/harness/drawn_gate.py LGAV --replay DIR
    venv/bin/python tools/harness/drawn_gate.py LGAV --predict PATCH --site NAME=LAT,LON[,R] \\
        [--plan PLAN.json]
    ... [--json OUT] [--top N]
"""
from __future__ import annotations

import argparse
import copy
import glob
import json
import math
import os
import sys
import time
import xml.etree.ElementTree as ET

_TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(os.path.dirname(_TOOLS), "src"), _TOOLS):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# The console is UTF-8 before anything prints (#171, #125): ONE derivation
# site, ``src/O4_Console_Encoding.py``.  Twin: ``tests/test_console_encoding.py``.
import O4_Console_Encoding as _o4console  # noqa: E402, I001

_o4console.configure_console_streams()

import drawn_check as DC  # noqa: E402
import drawn_observer as OBS  # noqa: E402
from drawn_site import GROUND_BAR_M, PAVEMENT_BAR_M  # noqa: E402

__all__ = ["CLUSTER_M", "XY_TOL_M", "SITE_RADIUS_M", "MOVED_M", "patch_nodes",
           "mesh_follows_patch", "mesh_layer", "gate", "replay_gate", "judge", "after_build",
           "summary_line", "print_gate", "predict", "print_predict", "main"]

#: Failing patch nodes within this distance are one site.
CLUSTER_M = 10.0
#: The horizontal slack of a patch node's reading: the drawn heights within
#: this radius bound it.  The mesh carries a patch node a few cm off its
#: (x, y) (measured 0.01-0.07 m, LOWS / LGAV .mesh), and on a near-vertical
#: step (LOWS east: 469.20 -> 435.11 m over 0.49 m) a fixed-(x, y) read is
#: off by metres that no eye sees.
XY_TOL_M = 0.15
#: A ``--site`` judges what lies within this radius unless it names one.
SITE_RADIUS_M = 150.0
#: ``--against``: a site worse than its control by more than this moved.
MOVED_M = 0.05


# -- layer 2: does the drawn mesh carry the patch? -------------------------

def patch_nodes(patch_path):
    """``[(node_id, lon, lat, alt_abs, roles)]`` of every patch node with an
    ``alt_abs``; ``roles`` is the ``role`` (else ``o4_feature``) of each way
    through it, ``("(free)",)`` for a node on no way."""
    nodes, roles = {}, {}
    for _ev, el in ET.iterparse(patch_path):
        if el.tag == "node":
            alt = [t.get("v") for t in el.findall("tag") if t.get("k") == "alt_abs"]
            if alt:
                nodes[el.get("id")] = (float(el.get("lon")), float(el.get("lat")),
                                       float(alt[0]))
        elif el.tag == "way":
            tags = {t.get("k"): t.get("v") for t in el.findall("tag")}
            role = tags.get("role") or tags.get("o4_feature") or "?"
            for nd in el.findall("nd"):
                roles.setdefault(nd.get("ref"), set()).add(role)
            el.clear()
    return [(nid, x, y, z, tuple(sorted(roles.get(nid, ()))) or ("(free)",))
            for nid, (x, y, z) in nodes.items()]


def _cluster(rows):
    """Greedy fold of failing node rows (worst first) into sites."""
    sites = []
    for r in sorted(rows, key=lambda r: -abs(r["delta"])):
        kx = DC.M_PER_DEG * math.cos(math.radians(r["lat"]))
        for s in sites:
            if math.hypot((s["lon"] - r["lon"]) * kx,
                          (s["lat"] - r["lat"]) * DC.M_PER_DEG) <= CLUSTER_M:
                s["nodes"] += 1
                s["roles"] = sorted(set(s["roles"]) | set(r["roles"]))
                break
        else:
            sites.append(dict(r, nodes=1, roles=list(r["roles"])))
    return sites


def _ring(sample, x, y, n=8):
    """Drawn heights on a circle of ``XY_TOL_M`` around (x, y)."""
    kx = DC.M_PER_DEG * math.cos(math.radians(y))
    out = []
    for k in range(n):
        a = 2.0 * math.pi * k / n
        z = sample(x + XY_TOL_M * math.cos(a) / kx, y + XY_TOL_M * math.sin(a) / DC.M_PER_DEG)
        if not math.isnan(z):
            out.append(z)
    return out


def _off_by(z, at, ring):
    """How far ``z`` lies outside the drawn heights near it (signed: drawn
    minus patch); 0 when the mesh passes through ``z`` within ``XY_TOL_M``."""
    lo, hi = min([at] + ring), max([at] + ring)
    return 0.0 if lo <= z <= hi else (lo - z if z < lo else hi - z)


def mesh_follows_patch(nodes, sample, tile_ll, pavement,
                       pavement_bar=PAVEMENT_BAR_M, ground_bar=GROUND_BAR_M):
    """Layer 2 over ``nodes`` (:func:`patch_nodes`) inside the tile
    ``tile_ll`` = (lat, lon); ``sample(lon, lat)`` is the drawn mesh height
    (nan off the mesh); ``pavement`` the pavement role names."""
    lat0, lon0 = tile_ll
    by_role, over, off_mesh, n = {}, [], 0, 0
    for nid, x, y, z, roles in nodes:
        if not (lat0 <= y < lat0 + 1 and lon0 <= x < lon0 + 1):
            continue
        m = sample(x, y)
        if math.isnan(m):
            off_mesh += 1
            continue
        n += 1
        paved = any(r in pavement for r in roles)
        bar = pavement_bar if paved else ground_bar
        d = _off_by(z, m, _ring(sample, x, y))
        key = ("pavement " if paved else "ground ") + "+".join(roles)
        st = by_role.setdefault(key, {"nodes": 0, "over_bar": 0, "worst": 0.0})
        st["nodes"] += 1
        if abs(d) > abs(st["worst"]):
            st["worst"] = round(d, 2)
        if abs(d) > bar:
            st["over_bar"] += 1
            over.append({"node": nid, "lat": round(y, 6), "lon": round(x, 6),
                         "patch": round(z, 2), "drawn": round(m, 2),
                         "delta": round(d, 2), "bar": bar, "roles": roles})
    return {"nodes": n, "off_mesh": off_mesh, "over_bar": len(over),
            "pavement_bar_m": pavement_bar, "ground_bar_m": ground_bar,
            "by_role": by_role, "sites": _cluster(over),
            "verdict": "FAIL" if over else "PASS" if n else "NOT MEASURED"}


# -- layer 1: which mesh is drawn ------------------------------------------

def mesh_layer(dsfs, patch_path, hidden_by):
    """Layer 1: the drawn DSF(s), a pack hiding our tile, a stale DSF."""
    fails = [f"hidden by {name}: its base mesh is drawn on this tile, ours is not"
             for name in hidden_by]
    patch_t = os.path.getmtime(patch_path)
    fails += [f"stale: {d} is older than the patch (the drawn mesh cannot carry it)"
              for d in dsfs if os.path.getmtime(d) < patch_t]
    verdict = "FAIL" if fails else "PASS" if dsfs else "NOT MEASURED"
    return {"dsfs": list(dsfs), "hidden_by": list(hidden_by), "fails": fails,
            "verdict": verdict}


# -- the products ----------------------------------------------------------

def _custom_scenery(explicit):
    if explicit:
        return explicit
    import O4_Config_Utils  # noqa: F401
    from auto_patch_v2.planar.__main__ import _cfg_value
    return (_cfg_value("custom_scenery_dir")
            or os.path.expanduser("~/X-Plane 12/Custom Scenery"))


def _products(args):
    """(patch path, tile ``+LL+LLL``, drawn DSF list, hidden_by, incomplete)."""
    import O4_Mesh_Order
    if args.tag:
        res = json.load(open(os.path.join(args.out, f"{args.tag}.result.json"),
                             encoding="utf-8"))
        if not res.get("build_dir"):
            raise SystemExit("NOT MEASURED: a patch-only build has no drawn "
                             "product -- rebuild with --tile")
        patch_dir, build_dir = res["patch_dir"], res["build_dir"]
        tile = os.path.basename(patch_dir)
        dsfs = sorted(glob.glob(os.path.join(build_dir, "Earth nav data", "*",
                                             f"{tile}.dsf")))
    else:
        tile, build_dir = args.tile, ""
        lat, lon = int(tile[:3]), int(tile[3:])
        patch_dir = os.path.join(
            args.patches, f"{lat // 10 * 10:+03d}{lon // 10 * 10:+04d}", tile)
        drawn = O4_Mesh_Order.drawn_mesh_dsf(args.custom_scenery, lat, lon)
        dsfs = [drawn] if drawn else []
    lat, lon = int(tile[:3]), int(tile[3:])
    order = O4_Mesh_Order.tile_mesh_order(args.custom_scenery, lat, lon,
                                          build_dir=build_dir)
    incomplete = [] if order["checked"] else [
        f"our tile is not in the load order of {args.custom_scenery}: whether "
        f"a pack above it would hide it is not known (today X-Plane draws "
        f"{O4_Mesh_Order.drawn_mesh_dsf(args.custom_scenery, lat, lon) or 'nothing'})"]
    patch = os.path.join(patch_dir, f"{args.icao}_auto.patch.osm")
    if not os.path.isfile(patch):
        raise SystemExit(f"NOT MEASURED: no patch {patch}")
    return patch, tile, dsfs, order["hidden_by"], incomplete


def gate(args):
    """The three layers and the verdict for ``args`` (see :func:`main`)."""
    t0 = time.time()
    args.custom_scenery = _custom_scenery(getattr(args, "custom_scenery", None))
    patch, tile, dsfs, hidden, incomplete = _products(args)
    rep = {"icao": args.icao, "tile": tile, "patch": patch,
           "mesh": mesh_layer(dsfs, patch, hidden), "incomplete": incomplete}
    if not dsfs:
        rep["patch_to_drawn"] = {"verdict": "NOT MEASURED"}
        rep["objects"] = {"verdict": "NOT MEASURED", "why": "no drawn DSF"}
        return _verdict(rep, t0)
    sampler = DC.drawn_mesh([DC.stream_dsf(d) for d in dsfs],
                            DC.patch_bbox(patch, 0.012))
    from auto_patch_v2.law import Law
    from auto_patch_v2.law.tables import pavement_roles
    rep["patch_to_drawn"] = mesh_follows_patch(
        patch_nodes(patch), lambda x, y: DC.mesh_z(sampler, x, y),
        (int(tile[:3]), int(tile[3:])), set(pavement_roles(Law.for_airport(args.icao))))
    rep["objects"] = _objects(args, sampler, dsfs)
    card = OBS.products_card(args.icao, patch, sampler)
    if card is not None:
        card["object_defs"] = OBS.object_defs_of(os.path.dirname(patch), args.icao)
        rep["scorecard"] = card
    # owner 2026-12-16: a pack shipping its authored ground -- the drawn
    # ground under its kept objects against the author's
    from drawn_authored import authored_layer
    _root = rep["objects"].get("pack_root")
    _authored = authored_layer(_root, lambda x, y: DC.mesh_z(sampler, x, y)) if _root else None
    if _authored is not None:
        rep["authored"] = _authored
        rep["authored"]["seat"] = _authored_seat(args, _root, patch, sampler)
    _agp_joins(rep, tile, sampler,
               [parse_site(t) for t in getattr(args, "site", None) or ()])
    sites = [parse_site(t) for t in getattr(args, "site", None) or ()]
    if sites:
        import O4_File_Names as FNAMES
        from drawn_roads import ROAD_STEP_M, claimed_mouths, floor_rings, road_layer, wall_rings
        step = getattr(args, "road_step", None)
        try:
            side = json.load(open(patch + ".axes.json", encoding="utf-8"))
        except (OSError, ValueError):
            side = {}
        from drawn_deck_trench import road_decks
        rep["roads"] = road_layer(sites, lambda x, y: DC.mesh_z(sampler, x, y),
                                  FNAMES.OSM_dir, ROAD_STEP_M if step is None else step,
                                  mouths=claimed_mouths(side), floors=floor_rings(side),
                                  walls=wall_rings(side),
                                  decks=road_decks(getattr(args, "trenches", ()), patch))
        from drawn_walls import layer_for_gate
        walls = layer_for_gate(args, rep, sites, sampler, tile)
        if walls is not None:
            rep["walls"] = walls
        if getattr(args, "lidar_dev", False):
            rep["lidar"] = _lidar(args, sites, sampler, patch, tile, side)
    if getattr(args, "navscore", False):
        # an ADDED report (drawn_navscore): never part of the verdict
        import drawn_navscore
        rep["navscore"] = drawn_navscore.gate_card(
            rep, lambda x, y: DC.mesh_z(sampler, x, y), patch, args.icao)
    return _verdict(rep, t0)


def replay_gate(args):
    """``--replay DIR``: the scorecard alone, off a replay's products."""
    t0 = time.time()
    rep = {"icao": args.icao, "tile": "-", "patch": args.replay, "incomplete": [],
           "scorecard": OBS.replay_card(args.icao, args.replay)}
    rep["scorecard"]["object_defs"] = OBS.object_defs_of(args.replay, args.icao)
    for layer in ("mesh", "patch_to_drawn", "objects"):
        rep[layer] = {"verdict": "NOT JUDGED", "why": "a replay draws nothing",
                      "dsfs": [], "fails": []}
    rep["seconds"] = round(time.time() - t0, 1)
    return judge(rep)


def _lidar(args, sites, sampler, patch, tile, side):
    """Layer 5 (#2128, ``tools/harness/drawn_lidar.py``): the drawn ground and
    roads at each ``--site`` against the airport's cached inset."""
    import numpy
    import O4_File_Names as FNAMES
    from drawn_lidar import Lidar, airside_pavement, deck_rings, inset_path, lidar_layer
    path = inset_path(args.icao, int(tile[:3]), int(tile[3:]))
    if path is None:
        return {"verdict": "NOT MEASURED", "why": "no cached inset names the airport"}

    def many(lats, lons):
        got = sampler.sample_many(numpy.asarray(lats), numpy.asarray(lons))
        return numpy.array([numpy.nan if g is None else g.elevation_metres for g in got])
    rep = lidar_layer(sites, many, Lidar(path), deck_rings(side),
                      airside_pavement(patch, args.icao), FNAMES.OSM_dir)
    rep["inset"] = path
    return rep


def _objects(args, sampler, dsfs):
    """Layer 3 through ``drawn_check.run`` on the same sampler."""
    ns = argparse.Namespace(
        icao=args.icao, tile=getattr(args, "tile", None), tag=args.tag,
        out=getattr(args, "out", None), patches=getattr(args, "patches", None),
        radius=15.0, tol=0.3, margin=0.012, plan=getattr(args, "plan", None), mesh=None,
        sampler=sampler, sampler_dsfs=dsfs)
    try:
        rep = DC.run(ns)
    except SystemExit as exc:
        return {"verdict": "NOT MEASURED", "why": str(exc)}
    finally:
        # the deck trenches the road layer reads its decks from (G4)
        args.trenches = getattr(ns, "trenches", ())
    if not rep.get("pack_is_build_product", True):
        return {"verdict": "NOT MEASURED", "pack_root": rep["pack_root"],
                "why": "no --pack-copy: the pack on disk is the owner's install "
                       "as last written, not this build's objects"}
    sites = rep["sites"]
    failed = sum(s.get("verdict") == "FAIL" for s in sites)
    claimed = sum(s.get("verdict") in ("PASS", "FAIL") for s in sites)
    out = {"pack_root": rep["pack_root"], "sites": sites, "claimed": claimed,
           "failed": failed, "verdict": "FAIL" if failed else "PASS"}
    unclaimed = sum(s.get("role") == "UNCLAIMED" for s in sites)
    elsewhere = sorted({c["claim_id"] for c in rep["claims"] if not c["resource"]})
    if not claimed and (unclaimed or elsewhere):
        # a vacuous PASS is not a pass: cut sites with no object read
        # (a claim on a tile this build did not write -- LOWS +47+013's
        # mouths are claimed by +47+012's entrance object)
        out["verdict"] = "NOT MEASURED"
        out["why"] = (f"no claimed object read at {unclaimed} cut site(s)"
                      + (f"; {len(elsewhere)} claim(s) resolve to no written "
                         f"row here (a tile this build did not write?)"
                         if elsewhere else ""))
    return out


def _agp_joins(rep, tile, sampler, sites=()):
    """#2090: the joined .agp groups of the written pack, judged at their
    floor joints (``tools/drawn_agp.py``) -- part of the objects layer."""
    obj = rep["objects"]
    root = obj.get("pack_root")
    if not root or "no --pack-copy" in obj.get("why", ""):
        return
    from drawn_agp import join_rows, lifted_or_near, written_rows
    from drawn_site import dsftool
    try:
        dump = written_rows(root, tile, dsftool())
    except (OSError, RuntimeError, SystemExit) as exc:
        obj["agp_joins_why"] = str(exc)
        return
    if dump is None:
        return
    rows = join_rows(dump, root, lambda lon, lat: DC.mesh_z(sampler, lon, lat),
                     lifted_or_near(sites))
    if not rows:
        return
    obj.setdefault("sites", []).extend(rows)
    obj["failed"] = obj.get("failed", 0) + sum(r["verdict"] == "FAIL" for r in rows)
    obj["claimed"] = obj.get("claimed", 0) + sum(r["verdict"] in ("PASS", "FAIL")
                                                 for r in rows)
    if obj["failed"]:
        obj["verdict"] = "FAIL"
    elif obj["verdict"] == "NOT MEASURED" and obj["claimed"]:
        obj["verdict"] = "PASS"
        obj.pop("why", None)


def _verdict(rep, t0):
    rep["seconds"] = round(time.time() - t0, 1)
    return judge(rep)


# -- judging a round: its sites, its control -------------------------------

def _near(row, sites):
    for _name, lat, lon, r in sites:
        kx = DC.M_PER_DEG * math.cos(math.radians(lat))
        if math.hypot((row["lon"] - lon) * kx, (row["lat"] - lat) * DC.M_PER_DEG) <= r:
            return True
    return False


# Rows without a way id: their name IS their identity.
_NAMED_ROLES = frozenset(("stack", "split_level", "join", "mouth", "probe", "deck_trench"))


def _place(row):
    """An object site's identity across two builds: ``(role, lat, lon)`` at
    6 dp -- way ids are minted per emit and shift when an upstream pass
    re-rings a way -- or the name of a row that carries no way id."""
    name = str(row.get("site", ""))
    role = name.split(" ", 1)[0]
    if role in _NAMED_ROLES or row.get("lat") is None:
        return name
    return (role, round(row["lat"], 6), round(row["lon"], 6))


def _by_place(rows):
    out = {}
    for r in rows:
        out.setdefault(_place(r), []).append(r)
    return out


def _fails(rows):
    """``(FAIL count, worst |delta| of the FAILs or None, a site name)``."""
    bad = [r for r in rows if r.get("verdict") == "FAIL"]
    deltas = [abs(r["delta"]) for r in bad if r.get("delta") is not None]
    return len(bad), (max(deltas) if deltas else None), (bad or rows)[0]["site"]


def _metres(a, b):
    kx = DC.M_PER_DEG * math.cos(math.radians(a["lat"]))
    return math.hypot((a["lon"] - b["lon"]) * kx, (a["lat"] - b["lat"]) * DC.M_PER_DEG)


def _held_by_control(row, base_fails):
    """A FAIL at a place the control lacks is not new when a control FAIL of
    the same role, claiming the same object row, within ``CLUSTER_M``, was
    at least as bad (less ``MOVED_M``): the same defect read one node over."""
    role = str(row["site"]).split(" ", 1)[0]
    claims = {o.get("row") for o in row.get("objects") or ()} - {None}
    worst = abs(row["delta"]) if row.get("delta") is not None else None
    for b in base_fails:
        if str(b["site"]).split(" ", 1)[0] != role or _metres(row, b) > CLUSTER_M:
            continue
        theirs = {o.get("row") for o in b.get("objects") or ()} - {None}
        if (claims or theirs) and not claims & theirs:
            continue
        if worst is None or (b.get("delta") is not None
                             and abs(b["delta"]) >= worst - MOVED_M):
            return b
    return None


def _moved_objects(rows, base_rows):
    out = []
    was = _by_place(base_rows)
    base_fails = [r for r in base_rows if r.get("verdict") == "FAIL"]
    for key, here in _by_place(rows).items():
        n, worst, name = _fails(here)
        if not n:
            continue
        b = was.get(key)
        if b is None:
            if any(_held_by_control(r, base_fails) is None
                   for r in here if r.get("verdict") == "FAIL"):
                out.append(f"objects {name}: new -> FAIL"
                           + (f" {worst:.2f}" if worst is not None else ""))
            continue
        bn, bworst, bname = _fails(b)
        ctl = f"objects {name} (control {bname})"
        if not bn:
            out.append(f"{ctl}: {b[0].get('verdict')} -> FAIL")
        elif n > bn:
            out.append(f"{ctl}: {bn} -> {n} FAIL rows")
        elif worst is not None and bworst is not None and worst > bworst + MOVED_M:
            out.append(f"{ctl}: FAIL |{bworst:.2f}| -> |{worst:.2f}|")
    return out


def _moved(rep, base):
    """Sites new or worse than the control ``base`` (a gate ``--json``),
    joined by PLACE: a patch site by (lat, lon), an object site by
    ``_place`` -- never by an id the emit mints."""
    out = []
    was = {(round(s["lat"], 6), round(s["lon"], 6)): s
           for s in base.get("patch_to_drawn", {}).get("sites", [])}
    for s in rep.get("patch_to_drawn", {}).get("sites", []):
        b = was.get((round(s["lat"], 6), round(s["lon"], 6)))
        if b is None or abs(s["delta"]) > abs(b["delta"]) + MOVED_M:
            ctl = "" if b is None else f" (control node {b['node']})"
            out.append(f"patch->drawn node {s['node']}{ctl} @{s['lat']},{s['lon']}: "
                       f"{'new' if b is None else b['delta']} -> {s['delta']:+.2f}")
    was = {r["site"]: r for r in base.get("roads", {}).get("sites", [])}
    for r in rep.get("roads", {}).get("sites", []):
        b = was.get(r["site"])
        if r.get("verdict") == "FAIL" and (b is None or b.get("max_step_m") is None or
                                           r["max_step_m"] > b["max_step_m"] + MOVED_M):
            out.append(f"roads {r['site']}: {'new' if b is None else b.get('max_step_m')} "
                       f"-> {r['max_step_m']:.2f} m step")
    from drawn_walls import moved as walls_moved
    out += walls_moved(rep.get("walls"), base.get("walls"), MOVED_M)
    out += OBS.moved(rep.get("scorecard"), base.get("scorecard"))
    return out + _moved_objects(rep.get("objects", {}).get("sites", []),
                                base.get("objects", {}).get("sites", []))


def judge(rep, sites=(), base=None):
    """Narrow ``rep``'s verdict to ``sites`` (``(name, lat, lon, r)``) and
    fail anything that moved against ``base``; records what it judged."""
    if sites:
        for layer in ("patch_to_drawn", "objects"):
            rows = rep.get(layer, {}).get("sites")
            if rows is None or rep[layer]["verdict"] == "NOT MEASURED":
                continue
            kept = [r for r in rows if _near(r, sites)]
            rep[layer]["elsewhere"] = len(rows) - len(kept)
            rep[layer]["sites"] = kept
            bad = [r for r in kept if layer == "patch_to_drawn" or r.get("verdict") == "FAIL"]
            if layer == "objects":
                rep[layer]["failed"] = len(bad)
                rep[layer]["claimed"] = sum(r.get("verdict") in ("PASS", "FAIL") for r in kept)
            else:
                rep[layer]["over_bar"] = sum(r["nodes"] for r in kept)
            rep[layer]["verdict"] = "FAIL" if bad else "PASS"
        rep["judged_sites"] = [list(s) for s in sites]
    if base is not None:
        rep["moved"] = _moved(rep, base)
        # riders review §6 B3: new only because the key changed (unit:N ->
        # g<gid>): counted apart, never MOVED
        rep["rekeyed"] = OBS.rekeyed(rep.get("scorecard"), base.get("scorecard"))
    layers = [rep["mesh"]["verdict"], rep["patch_to_drawn"]["verdict"],
              rep["objects"]["verdict"]] + ([rep["roads"]["verdict"]] if "roads" in rep else []) \
        + [rep[k]["verdict"] for k in ("lidar", "walls", "authored") if k in rep]
    layers = [v for v in layers if v != "NOT JUDGED"]
    rep["verdict"] = ("FAIL" if "FAIL" in layers or rep.get("moved") else
                      "INCOMPLETE" if "NOT MEASURED" in layers or rep["incomplete"]
                      else "PASS")
    return rep


def _authored_seat(args, root, patch, sampler):
    """The skirt-aware seat of an authored-ground pack's objects on the
    drawn mesh (``drawn_authored.seat_layer``), per ``--site`` (a box of
    half-side R) and in-core."""
    import numpy as np
    from drawn_authored import pack_placements, seat_layer
    z = np.vectorize(lambda x, y: DC.mesh_z(sampler, float(x), float(y)), otypes=[float])
    regions = {}
    for name, lat, lon, r in (parse_site(t) for t in getattr(args, "site", None) or ()):
        regions[name] = (lambda la, lo, a=lat, b=lon, rr=r: abs(la - a) * 111_320.0 < rr
                         and abs(lo - b) * 111_320.0 * math.cos(math.radians(a)) < rr)
    try:
        rows = pack_placements(root, os.path.join(os.path.dirname(patch), "authored_seat"))
    except Exception as exc:                      # the gate reports, never dies here
        return {"verdict": "NOT MEASURED", "why": f"{type(exc).__name__}: {exc}"}
    # the bar's populations are "in core"; off-core rows stand on the pack's
    # missing base terrain (msfs-authored-ground addendum) and are not ours.
    # With DEM prep's verdict in the sidecar (hybrid spec §6.3) the anchor
    # population splits kept / withdrawn / off-core, per --site
    from roadstep import _sidecar
    cls = _sidecar(patch).get("authored_classes")
    cls = {int(k): int(v) for k, v in cls.items()} if cls else None
    return {"in core": seat_layer(root, rows, z, z, regions, core_only=True, classes=cls),
            "whole": seat_layer(root, rows, z, z, regions, classes=cls)}


def parse_site(text):
    """``NAME=LAT,LON[,R]`` -> ``(name, lat, lon, r)``."""
    name, _, rest = text.rpartition("=")
    parts = [float(v) for v in rest.split(",")]
    if len(parts) not in (2, 3):
        raise SystemExit(f"--site {text!r}: want NAME=LAT,LON[,R]")
    return (name or rest, parts[0], parts[1],
            parts[2] if len(parts) == 3 else SITE_RADIUS_M)


# -- reporting -------------------------------------------------------------

def summary_line(rep):
    """One line: the verdict and each layer's count."""
    p2d, obj = rep.get("patch_to_drawn", {}), rep.get("objects", {})
    tail = (f" ({obj['why']})" if obj.get("why") else
            f" ({obj['failed']} of {obj['claimed']} claimed sites FAIL)" if "failed" in obj
            else "")
    return (f"DRAWN {rep['verdict']} {rep['icao']} {rep['tile']}: mesh "
            f"{rep['mesh']['verdict']}; patch->drawn {p2d.get('verdict')} "
            f"({p2d.get('over_bar', '-')} of {p2d.get('nodes', '-')} nodes over the "
            f"bars, {len(p2d.get('sites', []))} sites); objects {obj.get('verdict')}"
            + tail + (f"; roads {rep['roads']['verdict']} ({rep['roads']['failed']} "
                      f"site(s) over {rep['roads']['bar_m']} m)" if rep.get("roads") else "")
            + (f"; lidar {rep['lidar']['verdict']} ({rep['lidar'].get('failed', '-')} "
               f"site(s))" if rep.get("lidar") else "")
            + (f"; walls {rep['walls']['verdict']} ({rep['walls']['failed']} cut(s))"
               if rep.get("walls") else "")
            + (f"; scorecard {OBS.counts_line(rep['scorecard'])}"
               if rep.get("scorecard") else "")
            + (f"; authored ground {rep['authored']['verdict']} "
               f"({rep['authored'].get('failed', '-')} of {rep['authored'].get('measured', '-')} "
               f"rows over {rep['authored'].get('bar_m', '-')} m, median "
               f"{rep['authored'].get('median_off_m')} m)" if rep.get("authored") else ""))


def print_gate(rep, top=20):
    if rep.get("scorecard"):
        print("\n".join(OBS.card_lines(rep["scorecard"], min(top, 5))))
        print("\n".join(OBS.object_defs_lines(rep["scorecard"].get("object_defs"),
                                               min(top, 5))))
    m = rep["mesh"]
    print(f"DRAWN GATE {rep['icao']} {rep['tile']}  patch {rep['patch']}")
    print(f"  mesh {m['verdict']}: {', '.join(m['dsfs']) or 'no drawn DSF'}")
    for f in m["fails"] + rep["incomplete"]:
        print(f"     {f}")
    p2d = rep["patch_to_drawn"]
    if "sites" in p2d and "nodes" in p2d:
        print(f"  patch->drawn {p2d['verdict']}: {p2d['over_bar']} of {p2d['nodes']} "
              f"nodes over the bars (pavement {p2d['pavement_bar_m']} m, ground "
              f"{p2d['ground_bar_m']} m), {len(p2d['sites'])} sites")
        for s in p2d["sites"][:top]:
            print(f"     {s['delta']:+7.2f} @{s['lat']},{s['lon']} node {s['node']} "
                  f"patch {s['patch']:.2f} drawn {s['drawn']:.2f} ({s['nodes']} "
                  f"nodes; {'+'.join(s['roles'])})")
    obj = rep["objects"]
    print(f"  objects {obj['verdict']}: " + (obj["why"] if obj.get("why") else
          f"{obj['failed']} of {obj['claimed']} claimed sites FAIL"))
    for s in [s for s in obj.get("sites", []) if s.get("verdict") == "FAIL"][:top]:
        print(f"     FAIL {s['site']} @{s['lat']},{s['lon']}: {'; '.join(s['fails'])}")
    for s in [s for s in obj.get("sites", []) if str(s.get("site", "")).startswith("join ")
              and s.get("verdict") != "FAIL"][:top]:
        apart = "unread" if s["delta"] is None else f"{s['delta']:+.2f} m apart"
        print(f"     {s['verdict']} {s['site']} @{s['lat']},{s['lon']}: joined floors "
              f"{apart} (datums {s['datums'][0]:.2f} / "
              f"{s['datums'][1]:.2f}, step {s['step']:+.2f}; .agp, #2090)")
    roads = rep.get("roads")
    if roads:
        print(f"  roads {roads['verdict']}: {roads['failed']} site(s) over a "
              f"{roads['bar_m']} m step between {roads['step_m']} m samples")
        for r in roads["sites"]:
            print(f"     {r['verdict']} {r['site']}: {r['roads']} road run(s), max step "
                  f"{r.get('max_step_m', '-')} m" + (f" @{r['lat']},{r['lon']} way {r['way']} "
                                                    f"({r['highway']}) drawn {r['drawn']}"
                                                    if r.get("lat") is not None else ""))
            for g in r.get("over_bar", [])[1:]:
                print(f"       also over the bar: way {g['way']} ({g['highway']}) "
                      f"{g['max_step_m']} m @{g['lat']},{g['lon']} drawn {g['drawn']}")
            for f in r.get("mouth_faces", [])[:3]:
                print(f"       mouth face (not judged) way {f['way']} {f['step_m']} m "
                      f"@{f['lat']},{f['lon']}")
    lid = rep.get("lidar")
    if lid:
        print(f"  lidar {lid['verdict']}: " + (lid.get("why") or (
              f"{lid['failed']} site(s) over {lid['share_bar_pct']} % of the ground "
              f"{lid['dev_m']} m off the survey, or a road {lid['road_dev_m']} m off it "
              f"farther than {lid['deck_edge_m']} m from a deck")))
        for r in lid.get("sites", []):
            print(f"     {r['verdict']} {r['site']}: |drawn-lidar|>{lid['dev_m']} m "
                  f"{r['share_pct']} % of {r['samples']} (above {r['above_pct']} %, below "
                  f"{r['below_pct']} %); roads worst {r.get('road_dev_m')} m"
                  + (f" @{r['road_at'][0]},{r['road_at'][1]} way {r['road_way']} "
                     f"({r['road_delta']:+.2f})" if r.get("road_at") else ""))
    if rep.get("walls"):
        from drawn_walls import layer_lines
        print("\n".join(layer_lines(rep["walls"], top)))
    if rep.get("judged_sites"):
        where = ", ".join(f"{n} {r:.0f} m" for n, _a, _o, r in rep["judged_sites"])
        print(f"  judged within {where}"
              f" (elsewhere: patch->drawn {p2d.get('elsewhere', 0)}, objects "
              f"{obj.get('elsewhere', 0)} sites, not judged)")
    for m in rep.get("moved", []):
        print(f"     MOVED {m}")
    if rep.get("rekeyed"):
        print(f"  new keys (unit:N -> g<gid>, nothing of the control's at the place; not "
              f"MOVED): {len(rep['rekeyed'])}")
        for m in rep["rekeyed"][:min(top, 5)]:
            print(f"     NEW KEY {m}")
    print(summary_line(rep) + f"  [{rep['seconds']} s]")


# -- the prediction (#2396 G1) ---------------------------------------------

def predict(args):
    """``--predict PATCH``: the ROADS and OBJECTS layers on the emitted
    patch (module doc), each judged within the ``--site``s.  A PREDICTION:
    its verdict is FAIL or PREDICTED, never PASS."""
    t0 = time.time()
    import O4_File_Names as FNAMES
    from drawn_deck_trench import road_decks
    from roadstep import _sidecar, site_row
    sites = [parse_site(t) for t in args.site]
    ns = argparse.Namespace(icao=args.icao, predict=args.predict, plan=args.plan, dem=None,
                            tol=0.3, radius=15.0, sites=sites)
    rep = {"icao": args.icao, "patch": args.predict, "judged_sites": [list(s) for s in sites]}
    try:
        got = DC.run_predict(ns)
        rows = [r for r in got["sites"] if r.get("lat") is None or _near(r, sites)]
        failed = sum(r.get("verdict") == "FAIL" for r in rows)
        # #2396 P1: a deck trench read off its sidecar alone (no --plan)
        # has no verdict, and the gate fails CLOSED on it
        unwritten = sum(r.get("verdict") == "INCOMPLETE" and r.get("unwritten") for r in rows)
        rep["objects"] = {"pack_root": got["pack_root"], "sites": rows, "failed": failed,
                          "unwritten": unwritten,
                          "verdict": "FAIL" if failed or unwritten else "PREDICTED"}
    except SystemExit as exc:
        rep["objects"] = {"verdict": "NOT MEASURED", "why": str(exc), "sites": []}
    side = _sidecar(args.predict)
    decks = road_decks(getattr(ns, "trenches", ()), args.predict)
    roads = [site_row(args.predict, s, FNAMES.OSM_dir, side, decks) for s in sites]
    rep["roads"] = {"sites": roads, "failed": sum(r["verdict"] == "FAIL" for r in roads),
                    "decks": len(decks)}
    rep["verdict"] = ("FAIL" if rep["roads"]["failed"] or rep["objects"]["verdict"] == "FAIL"
                      else "PREDICTED")
    rep["seconds"] = round(time.time() - t0, 1)
    return rep


def print_predict(rep, top=20):
    """The prediction's lines (``drawn_check.print_report``'s object rows)."""
    print(f"PREDICTED GATE {rep['icao']}  patch {rep['patch']}  (a prediction, never a pass)")
    obj = rep["objects"]
    print(f"  objects {obj['verdict']}: " + (obj.get("why") or
          f"{obj['failed']} of {len(obj['sites'])} rows FAIL ({obj['pack_root']})"))
    if obj.get("pack_root") == "(sidecar frame)":
        print("     no --plan: a floor publishing no decks is not read as a deck trench "
              "(its roles need the written pack's geometry)")
    if obj.get("unwritten"):
        print(f"     {obj['unwritten']} deck trench row(s) PUBLISHED, NOT WRITTEN: no "
              "verdict, the gate fails closed (#2396 P1). Replay the object stage and "
              "read its WRITTEN rows (spec ybbn-trench-review-20261209 §4):\n"
              "       venv/bin/python tools/v2_solve_replay.py --replay PKL --from planar "
              "--emit DIR --rebake-plan --verify --site ...\n"
              "       venv/bin/python tools/v2_rebake_replay.py plan "
              "DIR/o4_v2_rebake_<ICAO>.json <tile .mesh> --graded DIR/<ICAO>.graded.json "
              "--tile LAT LON --runs 1 --sampler patch --write-pack COPY --plan-out "
              "DIR/o4_v2_placement_<ICAO>.json\n"
              "       venv/bin/python tools/harness/drawn_gate.py <ICAO> --predict "
              "DIR/<ICAO>_auto.patch.osm --plan DIR/o4_v2_placement_<ICAO>.json --site ...")
    for r in obj["sites"][:top]:
        if r.get("role") == "DECK_TRENCH" or r.get("verdict") == "FAIL":
            if r.get("role") == "DECK_TRENCH":
                from drawn_deck_trench import print_row
                print_row(r)
            else:
                print(f"     FAIL {r['site']} @{r.get('lat')},{r.get('lon')}: "
                      f"{'; '.join(r['fails'])}")
    roads = rep["roads"]
    print(f"  roads: {roads['failed']} site(s) over the step bar ({roads['decks']} deck "
          f"plate(s) not read: T3 / deck_flush judge their end lines)")
    for r in roads["sites"]:
        print(f"     {r['verdict']} {r['site']}: {r['roads']} road run(s), max step "
              f"{r.get('max_step_m', '-')} m" + (f" @{r['lat']},{r['lon']} way {r['way']} "
                                                f"({r['highway']}) patch {r['drawn']}"
                                                if r.get("lat") is not None else ""))
        for g in r.get("over_bar", [])[1:]:
            print(f"       also over the bar: way {g['way']} ({g['highway']}) "
                  f"{g['max_step_m']} m @{g['lat']},{g['lon']} patch {g['drawn']}")
    print(f"PREDICTED {rep['verdict']} {rep['icao']}: objects {obj['verdict']}; roads "
          f"{roads['failed']} site(s) FAIL  [{rep['seconds']} s]")


# -- the harness hook ------------------------------------------------------

def after_build(icao, tag, out_dir, custom_scenery=None, prog=None):
    """``build_airport.py --tile``'s closing gate on its own products:
    writes ``<out>/<tag>.drawn.json`` and returns the record for
    ``result["drawn_gate"]``.  Never raises: an error is the record."""
    ns = argparse.Namespace(icao=icao, tag=tag, out=str(out_dir), tile=None,
                            patches=None, custom_scenery=custom_scenery)
    path = os.path.join(str(out_dir), f"{tag}.drawn.json")
    try:
        rep = gate(ns)
        line = summary_line(rep)
    except SystemExit as exc:
        rep = {"icao": icao, "verdict": "INCOMPLETE", "error": str(exc)}
        line = f"DRAWN INCOMPLETE {icao}: {exc}"
    except Exception as exc:  # noqa: BLE001 -- the build stands; the record says why
        rep = {"icao": icao, "verdict": "INCOMPLETE", "error": repr(exc)}
        line = f"DRAWN INCOMPLETE {icao}: the gate raised {exc!r}"
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(rep, fh, indent=1, default=str)
    if prog is not None:
        prog.note(line)
    return {"verdict": rep["verdict"], "json": path, "line": line}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("icao")
    ap.add_argument("--tag", help="a harness build: <out>/<tag>.result.json")
    ap.add_argument("--out", default="/tmp/harness", help="harness --out dir")
    ap.add_argument("--tile", help="+LL+LLL: the owner's installed products")
    ap.add_argument("--patches", default=None,
                    help="Patches root for --tile (default: FNAMES.Patch_dir)")
    ap.add_argument("--custom-scenery", default=None,
                    help="X-Plane Custom Scenery (default: the cfg's custom_scenery_dir)")
    ap.add_argument("--site", action="append", default=[], metavar="NAME=LAT,LON[,R]",
                    help=f"judge only within R (default {SITE_RADIUS_M:.0f} m) of it; repeat")
    ap.add_argument("--road-step", type=float, default=None, metavar="M",
                    help="the roads layer's bar: FAIL a --site whose mapped roads step "
                         "more than M between 1 m drawn samples (default 0.5)")
    ap.add_argument("--lidar-dev", action="store_true",
                    help="the lidar layer (#2128): at each --site, the share of drawn "
                         "ground off the airport's inset by > 2 m outside deck rings and "
                         "airside pavement (bar 2 %%), and mapped roads > 25 m from a deck "
                         "within 0.5 m of it")
    ap.add_argument("--against", default=None, metavar="BASE.json",
                    help="the control's --json: fail any site new or worse")
    ap.add_argument("--plan", default=None, metavar="PLAN.json",
                    help="the objects layer reads a pack COPY's written plan "
                         "(v2_rebake_replay.py plan --write-pack COPY --plan-out PLAN; "
                         "pass --custom-scenery holding the copy)")
    ap.add_argument("--replay", default=None, metavar="DIR",
                    help="the lane gate: the scorecard alone off a replay's --emit "
                         "DIR --rebake-plan products and its placement plan "
                         "(v2_rebake_replay.py plan --sampler graded --plan-out "
                         "DIR/o4_v2_placement_<ICAO>.json)")
    ap.add_argument("--predict", default=None, metavar="PATCH",
                    help="#2396 G1: the roads and objects layers on a replay's emitted patch "
                         "(--plan for the written members); a prediction, never a pass")
    ap.add_argument("--navscore", action="store_true",
                    help="add the whole-airport NAVIGABILITY card (drawn_navscore; a "
                         "report, never the verdict); with --against, its diff")
    ap.add_argument("--json", default=None, help="write the full report here")
    ap.add_argument("--top", type=int, default=20, help="sites printed per layer")
    args = ap.parse_args(argv)
    if args.predict:
        if args.tag or args.tile or args.replay:
            ap.error("--predict reads a patch: no --tag / --tile / --replay")
        rep = predict(args)
        print_predict(rep, args.top)
        if args.json:
            with open(args.json, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(rep, fh, indent=1, default=str)
        return 1 if rep["verdict"] == "FAIL" else 0
    if sum(map(bool, (args.tag, args.tile, args.replay))) != 1:
        ap.error("exactly one of --tag, --tile, --replay or --predict")
    if args.tile and args.patches is None:
        import O4_File_Names as FNAMES
        args.patches = FNAMES.Patch_dir
    # 2026-12-09: the gate reads a built tile's meshes and plans — a lane
    # job like a replay: it takes its memory on the machine ledger first
    # (O4_Machine_Jobs; released at exit) and the machine watch sees it
    import O4_Machine_Jobs as _jobs
    _jobs.admit_process("drawn_gate", args.icao)
    full = replay_gate(args) if args.replay else gate(args)
    base = json.load(open(args.against, encoding="utf-8")) if args.against else None
    rep = judge(copy.deepcopy(full), [parse_site(t) for t in args.site], base)
    print_gate(rep, args.top)
    if full.get("navscore"):
        import drawn_navscore
        drawn_navscore.print_card(full["navscore"], 3)
        if (base or {}).get("navscore"):
            drawn_navscore.print_diff(drawn_navscore.diff(full["navscore"], base["navscore"]), 3)
    if args.json:
        # the WHOLE reading (a later round's --against control) and the
        # judged verdict beside it
        full["judged"] = {k: rep.get(k) for k in ("verdict", "judged_sites", "moved")}
        with open(args.json, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(full, fh, indent=1, default=str)
    return 0 if rep["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
