"""roadstep.py — the drawn gate's ROAD layer read on a PATCH's own surface
(a PREDICTION of what ``drawn_gate.py --site`` will draw), for a replay's
``--emit`` patch before any tile is built.

    venv/bin/python tools/harness/roadstep.py PATCH.osm NAME=LAT,LON[,R] [...] [--json OUT]
        [--graded ICAO.graded.json]

Each site prints the gate's verdict line and every road run over the bar
(``drawn_roads.road_layer``'s ``over_bar``, worst first), so one defect
never hides another (LEMD old terminal, 2026-11-27: a 3.33 m mouth face
hid three pad-rim steps of 0.6-1.4 m in the same circle).  The surface
is ``tools/patch_faces.PatchFaces`` (the patch's faces, 3 m stand-off;
where no face covers, ``patch_faces.fallback_dem``: the airport's
production tile DEM, or ``--dem GEOTIFF``); the mouths, floors and walls
the gate never judges come from the patch's ``.axes.json`` sidecar.  A
road sample the fallback cannot read turns a PASS into NOT MEASURED
(``unmeasured`` counts them): a road in a patch hole is judged or the row
says it was not (lane lpredhole, KATL: predicted 0.22, drawn 2.17).
Promoted on its second use from a one-miss review's scratch tool
(lane llemd3).

``--graded`` (``graded_faces.GradedFaces``) says WHAT each step stands on --
every run over the bar carries ``faces`` ({class: refs} within 3 m) -- and
adds three reads: the mapped-road metres per class over the sites, the metres
of it on each run-out's side BANK (``roads_on_banks``), and each site's steps
of groundside pavement that is NO road, by the classes that meet (owner
2026-12-12: "we want to solve all the groundside pavement").

``--edges`` (owner 2026-12-12T13:41Z: a graded road runs on past the patch
"where needed to bring roads smoothly to the base terrain with no steps")
lists every place a mapped road LEAVES the patch more than the bar off the
base terrain UNDER THAT POINT (:func:`edge_rows`) -- never the ground's own
fall over the sample step, and never only the worst of a road.

``--pad-air OFF.graded.json`` (with ``--graded``; spec group-pads-respec §6)
lists the pad-to-airside steps at each site (``graded_faces.pad_air_steps``:
a weld step over 0.05 m, a rise over 0.5 m across the keep-off band) and
apart those on pads OFF's map lacks (an A/B's outline additions).

``--grades`` lists every road whose worst grade over 10 m passes the road's cap
plus its crossfall (:func:`grade_rows`): a dip of a step every metre under the
bar is no step, and no road.

A patch that lies in a tile's folder is read WITH the other airports'
patches there (:func:`tile_patches`): the mesh takes the nodes of them all.
A replay's ``--emit`` folder holds one, so it says nothing of a neighbour."""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

_TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(os.path.dirname(_TOOLS), "src"), _TOOLS,
           os.path.join(_TOOLS, "harness")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# The console is UTF-8 before anything prints (#171, #125): ONE derivation
# site, ``src/O4_Console_Encoding.py``.  Twin: ``tests/test_console_encoding.py``.
import O4_Console_Encoding as _o4console  # noqa: E402, I001

_o4console.configure_console_streams()

import drawn_roads as DR  # noqa: E402
from drawn_gate import parse_site  # noqa: E402
from patch_faces import PatchFaces  # noqa: E402

#: the faces read around a site reach this far past its radius
_MARGIN_M = 60.0
#: a point this near a face reads it (``PatchFaces``' stand-off)
_STANDOFF_M = 3.0


def _sidecar(patch: str) -> dict:
    for cand in (patch + ".axes.json", patch.replace(".patch.osm", ".axes.json")):
        try:
            with open(cand, encoding="utf-8") as fh:
                return json.load(fh)
        except (OSError, ValueError):
            continue
    return {}


def ramp_rings(pf) -> list:
    """``[[(lat, lon), ...]]``: the outline of every tunnel ramp face of the
    patch as the sampler reads it (the face and its stand-off).  Where a
    TUNNEL way leaves one it goes underground through the ramp's end cap: the
    read jumps from the ramp's floor to the surface over the tunnel, which no
    driver meets (MEASURED HECA -1206 / -1207: 7.72 / 7.39 m, 3 m inside the
    tunnel way, the open roads -1205 / -2408 running onto the floor with no
    step).  Read as ``drawn_roads``' ``floors``: a tunnel way's alone."""
    out = []
    for role, _ref, poly in pf.faces:
        if role == "tunnel_ramp":
            grown = poly.buffer(pf.standoff)
            out.extend([(pf.lat0 + y / DR._M_PER_DEG, pf.lon0 + x / pf.kx)
                        for x, y in g.exterior.coords]
                       for g in getattr(grown, "geoms", [grown]))
    return out


