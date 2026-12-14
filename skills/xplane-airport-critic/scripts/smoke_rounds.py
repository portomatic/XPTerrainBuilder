"""Synthetic self-test of the review-round tools, run by ``critic.py smoke``
after the measured-check test: WED input, the taxi-line focus, a linked
(review-copy) pack, fixed sites, source dates, two-reviewer agreement, the
category repair, notes, the reference score and given design groups."""

from __future__ import annotations

import json
import os
import shutil
import sys

import critic
import geo
import report as R
import smoke as SM

# chains in the smoke frame (e, n): the taxiway centreline, the runway hold and a
# hidden line that must not be reviewed
CENTRE = [(0, 20), (0, 150)]
HOLD = [(-15, 40), (15, 40)]
HIDDEN = [(100, 250), (200, 250)]


def write_wed(path: str, centre_e: float) -> None:
    objs, kids = [], []
    nid = [10]

    def new():
        nid[0] += 1
        return nid[0]

    def chain(pts, marks, hidden=False, lights=()):
        cid = new()
        nodes = []
        for e, n in pts:
            k = new()
            la, lo = SM.FR.ll(e, n)
            mk = "".join(f'<marking value="{m}"/>' for m in (*marks, *lights))
            nodes.append(
                f'<object class="WED_AirportNode" id="{k}" parent_id="{cid}"><children/>'
                f'<hierarchy name="n" locked="0" hidden="0"/>'
                f'<point latitude="{float(la):.9f}" longitude="{float(lo):.9f}" split="0" '
                'ctrl_latitude_lo="0" ctrl_longitude_lo="0" ctrl_latitude_hi="0" '
                f'ctrl_longitude_hi="0"/><markings>{mk}</markings></object>'
            )
        ch = "".join(f'<child id="{k}"/>' for k in range(cid + 1, cid + 1 + len(pts)))
        objs.append(
            f'<object class="WED_AirportChain" id="{cid}" parent_id="2"><children>{ch}</children>'
            f'<hierarchy name="line{cid}" locked="0" hidden="{int(hidden)}"/>'
            '<airport_chain closed="0"/></object>'
        )
        objs.extend(nodes)
        kids.append(cid)

    chain(
        [(centre_e + 0 * e, n) for e, n in CENTRE],
        ["Solid Yellow"],
        lights=["Taxiway Centerline Lights (Green)"],
    )
    chain(HOLD, ["Runway Hold"])
    chain(HIDDEN, ["Solid Yellow"], hidden=True)
    ap = (
        '<object class="WED_Airport" id="2" parent_id="1"><children>'
        + "".join(f'<child id="{k}"/>' for k in kids)
        + '</children><hierarchy name="Smoke Test Field" locked="0" hidden="0"/>'
        '<airport icao="XTST"/></object>'
    )
    root = (
        '<object class="WED_Root" id="1" parent_id="0"><children><child id="2"/></children>'
        '<hierarchy name="root" locked="0" hidden="0"/></object>'
    )
    with open(path, "w") as fh:
        fh.write(
            '<?xml version="1.0" encoding="UTF-8"?>\n<doc><objects>'
            + root
            + ap
            + "".join(objs)
            + "</objects></doc>\n"
        )


def _fail(msg):
    print("SMOKE FAIL (rounds):", msg)
    sys.exit(1)


def _box(view, frame, e0, n0, e1, n1):
    """0..1000 box of a smoke-frame rectangle in a view of the scene frame."""
    (e0, n0), (e1, n1) = (frame.en(*SM.FR.ll(e, n)) for e, n in ((e0, n0), (e1, n1)))
    c, h = view["centre"], view["half_m"]
    x = lambda e: round((e - (c[0] - h)) / (2 * h) * 1000)  # noqa: E731
    y = lambda n: round(((c[1] + h) - n) / (2 * h) * 1000)  # noqa: E731
    return [x(e0), y(n1), x(e1), y(n0)]


