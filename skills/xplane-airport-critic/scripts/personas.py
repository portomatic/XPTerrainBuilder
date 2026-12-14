"""Persona reviewers and the lead critic that merges them into one ranked
list (from XPAirportBuilder ``layout.critic_personas``, owner-approved
2026-12-11).  Plain Python 3.9+, no other dependency.

    personas.py list
    personas.py brief OUT PERSONA [PERSONA ...]  # OUT/review_<persona>.md ('all': every one)
    personas.py merge OUT [ANSWERS.json ...]     # answers_<persona>*.json -> answers.json, lead.md
    personas.py calibrate OUT REFERENCE.wed.xml  # precision / recall per persona (prepare --wed)

OUT is a ``critic.py prepare`` folder (or a taxi_critic folder: sites.json).
A persona is a LENS, not a voice: it reviews the same images, looks only for
the defects its job makes it notice, cites its own sources, and stays quiet
about the rest.  Each persona reviewer is an independent pass that reads
OUT/review_<persona>.md, views the images it lists, and writes
OUT/answers_<persona>.json in the critic's answer shape (each finding may add
"why": the persona's one-line reason; ``ingest`` keeps it).  Two personas that
independently flag the same spot count as agreement, so personas replace the
second identical reviewer that one noisy pass needs (``critic.py agree``).  A
single-persona finding is kept only when it is major or critical with
confidence >= 0.7, or when the persona is the only one whose lens covers that
kind of defect (its "owns" list).

merge writes OUT/answers.json in the critic's own shape, so ``critic.py
ingest`` grades the merged list unchanged, and OUT/lead.md: one list ranked by
severity, agreement and confidence, each finding naming its personas.

Pick personas per task (cost): marking rounds engineer, airline_pilot,
ga_piston, ga_jet, atc; building rounds passenger, ramp (+ airline_pilot for
stands); all seven only before a release.
"""

import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

SEV = ["minor", "major", "critical"]
W = dict(minor=1, major=5, critical=20)

# Each persona (references/personas.json): title, role, eye (camera height for
# 3-D or in-sim views, m), looks (checklist), owns (defect kinds no other lens
# covers well: a single-persona finding of these is kept), cats (categories it
# may use), sources (cite these), ignore (stay quiet).
with open(
    os.path.join(os.path.dirname(HERE), "references", "personas.json"), encoding="utf-8"
) as _fh:
    PERSONAS = json.load(_fh)

ORDER = list(PERSONAS)


def host(out):
    """which critic made OUT: 'shared' (xplane-airport-critic) or 'taxi' (layout.taxi_critic)"""
    if os.path.exists(os.path.join(out, "sites.json")):
        return "taxi"
    if os.path.exists(os.path.join(out, "critic.json")):
        return "shared"
    sys.exit("%s: not a critic output folder (no sites.json or critic.json)" % out)


def brief(out, pid):
    p = PERSONAS[pid]
    base = open(os.path.join(out, "review.md")).read()
    L = (
        [
            "# Persona review: %s" % p["title"],
            "",
            p["role"],
            "",
            "Review the images of the packet below as THIS person. Report only what your "
            "job makes you notice; leave the rest to the other reviewers (another persona "
            "covers it). Use the packet's defect names and answer shape, and add to each "
            'finding a key "why": one sentence on why this matters to you.',
            "",
            "## What you look for",
            "",
        ]
        + ["- " + x for x in p["looks"]]
        + ["", '## Your sources (cite them in "regulation" where the packet has that field)', ""]
        + ["- " + x for x in p["sources"]]
        + [
            "",
            "## Stay quiet about",
            "",
            "- " + "; ".join(p["ignore"]),
            "",
            "## Weighing sources",
            "",
            "Date each source before calling a difference a defect: photo capture date, the "
            "OSM edit date, the WED file's Gateway id or date, the chart cycle. The newest "
            "wins; FAA charts and NASR beat older imagery. A difference the photo predates is "
            "`real_world/photo_outdated` (a note naming the newer source), not a defect.",
            "",
        ]
    )
    if p["eye"]:
        L += [
            "## Your eye",
            "",
            "Judge 3-D and in-sim views as if your eye were about %.1f m above the "
            "pavement; prefer the low views (lo_*) and say when a view you would need "
            "(cockpit height, tower cab) is missing." % p["eye"],
            "",
        ]
    L += [
        "## Write",
        "",
        "Write `%s` (the template's shape). Then the lead critic merges all personas:"
        % os.path.join(os.path.abspath(out), "answers_%s.json" % pid),
        "",
        "    python3 %s merge %s" % (os.path.join(HERE, "personas.py"), os.path.abspath(out)),
        "",
        "---",
        "",
        base,
    ]
    f = os.path.join(out, "review_%s.md" % pid)
    open(f, "w").write("\n".join(L))
    return f