def tile_patches(patch: str) -> list[str]:
    """The OTHER airports' patches of the tile ``patch`` is laid on (its
    folder's ``*_auto.patch.osm``): the mesh takes the nodes of them all
    (RULINGS 2026-12-12v site 5: HEAZ's patch dug two 7-9 m pits in HECA's
    pad, and HECA's patch alone read no step there)."""
    me = os.path.realpath(patch)
    return sorted(p for p in glob.glob(os.path.join(os.path.dirname(me), "*_auto.patch.osm"))
                  if os.path.realpath(p) != me)


def _on_the_tile(z, lat: float, lon: float, others):
    """The height the tile draws where this patch reads ``z``: another
    patch's face there that says otherwise by a step wins -- its nodes are
    in the mesh too."""
    for pf in others:
        got = pf.at(lat, lon)
        if got is not None and (z is None or abs(got[0] - z) > DR.ROAD_STEP_M):
            return got[0]
    return z


def site_row(patch: str, site, osm_root: str, side: dict, decks=(), dem=None) -> dict:
    """The road layer's row for one ``(name, lat, lon, r)`` site on the
    patch surface; ``decks`` the deck plates' rings never read
    (``drawn_deck_trench.road_decks``); ``dem`` the uncovered points'
    ``(lat, lon) -> z`` (default ``patch_faces.fallback_dem``)."""
    _name, lat, lon, r = site
    pf = PatchFaces(patch, (lat, lon), r + _MARGIN_M, dem=dem, standoff=_STANDOFF_M)
    others = [f for f in (PatchFaces(p, (lat, lon), r + _MARGIN_M, dem=pf.dem)
                          for p in tile_patches(patch)) if f.faces]

    seq: list = []          # (lat, lon, read the DEM) per sample, in order

    def sample(x, y):
        n = len(pf.uncovered)
        z = _on_the_tile(pf.elevation_at_or_none(y, x), y, x, others)
        seq.append((round(y, 6), round(x, 6), len(pf.uncovered) > n))
        return float("nan") if z is None else float(z)
    rep = DR.road_layer([site], sample, osm_root, mouths=DR.claimed_mouths(side),
                        floors=DR.floor_rings(side) + ramp_rings(pf), walls=DR.wall_rings(side),
                        decks=decks)
    row = rep["sites"][0]
    _mark_face_edges([row] + row.get("over_bar", []), seq)
    if pf.uncovered:
        row["uncovered"] = len(pf.uncovered)
    if pf.unmeasured:
        row["unmeasured"] = len(pf.unmeasured)
        if row["verdict"] == "PASS":
            row["verdict"] = "NOT MEASURED"
    return row


def _mark_face_edges(steps, seq) -> None:
    """``face_edge`` on a step whose pair runs from a face onto the DEM: the
    patch reads a cliff at the face's edge where the mesh draws a ramp down
    to its first DEM vertex, so the step is an UPPER BOUND on the drawn one
    (lane lpredhole: KATL 16.79 predicted, 2.17 drawn; HECA T3J 4.57, 0.42)."""
    at = {}
    for i in range(len(seq) - 1):
        at.setdefault(seq[i][:2], []).append(seq[i][2] != seq[i + 1][2])
    for st in steps:
        if any(at.get((st.get("lat"), st.get("lon")), ())):
            st["face_edge"] = True


def edge_rows(patch: str, site, osm_root: str, side: dict, decks=(), dem=None,
              bar: float = DR.ROAD_STEP_M) -> list[dict]:
    """Every crossing of the patch's edge by a mapped at-grade road of
    ``site`` whose last sample on a face stands more than ``bar`` off the
    base terrain under it, worst first (``--edges``)."""
    _name, lat, lon, r = site
    pf = PatchFaces(patch, (lat, lon), r + _MARGIN_M, dem=dem, standoff=3.0)
    bridges: list = []
    roads = DR.road_lines(osm_root, lat, lon, r, bridges)
    # nan where no road is judged: under a bridge, in a wall, on a deck
    judged, _in_wall = DR.masked_sampler(lambda _lo, _la: 0.0, lat, lon, bridges,
                                         DR.wall_rings(side), decks)
    out = []
    for wid, hw, pts, tunnel in roads:
        if tunnel:
            continue
        for run in DR._clip_runs(pts, lat, lon, r, DR.STEP_M):
            # a face's reading; ``True`` in a stand-off gap (still the patch);
            # ``None`` where no road is judged
            got = [None if judged(lo, la) != 0.0 else
                   pf.at(la, lo) or pf.across_gap(la, lo) is not None for la, lo in run]
            for i, (a, b) in enumerate(zip(got, got[1:], strict=False)):
                if a is None or b is None or bool(a) == bool(b):
                    continue
                k = i if a else i + 1
                la, lo = run[k]
                # a stand-off gap is named by the face the road came from
                inward = reversed(got[:i + 1]) if a else got[i + 1:]
                _z, role, ref = next((g for g in inward if isinstance(g, tuple)),
                                     (0.0, "", "(stand-off)"))
                z = got[k][0] if got[k] is not True else pf.across_gap(la, lo)
                off = z - float(pf.dem(la, lo))
                if abs(off) > bar:
                    out.append({"way": wid, "highway": hw, "lat": round(la, 6),
                                "lon": round(lo, 6), "off_m": round(off, 2),
                                "role": role, "ref": ref})
    return sorted(out, key=lambda q: (-abs(q["off_m"]), q["way"]))