def run(out: str, paths: dict, have_pil: bool) -> None:
    out = os.path.abspath(out)
    root = os.path.join(out, "rounds")
    shutil.rmtree(root, ignore_errors=True)
    os.makedirs(root)
    gen, ref = os.path.join(root, "gen.wed.xml"), os.path.join(root, "hand.wed.xml")
    write_wed(gen, 0.0)
    write_wed(ref, 6.0)  # the reference has the centreline 6 m east
    # a review copy of the pack: its own apt.dat, the tile folder LINKED to the real one
    copy = os.path.join(root, "copy")
    os.makedirs(os.path.join(copy, "Earth nav data"))
    shutil.copy(
        os.path.join(paths["pack"], "Earth nav data", "apt.dat"),
        os.path.join(copy, "Earth nav data"),
    )
    os.symlink(
        os.path.join(paths["pack"], "Earth nav data", "+40+010"),
        os.path.join(copy, "Earth nav data", "+40+010"),
    )
    # dates for the first site: OSM edited after the photo
    la, lo = SM.FR.ll(0, 40)
    dates = os.path.join(root, "dates.json")
    with open(dates, "w") as fh:
        json.dump(
            {
                "wed": {"accepted": "2026-02-14"},
                "chart": None,
                "sites": [
                    {
                        "site": "x",
                        "lat": float(la),
                        "lon": float(lo),
                        "photo": {"provider": "BI", "capture": None, "before": "2025-10-01"},
                        "osm": {"ways": 2, "newest": "2026-05-01", "edited_after_photo": 1},
                        "newer": ["wed", "osm"],
                    }
                ],
            },
            fh,
        )
    a = os.path.join(root, "a")
    argv = [
        "prepare",
        "--pack",
        copy,
        "--mesh",
        paths["mesh"],
        "--wed",
        gen,
        "--focus",
        "taxi_lines",
        "--dates",
        dates,
        "--max-sites",
        "3",
        "--out",
        a,
    ]
    if have_pil:
        argv += ["--ortho", paths["ortho"]]
    critic.main(argv)
    data = R.load(os.path.join(a, "critic.json"))
    apt = open(os.path.join(a, "wed_apt", "Earth nav data", "apt.dat")).read().splitlines()
    feats = [x for x in apt if x.startswith("120 ")]
    if len(feats) != 2:
        _fail(f"expected the 2 visible WED chains as 120 features, got {feats}")
    if not any(x.startswith("111 ") and x.split()[3:] == ["1", "101"] for x in apt):
        _fail("centreline nodes lack line 1 + light 101")
    if data["scene"]["objects"].split()[0] != "3":
        _fail(f"linked tile folder: expected 3 objects, got {data['scene']['objects']}")
    if {f["category"] for f in data["findings"]} - {"markings"}:
        _fail("taxi_lines focus ran checks other than markings")
    hold = [f for f in data["findings"] if f["check"] == "hold_line_too_close"]
    if not hold or hold[0]["severity"] != "minor" or "INFERRED" not in hold[0]["message"]:
        _fail(f"inferred hold distance should be a minor question: {hold}")
    fr = geo.Frame(*data["airport"]["frame"])
    ce, cn = fr.en(*SM.FR.ll(0, 90))
    site = next(
        (
            s
            for s in data["sites"]
            if abs(s["e"] - ce) < s["radius"] - 20 and abs(s["n"] - cn) < s["radius"] - 40
        ),
        None,
    )
    if site is None:
        _fail(
            f"no site over the centreline: {[(s['name'], s['e'], s['n']) for s in data['sites']]}"
        )
    lv = [v for v in site["views"] if v["name"].endswith("plan_lines")]
    if not lv or not os.path.isfile(os.path.join(a, "img", lv[0]["file"])):
        _fail("no plan_lines image")
    if "dates:" not in open(os.path.join(a, "review.md")).read():
        _fail("review.md lists no source dates")
    # a second round on the same sites
    b = os.path.join(root, "b")
    critic.main(
        [
            "prepare",
            "--pack",
            copy,
            "--wed",
            gen,
            "--focus",
            "taxi_lines",
            "--sites",
            os.path.join(a, "sites.json"),
            "--rdc",
            "*=4",
            "--out",
            b,
        ]
        + (["--ortho", paths["ortho"]] if have_pil else [])
    )
    d2 = R.load(os.path.join(b, "critic.json"))
    if [(s["name"], round(s["lat"], 6)) for s in d2["sites"]] != [
        (s["name"], round(s["lat"], 6)) for s in data["sites"]
    ]:
        _fail("--sites did not reuse the earlier sites")
    hold2 = [f for f in d2["findings"] if f["check"] == "hold_line_too_close"]
    if not hold2 or hold2[0]["severity"] == "minor":
        _fail(f"--rdc given: the hold distance should be graded: {hold2}")
    # two reviewers; the first writes a regulation into 'category'
    v = next(v for v in site["views"] if v["name"].endswith("plan_lines"))
    near = _box(v, fr, -3, 60, 3, 120)
    near_b = _box(v, fr, -2, 70, 4, 125)
    lone = _box(v, fr, 40, 150, 60, 170)
    fa = {
        "category": "AC 150/5340-1M",
        "type": "line_off_paint",
        "view": v["name"],
        "box": near,
        "severity": "major",
        "confidence": 0.8,
        "note": "centreline beside its paint",
        "why": "pilot",
    }
    fl = dict(fa, category="markings", type="kink_or_jag", box=lone)
    fn = dict(fa, category="real_world", type="photo_outdated", box=lone, note="OSM newer")
    fb = dict(fa, category="markings", box=near_b, severity="minor", confidence=0.6)
    A = {
        "airport_summary": "a",
        "sites": {site["name"]: {"plausible": False, "summary": "a", "findings": [fa, fl, fn]}},
        "verdicts": {f["id"]: "confirmed" for f in data["findings"]},
    }
    B = {
        "airport_summary": "b",
        "sites": {site["name"]: {"plausible": False, "summary": "b", "findings": [fb, fn]}},
        "verdicts": {f["id"]: "rejected" for f in data["findings"]},
    }
    pa, pb = os.path.join(a, "answers_A.json"), os.path.join(a, "answers_B.json")
    for p, x in ((pa, A), (pb, B)):
        with open(p, "w") as fh:
            json.dump(x, fh)
    errs, warns = R.check_answers(json.load(open(pa)), data)
    if errs or not warns:
        _fail(f"category repair: errors {errs}, warnings {warns}")
    critic.main(["agree", "--out", a, pa, pb])
    ans = R.load(os.path.join(a, "answers.json"))
    kept = ans["sites"][site["name"]]["findings"]
    if (
        sorted(f["type"] for f in kept) != ["line_off_paint", "photo_outdated"]
        or kept[0]["severity"] != "minor"
    ):
        _fail(f"agree kept {kept}")
    if set(ans["verdicts"].values()) - {"unsure"}:
        _fail("a 1-1 verdict split should be unsure")
    critic.main(["ingest", "--out", a, "--reference", ref])
    rep = R.load(os.path.join(a, "report.json"))
    r = rep.get("reference") or {}
    if r.get("precision") != 1.0 or not r.get("sites_differing"):
        _fail(f"reference score {r}")
    notes = [f for f in rep["findings"] if f["source"] == "note"]
    if len(notes) != 1 or "Newer than the photo" not in open(os.path.join(a, "report.md")).read():
        _fail("photo_outdated should be one unscored note")
    print(
        "SMOKE PASS (rounds): wed input, taxi_lines focus, linked pack, fixed sites, dates, agree, "
        "category repair, notes, reference score, --rdc"
    )
