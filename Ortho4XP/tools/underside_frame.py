"""THE FRAME CENSUS (architecture review
``docs/specs/beta12-seating-arch-review-20261208.md`` §7 S0; library of
``tools/underside_census.py --frame``).  Reads only; seats nothing.

Per capture, with the clusters and the underside / water maps re-derived
under the current tree (as ``v2_solve_replay --from classify`` does), the
GROUP RECORDS (``airport/group_record.build``) built twice: each map in its
own row frame (``framed=False``, the step-B reading) and in each group's
ONE frame (I1, ``airport/group_frame``).  Printed:

* FAMILIES: anchor families (partition units), plan rows per family;
* SEVERAL-FAMILY STRUCTURES: their ``P`` spread, the door line and levels
  before / after the shift, the door cells by family -- STOP (i): a door
  line or level moving more than 0.5 m while no family holds 90 % of the
  door cells;
* SINGLE-FAMILY IDENTITY: records whose door, root, levels or contacts
  differ between the two readings (must be 0: the shift moves nothing in
  one frame);
* I4: per building record its contact ``y`` against its lowest solid
  geometry (``base_y``): 0.5 m or more with no lower level named is a
  failed read -- STOP (iii) when its reader is not traced (printed); a
  floor read over buried geometry is listed, not failed (12-08b (7)):
  foundations up to 1.5 m, deeper ones apart;
* I6: seeds and pieces by rule (``airport/group_attach``: ``zero`` /
  ``free``; a piece rides nothing, RULINGS 2026-12-08p); STOP (ii): more
  than 5 % of pieces ORPHANED -- no geometry of their own (master reading
  RULINGS 2026-12-08b (6));
* ON THE AIRSIDE: building records whose contact samples stand mostly on
  routed airside pavement (I5).
"""
from __future__ import annotations

import collections
import dataclasses as _dc
import pickle
import statistics
import typing as _t

__all__ = ["frame_of", "frame_lines"]

#: the visibility bar on ground / objects (09-12y)
BAR_M = 0.5


def _rederive(airport: _t.Any, law: _t.Any) -> _t.Any:
    """The clusters and maps under the current tree (``v2_solve_replay``'s
    classify resume: connectors stamped, clusters, undersides uncached)."""
    from auto_patch_v2.airport import frame_entry as _fe
    from auto_patch_v2.airport import unit_underside as _uu
    from auto_patch_v2.airport.obj8 import ResourceCache
    from auto_patch_v2.planar.cluster import clusters, connector_verdicts
    part = airport.partition
    if getattr(part, "connectors", None) is None:
        airport = _dc.replace(airport, partition=_dc.replace(
            part, connectors=connector_verdicts(airport, law)))
    cache = ResourceCache(law.tables.structures.basin.min_solid_thickness_m, _fe.quantum(law))
    airport = _dc.replace(airport, clusters=clusters(airport, law))
    return _uu.attach_undersides(airport, law, cache, cached=False)[0]


def _sig(r: _t.Any) -> tuple:
    d = r.door_line
    return ((None if d is None else (d.y, d.stations)),
            tuple((x.kind, x.y, round(x.area_m2)) for x in r.levels), r.contacts)


def _contact_y(r: _t.Any) -> "float | None":
    ys = [c[2] for c in r.contacts or ()]
    return float(statistics.median(ys)) if ys else None


def _airside(airport: _t.Any, recs: _t.Sequence[_t.Any]) -> list[dict]:
    """I5: building records whose contact samples stand mostly on routed
    airside pavement."""
    import numpy as np
    import shapely
    from auto_patch_v2.airport.unit_underside import _routed_pavement
    air = _routed_pavement(airport)
    if air is None:
        return []
    shapely.prepare(air)
    to_xy = airport.frame.transformers()[0]
    out = []
    for r in recs:
        if r.cls not in ("building", "isolated") or not r.contacts:
            continue
        xy = [to_xy(c[1], c[0]) for c in r.contacts]
        on = shapely.contains_xy(air, np.array([p[0] for p in xy]), np.array([p[1] for p in xy]))
        if on.mean() > 0.5:
            out.append({"gid": r.gid, "cls": r.cls, "at": r.at, "share": round(float(on.mean()), 2),
                        "door": None if r.door_line is None else r.door_line.y,
                        "rows": len(r.rows)})
    return out


