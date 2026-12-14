"""Comparing reviews: two reviewers agreeing, and a review scored against a
reference layout (proposal from XPAirportBuilder, 2026-12-11; recipes of its
``layout.taxi_critic agree`` and ``ingest --gen --hand``).

One reviewer pass is noisy: an unchanged layout went from 19/30 to 33/40
sites plausible between two passes, and about half the findings repeat.  So
rounds are compared on FIXED sites (``prepare --sites EARLIER/sites.json``)
with two reviewers, counting only the findings they share (``agree``).

``reference_score`` judges the CRITIC, not the layout: against a file
accepted as right (an owner's hand edit), the share of findings that sit
where the reviewed layout and the reference differ (precision) and the share
of differing sites that got a finding (recall).  This is how a change to the
critic, its rubric or a persona is judged.
"""

from __future__ import annotations

import json
import os

import findings as F
import numpy as np
import views

#: boxes touch when each is grown by this share of the site's plan width
#: (40/1000, about 7 m on a 180 m view, as the taxi critic)
TOUCH_SHARE = 0.04
#: reference test: a finding agrees when, inside its box grown by PAD_M, the
#: two layouts differ by more than AGREE_M of paint farther than THR_M apart;
#: a site differs when the layouts differ by more than SITE_M inside it
THR_M, PAD_M, AGREE_M, SITE_M = 1.0, 3.0, 3.0, 10.0
SAMPLE_M = 0.25


def _views(data: dict) -> dict:
    return {v["name"]: v for s in data["sites"] for v in s["views"]}


def _extent(f, vmeta, img_dir):
    v = vmeta.get(f.get("view"))
    if v is None or not isinstance(f.get("box"), list) or len(f["box"]) != 4:
        return None
    try:
        return views.box_extent_en(v, f["box"], img_dir)
    except (OSError, KeyError, ValueError):
        return None


def _touch(a, b, pad) -> bool:
    return (
        a[0] - pad < b[2] + pad
        and b[0] - pad < a[2] + pad
        and a[1] - pad < b[3] + pad
        and b[1] - pad < a[3] + pad
    )


def same_spot(f, g, site, vmeta, img_dir) -> bool:
    """Same category, boxes that touch on the ground (or on the same view
    when either box shows no ground)."""
    if f.get("category") != g.get("category"):
        return False
    a, b = _extent(f, vmeta, img_dir), _extent(g, vmeta, img_dir)
    if a is not None and b is not None:
        return _touch(a, b, TOUCH_SHARE * 2 * site["radius"])
    if f.get("view") != g.get("view"):
        return False
    return _touch(f["box"], g["box"], TOUCH_SHARE * 1000)


def agree(out_dir: str, files: list[str]) -> dict:
    """``OUT/answers.json`` from two or more reviewers' answer files.  A finding
    counts only when another reviewer reports the same category at a touching
    box; the kept one is the first reviewer's, at the lower severity of the
    pair and their mean confidence.  A site is plausible when no finding is
    agreed.  Measured-finding verdicts: the majority, 'unsure' on a tie."""
    with open(os.path.join(out_dir, "critic.json"), encoding="utf-8") as fh:
        data = json.load(fh)
    import report

    R = []
    for p in files:
        with open(p, encoding="utf-8") as fh:
            a = json.load(fh)
        errs, warns = report.check_answers(a, data)  # repairs categories in place
        for w in warns:
            print(f"WARNING {os.path.basename(p)}: {w}")
        if errs:
            raise SystemExit(f"{p} does not match the template:\n  " + "\n  ".join(errs))
        R.append(a)
    vmeta, img = _views(data), os.path.join(out_dir, "img")
    rank = {s: i for i, s in enumerate(F.SEVERITIES)}
    sites = {}
    for s in data["sites"]:
        name = s["name"]
        mine = (R[0].get("sites") or {}).get(name) or {}
        keep = []
        for f in mine.get("findings") or []:
            m = [
                g
                for r in R[1:]
                for g in ((r.get("sites") or {}).get(name) or {}).get("findings") or []
                if same_spot(f, g, s, vmeta, img)
            ]
            if not m:
                continue
            g = m[0]
            keep.append(
                dict(
                    f,
                    severity=F.SEVERITIES[
                        min(rank.get(f.get("severity"), 0), rank.get(g.get("severity"), 0))
                    ],
                    confidence=round(
                        (float(f.get("confidence", 0.7)) + float(g.get("confidence", 0.7))) / 2, 2
                    ),
                )
            )
        summ = " | ".join(
            ((r.get("sites") or {}).get(name) or {}).get("summary", "") for r in R
        ).strip(" |")
        sites[name] = {"plausible": not keep, "summary": summ, "findings": keep}
    votes: dict = {}
    for r in R:
        for k, v in (r.get("verdicts") or {}).items():
            votes.setdefault(k, []).append(v)
    verdicts = {}
    for k, v in votes.items():
        top = max(set(v), key=v.count)
        verdicts[k] = top if v.count(top) * 2 > len(v) else "unsure"
    ans = {
        "airport_summary": " | ".join(
            r.get("airport_summary", "") for r in R if r.get("airport_summary")
        ),
        "sites": sites,
        "verdicts": verdicts,
        "reviewers": files,
    }
    views.dump(os.path.join(out_dir, "answers.json"), ans)
    raised = [
        sum(len((v or {}).get("findings") or []) for v in (r.get("sites") or {}).values())
        for r in R
    ]
    kept = sum(len(v["findings"]) for v in sites.values())
    print(
        f"agreed {kept} of {raised} findings; "
        f"{sum(v['plausible'] for v in sites.values())}/{len(sites)} sites plausible"
    )
    return ans


