#!/usr/bin/env python3
"""THE UNDERSIDE CENSUS (owner RULINGS 2026-11-25m, 25n; spec
``docs/specs/underside-height-map-20261125.md`` §6, §7 step 1): every
footprint unit's underside map (``auto_patch_v2/airport/unit_underside``)
over capture pickles, or over an airport's pack (``--pack ICAO``: load and
the build's own ``pipeline/build.pack_stage``, no cache write), read
against TODAY's seat from the last object-stage plan
(``o4_v2_placement_<ICAO>.json``: each body's zero ``surface_z - y_zero``
and the pad level its anchor reason names, ``on pad X at Z``).

Per unit: rows, stations (airside), ``t``, ``base``, levels, relief,
interiors, composite; ``D`` and today's zero from the plan; 25n (2) the
airside contact stations still more than 0.5 m off ``t``; 25n (1) the
no-pad units and their perimeter gaps over 0.5 m (our DEM against today's
zero).  Then the table per airport (units, no-pad, gaps, airside-off) and
the derivation seconds.  (The S3 admission verdict and the step-2 seat are
gone: the group seat is the one zero, spec beta12-seating-core R2.)  Reads only; builds
nothing; one capture at a time.

    venv/bin/python tools/underside_census.py CAP.pkl [...] [--plan P.json] [--json OUT]
    venv/bin/python tools/underside_census.py --registered [--icao ICAO ...]
    venv/bin/python tools/underside_census.py --pack ICAO [...]
    venv/bin/python tools/underside_census.py ... --unit firestation --unit pool_5
    venv/bin/python tools/underside_census.py CAP.pkl --water [--unit TEXT] [--gid N] [--json OUT]

``--water`` (spec beta12-seating-core §2.3, R1; one-seat-s2d §9 S0): the
group records (``airport/group_record``) -- per group its class, root, levels
with their witness verdicts and door line, today's lower slices beside; the
level-area histogram, the unwitnessed levels, the near-threshold lists; the
build and reader seconds.

``--pads`` (spec beta12-seating-core §4.2 G3a; library
``tools/underside_pads.py``): per capture, today's building pads against
the pads the G3 mint would make from the group records -- count, area,
groups gaining a pad, airside overlap, overlap between groups, vertex
growth, pieces under 50 m2, and the STOP verdict.

``--frame`` (architecture review beta12-seating-arch-review-20261208 §7
S0; library ``tools/underside_frame.py``): anchor families, the
several-family structures before / after the one frame (I1), I4 failed
reads, I6 seeds and pieces, I5 bodies on the airside, and the STOPs.

``--doors`` (review beta12-r2-review-20261207 §6 S0; library
``tools/underside_doors.py``): per record the old door against the wall
door, the class and the isolated witness, its place; the groups with no water cell and why.

``--registered`` reads the newest capture per ICAO in ``docs/frames.jsonl``
(``tools/sunk_census.registered``); ``--unit`` prints every unit whose
members' resources contain the text.  Twin: ``tests/test_underside_census.py``.
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import pickle
import re
import statistics as _st
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import O4_Console_Encoding as _o4console  # noqa: E402

_o4console.configure_console_streams()

#: where the last object-stage plans stand
PATCHES = os.environ.get("O4_PATCHES_ROOT", "/Users/noah/XPTerrainBuilderData/Patches")
#: a station this far off is a gap (m; 25n)
GAP_M = 0.5
_PAD = re.compile(r"on pad (\S+) at (-?\d+(?:\.\d+)?)")


def plan_path(icao: str) -> "str | None":
    """The newest ``o4_v2_placement_<ICAO>.json`` under :data:`PATCHES`."""
    got = glob.glob(os.path.join(PATCHES, "*", "*", f"o4_v2_placement_{icao}.json"))
    return max(got, key=os.path.getmtime) if got else None


def today_of(plan: "str | None") -> dict[str, list[tuple[float, "float | None"]]]:
    """``{row id: [(body zero, pad level or None), ...]}`` from a placement
    plan (module doc); ``{}`` without one."""
    if not plan:
        return {}
    out: dict[str, list] = {}
    for s in json.loads(Path(plan).read_text()).get("splits", ()):
        rid = f"dsf:obj{s['placement']['index']}"
        for b in s.get("bodies", ()):
            if b.get("surface_z") is None:
                continue
            m = _PAD.search(str(b.get("anchor_reason", "")))
            out.setdefault(rid, []).append(
                (float(b["surface_z"]) - float(b.get("y_zero") or 0.0),
                 float(m.group(2)) if m else None))
    return out


def _mode(xs: list[float]) -> "float | None":
    return float(_st.mode(round(x, 2) for x in xs)) if xs else None


def row_of(m, today: dict, many, to_ll, rsc: dict) -> dict:
    """One unit's census row (module doc)."""
    bodies = [b for r in m.key for b in today.get(r, ())]
    pads = [p for _z, p in bodies if p is not None]
    D = _mode(pads)
    z_today = _mode([z for z, p in bodies if p is not None] or [z for z, _p in bodies])
    g = np.asarray(many(m.e, m.n), dtype=float) if len(m.e) else np.zeros(0)
    air = np.asarray(m.airside, dtype=bool)
    row = {"unit": m.unit, "rows": len([r for r in m.key if not str(r).startswith("@")]),
           "res": sorted({rsc.get(r, "") for r in m.key})[:3],
           "stations": int(len(m.e)), "airside": int(air.sum()),
           "t": None if m.t is None else round(m.t, 3), "t_from": m.t_from,
           "base": None if m.base is None else round(m.base, 3),
           "levels": list(m.levels), "relief": round(m.relief, 2),
           "interiors": [i.kind for i in m.interiors], "composite": m.composite,
           "D": D, "z_today": z_today,
           "air_off": int(np.sum(np.abs(m.h[air] - m.t) > GAP_M)) if m.t is not None else 0}
    if len(m.e):
        c = to_ll(float(np.mean(m.e)), float(np.mean(m.n)))
        row["lat"], row["lon"] = round(c[0], 6), round(c[1], 6)
    if D is None and z_today is not None and len(g):
        row["no_pad_gaps"] = int(np.sum(np.abs(g - (z_today + m.h)) > GAP_M))
    return row