def grade_rows(patch: str, site, osm_root: str, side: dict, decks=(), dem=None,
               spans: tuple[float, ...] = (10.0, 4.0)) -> list[dict]:
    """Every mapped at-grade road of ``site`` with its worst grade over each of
    ``spans`` metres (``{"grade": {span: [grade, lat, lon]}}``), steepest over
    the first span first (``--grades``)."""
    import math
    _name, lat, lon, r = site
    pf = PatchFaces(patch, (lat, lon), r + _MARGIN_M, dem=dem, standoff=3.0)

    def sample(lo, la):
        z = pf.elevation_at_or_none(la, lo)
        return float("nan") if z is None else float(z)
    bridges: list = []
    roads = DR.road_lines(osm_root, lat, lon, r, bridges)
    drawn, _in_wall = DR.masked_sampler(sample, lat, lon, bridges, DR.wall_rings(side), decks)
    kx = math.cos(math.radians(lat))
    out: dict = {}
    for wid, hw, pts, tunnel in roads:
        if tunnel:
            continue
        row = out.setdefault(wid, {"way": wid, "highway": hw, "grade": {}})
        for run in DR._clip_runs(pts, lat, lon, r, DR.STEP_M):
            z = [drawn(lo, la) for la, lo in run]
            s = [0.0]
            for (la0, lo0), (la1, lo1) in zip(run, run[1:], strict=False):
                s.append(s[-1] + 111_320.0 * math.hypot(la1 - la0, (lo1 - lo0) * kx))
            for span in spans:
                j, best = 0, row["grade"].get(span, [0.0, None, None])
                for i, (la, lo) in enumerate(run):
                    while j < len(run) and s[j] - s[i] < span:
                        j += 1
                    if j == len(run):
                        break
                    g = abs(z[j] - z[i]) / (s[j] - s[i])        # nan never passes
                    if g > best[0]:
                        best = [round(g, 4), round(la, 6), round(lo, 6)]
                row["grade"][span] = best
    return sorted((q for q in out.values() if q["grade"]),
                  key=lambda q: -q["grade"][spans[0]][0])


def _road_limit() -> float:
    """The road's cap along its travel plus its crossfall: the steepest a road
    within the law reads along a line."""
    from auto_patch_v2.law import Law
    from auto_patch_v2.law.tables import role_cap
    rc = role_cap(Law.load(), "service_road")
    return float(rc.longitudinal) + float(rc.transverse)


def _name_faces(rows, sites, graded: str, side: dict, osm_root: str) -> None:
    """``--graded`` (module doc): ``faces`` on every step, ``off_road`` on
    every row, and the mapped-road metres by class printed."""
    from graded_faces import GradedFaces
    gf = GradedFaces(graded, side)
    print(f"mapped road by class (m): {gf.road_metres(sites, osm_root)}")
    for ref, on in gf.roads_on_banks(sites, osm_root).items():
        if ref.startswith("runout:"):
            print(f"mapped road on {ref} (m): {on}")
    for row, site in zip(rows, sites, strict=True):
        for st in row.get("over_bar", ()):
            st["faces"] = gf.at(st["lat"], st["lon"])
        row["off_road"] = gf.off_road_steps(site)
        print(f"{row['site']}: {len(row['off_road'])} step(s) > 1 m of pavement off the roads")