def _ov(a, b, pad=40):
    return (
        a[0] - pad < b[2] + pad
        and b[0] - pad < a[2] + pad
        and a[1] - pad < b[3] + pad
        and b[1] - pad < a[3] + pad
    )


def _pid(path):
    m = re.search(r"answers_([a-z_]+?)(?:[_-]?\d+)?\.json$", os.path.basename(path))
    return m.group(1) if m else os.path.basename(path)


def _kind(f):
    return f.get("type") or f.get("category")


def merge(out, files=None, min_conf=0.7):
    """Lead critic.  Clusters findings of every persona per site and view by
    touching boxes (grown 40/1000); a cluster is AGREED when two or more
    personas (or two passes of one) raised it.  Kept: agreed clusters,
    single-persona major/critical with confidence >= min_conf, and
    single-persona findings of a kind that persona owns.  Rank = severity
    weight x (1 + 0.5 per extra persona) x mean confidence.  The kept finding
    is the highest-severity member's, at the median severity of the cluster (a
    lone 'critical' among 'major's becomes major), with every reason attached."""
    h = host(out)
    files = files or sorted(
        f for f in glob.glob(os.path.join(out, "answers_*.json")) if not f.endswith("template.json")
    )
    if not files:
        sys.exit("no answers_<persona>.json in " + out)
    R = [(_pid(f), json.load(open(f))) for f in files]
    sites = sorted({s for _, a in R for s in a.get("sites", {})})
    merged, lead, verdicts = {}, [], {}
    for _, a in R:  # shared critic: measured findings, majority vote across personas
        for k, v in a.get("verdicts", {}).items():
            verdicts.setdefault(k, []).append(v)
    for s in sites:
        F = []
        for pid, a in R:
            for f in a.get("sites", {}).get(s, {}).get("findings", []):
                F.append((pid, f))
        cl = []
        for pid, f in F:
            for c in cl:
                if any(
                    g.get("view") == f.get("view")
                    and _ov(g["box"], f["box"])
                    and (_kind(g) == _kind(f) or g.get("category") == f.get("category"))
                    for _, g in c
                ):
                    c.append((pid, f))
                    break
            else:
                cl.append([(pid, f)])
        keep = []
        for c in cl:
            who = sorted({p for p, _ in c})
            passes = len(c)
            top = max(c, key=lambda x: (SEV.index(x[1]["severity"]), x[1].get("confidence", 0)))[1]
            sv = (
                sorted(SEV.index(f["severity"]) for _, f in c)[(len(c) - 1) // 2]
                if len(who) > 1
                else SEV.index(top["severity"])
            )
            conf = sum(f.get("confidence", 0.5) for _, f in c) / len(c)
            owns = any(_kind(f) in PERSONAS.get(p, {}).get("owns", []) for p, f in c)
            agreed = len(who) > 1 or passes > 1
            if not (agreed or (sv >= 1 and conf >= min_conf) or owns):
                continue
            f = {k: v for k, v in top.items() if k != "why"}
            f["severity"] = SEV[sv]
            f["confidence"] = round(conf, 2)
            keep.append(f)
            lead.append(
                dict(
                    site=s,
                    finding=f,
                    personas=who,
                    agreed=agreed,
                    owned=owns,
                    why={p: g.get("why", "") for p, g in c if g.get("why")},
                    rank=round(W[SEV[sv]] * (1 + 0.5 * (len(who) - 1)) * conf, 2),
                )
            )
        summ = " | ".join(
            "%s: %s" % (p, a["sites"][s]["summary"])
            for p, a in R
            if s in a.get("sites", {}) and a["sites"][s].get("summary")
        )
        merged[s] = dict(plausible=not keep, summary=summ[:1500], findings=keep)
    A = dict(sites=merged)
    if h == "shared":
        A["airport_summary"] = " | ".join(
            "%s: %s" % (p, a.get("airport_summary", "")) for p, a in R if a.get("airport_summary")
        )[:3000]
        A["verdicts"] = {k: max(set(v), key=v.count) for k, v in verdicts.items()}
    else:
        A["reviewers"] = files
    json.dump(A, open(os.path.join(out, "answers.json"), "w"), indent=1)
    lead.sort(key=lambda x: -x["rank"])
    json.dump(lead, open(os.path.join(out, "lead.json"), "w"), indent=1)
    raised = {p: sum(len(v.get("findings", [])) for v in a.get("sites", {}).values()) for p, a in R}
    kept = {p: sum(p in x["personas"] for x in lead) for p in raised}
    L = [
        "# Lead critic: one ranked list",
        "",
        "Personas: "
        + ", ".join("%s (%d raised, %d kept)" % (p, raised[p], kept[p]) for p in raised),
        "",
        "| # | rank | severity | site | kind | personas | finding |",
        "|---|---|---|---|---|---|---|",
    ]
    for i, x in enumerate(lead, 1):
        f = x["finding"]
        L.append(
            "| %d | %.1f | %s | %s | %s | %s%s | %s |"
            % (
                i,
                x["rank"],
                f["severity"],
                x["site"],
                _kind(f),
                ", ".join(x["personas"]),
                " (agreed)" if x["agreed"] else "",
                (f.get("note") or f.get("description", "")).replace("|", "/"),
            )
        )
    L += ["", "## Why each persona cares", ""]
    for i, x in enumerate(lead, 1):
        for p, w in x["why"].items():
            L.append("- #%d %s: %s" % (i, p, w))
    open(os.path.join(out, "lead.md"), "w").write("\n".join(L) + "\n")
    print(
        "%d findings raised, %d kept (%d agreed by 2+ personas) -> %s"
        % (
            sum(raised.values()),
            len(lead),
            sum(x["agreed"] for x in lead),
            os.path.join(out, "lead.md"),
        )
    )
    print("next: python3 %s ingest --out %s" % (os.path.join(HERE, "critic.py"), out))
    return lead


def calibrate(out, reference):
    """For each persona's RAW answers (not the merged list, so a persona that
    only adds noise shows up): precision and recall against ``reference``, the
    same test as ``critic.py ingest --reference``.  A persona under about 60 %%
    precision is narrowed or cut."""
    sys.path.insert(0, HERE)
    import geo  # noqa: E401
    import report as R
    import rounds

    data = R.load(os.path.join(out, "critic.json"))
    fr = geo.Frame(*data["airport"]["frame"])
    rows = []
    for f in sorted(glob.glob(os.path.join(out, "answers_*.json"))):
        if f.endswith("template.json"):
            continue
        ans = R.load(f)
        errs, _ = R.check_answers(ans, data)
        if errs:
            print("%s: %d schema errors, skipped" % (f, len(errs)))
            continue
        rep = R.ingest(out, data, ans, fr)
        r = rounds.reference_score(out, data, rep, os.path.abspath(reference), fr)
        rows.append(
            dict(
                persona=_pid(f),
                findings=r["findings_tested"],
                agree=r["findings_agree"],
                precision=r["precision"],
                recall=r["recall"],
            )
        )
    json.dump(rows, open(os.path.join(out, "calibration.json"), "w"), indent=1)
    for r in rows:
        print(
            "%-14s findings %3d  agree %3d  precision %s  recall %s"
            % (r["persona"], r["findings"], r["agree"], r["precision"], r["recall"])
        )
    return rows


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] == "list":
        for k, p in PERSONAS.items():
            print("%-14s %s" % (k, p["title"]))
    elif a[0] == "brief":
        for pid in ORDER if a[2:] == ["all"] else a[2:]:
            print(brief(a[1], pid))
    elif a[0] == "merge":
        merge(a[1], a[2:] or None)
    elif a[0] == "calibrate":
        if len(a) < 3:
            sys.exit("calibrate OUT REFERENCE.wed.xml")
        calibrate(a[1], a[2])