def census_of(icao: str, airport, law, cache, plan: "str | None") -> dict:
    """The rows of one airport (module doc) and the derivation seconds."""
    import dataclasses as _dc

    from auto_patch_v2.airport.underside_composite import dem_many
    from auto_patch_v2.airport.unit_underside import attach_undersides
    if not any(getattr(c, "pids", None) for c in airport.clusters or ()):
        from auto_patch_v2.planar.cluster import clusters
        airport = _dc.replace(airport, clusters=tuple(clusters(airport, law)))
    t0 = time.perf_counter()
    airport, _w = attach_undersides(airport, law, cache, cached=False)
    cold = time.perf_counter() - t0          # the files parsed here too
    t0 = time.perf_counter()
    attach_undersides(airport, law, cache, cached=False)
    warm = time.perf_counter() - t0          # the MISS cost: files already read
    today = today_of(plan)
    rsc = {mm.id: mm.resource for u in airport.partition.units for mm in u.members}
    many, to_ll = dem_many(airport.dem), airport.frame.transformers()[1]
    rows = [row_of(m, today, many, to_ll, rsc) for m in airport.undersides.values()]
    return {"icao": icao, "plan": plan, "seconds": round(warm, 2),
            "seconds_with_parse": round(cold, 2), "rows": rows}


def from_capture(path: str, plan: "str | None") -> dict:
    """:func:`census_of` over one capture pickle."""
    from auto_patch_v2.airport import frame_entry as _fe
    from auto_patch_v2.airport.obj8 import ResourceCache
    from auto_patch_v2.law import Law
    with open(path, "rb") as fh:
        cap = pickle.load(fh)
    icao, airport = cap["icao"], cap["airport"]
    del cap
    law = Law.for_airport(icao)
    cache = ResourceCache(law.tables.structures.basin.min_solid_thickness_m, _fe.quantum(law))
    return census_of(icao, airport, law, cache, plan or plan_path(icao))


def from_pack(icao: str, plan: "str | None") -> dict:
    """:func:`census_of` over the airport's pack, read by the build's own
    pack stage (no cache written)."""
    from auto_patch_v2.airport.load import load_with_report
    from auto_patch_v2.law import Law
    from auto_patch_v2.pipeline.build import pack_stage
    from auto_patch_v2.planar.__main__ import default_inputs
    law = Law.for_airport(icao)
    inputs = default_inputs()
    airport, lrep = load_with_report(icao, inputs, law)
    ps = pack_stage(icao, airport, law, inputs, lrep, out=lambda _m: None, write_cache=False)
    return census_of(icao, ps["airport"], law, ps["ocache"], plan or plan_path(icao))


