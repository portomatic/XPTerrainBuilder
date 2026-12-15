#!/usr/bin/env python3
"""padlevel.py -- EVERY PAD PIECE OF A GROUP AT ITS LEVEL, AND WHERE AN
OUTLINE PAD STANDS OFF THE AIRSIDE (spec ``group-pads-architecture-review-
20261215`` §4.1 row "Level" and owner question Q2; promoted from lane
lpads2's scratch ``bars.py`` by lane lpadsB).

    venv/bin/python tools/harness/padlevel.py ICAO DIR [--against CTL_DIR]
        [--json OUT] [--top N] [--standoff]

``DIR`` is a replay's ``--emit DIR --rebake-plan`` products.

* LEVEL: each group seat of the rebake plan (``groups[].seat``: ``z0``,
  ``pads`` = ``[face, ref, y_k]``) read on ``<ICAO>.graded.json``: every
  vertex of every graded face carrying the pad's ref against ``z0 + y_k``
  (the worst ``|dz|`` per piece).  The bar: within 0.05 m (the pavement
  visibility bar).  A piece is an ADDITION when its base ref is absent from
  the control's graded map (``--against``: an A/B with the outline arm off,
  whose roots keep their refs); the counts print roots and additions apart,
  with the additions no seat names (``unseated``: no level at all).
* ``--standoff``: along every addition's rim, the runs that stand in the
  airside keep-off band (``graded_faces.GradedFaces.band_runs``): per run
  its group, its midpoint, its length, the level difference across the band
  and the airside role it faces; a run over taxiway shoulder pavement is
  flagged.

Reads only.  Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import argparse
import json
import os
import sys

_TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(os.path.dirname(_TOOLS), "src"), _TOOLS,
           os.path.dirname(os.path.abspath(__file__))):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# The console is UTF-8 before anything prints (#171, #125): ONE derivation
# site, ``src/O4_Console_Encoding.py``.  Twin: ``tests/test_console_encoding.py``.
import O4_Console_Encoding as _o4console  # noqa: E402, I001

_o4console.configure_console_streams()

__all__ = ["BAR_M", "pad_levels", "level_text", "main"]

#: a pad piece off ``z0 + y_k`` by more than this misses the row (m)
BAR_M = 0.05


def _base(ref: str) -> str:
    return str(ref).split("#", 1)[0]


def _pad_refs(graded: dict) -> set[str]:
    return {_base(f["ref"]) for f in graded["faces"] if f["role"] == "building"}


def pad_levels(plan: dict, graded: dict, control: "dict | None" = None) -> dict:
    """The level rows (module doc): ``{"rows": [...], "additions": [...],
    "unseated": [...]}``; a row is ``{gid, ref, kind, y, z0, dz, worst}``
    with ``worst`` the vertex furthest off ``z0 + y`` (``lat, lon, z``)."""
    z = {v[0]: (float(v[1]), float(v[2]), float(v[3])) for v in graded["vertices"]}
    by_ref: dict[str, list] = {}
    for f in graded["faces"]:
        if f["role"] == "building":
            by_ref.setdefault(str(f["ref"]), []).append(f)
    adds = (_pad_refs(graded) - _pad_refs(control)) if control is not None else set()
    rows, seen = [], set()
    for g in plan.get("groups") or ():
        st = g.get("seat") or {}
        z0 = st.get("z0")
        if z0 is None:
            continue
        for _fid, ref, yk in st.get("pads") or ():
            if (g["gid"], ref) in seen:
                continue
            seen.add((g["gid"], ref))
            vs = {v for f in by_ref.get(str(ref), ()) for h in (f["ring"], *f["holes"])
                  for v in h}
            if not vs:
                continue
            want = float(z0) + float(yk)
            w = max(vs, key=lambda v: abs(z[v][2] - want))
            rows.append({"gid": int(g["gid"]), "ref": str(ref),
                         "kind": "addition" if _base(ref) in adds else "root",
                         "y": float(yk), "z0": float(z0),
                         "dz": round(z[w][2] - want, 3),
                         "worst": [round(z[w][0], 7), round(z[w][1], 7), z[w][2]]})
    seated = {_base(r["ref"]) for r in rows}
    return {"rows": sorted(rows, key=lambda r: -abs(r["dz"])), "additions": sorted(adds),
            "unseated": sorted(a for a in adds if a not in seated)}


def level_text(got: dict, top: int = 12) -> list[str]:
    """The level rows as text (roots and additions apart)."""
    out = []
    for kind in ("root", "addition"):
        rs = [r for r in got["rows"] if r["kind"] == kind]
        over = [r for r in rs if abs(r["dz"]) > BAR_M]
        out.append(f"  LEVEL {kind}s: {len(rs)} piece(s) in "
                   f"{len({r['gid'] for r in rs})} group(s); off z0 + y_k by more than "
                   f"{BAR_M} m: {len(over)} in {len({r['gid'] for r in over})} group(s)")
        for r in over[:top]:
            out.append(f"      g{r['gid']:<8d} {r['ref']:22s} y {r['y']:+.2f} z0 {r['z0']:.3f} "
                       f"dz {r['dz']:+.3f} @{r['worst'][0]},{r['worst'][1]}")
    if got["additions"]:
        out.append(f"  additions {len(got['additions'])}; in no seat (no level): "
                   f"{len(got['unseated'])} {' '.join(got['unseated'][:top])}")
    return out


def _standoff(graded_path: str, got: dict, top: int) -> tuple[list, list[str]]:
    from graded_faces import GradedFaces
    gf = GradedFaces(graded_path)
    gid = {_base(r["ref"]): r["gid"] for r in got["rows"]}
    runs = gf.band_runs(set(got["additions"]))
    for r in runs:
        r["gid"] = gid.get(r["ref"])
    out = [f"  STAND-OFF (an addition's rim in the airside band): {len(runs)} run(s), "
           f"{sum(r['length_m'] for r in runs):,.0f} m; over shoulder pavement "
           f"{sum(1 for r in runs if r['shoulder'])}"]
    for r in runs[:top]:
        out.append(f"      g{r['gid']} {r['ref']:14s} @{r['at'][0]},{r['at'][1]} "
                   f"{r['length_m']:7.1f} m  step {r['step_m']:+.2f} (worst {r['worst_m']:+.2f})"
                   f" faces {r['role']}{'  SHOULDER' if r['shoulder'] else ''}")
    return runs, out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("icao")
    ap.add_argument("dir")
    ap.add_argument("--against", default=None, help="the control's replay DIR (arm off)")
    ap.add_argument("--json", default=None)
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--standoff", action="store_true")
    a = ap.parse_args(argv)

    def load(d, name):
        with open(os.path.join(d, name), encoding="utf-8") as fh:
            return json.load(fh)
    graded = os.path.join(a.dir, f"{a.icao}.graded.json")
    got = pad_levels(load(a.dir, f"o4_v2_rebake_{a.icao}.json"),
                     load(a.dir, f"{a.icao}.graded.json"),
                     load(a.against, f"{a.icao}.graded.json") if a.against else None)
    lines = level_text(got, a.top)
    if a.standoff:
        got["standoff"], more = _standoff(graded, got, a.top)
        lines += more
    print("\n".join(lines))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(got, fh, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