def frame_of(path: str) -> dict:
    """The frame census of one capture (module doc)."""
    from auto_patch_v2.airport import group_record as _grec
    from auto_patch_v2.law import Law
    with open(path, "rb") as fh:
        cap = pickle.load(fh)
    icao, airport = cap["icao"], cap["airport"]
    del cap
    law = Law.for_airport(icao)
    airport = _rederive(airport, law)
    before, _sb = _grec.build(airport, law, framed=False)
    after, st = _grec.build(airport, law)
    part = airport.partition
    rows = [len(u.members) for u in part.units]
    by_b = {r.gid: r for r in before}
    multi = st["frames"]
    same = [r.gid for r in after if r.gid not in multi and r.gid in by_b
            and _sig(r) != _sig(by_b[r.gid])]
    fam = []
    for gid, f in sorted(multi.items(), key=lambda kv: -kv[1]["spread"]):
        a, b = next(r for r in after if r.gid == gid), by_b.get(gid)
        door = f["door"]
        top = max(door.values()) / sum(door.values()) if door else None
        moves = []
        if a.door_line is not None and b is not None and b.door_line is not None:
            moves.append(abs(a.door_line.y - b.door_line.y))
        la = sorted(x.y for x in a.levels)
        lb = sorted(x.y for x in b.levels) if b is not None else []
        if len(la) == len(lb):
            moves.extend(abs(x - y) for x, y in zip(la, lb, strict=True))
        moved = max(moves) if moves else None
        fam.append({"gid": gid, "cls": a.cls, "at": a.at, "spread": f["spread"],
                    "families": f["families"], "ref": f["ref"], "door_by_family": door,
                    "door_top_share": None if top is None else round(top, 3),
                    "door": [None if b is None or b.door_line is None else b.door_line.y,
                             None if a.door_line is None else a.door_line.y],
                    "levels": [lb, la], "moved": moved,
                    "stop": bool(moved is not None and moved > BAR_M
                                 and (top is None or top < 0.9))})
    i4 = []
    for r in after:
        if r.cls != "building" or r.base_y is None:
            continue
        cy = _contact_y(r)
        root = next((x.y for x in r.levels if x.kind == "root"), None)
        low = [x.y for x in r.levels if x.kind == "lower"]
        y = root if root is not None and r.root_how != "none" else cy
        if y is None or (y - r.base_y < BAR_M and (cy is None or cy - r.base_y < BAR_M)):
            continue
        i4.append({"gid": r.gid, "at": r.at, "contact_y": None if cy is None else round(cy, 3),
                   "root": root, "how": r.root_how, "base_y": r.base_y,
                   "root_fails": bool(y - r.base_y >= BAR_M
                                      and not any(v <= r.base_y + BAR_M for v in low)),
                   "lower": low, "water": bool(r.levels), "parts": len(r.pids),
                   "rows": list(r.rows[:3])})
    att = st["attach"]
    res_of = {m.id: m.resource.rsplit("/", 1)[-1] for u in part.units for m in u.members}
    for x in i4:
        rec = next(r for r in after if r.gid == x["gid"])
        x["door"] = None if rec.door_line is None else rec.door_line.y
        x["objs"] = sorted({res_of.get(q, q) for q in rec.rows})[:3]
        # a failed read seats by its own contact (no door line) off its
        # own floor and lowest geometry; a floor read over buried geometry
        # is LISTED (master reading 12-08b (7))
        own = x["how"] in ("own", "thin")
        x["failed"] = bool(x["root_fails"] and x["door"] is None and not own)
        x["buried"] = (None if not (x["root_fails"] and own) else
                       round(float(x["root"]) - float(x["base_y"]), 3))
    rules = collections.Counter(v if isinstance(v, str) else v.rule for v in att.values())
    pieces = sum(n for k, n in rules.items() if k != "seed")
    orphans = sorted(g for g, v in att.items() if not isinstance(v, str)
                     and next(r for r in after if r.gid == g).base_y is None)
    return {"icao": icao, "units": len(rows), "rows": sum(rows),
            "rows_per_family": sorted(collections.Counter(rows).items()),
            "families_top": sorted(rows, reverse=True)[:6],
            "multi": fam, "single_changed": same, "i4": i4,
            "attach": dict(rules), "pieces": pieces,
            # 12-08b (6): only ORPHANS stop -- no geometry of their own
            "orphans": orphans,
            "stop_air": bool(pieces and len(orphans) > 0.05 * pieces),
            "airside": _airside(airport, after), "seconds": st["seconds"],
            "classes": st["classes"]}