def table(results: list[dict]) -> list[str]:
    """The table: per airport the units, the no-pad units, those with
    gaps, airside-off units and the derivation seconds."""
    out = [f"{'ICAO':5} {'units':>6} {'no-pad':>7} {'gaps>0.5':>8} {'air_off':>7} {'sec':>6}"]
    for r in results:
        rows = r["rows"]
        nopad = sum(1 for x in rows if x.get("D") is None and not x["stations"] == 0)
        gaps = sum(1 for x in rows if x.get("no_pad_gaps", 0) > 0)
        off = sum(1 for x in rows if x["air_off"] > 0)
        out.append(f"{r['icao']:5} {len(rows):>6} {nopad:>7} {gaps:>8} {off:>7} "
                   f"{r['seconds']:>6.2f}")
    return out


def _fmt(x: dict) -> str:
    return (f"  {x['unit']:<22} {','.join(x['res'])[:48]:<48} rows {x['rows']:>3} "
            f"st {x['stations']:>5}/{x['airside']:<4} t {x['t']} base {x['base']} "
            f"D {x['D']} today {x['z_today']}"
            f"{' COMPOSITE' if x['composite'] else ''} air_off {x['air_off']}"
            f" levels {x['levels']} interiors {x['interiors']}")


def perimeter_of(path: str, plan: "str | None" = None) -> dict:
    """STEP 3 (spec §3 G4, ``tools/perimeter_judge``): one ``--solved-out``
    pickle's graded perimeters judged in the patch and on the free raster;
    ``plan``: a rebake plan whose ``perimeters`` are the build's own."""
    from auto_patch_v2.law import Law
    from perimeter_judge import judge_solved
    with open(path, "rb") as fh:
        solved = pickle.load(fh)
    law = Law.for_airport(solved.get("law_icao") or solved["icao"])
    records = (json.loads(Path(plan).read_text(encoding="utf-8")).get("perimeters") or []
               if plan else None)
    t = time.time()
    res = judge_solved(solved, law, records)
    res.update(icao=solved["icao"], path=path, seconds=round(time.time() - t, 1))
    return res


def perimeter_lines(res: dict, units: "list[str]" = ()) -> list[str]:
    """The step-3 report of :func:`perimeter_of`: per graded unit (every one
    with an over; ``units`` the ones always printed) its free stations over
    0.5 m before and after the raster grade, its in-patch groundside over by
    role, and the totals."""
    out = [f"== {res['icao']} {res['path']}: {len(res['perimeters'])} graded perimeter(s) "
           f"({res['seconds']} s); raster grade {res.get('grade')}"]
    tot = {"free": 0, "before": 0, "after": 0, "ground": 0, "ground_over": 0, "uncut": 0}
    for pr, ip, fb, fa in zip(res["perimeters"], res["in_patch"], res["free_before"],
                              res["free_after"], strict=True):
        tot["free"] += fa.get("free", 0)
        tot["before"] += fb.get("over", 0)
        tot["after"] += fa.get("over", 0)
        tot["ground"] += ip["groundside"]
        tot["ground_over"] += ip["groundside_over"]
        tot["uncut"] += fa.get("uncut", 0)
        if not (fa.get("over") or ip["groundside_over"] or fb.get("over")
                or any(u in pr["unit"] or u in pr.get("res", "") for u in units)):
            continue
        roles = ", ".join(f"{r} {v[1]}/{v[0]} ({v[2]:+.2f})" for r, v in ip["by_role"].items())
        out.append(f"  {pr['unit'][:24]:<24} {pr.get('res', '')[:22]:<22} {pr['why']:<13} "
                   f"z0 {pr['z0']:.2f} st "
                   f"{pr['stations']} far {pr['far']} | free {fa.get('free', 0)} over "
                   f"{fb.get('over', 0)} -> {fa.get('over', 0)} boundary "
                   f"{fa.get('boundary', 0)} patch {fa.get('patch', 0)}"
                   + (f" interiors {fa.get('interior_cells')} postings: in patch "
                      f"{fa.get('in_patch', 0)} cut {fa.get('cut', 0)} uncut {fa['uncut']}, "
                      f"sub-posting cells {fa.get('subposting', 0)}" if "uncut" in fa else "")
                   + f" | in patch {roles}")
    out.append(f"  TOTAL free stations {tot['free']}: over 0.5 m {tot['before']} -> "
               f"{tot['after']}; in-patch groundside {tot['ground']}: over "
               f"{tot['ground_over']}; open-interior postings uncut {tot['uncut']}")
    return out


