#!/usr/bin/env python3
"""X-Plane airport critic: measured checks + rendered views for a Claude
Code session to grade an airport build.  numpy (+ Pillow for photos and
labels).  No network, no API key.

  critic.py prepare --pack PACK [--pack PACK2] [--icao KATL] --out DIR
                    [--mesh TILE_DIR_OR_DSF ...] [--ortho DIR] [--xplane ROOT]
                    [--cifp FILE_OR_DIR] [--site NAME=LAT,LON[,R] ...]
                    [--grid-m 600] [--no-runway-ends] [--max-sites 8]
                    [--views plan_photo,plan_overlay,ne,bare_sw]
                    [--wed FILE.wed.xml] [--focus all|taxi_lines]
                    [--sites EARLIER/sites.json] [--dates DATES.json] [--rdc RWY=GROUP]
  critic.py ingest --out DIR [--answers A.json] [--reference REF.wed.xml]
  critic.py agree --out DIR A.json B.json [...]   # only findings two reviewers share
  critic.py smoke --out DIR             # synthetic self-test, no inputs

prepare writes DIR/review.md (what to look at), DIR/answers.template.json,
DIR/report.md (measured-only grade), DIR/index.html, DIR/img/*.png and
DIR/sites.json (pass it to a later round's --sites so rounds compare).
"""

from __future__ import annotations

import argparse
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import check_markings  # noqa: E402
import check_objects  # noqa: E402
import check_pavement  # noqa: E402
import check_terrain  # noqa: E402
import findings as F  # noqa: E402
import geo  # noqa: E402
import numpy as np  # noqa: E402
import regs  # noqa: E402
import report as R  # noqa: E402
import rounds  # noqa: E402
import scene as S  # noqa: E402
import views  # noqa: E402
import wed as WED  # noqa: E402

SKILL = os.path.dirname(HERE)
RUBRIC = os.path.join(SKILL, "references", "rubric.md")
REGS = os.path.join(SKILL, "references", "regulations.md")
DEFAULT_VIEWS = "plan_photo,plan_overlay,ne,bare_sw"
#: --focus profiles: the measured checks run, the default views, the extra rubric
FOCUS = {
    "all": {"checks": None, "views": DEFAULT_VIEWS, "rubric": None},
    "taxi_lines": {
        "checks": ("check_markings",),
        "views": "plan_photo,plan_lines",
        "rubric": os.path.join(SKILL, "references", "taxi_lines.md"),
    },
}
WEIGHT_SITE_R = 200.0


def measure(sc, only=None) -> tuple[list, dict]:
    out = []
    for mod in (check_terrain, check_objects, check_pavement, check_markings):
        if only and mod.__name__ not in only:
            continue
        t = time.time()
        try:
            out += mod.run(sc)
        except Exception as ex:  # a check that fails must not sink the review
            sc.notes.append(f"{mod.__name__} failed: {type(ex).__name__}: {ex}")
        sc.notes.append(f"{mod.__name__}: {time.time() - t:.1f} s")
    kept, dropped = F.cap(out)
    order = {s: i for i, s in enumerate(reversed(F.SEVERITIES))}
    kept.sort(key=lambda f: (order[f["severity"]], f["category"], f["check"]))
    for k, f in enumerate(kept, 1):
        f["id"] = f"M{k:03d}"
    return kept, dropped


def fixed_sites(sc, path) -> list[dict]:
    """The sites of an earlier round (its sites.json or critic.json), by
    lat/lon, keeping their names, so two rounds are judged on the same boxes."""
    d = R.load(path)
    out = []
    for s in d.get("sites", []):
        if "lat" not in s or "lon" not in s:
            raise SystemExit(
                f"{path}: site {s.get('name')} has no lat/lon (not a critic sites file)"
            )
        e, n = sc.frame.en(s["lat"], s["lon"])
        out.append(
            {
                "name": s["name"],
                "key": s.get("key") or s["name"].split("_")[0],
                "e": float(e),
                "n": float(n),
                "radius": float(s.get("radius", 200.0)),
                "why": s.get("why", "fixed site from an earlier round"),
                "lat": float(s["lat"]),
                "lon": float(s["lon"]),
            }
        )
    return out


def attach_dates(sites, path) -> None:
    """Give each site the source dates (a ``layout.source_dates`` file) of the
    nearest dated site within its radius (or of the same name)."""
    d = R.load(path)
    rows = d.get("sites", [])
    for s in sites:
        best = next((r for r in rows if r.get("site") == s["name"]), None)
        if best is None and rows:
            kx = math.cos(math.radians(s["lat"]))

            def dist(r, s=s, kx=kx):
                return math.hypot(
                    (r["lat"] - s["lat"]) * 111320.0, (r["lon"] - s["lon"]) * 111320.0 * kx
                )

            r = min(rows, key=dist)
            best = r if dist(r) <= max(s["radius"], 150.0) else None
        if best is not None:
            s["dates"] = dict(
                best,
                wed=(d.get("wed") or {}).get("accepted"),
                chart=d.get("chart"),
            )


