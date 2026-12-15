"""roadsin.py — ROADS INSIDE OBJECT GROUPS (owner RULINGS 2026-12-14b (1):
"we should not try to create any roads inside an object group"; spec
``group-pads-respec-20261214`` §6 row 5), read on a replay's ``--emit``
patch.

    venv/bin/python tools/harness/roadsin.py OUTLINES PATCH.osm [PATCH2.osm ...] [--json OUT]

``OUTLINES`` is either a JSON of the groups' outlines
(``{"lat0", "lon0", "groups": {id: [[exterior, hole, ...], ...]}, "cls": {id:
class}}``, rings of ``(lat, lon)``) -- ``tools/outline_census.py STAGE.pkl
--outlines OUT.json`` writes it per VIEW group with its record class (spec
``group-pads-architecture-review-20261215`` G6; a dump off the clusters
missed every group a deck cut parted) -- or a patch ``.osm`` whose PAD ways
(role ``building``) stand in for them.  For each patch every road face (``service_road`` /
``service_junction``) and lot face (``parking_lot`` / ``groundside_pavement``)
standing more than half inside the outlines is counted, with its area inside
and the outline it lies in.  Promoted from lane lpads' scratch on its second
use (lane lpads2)."""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

_TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(os.path.dirname(_TOOLS), "src"), _TOOLS):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# The console is UTF-8 before anything prints (#171, #125): ONE derivation
# site, ``src/O4_Console_Encoding.py``.  Twin: ``tests/test_console_encoding.py``.
import O4_Console_Encoding as _o4console  # noqa: E402, I001

_o4console.configure_console_streams()

from shapely.geometry import Polygon  # noqa: E402
from shapely.strtree import STRtree  # noqa: E402

ROADS = ("service_road", "service_junction")
LOTS = ("parking_lot", "groundside_pavement")
_M = 111_320.0


def _frame(lat0: float, lon0: float):
    k = math.cos(math.radians(lat0))
    return lambda la, lo: ((lo - lon0) * _M * k, (la - lat0) * _M)


def outlines(path: str) -> tuple[list[Polygon], list[str], object]:
    """``(polygons, their ids, the (lat, lon) -> metres frame)``; an id is
    ``<group>`` or ``<group>:<class>`` where the JSON names classes."""
    from check_grade import _parse_osm
    polys, ids = [], []
    if path.endswith(".osm"):
        nodes, ways = _parse_osm(Path(path))
        first = list(nodes.values())[:1000]
        xy = _frame(sum(v[0] for v in first) / len(first), sum(v[1] for v in first) / len(first))
        for w in ways:
            pts = [xy(*nodes[n]) for n in w.nids if n in nodes] if w.role == "building" else []
            g = Polygon(pts).buffer(0) if len(pts) >= 3 else None
            if g is not None and not g.is_empty:
                polys.append(g)
                ids.append(str(w.ref))
        return polys, ids, xy
    with open(path, encoding="utf-8") as fh:
        o = json.load(fh)
    xy = _frame(o["lat0"], o["lon0"])
    cls = o.get("cls") or {}
    for gid, ps in o["groups"].items():
        for p in ps:
            g = Polygon([xy(*q) for q in p[0]], [[xy(*q) for q in h] for h in p[1:]]).buffer(0)
            if not g.is_empty:
                polys.append(g)
                ids.append(f"{gid}:{cls[gid]}" if gid in cls else str(gid))
    return polys, ids, xy


def faces_inside(patch: str, polys: list, ids: list, xy) -> list[dict]:
    """Every road and lot face of ``patch`` more than half inside ``polys``."""
    from check_grade import _parse_osm
    tree = STRtree(polys)
    nodes, ways = _parse_osm(Path(patch))
    out = []
    for w in ways:
        if w.role not in ROADS + LOTS:
            continue
        pts = [xy(*nodes[n]) for n in w.nids if n in nodes]
        f = Polygon(pts).buffer(0) if len(pts) >= 3 else None
        if f is None or f.area <= 0.0:
            continue
        hit = [(polys[int(j)].intersection(f).area, ids[int(j)])
               for j in tree.query(f, predicate="intersects")]
        inside = sum(a for a, _i in hit)
        if inside > 0.5 * f.area and inside > 1.0:
            la, lo = nodes[w.nids[0]]
            out.append({"ref": str(w.ref), "kind": "road" if w.role in ROADS else "lot",
                        "role": w.role, "m2": round(inside, 1), "group": max(hit)[1],
                        "at": [round(la, 6), round(lo, 6)]})
    return sorted(out, key=lambda r: -r["m2"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("outlines")
    ap.add_argument("patches", nargs="+")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    polys, ids, xy = outlines(a.outlines)
    got = {}
    for p in a.patches:
        rows = got[p] = faces_inside(p, polys, ids, xy)
        for kind in ("road", "lot"):
            ks = [r for r in rows if r["kind"] == kind]
            print(f"{p}: {kind} faces inside outlines {len(ks)} "
                  f"({sum(r['m2'] for r in ks):,.0f} m2)")
            by: dict[str, list] = {}
            for r in ks:
                by.setdefault(r["group"].split(":", 1)[1] if ":" in r["group"] else "-",
                              []).append(r["m2"])
            if len(by) > 1 or "-" not in by:
                print("   by class: " + ", ".join(f"{c} {len(v)} ({sum(v):,.0f} m2)"
                                                  for c, v in sorted(by.items())))
        for r in [r for r in rows if r["kind"] == "road"][:12]:
            print(f"   road {r['ref']} {r['m2']} m2 in {r['group']} @{r['at'][0]},{r['at'][1]}")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(got, fh, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