# --- scoring against a reference layout ----------------------------------


def _near(A: np.ndarray, B: np.ndarray, thr: float) -> np.ndarray:
    """For each point of A: is some point of B within ``thr``?"""
    out = np.zeros(len(A), bool)
    if not len(A) or not len(B):
        return out
    for k in range(0, len(A), 2048):
        a = A[k : k + 2048]
        lo, hi = a.min(0) - thr, a.max(0) + thr
        b = B[((B >= lo) & (B <= hi)).all(1)]
        if not len(b):
            continue
        for j in range(0, len(b), 4096):
            d2 = ((a[:, None, :] - b[None, j : j + 4096, :]) ** 2).sum(-1)
            out[k : k + len(a)] |= (d2 <= thr * thr).any(1)
    return out


def _inbox(P, box):
    e0, n0, e1, n1 = box
    return P[(P[:, 0] >= e0) & (P[:, 0] <= e1) & (P[:, 1] >= n0) & (P[:, 1] <= n1)]


def layout_diff(G, H, box, thr=THR_M) -> tuple[float, float]:
    """Metres of reviewed paint farther than ``thr`` from the reference, and of
    reference paint farther than ``thr`` from the reviewed one, inside ``box``."""
    pad = (box[0] - thr, box[1] - thr, box[2] + thr, box[3] + thr)
    g, h = _inbox(G, box), _inbox(H, box)
    if not len(g) and not len(h):
        return 0.0, 0.0
    extra = float((~_near(g, _inbox(H, pad), thr)).sum()) * SAMPLE_M
    missing = float((~_near(h, _inbox(G, pad), thr)).sum()) * SAMPLE_M
    return extra, missing


def reference_score(out_dir: str, data: dict, rep: dict, reference: str, frame) -> dict:
    """Precision and recall of the review's findings against ``reference`` (a
    WED file accepted as right).  The reviewed layout is ``prepare --wed``'s."""
    import wed

    gen = data.get("wed")
    if not gen:
        raise SystemExit(
            "ingest --reference needs a review prepared with --wed (the layout reviewed)"
        )
    icao = data["airport"]["icao"]
    G = wed.paint_points(gen, icao, SAMPLE_M)
    H = wed.paint_points(reference, icao, SAMPLE_M)
    G = frame.en(G[:, 0], G[:, 1]).reshape(-1, 2)
    H = frame.en(H[:, 0], H[:, 1]).reshape(-1, 2)
    vmeta, img = _views(data), os.path.join(out_dir, "img")
    per_finding, hit, n = [], 0, 0
    for f in rep["findings"]:
        if f["source"] != "visual":
            continue
        ext = _extent(f, vmeta, img)
        if ext is None:
            continue
        box = (ext[0] - PAD_M, ext[1] - PAD_M, ext[2] + PAD_M, ext[3] + PAD_M)
        x, m = layout_diff(G, H, box)
        ok = x + m > AGREE_M
        f["reference"] = {"extra_m": round(x, 1), "missing_m": round(m, 1), "agrees": ok}
        n += 1
        hit += ok
        per_finding.append(f["id"])
    differing = []
    for s in data["sites"]:
        c = np.array([s["e"], s["n"]])
        r = s["radius"]
        x, m = layout_diff(G, H, (c[0] - r, c[1] - r, c[0] + r, c[1] + r))
        if x + m > SITE_M:
            flagged = any(
                f.get("site") == s["name"] and f["source"] == "visual" for f in rep["findings"]
            )
            differing.append(
                {
                    "site": s["name"],
                    "extra_m": round(x, 1),
                    "missing_m": round(m, 1),
                    "flagged": flagged,
                }
            )
    res = {
        "reference": reference,
        "findings_tested": n,
        "findings_agree": hit,
        "precision": round(hit / n, 3) if n else None,
        "sites_differing": len(differing),
        "sites_differing_flagged": sum(d["flagged"] for d in differing),
        "recall": round(sum(d["flagged"] for d in differing) / len(differing), 3)
        if differing
        else None,
        "per_site": differing,
        "rule": f"a finding agrees when the layouts differ by > {AGREE_M} m of paint "
        f"(> {THR_M} m apart) inside its box + {PAD_M} m; a site differs at > {SITE_M} m",
    }
    return res
