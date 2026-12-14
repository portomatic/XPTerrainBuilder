"""THE WINDOWS STOP OF A REPLAY: the replay's own prefix (classify -> map ->
rows) through ``pipeline/connected_pavement.join_pavement``, handed a
CONTROL's stage-1 levels matched by position, and NO solve.  Promoted from
the third scratch copy of one pattern (lane lramps2 ``windows.py``, the
architecture review lrampsarch ``probe.py``, lane lrunroad's gates).

    cd Ortho4XP && venv/bin/python tools/replay_windows.py --replay DIR/ICAO.pkl
        --levels CTL/levels.pkl --out OUT [--site LAT,LON,R ...]

Writes, in OUT: ``map.graded.json`` (the map, z = the ground: the
``tools/harness/graded_faces`` reader's input, e.g. ``roads_on_banks``),
``lift.txt`` (every EMPTY window and LIFT line of the join's report,
sorted: diff it against a control's), ``win.json`` (each window within a
``--site``: ``[v, lat, lon, dem, lo, hi, lo holder, hi holder, lo run, hi run,
lift target, faces]``) and ``exits.txt`` (the pad exits at landings and at
the sites).  ``--levels``: a ``{key: (lat, lon, z)}`` pickle of the
control's stage-1 levels (a replay's ``levels.pkl``); a vertex within 2 cm
of one takes its level.  Nothing else is written; memory admission is the
replay's own."""
from __future__ import annotations

import argparse
import json
import math
import pickle
import sys
from pathlib import Path

import os as _o4os, sys as _o4sys                                    # noqa: E402
_o4sys.path.insert(0, _o4os.path.join(_o4os.path.dirname(_o4os.path.dirname(
    _o4os.path.abspath(__file__))), "src"))
import O4_Console_Encoding as _o4console                             # noqa: E402
_o4console.configure_console_streams()



class _Done(Exception):
    pass


def _sites(specs):
    return [tuple(float(q) for q in s.split(",")) for s in specs]


def _write_map(pm, to_ll, out: Path) -> None:
    la0, lo0 = to_ll(0.0, 0.0)
    g = {"frame": {"origin": [la0, lo0]},
         "vertices": [[v, *to_ll(*q.xy), float(q.dem_z or 0.0)] for v, q in pm.vertices.items()],
         "faces": [{"id": f.id, "ref": str(f.ref), "role": f.role, "side": getattr(f, "side", None),
                    "ring": list(pm.ring_vertices(f.ring)),
                    "holes": [list(pm.ring_vertices(h)) for h in f.holes]}
                   for f in pm.faces.values()]}
    (out / "map.graded.json").write_text(json.dumps(g), encoding="utf-8")


def _write_windows(pm, rep, law, airport, sites, out: Path) -> None:
    from auto_patch_v2.pipeline import connected_pavement as cp
    to_xy, to_ll = airport.frame.transformers()
    lines = sorted(q.strip() for q in cp._lines(pm, rep, to_ll, cp.storey_m(law))
                   if q.strip().startswith(("EMPTY window", "LIFT")))
    (out / "lift.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    cen = [(to_xy(lo, la), r) for la, lo, r in sites]

    def near(x, y):
        return any(math.hypot(x - c[0], y - c[1]) <= r for c, r in cen)
    rows = []
    for v, w in rep["windows"].items():
        x, y = pm.vertices[v].xy
        if not near(x, y):
            continue
        la, lo = to_ll(x, y)
        refs = sorted(str(pm.faces[f].ref) for f in pm.vertices[v].incident_faces
                      if f in pm.faces)[:4]
        lift = rep["lifted"].get(v)
        rows.append([int(v), round(la, 7), round(lo, 7), pm.vertices[v].dem_z,
                     round(w.lo, 3), round(w.hi, 3), cp.holder_name(pm, rep, w.lo_at),
                     cp.holder_name(pm, rep, w.hi_at), round(w.lo_run, 1), round(w.hi_run, 1),
                     None if lift is None else round(lift[0], 3), refs])
    (out / "win.json").write_text(json.dumps(rows), encoding="utf-8")
    from auto_patch_v2.airport.pad_exits import pad_exits
    with open(out / "exits.txt", "w", encoding="utf-8") as fh:
        for e in pad_exits(pm, law, airport):
            if "landing" not in e.pad.ref and not near(*e.xy):
                continue
            la, lo = to_ll(*e.xy)
            s = sorted(e.vertices.values())
            fh.write(f"{e.pad.ref} level {e.pad.level:.2f} way {e.way} exit {la:.6f},{lo:.6f} "
                     f"ground {e.ground:.2f}: {len(s)} ribbon vertices, "
                     f"s0 {s[0]:.1f}-{s[-1]:.1f} m\n")
    print(f"WINDOWS {len(rows)} near the sites; {len(lines)} EMPTY/LIFT lines", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--replay", type=Path, required=True, metavar="PKL")
    ap.add_argument("--levels", type=Path, required=True, metavar="LEVELS.pkl")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--site", action="append", default=[], metavar="LAT,LON,R")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import v2_solve_replay as T
    import auto_patch_v2.solve as S
    import auto_patch_v2.solve.design as D
    from auto_patch_v2.pipeline import connected_pavement as cp
    keep: dict = {}
    join = cp.join_pavement

    def joined(pm, law, airport, cs, levels, seats=()):
        got = join(pm, law, airport, cs, levels, seats)
        keep.update(rep=got[2], law=law, pm=pm)
        return got
    cp.join_pavement = joined
    problem = T.replay_problem

    def prefix(*args, **kw):
        p = problem(*args, **kw)
        keep["airport"] = p["airport"]
        _write_map(p["pm"], p["airport"].frame.transformers()[1], a.out)
        return p
    T.replay_problem = prefix

    def windows(pm, cs, law, *_args, **kw):
        from scipy.spatial import cKDTree
        to_xy = keep["airport"].frame.transformers()[0]
        with open(a.levels, "rb") as fh:
            ctl = list(pickle.load(fh).values())
        tree = cKDTree([to_xy(c[1], c[0]) for c in ctl])
        ids = sorted(pm.vertices)
        d, i = tree.query([pm.vertices[v].xy for v in ids])
        hit = [(v, int(j)) for v, q, j in zip(ids, d, i, strict=True) if q <= 0.02]
        lv = {v: float(ctl[j][2]) for v, j in hit}
        print(f"LEVELS matched {len({j for _v, j in hit})} of {len(ctl)}", flush=True)
        kw["stage2_rewrite"](lv)
        _write_windows(keep["pm"], keep["rep"], keep["law"], keep["airport"],
                       _sites(a.site), a.out)
        raise _Done
    S.solve_design = D.solve_design = T.solve_design = windows
    sys.argv = ["v2_solve_replay.py", "--replay", str(a.replay), "--from", "classify", "--gap-free"]
    try:
        T.main()
    except _Done:
        print("WINDOWS DONE", flush=True)
        return 0
    print("WINDOWS NOT REACHED", flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())
