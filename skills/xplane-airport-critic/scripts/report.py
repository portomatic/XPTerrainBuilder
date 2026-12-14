"""Review packet (review.md + answers template), answer ingest, the
graded report (report.md / report.json) and the HTML contact sheet."""

from __future__ import annotations

import html
import json
import os

import findings as F
import views

VISUAL_TYPES = {
    "terrain": [
        "terrain_step_across_route",
        "cliff_or_pit",
        "implausible_pavement_slope",
        "spike_or_hole",
    ],
    "objects": [
        "floating_object",
        "buried_object",
        "intersecting_objects",
        "object_on_pavement_or_route",
        "unsupported_vehicle_or_person",
        "jetway_or_stand_misaligned",
        "road_into_wall",
        "blocked_tunnel_or_portal",
    ],
    "pavement": [
        "pavement_misaligned_with_photo",
        "missing_pavement",
        "extra_pavement",
        "runway_misaligned",
    ],
    "markings": [
        "marking_missing",
        "marking_misplaced",
        "wrong_marking_type",
        "centreline_discontinuous",
        "hold_line_misplaced",
        "sign_misplaced_or_missing",
        "lights_missing_or_misplaced",
    ],
    "real_world": [
        "building_missing",
        "building_misplaced",
        "layout_differs_from_photo",
        "photo_outdated",
        "other",
    ],
}
#: the taxi-line part (``--focus taxi_lines``; the types of XPAirportBuilder's
#: taxi_critic), graded under ``markings``
TAXI_LINE_TYPES = [
    "line_off_paint",
    "painted_line_missing",
    "line_without_paint",
    "wrong_curve",
    "kink_or_jag",
    "bad_junction",
    "hold_wrong",
    "off_pavement",
    "edge_wrong",
]
VISUAL_TYPES["markings"] += TAXI_LINE_TYPES
#: a note, not a defect: a newer source (OSM, WED, chart) covers the spot, so
#: the scenery may rightly differ from the photo.  Listed, never scored.
NOTE_TYPES = {"photo_outdated"}
TYPE_CATEGORY = {t: c for c, ts in VISUAL_TYPES.items() for t in ts}