def frame_lines(res: dict) -> list[str]:
    """The census's printed table (module doc)."""
    out = [f"== {res['icao']}: {res['units']} anchor families, {res['rows']} plan rows; "
           f"rows per family {res['rows_per_family']}; largest {res['families_top']}"]
    out.append(f"  several-family structures {len(res['multi'])}; STOP(i) "
               f"{sum(1 for m in res['multi'] if m['stop'])}")
    for m in res["multi"]:
        out.append(f"    g{m['gid']} {m['cls']} @{m['at']} spread {m['spread']} ref {m['ref']} "
                   f"door {m['door'][0]} -> {m['door'][1]} share {m['door_top_share']} "
                   f"moved {m['moved']} levels {m['levels'][0][:5]} -> {m['levels'][1][:5]}"
                   f"{'  STOP' if m['stop'] else ''}")
    out.append(f"  single-family records changed by the shift: {len(res['single_changed'])} "
               f"{res['single_changed'][:10]}")
    out.append(f"  I4 rule-5 contact or root >= {BAR_M} m over the lowest geometry: "
               f"{len(res['i4'])}; the ROOT (own read) itself failing, no lower level "
               f"there: {sum(1 for x in res['i4'] if x['root_fails'])}; FAILED READS (seating "
               f"by that contact: no door line): "
               f"{sum(1 for x in res['i4'] if x.get('failed'))}")
    for name, lo, hi in (("foundations (floor over buried geometry <= 1.5 m)", 0.0, 1.5),
                         ("floor over geometry deeper than 1.5 m: needs a look", 1.5, 1e9)):
        got = [x for x in res["i4"] if x.get("buried") is not None and lo < x["buried"] <= hi]
        out.append(f"  I4 listed, {name}: {len(got)}")
        for x in got:
            out.append(f"    g{x['gid']} @{x['at']} floor {x['root']} ({x['how']}) base "
                       f"{x['base_y']} depth {x['buried']} {x.get('objs')}")
    for x in sorted(res["i4"], key=lambda x: (not x.get("failed"), not x["root_fails"]))[:60]:
        if x.get("buried") is not None:
            continue
        out.append(f"    g{x['gid']} @{x['at']} contact {x['contact_y']} root {x['root']} "
                   f"({x['how']}) base {x['base_y']} lower {x['lower'][:3]} root_fails "
                   f"{x['root_fails']} door {x.get('door')} "
                   f"FAILED {x.get('failed')} parts {x['parts']} {x.get('objs')}")
    out.append(f"  I6 {res['attach']}; pieces {res['pieces']}; orphans "
               f"{len(res.get('orphans', []))}{'  STOP(ii)' if res['stop_air'] else ''}")
    out.append(f"  on the airside (I5): {len(res['airside'])}")
    for x in res["airside"][:40]:
        out.append(f"    g{x['gid']} {x['cls']} share {x['share']} door {x['door']} rows "
                   f"{x['rows']} @{x['at']}")
    out.append(f"  record build {res['seconds']} s; classes {res['classes']}")
    return out