def pick_sites(sc, args, fnd) -> list[dict]:
    sites = []
    for s in args.site or []:
        name, _, rest = s.partition("=")
        v = [float(x) for x in rest.split(",")]
        e, n = sc.frame.en(v[0], v[1])
        sites.append(
            {
                "name": name,
                "e": float(e),
                "n": float(n),
                "radius": v[2] if len(v) > 2 else 200.0,
                "why": "requested",
            }
        )
    # findings: the worst of each check first (round robin), at most half the sites
    by: dict = {}
    for f in sorted(fnd, key=lambda f: -F.WEIGHT[f["severity"]]):
        by.setdefault(f["check"], []).append(f)
    queue = []
    while any(by.values()):
        for chk in sorted(by, key=lambda c: -F.WEIGHT[by[c][0]["severity"]] if by[c] else 0):
            if by[chk]:
                queue.append(by[chk].pop(0))
    budget = max(1, args.max_sites // 2) + len(sites)
    for f in queue:
        if len(sites) >= budget:
            break
        sites.append(
            {
                "name": f"f_{f['id']}",
                "e": f["e"],
                "n": f["n"],
                "radius": WEIGHT_SITE_R,
                "why": f"measured {f['id']} {f['check']}",
            }
        )
    if not args.no_runway_ends:
        for g in sc.runways:
            for i, end in enumerate(g["rwy"].ends):
                ax = g["axis"] if i == 0 else -g["axis"]
                c = g["thr"][i] + ax * 250.0
                sites.append(
                    {
                        "name": f"rwy{end.name}",
                        "e": float(c[0]),
                        "n": float(c[1]),
                        "radius": 350.0,
                        "why": f"runway {end.name} threshold area (markings, holds, PAPI)",
                    }
                )
    if args.grid_m:
        e0, n0, e1, n1 = sc.extent
        G = args.grid_m
        for e in np.arange(e0 + G / 2, e1, G):
            for n in np.arange(n0 + G / 2, n1, G):
                box = geo.rect((e, n), np.array([0, 1.0]), G / 2, G / 2)
                if sc.on_pavement(box).any() or sc.on_pavement(np.array([[e, n]]))[0]:
                    sites.append(
                        {
                            "name": f"g{int(e)}_{int(n)}",
                            "e": float(e),
                            "n": float(n),
                            "radius": G / 2,
                            "why": "grid",
                        }
                    )
    kept = []
    for s in sites:
        if any(
            math.hypot(s["e"] - k["e"], s["n"] - k["n"]) < 0.6 * min(s["radius"], k["radius"])
            for k in kept
        ):
            continue
        kept.append(s)
        if len(kept) >= args.max_sites:
            break
    for k, s in enumerate(kept, 1):
        s["key"] = f"s{k}"
        la, lo = sc.frame.ll(s["e"], s["n"])
        s["lat"], s["lon"] = float(la), float(lo)
    return kept


LABELS = {
    "plan_photo": "plan, orthophoto only (the real-world witness), north up",
    "plan_overlay": "plan, apt.dat + DSF overlay drawn over the dimmed photo (legend in "
    "the rubric)",
    "top": "3-D top view of the drawn terrain + untextured objects",
    "bare": "ground only (objects hidden)",
    "plan_lines": "plan, the painted lines and light strings only, drawn thin over the "
    "photo (no pavement fill): compare each line with its paint in plan_photo",
}


def render_site(sc, s, args, img_dir, fnd) -> list:
    out = []
    c = np.array([s["e"], s["n"]])
    r = s["radius"]
    here = [f for f in fnd if abs(f["e"] - c[0]) <= r and abs(f["n"] - c[1]) <= r]
    s["finding_ids"] = [f["id"] for f in here]
    for v in args.views.split(","):
        name = f"{s['key']}_{v}"
        fn = name + ".png"
        if v in ("plan_photo", "plan_overlay", "plan_lines"):
            if v == "plan_photo" and not sc.photo.available:
                continue
            cv = views.plan(
                sc,
                name,
                c,
                r,
                args.plan_px,
                v == "plan_overlay",
                here,
                lines_only=v == "plan_lines",
            )
            meta = views.save_plan(
                cv, os.path.join(img_dir, fn), {"name": name, "file": fn, "label": LABELS[v]}
            )
        else:
            if sc.zgrid is None:
                continue
            res = views.render_3d(sc, c, r, v)
            if res is None:
                continue
            label = (LABELS["bare"] + ", " if v.startswith("bare_") else "") + (
                LABELS["top"]
                if v.endswith("top")
                else f"3-D oblique from {v.split('_')[-1].upper()}"
                f"{' (low, 12 deg)' if 'lo_' in v else ' (35 deg)'}, drawn terrain + "
                "untextured objects"
            )
            meta = views.save_3d(
                *res, os.path.join(img_dir, fn), {"name": name, "file": fn, "label": label}
            )
        out.append(meta)
    return out


def prepare(args):
    out = os.path.abspath(args.out)
    img = os.path.join(out, "img")
    os.makedirs(img, exist_ok=True)
    t0 = time.time()
    focus = FOCUS[args.focus]
    args.views = args.views or focus["views"]
    for item in args.rdc or []:
        k, _, v = item.rpartition("=")
        regs.DESIGN[k or "*"] = v
    override = None
    if args.wed:
        # the WED file's lines over the FIRST pack's apt.dat; no review copy of the pack
        apt = os.path.join(args.pack[0], "Earth nav data", "apt.dat")
        override = {
            args.pack[0]: WED.apt_with_wed_lines(
                apt, os.path.abspath(args.wed), args.icao, os.path.join(out, "wed_apt")
            )
        }
    scenes = S.load(
        args.pack, args.icao, args.mesh or [], args.ortho, args.xplane, args.cifp, out, override
    )
    if len(scenes) > 1:
        print(
            f"{len(scenes)} airports in the pack: {[s.ap.icao for s in scenes]}; "
            f"reviewing {scenes[0].ap.icao} (pass --icao to choose)"
        )
    sc = scenes[0]
    print(
        f"scene loaded in {time.time() - t0:.1f} s: {len(sc.objects)} objects, "
        f"{len(sc.tris)} terrain "
        f"triangles, photo={'yes' if sc.photo.available else 'no'}"
    )
    if args.wed:
        sc.notes.append(
            f"painted lines and light strings from {args.wed} (pack's own 120 lines dropped)"
        )
    if regs.DESIGN:
        sc.notes.append(f"design parameters given: {regs.DESIGN}")
    fnd, dropped = measure(sc, focus["checks"])
    if args.sites:
        sites = fixed_sites(sc, args.sites)
    else:
        sites = pick_sites(sc, args, fnd)
        for s in sites:
            s["name"] = s["key"] + ("" if s["name"].startswith("g") else "_" + s["name"])
    if args.dates:
        attach_dates(sites, args.dates)
    for s in sites:
        s["views"] = render_site(sc, s, args, img, fnd)
    ov = views.plan(
        sc,
        "overview",
        np.array([(sc.extent[0] + sc.extent[2]) / 2, (sc.extent[1] + sc.extent[3]) / 2]),
        max(sc.extent[2] - sc.extent[0], sc.extent[3] - sc.extent[1]) / 2,
        1600,
        True,
        fnd,
        detail=False,
    )
    ov.save(os.path.join(img, "overview.png"))
    unresolved = sum(not o.resolved for o in sc.objects)
    data = {
        "airport": {
            "icao": sc.ap.icao,
            "name": sc.ap.name,
            "authority": "FAA (US advisory circulars)" if sc.ap.is_faa else "ICAO Annex 14",
            "frame": [sc.frame.lat0, sc.frame.lon0],
        },
        "scene": {
            "terrain": f"{len(sc.tris)} triangles" if len(sc.tris) else "none",
            "photo": "available" if sc.photo.available else sc.photo.note,
            "objects": f"{len(sc.objects)} ({unresolved} unresolved definitions)",
            "notes": sc.notes,
        },
        "findings": fnd,
        "dropped": dropped,
        "sites": sites,
        "overview": "overview.png",
        "inputs": {
            k: getattr(args, k)
            for k in (
                "pack",
                "icao",
                "mesh",
                "ortho",
                "xplane",
                "cifp",
                "wed",
                "sites",
                "dates",
                "rdc",
            )
        },
        "focus": args.focus,
        "wed": os.path.abspath(args.wed) if args.wed else None,
        "dates": bool(args.dates),
    }
    views.dump(os.path.join(out, "critic.json"), data)
    views.dump(
        os.path.join(out, "sites.json"),
        {
            "icao": sc.ap.icao,
            "sites": [
                {k: s[k] for k in ("name", "key", "lat", "lon", "radius", "why")} for s in sites
            ],
        },
    )
    R.review_md(out, data, RUBRIC, REGS, focus["rubric"])
    rep = {
        "airport": data["airport"],
        "scores": F.score(fnd, dropped),
        "findings": fnd,
        "summary": "",
        "sites": {},
    }
    path = R.write_report(out, rep, data)
    n_img = sum(len(s["views"]) for s in sites) + 1
    print(
        f"{len(fnd)} measured findings ({sum(dropped.values())} more beyond the cap), "
        f"{len(sites)} sites, "
        f"{n_img} images in {time.time() - t0:.0f} s"
    )
    print(f"review packet: {os.path.join(out, 'review.md')}\nmeasured report: {path}")


def ingest(args):
    out = os.path.abspath(args.out)
    data = R.load(os.path.join(out, "critic.json"))
    ans = R.load(args.answers or os.path.join(out, "answers.json"))
    errs, warns = R.check_answers(ans, data)
    for w in warns:
        print("WARNING:", w)
    if errs:
        print("answers.json does not match the template:\n  " + "\n  ".join(errs))
        sys.exit(2)
    fr = geo.Frame(*data["airport"]["frame"])
    rep = R.ingest(out, data, ans, fr)
    if args.reference:
        rep["reference"] = rounds.reference_score(
            out, data, rep, os.path.abspath(args.reference), fr
        )
        r = rep["reference"]
        print(
            f"against the reference: precision {r['precision']} ({r['findings_agree']}/"
            f"{r['findings_tested']} findings where the layouts differ), recall {r['recall']} "
            f"({r['sites_differing_flagged']}/{r['sites_differing']} differing sites flagged)"
        )
    path = R.write_report(out, rep, data)
    print(f"graded report: {path}\ncontact sheet: {os.path.join(out, 'index.html')}")
    for cat, s in rep["scores"].items():
        print(
            f"  {cat:10s} {s['score']:3d}  critical {s['critical']}  major {s['major']} "
            f" minor {s['minor']}"
        )


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument(
        "--pack", action="append", required=True, help="airport scenery pack folder (repeatable)"
    )
    p.add_argument("--icao")
    p.add_argument("--mesh", action="append", help="base-mesh tile folder or .dsf (repeatable)")
    p.add_argument("--ortho", help="orthophoto folder (chunk jpgs or world-file images)")
    p.add_argument("--xplane", help="X-Plane root, to resolve library objects")
    p.add_argument(
        "--cifp",
        help="CIFP file or folder (X-Plane 'Custom Data/CIFP' or 'Resources/default data/CIFP')",
    )
    p.add_argument(
        "--wed",
        help="earth.wed.xml: review its painted lines instead of the pack's (no export needed)",
    )
    p.add_argument("--focus", choices=sorted(FOCUS), default="all")
    p.add_argument("--sites", help="an earlier round's sites.json: review the same site boxes")
    p.add_argument("--dates", help="source dates per site (layout.source_dates JSON)")
    p.add_argument(
        "--rdc",
        action="append",
        help="RWY=GROUP the runway's real design group (FAA B1/B2/CD, ICAO code 1-4); "
        "'*=CD' or 'CD' for every runway.  Without it hold distances are only questions",
    )
    p.add_argument(
        "--site", action="append", help="NAME=LAT,LON[,RADIUS_M] (radius = half the view width)"
    )
    p.add_argument(
        "--grid-m", type=float, default=0.0, help="also tile the airport with sites of this size"
    )
    p.add_argument("--no-runway-ends", action="store_true")
    p.add_argument("--max-sites", type=int, default=10)
    p.add_argument(
        "--views",
        default=None,
        help="comma list: plan_photo, plan_overlay, plan_lines, top, ne/sw/..., lo_ne, bare_ne "
        "(default from --focus)",
    )
    p.add_argument("--plan-px", type=int, default=1000)
    p.add_argument("--out", required=True)
    p.set_defaults(fn=prepare)
    q = sub.add_parser("ingest")
    q.add_argument("--out", required=True)
    q.add_argument("--answers")
    q.add_argument(
        "--reference", help="WED file accepted as right (an owner's hand edit): score the critic"
    )
    q.set_defaults(fn=ingest)
    g = sub.add_parser("agree")
    g.add_argument("--out", required=True)
    g.add_argument("answers", nargs="+", help="two or more reviewers' answers files")
    g.set_defaults(fn=lambda a: rounds.agree(os.path.abspath(a.out), a.answers))
    m = sub.add_parser("smoke")
    m.add_argument("--out", required=True)
    m.set_defaults(fn=lambda a: __import__("smoke").run(a.out))
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