def review_md(
    out_dir: str, data: dict, rubric_path: str, regs_path: str, extra_rubric: str | None = None
) -> str:
    L = [
        f"# Airport critic review: {data['airport']['icao']} {data['airport']['name']}",
        "",
        f"Read the rubric FIRST: `{rubric_path}`"
        + (f", then `{extra_rubric}`" if extra_rubric else "")
        + f". Regulation numbers: `{regs_path}`.",
        "View every image listed below with the Read tool (they are PNGs), then write "
        f"`{os.path.join(out_dir, 'answers.json')}` in the shape of "
        "`answers.template.json` and run "
        "`critic.py ingest --out " + out_dir + "`.",
        "",
        "## Scene",
        "",
        f"- grading against: **{data['airport']['authority']}**",
        f"- terrain: {data['scene']['terrain']}",
        f"- orthophoto: {data['scene']['photo']}",
        f"- objects: {data['scene']['objects']}",
        "",
    ]
    if data.get("focus") and data["focus"] != "all":
        L.append(f"- focus: **{data['focus']}** (see the extra rubric)")
    if data.get("wed"):
        L.append(
            f"- painted lines and light strings: from the WED file `{data['wed']}` "
            "(not yet exported); everything else from the pack"
        )
    for n in data["scene"]["notes"]:
        L.append(f"- NOTE: {n}")
    if data.get("dates"):
        L += [
            "",
            "## Source dates (read before calling a difference from the photo a defect)",
            "",
            "Each site lists how old each source is. Where a source NEWER than the photo "
            "(OSM ways edited after it, the WED file's Gateway scenery, a chart change) covers "
            "the spot, the scenery may rightly differ from the photo: report it as "
            "`real_world/photo_outdated` naming the newer source (a note, not scored), not as "
            "a defect. The reverse happens too: the photo can be newer than apt.dat.",
        ]
    L += ["", "## Measured findings (confirm or reject each in `verdicts`)", ""]
    for f in data["findings"]:
        L.append(
            f"- **{f['id']}** [{f['severity']}] {f['category']}/{f['check']}: {f['message']} "
            f"({f['lat']:.6f}, {f['lon']:.6f}) — {f['regulation']}"
        )
    if data.get("dropped"):
        L.append(f"- (more not listed, by check: {data['dropped']})")
    L += ["", "## Sites", ""]
    for s in data["sites"]:
        L.append(
            f"### {s['name']}  ({s['lat']:.6f}, {s['lon']:.6f}, r={s['radius']:.0f} m; plan "
            f"views span {2 * s['radius']:.0f} m) — {s['why']}"
        )
        L.append("")
        if s.get("dates"):
            L.append(f"- dates: {date_line(s['dates'])}")
        for v in s["views"]:
            L.append(f"- `{os.path.join(out_dir, 'img', v['file'])}` — {v['label']}")
        ids = [f["id"] for f in data["findings"] if f["id"] in s.get("finding_ids", [])]
        if ids:
            L.append(f"- measured findings in view: {', '.join(ids)}")
        L.append("")
    path = os.path.join(out_dir, "review.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))
    tpl = {
        "airport_summary": "",
        "sites": {
            s["name"]: {"plausible": True, "summary": "", "findings": []} for s in data["sites"]
        },
        "verdicts": {f["id"]: "unreviewed" for f in data["findings"]},
        "_example_finding": {
            "category": "objects",
            "type": "floating_object",
            "view": "s1_ne",
            "box": [400, 300, 520, 420],
            "severity": "major",
            "confidence": 0.8,
            "note": "one sentence",
            "regulation": "optional citation",
        },
        "_types": VISUAL_TYPES,
    }
    views.dump(os.path.join(out_dir, "answers.template.json"), tpl)
    return path


def date_line(d: dict) -> str:
    """One line of a site's source dates (a ``layout.source_dates`` site row)."""
    ph = d.get("photo") or {}
    photo = ph.get("capture") or (f"before {ph['before']}" if ph.get("before") else "undated")
    parts = [f"photo {ph.get('provider', '?')} {photo}"]
    osm = d.get("osm") or {}
    if osm:
        parts.append(
            f"OSM {osm.get('ways', 0)} layout ways, newest {osm.get('newest')}, "
            f"{osm.get('edited_after_photo', 0)} edited after the photo"
        )
    for k in ("wed", "chart"):
        if d.get(k):
            parts.append(f"{k} {d[k]}")
    newer = d.get("newer") or []
    parts.append("NEWER than the photo: " + ", ".join(newer) if newer else "photo is the newest")
    return "; ".join(parts)


def check_answers(ans: dict, data: dict) -> tuple[list[str], list[str]]:
    """``(errors, warnings)``.  Repairs what it safely can, in place: a
    regulation written into ``category`` moves to ``regulation`` when the
    ``type`` names the category (a warning, not a refusal of the whole file).
    Extra keys (a persona's ``why``) are kept."""
    errs, warns = [], []
    names = {s["name"] for s in data["sites"]}
    vnames = {v["name"] for s in data["sites"] for v in s["views"]}
    for sname, a in (ans.get("sites") or {}).items():
        if sname not in names:
            errs.append(f"unknown site {sname}")
            continue
        for k, f in enumerate(a.get("findings") or []):
            where = f"{sname}.findings[{k}]"
            if f.get("category") not in F.CATEGORIES and f.get("type") in TYPE_CATEGORY:
                bad = f.get("category")
                f["category"] = TYPE_CATEGORY[f["type"]]
                if bad and not f.get("regulation"):
                    f["regulation"] = str(bad)
                warns.append(
                    f"{where}: category {bad!r} is not a category; set to {f['category']!r} "
                    "from its type" + (", the text moved to regulation" if bad else "")
                )
            if f.get("category") not in F.CATEGORIES:
                errs.append(f"{where}: category must be one of {F.CATEGORIES}")
            if f.get("severity") not in F.SEVERITIES:
                errs.append(f"{where}: severity must be one of {F.SEVERITIES}")
            if f.get("view") not in vnames:
                errs.append(f"{where}: unknown view {f.get('view')}")
            b = f.get("box")
            if not (
                isinstance(b, list) and len(b) == 4 and all(isinstance(x, (int, float)) for x in b)
            ):
                errs.append(f"{where}: box must be [x0, y0, x1, y1] in 0..1000")
    for fid, v in (ans.get("verdicts") or {}).items():
        if v not in ("confirmed", "rejected", "unsure", "unreviewed"):
            errs.append(f"verdict {fid}: {v}")
    return errs, warns


def ingest(out_dir: str, data: dict, ans: dict, frame) -> dict:
    vmeta = {v["name"]: v for s in data["sites"] for v in s["views"]}
    measured = []
    for f in data["findings"]:
        v = (ans.get("verdicts") or {}).get(f["id"], "unreviewed")
        if v == "rejected":
            continue
        f = dict(f, verdict=v)
        if v == "confirmed":
            f["confidence"] = 1.0
        measured.append(f)
    visual = []
    k = 0
    for sname, a in (ans.get("sites") or {}).items():
        for f in a.get("findings") or []:
            k += 1
            en = views.box_to_en(vmeta[f["view"]], f["box"], os.path.join(out_dir, "img"))
            lat = lon = None
            if en is not None:
                la, lo = frame.ll(en[0], en[1])
                lat, lon = round(float(la), 7), round(float(lo), 7)
            note = f.get("type") in NOTE_TYPES
            visual.append(
                {
                    "id": f"{'N' if note else 'V'}{k:03d}",
                    "category": f["category"],
                    "check": f.get("type", "visual"),
                    "severity": f["severity"],
                    "lat": lat,
                    "lon": lon,
                    "e": None if en is None else round(float(en[0]), 1),
                    "n": None if en is None else round(float(en[1]), 1),
                    "message": f.get("note", ""),
                    "regulation": f.get("regulation", ""),
                    "confidence": float(f.get("confidence", 0.7)),
                    "source": "note" if note else "visual",
                    "site": sname,
                    "view": f["view"],
                    "box": f["box"],
                    **({"why": f["why"]} if f.get("why") else {}),
                }
            )
    allf = measured + visual
    rep = {
        "airport": data["airport"],
        "scores": F.score([f for f in allf if f["source"] != "note"], data.get("dropped")),
        "findings": allf,
        "summary": ans.get("airport_summary", ""),
        "sites": {
            s: {"plausible": a.get("plausible"), "summary": a.get("summary", "")}
            for s, a in (ans.get("sites") or {}).items()
        },
    }
    return rep


def write_report(out_dir: str, rep: dict, data: dict) -> str:
    views.dump(os.path.join(out_dir, "report.json"), rep)
    ap = rep["airport"]
    L = [
        f"# {ap['icao']} {ap['name']} — airport critic report",
        "",
        f"Authority: {ap['authority']}. Reviewed: "
        f"{'yes' if rep.get('sites') else 'measured checks only'}.",
        "",
    ]
    if rep.get("summary"):
        L += [rep["summary"], ""]
    L += ["| category | score | critical | major | minor |", "|---|---|---|---|---|"]
    for cat, s in rep["scores"].items():
        L.append(f"| {cat} | {s['score']} | {s['critical']} | {s['major']} | {s['minor']} |")
    L.append("")
    order = {s: i for i, s in enumerate(reversed(F.SEVERITIES))}
    notes = [f for f in rep["findings"] if f.get("source") == "note"]
    if notes:
        L += ["## Newer than the photo (notes, not scored)", ""]
        for f in notes:
            loc = f"{f['lat']:.6f}, {f['lon']:.6f}" if f.get("lat") is not None else "location n/a"
            L.append(f"- {f['id']} ({loc}; {f.get('site', '')}): {f['message']}")
        L.append("")
    for cat in F.CATEGORIES:
        fs = sorted(
            [f for f in rep["findings"] if f["category"] == cat and f.get("source") != "note"],
            key=lambda f: order[f["severity"]],
        )
        if not fs:
            continue
        L += [f"## {cat}", ""]
        for f in fs:
            loc = f"{f['lat']:.6f}, {f['lon']:.6f}" if f.get("lat") is not None else "location n/a"
            tag = f"{f['source']}" + (f", {f['verdict']}" if f.get("verdict") else "")
            L.append(
                f"- **{f['severity'].upper()}** {f['id']} `{f['check']}` ({loc}; "
                f"{tag}): {f['message']}"
                + (f" — *{f['regulation']}*" if f.get("regulation") else "")
            )
        L.append("")
    if rep.get("reference"):
        r = rep["reference"]
        L += [
            "## The critic against the reference",
            "",
            f"Reference `{r['reference']}`: precision **{r['precision']}** "
            f"({r['findings_agree']}/{r['findings_tested']} visual findings sit where the "
            f"layouts differ), recall **{r['recall']}** ({r['sites_differing_flagged']}/"
            f"{r['sites_differing']} differing sites got a finding). {r['rule']}.",
            "",
        ]
    if data.get("dropped"):
        L += [f"Findings beyond the per-check cap (counted, not listed): {data['dropped']}", ""]
    for n in data["scene"]["notes"]:
        L.append(f"- NOTE: {n}")
    path = os.path.join(out_dir, "report.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    contact_sheet(out_dir, data, rep)
    return path


def contact_sheet(out_dir: str, data: dict, rep: dict | None = None):
    rep = rep or {
        "scores": F.score(data["findings"], data.get("dropped")),
        "findings": data["findings"],
    }
    ap = data["airport"]
    H = [
        f"<!doctype html><meta charset=utf-8><title>{html.escape(ap['icao'])} critic</title>",
        "<style>body{font:14px "
        "system-ui;margin:16px;background:#111;color:#ddd}img{max-width:560px;"
        "border:1px solid #444;margin:2px}td,th{padding:2px "
        "8px}.critical{color:#f44}.major{color:#fa0}"
        ".minor{color:#ee4}</style>",
        f"<h1>{html.escape(ap['icao'])} "
        f"{html.escape(ap['name'])}</h1><table><tr><th>category<th>score"
        "<th>critical<th>major<th>minor</tr>",
    ]
    for cat, s in rep["scores"].items():
        H.append(
            f"<tr><td>{cat}<td>{s['score']}<td>{s['critical']}<td>{s['major']}<td>{s['minor']}</tr>"
        )
    H.append("</table>")
    if data.get("overview"):
        H.append(f"<h2>Overview</h2><img src='img/{data['overview']}' style='max-width:1100px'>")
    for s in data["sites"]:
        H.append(
            f"<h2>{html.escape(s['name'])} <small>({s['lat']:.6f}, {s['lon']:.6f}) "
            f"{html.escape(s['why'])}</small></h2>"
        )
        for v in s["views"]:
            H.append(f"<img src='img/{v['file']}' title='{html.escape(v['label'])}'>")
        fs = [
            f
            for f in rep["findings"]
            if f.get("site") == s["name"] or f.get("id") in s.get("finding_ids", [])
        ]
        if fs:
            H.append(
                "<ul>"
                + "".join(
                    f"<li class={f['severity']}>{f['id']} {html.escape(f['check'])}: "
                    f"{html.escape(f['message'])}</li>"
                    for f in fs
                )
                + "</ul>"
            )
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(H))


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


__all__ = [
    "review_md",
    "date_line",
    "check_answers",
    "ingest",
    "write_report",
    "contact_sheet",
    "load",
]