def water_of(path: str, units: "list[str]" = (), gids: "list[int]" = ()) -> dict:
    """``--water`` (spec beta12-seating-core §2.3, R1; one-seat-s2d §9 S0):
    the GROUP RECORDS of one capture (``airport/group_record.build``, the
    pack stage's own builder, on the captured clusters and maps): per group
    its class, root and how, levels with their witness verdicts, door line,
    and TODAY's lower slices of the group's seat cells beside
    (``underside_levels.flat_levels``); every raw piece off a root with its
    verdict (the level-area histogram); the upper candidates with their
    shares; the build and reader seconds."""
    from auto_patch_v2.airport import group_record as _grec
    from auto_patch_v2.airport import underside_levels as _ul
    from auto_patch_v2.airport.group_routing import seat_plan
    from auto_patch_v2.law import Law
    with open(path, "rb") as fh:
        cap = pickle.load(fh)
    icao, airport = cap["icao"], cap["airport"]
    del cap
    law = Law.for_airport(icao)
    recs, st = _grec.build(airport, law)
    seat = seat_plan(None, airport, law)
    kw = _ul.water_law(law)
    contacts = _ul.group_contacts(airport, _ul.map_groups(airport, seat.groups, seat.skip,
                                                          seat.adapted))
    res_of = _group_resources(airport, seat)
    groups = []
    for r in recs:
        named = r.gid in gids or any(u in x for u in units for x in res_of.get(r.gid, ()))
        if not (named or len(r.levels) > 1):
            continue
        sc = contacts.get(r.gid)
        today = ([x for x in _ul.flat_levels(sc, slope_max=kw["slope_max"], split_m=kw["split_m"])
                  if x.y <= -kw["split_m"] + 1e-9] if sc is not None and len(sc.h) else [])
        groups.append({**r.to_dict(), "res": sorted(res_of.get(r.gid, ()))[:6],
                       "today": [{"y": x.y, "m2": x.area_m2} for x in today]})
    cands = [{"gid": g, **_dc_dict(u)} for g, u in st["candidates"]]
    return {"icao": icao, "seconds": st["seconds"], "seconds_reader": st["reader_s"],
            "classes": st["classes"], "groups": groups, "pieces": st["pieces"],
            "candidates": cands, "kw": kw,
            "door_lines": sum(1 for r in recs if r.door_line is not None),
            "units": list(units), "gids": list(gids)}


def _dc_dict(u) -> dict:
    import dataclasses as _dc
    return _dc.asdict(u)


def _group_resources(airport, seat) -> dict[int, set]:
    """``gid -> its members' resource file names``."""
    pid_res = {p.pid: str(m.resource) for u in airport.partition.units for m in u.members
               for p in m.parts}
    out: dict[int, set] = {}
    for p, g in seat.groups.items():
        if p in pid_res:
            out.setdefault(g, set()).add(pid_res[p].rsplit("/", 1)[-1])
    return out


#: the level-area histogram's bin edges (m2; spec beta12 §2.3 R1)
AREA_BINS = (0, 10, 25, 50, 75, 100, 150, 250, 500, 1000, 1e12)


def area_histogram(pieces: list) -> list[str]:
    """Accepted / rejected raw pieces off a root by area (spec §2.3: the
    master records ``level_min_m2`` from it); a piece is accepted when the
    reader made it a level (``lower`` / ``upper``)."""
    rows = []
    for lo, hi in zip(AREA_BINS[:-1], AREA_BINS[1:], strict=True):
        got = [p for p in pieces if lo <= p[2] < hi]
        acc = sum(1 for p in got if p[3] in ("lower", "upper"))
        why = collections.Counter(p[3] for p in got if p[3] not in ("lower", "upper"))
        rows.append(f"    {lo:>6g}-{hi if hi < 1e12 else 'inf':<6} accepted {acc:>4} rejected "
                    f"{len(got) - acc:>5}  " + ", ".join(f"{k} {v}" for k, v in why.most_common()))
    return rows