def _pad_air(rows, sites, graded: str, off: str, side: dict) -> None:
    """``--pad-air`` (spec group-pads-respec §6): each site's pad-to-airside
    steps, and those of the pads OFF's map lacks (``new``)."""
    from graded_faces import GradedFaces
    gf = GradedFaces(graded, side)
    base = {str(f["ref"]).split("#", 1)[0] for f in GradedFaces(off).faces}
    new = {str(f["ref"]).split("#", 1)[0] for f in gf.faces} - base
    for row, site in zip(rows, sites, strict=True):
        row["pad_air"] = gf.pad_air_steps(site)
        row["pad_air_new"] = [q for q in row["pad_air"] if q["ref"].split("#", 1)[0] in new]
        print(f"{row['site']}: {len(row['pad_air'])} pad-to-airside step(s) "
              f"({len(row['pad_air_new'])} on pads OFF lacks)")
        for q in row["pad_air_new"][:12]:
            print(f"   {q['kind']} {q['step_m']} m at {q['run_m']} m @{q['at']} {q['ref']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("patch")
    ap.add_argument("sites", nargs="+", metavar="NAME=LAT,LON[,R]")
    ap.add_argument("--osm-root", default=None, help="default: the engine's OSM_data")
    ap.add_argument("--json", default=None)
    ap.add_argument("--graded", default=None, help="the replay's ICAO.graded.json: name the "
                    "faces at each step, and read the pavement off the roads too")
    ap.add_argument("--edges", action="store_true", help="list every place a road leaves "
                    "the patch more than the bar off the base terrain")
    ap.add_argument("--grades", action="store_true", help="list every road steeper over "
                    "10 m than its cap plus its crossfall")
    ap.add_argument("--pad-air", default=None, metavar="OFF.graded.json",
                    help="with --graded: the pad-to-airside steps (graded_faces."
                    "pad_air_steps) at each site; the pads whose refs OFF's graded map "
                    "lacks (the outline additions of an A/B) are listed apart")
    ap.add_argument("--dem", default=None, help="GeoTIFF for points no face covers "
                    "(default: the patch ICAO's production tile DEM, else its inset)")
    a = ap.parse_args(argv)
    if a.osm_root is None:
        import O4_File_Names as FNAMES
        a.osm_root = FNAMES.OSM_dir
    side = _sidecar(a.patch)
    from drawn_deck_trench import road_decks
    decks = road_decks((), a.patch)
    dem = None
    if a.dem:
        from patch_faces import _Dem
        dem = _Dem(a.dem)
    sites = [parse_site(t) for t in a.sites]
    rows = [site_row(a.patch, s, a.osm_root, side, decks, dem) for s in sites]
    if a.graded:
        _name_faces(rows, sites, a.graded, side, a.osm_root)
    for r in rows:
        print(f"{r['verdict']} {r['site']}: {r['roads']} road run(s), max step "
              f"{r.get('max_step_m', '-')} m"
              + (f" @{r['lat']},{r['lon']} way {r['way']} ({r['highway']}) patch {r['drawn']}"
                 if r.get("lat") is not None else "")
              + (" (face edge: an upper bound)" if r.get("face_edge") else "")
              + (f"; {r['unmeasured']} of {r['uncovered']} uncovered sample(s) UNREAD"
                 if r.get("unmeasured") else ""))
        for g in r.get("over_bar", [])[1:]:
            print(f"   also over the bar: way {g['way']} ({g['highway']}) {g['max_step_m']} m "
                  f"@{g['lat']},{g['lon']} patch {g['drawn']}")
    if a.pad_air and a.graded:
        _pad_air(rows, sites, a.graded, a.pad_air, side)
    if a.edges:
        for row, s in zip(rows, sites, strict=True):
            row["edges"] = edge_rows(a.patch, s, a.osm_root, side, decks, dem)
            print(f"{row['site']}: {len(row['edges'])} road(s) leave the patch more than "
                  f"{DR.ROAD_STEP_M} m off the base terrain")
            for q in row["edges"]:
                print(f"   {q['off_m']:+.2f} m way {q['way']} ({q['highway']}) @{q['lat']},"
                      f"{q['lon']} on {q['role']} {q['ref']}")
    if a.grades:
        limit = _road_limit()
        for row, s in zip(rows, sites, strict=True):
            got = grade_rows(a.patch, s, a.osm_root, side, decks, dem)
            row["grades"] = [q for q in got if q["grade"][10.0][0] > limit]
            print(f"{row['site']}: {len(row['grades'])} road(s) over {100 * limit:.0f} % over 10 m")
            for q in row["grades"]:
                print(f"   way {q['way']} ({q['highway']}) " + ", ".join(
                    f"{100 * g:.1f} % over {n:.0f} m @{la},{lo}"
                    for n, (g, la, lo) in q["grade"].items()))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, indent=1)
    if any(r["verdict"] == "FAIL" for r in rows):
        return 1
    return 2 if any(r.get("unmeasured") for r in rows) else 0


if __name__ == "__main__":
    raise SystemExit(main())