def _near_shares(res: dict) -> list[str]:
    """Upper candidates a share decides within a factor of two of its value
    (spec §2.3: the shares are provisional)."""
    kw, out = res["kw"], []
    for c in res["candidates"]:
        if c["why"] in ("beneath", "small"):
            continue
        st, ins = c["standing"], c["inside"]
        if (kw["standing_min"] / 2 <= st <= kw["standing_min"] * 2
                or kw["inside_max"] / 2 <= ins < min(1.0, kw["inside_max"] * 2) - 1e-9):
            out.append(f"    g{c['gid']} y {c['y']:+.2f} {c['m2']:,.0f} m2 standing {st:.0%} "
                       f"inside {ins:.0%} -> {'LEVEL' if c['piece'] else c['why']}")
    return out


def water_lines(res: dict) -> list[str]:
    """The ``--water`` report of :func:`water_of`: classes, the area
    histogram, per group its record, the unwitnessed levels, the levels
    within 0.5 m of a storey, the shares within a factor of two."""
    kw = res["kw"]
    out = [f"== {res['icao']}: {sum(res['classes'].values())} group(s), "
           f"{len(res['groups'])} with a level; build {res['seconds']} s, reader "
           f"{res['seconds_reader']} s; door lines {res['door_lines']}",
           "  CLASSES " + ", ".join(f"{k} {v}" for k, v in res["classes"].items()),
           "  LEVEL AREA HISTOGRAM (raw pieces off a root; level_min_m2 "
           f"{kw['level_min_m2']:g}):", *area_histogram(res["pieces"])]
    unw, near = [], []
    for g in res["groups"]:
        d = g["door_line"]
        today = "; ".join(f"{t['y']:+.2f} {t['m2']:,.0f} m2" for t in g["today"]) or "none"
        out.append(f"  g{g['gid']} {g['cls']} root {g['levels'][0]['y']:+.2f} [{g['root_how']}] "
                   f"z0* {g['z0_est']} door "
                   + (f"{d['y']:+.2f} ({d['length_m']:.0f} m, spread {d['spread_m']:.2f})"
                      if d else "none") + f" today: {today}  {','.join(g['res'])[:50]}")
        root = g["levels"][0]["y"]
        for x in g["levels"][1:]:
            out.append(f"    {x['kind'].upper():<5} y {x['y']:+.2f} ({x['y'] - root:+.2f}) "
                       f"{x['area_m2']:,.0f} m2 {x['pieces']} pc lift {x['lift']:.2f}"
                       + (f" standing {x['standing']:.0%} inside {x['inside']:.0%}"
                          if x["kind"] == "upper" else "")
                       + f" move {x['move_m']} {x['witness']} "
                       + ("ACCEPTED" if x["accepted"] else f"NOT ({x['why']})")
                       + f" @{x['at'][0]},{x['at'][1]}")
            if not x["accepted"]:
                unw.append(f"    g{g['gid']} {x['kind']} y {x['y']:+.2f} {x['area_m2']:,.0f} m2 "
                           f"move {x['move_m']} @{x['at'][0]},{x['at'][1]}")
            if x["move_m"] is not None and abs(x["move_m"] - kw["storey"]) <= 0.5:
                near.append(f"    g{g['gid']} {x['kind']} y {x['y']:+.2f} move {x['move_m']}")
    out += [f"  UNWITNESSED levels {len(unw)} (left as authored, listed):", *unw,
            f"  levels within 0.5 m of the storey ({kw['storey']:g} m) move {len(near)}:",
            *near]
    sh = _near_shares(res)
    out += [f"  shares within a factor of two (standing {kw['standing_min']:g}, inside "
            f"{kw['inside_max']:g}): {len(sh)}", *sh]
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("captures", nargs="*")
    ap.add_argument("--registered", action="store_true")
    ap.add_argument("--icao", action="append", default=None)
    ap.add_argument("--pack", action="append", default=[], metavar="ICAO")
    ap.add_argument("--plan", default=None, help="a placement plan (default: newest in Patches)")
    ap.add_argument("--unit", action="append", default=[],
                    help="print units whose resources contain this")
    ap.add_argument("--json", default=None)
    ap.add_argument("--perimeter", action="append", default=[], metavar="SOLVED.pkl",
                    help="STEP 3: judge the graded perimeters of a v2_solve_replay "
                         "--solved-out pickle (tools/perimeter_judge)")
    ap.add_argument("--perimeter-plan", default=None, metavar="REBAKE.json",
                    help="with --perimeter: the build's own perimeter records (the "
                         "replay's --emit --rebake-plan o4_v2_rebake_<ICAO>.json)")
    ap.add_argument("--water", action="store_true",
                    help="spec beta12 R1: the group records over the CAPTURES "
                         "(airport/group_record; levels, door line, witnesses)")
    ap.add_argument("--gid", action="append", type=int, default=[],
                    help="with --water: print this group's record whole")
    ap.add_argument("--doors", action="store_true",
                    help="review beta12-r2 S0: the door table (old vs wall door, class, "
                         "piece) over the CAPTURES (tools/underside_doors)")
    ap.add_argument("--pads", action="store_true",
                    help="spec beta12 G3a: the G3 pad mint vs today's pads over the "
                         "CAPTURES (tools/underside_pads)")
    ap.add_argument("--frame", action="store_true",
                    help="arch review beta12 S0: anchor families, several-family "
                         "structures before/after the one frame, I4, I6, I5 over the "
                         "CAPTURES (tools/underside_frame)")
    a = ap.parse_args(argv)
    if a.frame:
        import underside_frame as _uf
        results = []
        for path in a.captures:
            res = _uf.frame_of(path)
            print("\n".join(_uf.frame_lines(res)), flush=True)
            results.append(res)
            if a.json:
                Path(a.json).write_text(json.dumps(results, indent=1, default=str))
        return 0
    if a.doors:
        import underside_doors as _ud
        results = []
        for path in a.captures:
            res = _ud.doors_of(path)
            print("\n".join(_ud.doors_lines(res)), flush=True)
            results.append(res)
            if a.json:
                Path(a.json).write_text(json.dumps(results, indent=1, default=str))
        return 0
    if a.pads:
        import underside_pads as _up
        results = []
        for path in a.captures:
            res = _up.pads_of(path)
            print("\n".join(_up.pads_lines(res)), flush=True)
            results.append(res)
            if a.json:
                Path(a.json).write_text(json.dumps(results, indent=1, default=str))
        print("\n".join(_up.pads_table(results)))
        return 0
    if a.water:
        results = []
        for path in a.captures:
            res = water_of(path, a.unit, a.gid)
            print("\n".join(water_lines(res)), flush=True)
            results.append(res)
            if a.json:
                Path(a.json).write_text(json.dumps(results, indent=1, default=str))
        return 0
    if a.perimeter:
        results = []
        for path in a.perimeter:
            res = perimeter_of(path, a.perimeter_plan)
            print("\n".join(perimeter_lines(res, a.unit)), flush=True)
            results.append(res)
        if a.json:
            Path(a.json).write_text(json.dumps(results, indent=1, default=str))
        return 0
    from sunk_census import registered
    jobs = [("cap", p) for p in a.captures]
    if a.registered:
        jobs += [("cap", p) for p in registered(set(a.icao) if a.icao else None)]
    jobs += [("pack", i) for i in a.pack]
    results = []
    for kind, what in jobs:
        t = time.time()
        try:
            res = from_capture(what, a.plan) if kind == "cap" else from_pack(what, a.plan)
        except Exception as e:  # noqa: BLE001 -- a stale capture is reported, never fatal
            print(f"== {what}: UNREAD ({type(e).__name__}: {e})", flush=True)
            continue
        print(f"== {res['icao']} {what}: {len(res['rows'])} unit(s), derivation "
              f"{res['seconds']:.2f} s ({res['seconds_with_parse']:.2f} s with parse), "
              f"plan {res['plan']} ({time.time() - t:.0f} s)", flush=True)
        for x in res["rows"]:
            if x["composite"] or any(u in " ".join(x["res"]) for u in a.unit):
                print(_fmt(x))
        results.append(res)
        if a.json:
            Path(a.json).write_text(json.dumps(results, indent=1))
    print("\n".join(table(results)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
