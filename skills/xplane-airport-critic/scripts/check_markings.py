"""Painted markings, signs and lights from apt.dat, against FAA / ICAO
numbers: hold-line distances, hold signs, sign offsets, PAPI siting,
runway lighting flags, taxiway centreline continuity, windsock."""

from __future__ import annotations

import aptdat
import geo
import numpy as np
import regs
from findings import finding


def run(sc) -> list:
    out = []
    out += holds(sc)
    out += signs(sc)
    out += papi(sc)
    out += runway_lighting(sc)
    out += centreline_ends(sc)
    out += windsock(sc)
    return out


def _features_with(sc, codes) -> list:
    """``[(feature_name, (k,2) points of the coded segments)]`` per apt.dat feature."""
    A, B, LN, _LT, FI = sc.segs
    base = np.array([aptdat.base_line(c) for c in LN]) if len(LN) else LN
    out = []
    for fi in np.unique(FI[np.isin(base, codes)]) if len(FI) else []:
        m = (FI == fi) & np.isin(base, codes)
        pts = np.vstack([A[m], B[m]])
        feats = sc.ap.lines + sc.ap.pavements
        out.append((feats[fi].name, pts, A[m], B[m]))
    return out


def _dsf_lines(sc, keys) -> list:
    """DSF ``.lin`` lines whose library name says they are hold lines
    (``lib/airport/lines/<code>_<name>.lin``), as ``_features_with`` rows."""
    out = []
    for name, line in sc.dsf_lines:
        low = "/" + name.lower().rsplit("/", 1)[-1]
        if (
            low.endswith(".lin")
            and any(k in "/" + name.lower() or k in low for k in keys)
            and len(line) >= 2
        ):
            out.append((name.rsplit("/", 1)[-1], line, line[:-1], line[1:]))
    return out


def _centreline_dist(g, p):
    d, t = geo.seg_dist(p, g["a"][None], g["b"][None])
    return float(d[0, 0]), float(t[0, 0])


def holds(sc) -> list:
    out = []
    if not sc.runways:
        return out
    hold_feats = _features_with(sc, [4]) + _dsf_lines(
        sc, ("runway_hold", "double_hold", "rwy_hold", "/4_", "/54_")
    )
    ils_feats = _features_with(sc, [6]) + _dsf_lines(sc, ("ils_hold", "/6_", "/56_"))
    red = [s for s in sc.ap.signs if "{@R}" in s.text]
    red_pts = np.array([sc.frame.en(s.lat, s.lon) for s in red]).reshape(-1, 2)
    any_signs = bool(sc.ap.signs)
    for kind, feats in (("runway", hold_feats), ("ILS", ils_feats)):
        for name, pts, A, B in feats:
            mid = pts.mean(0)
            best = min(((_centreline_dist(g, mid), g) for g in sc.runways), key=lambda x: x[0][0])
            (d, t), g = best
            r = g["rwy"]
            need, ref = regs.hold_distance(sc.ap, r)
            label = f"{kind} hold line{' ' + name if name else ''}"
            if d > 400:
                out.append(
                    finding(
                        sc,
                        "markings",
                        "hold_line_far_from_runway",
                        "minor",
                        mid[0],
                        mid[1],
                        f"{label} is {d:.0f} m from the nearest runway ({r.name}); a runway "
                        "holding position marking (line type 4/6) belongs at a runway entrance",
                        "FAA AC 150/5340-1M §3.3; apt.dat line codes",
                        d,
                    )
                )
                continue
            if d < need - 1.5 and 0.0 < t < 1.0:
                given = regs.hold_distance_given(r)
                # graded only with the runway's real design parameters; inferred
                # ones make it a question for the reviewer (a hold on its painted
                # bar is right whatever the inferred RDC says)
                sev = ("critical" if d < 0.6 * need else "major") if given else "minor"
                out.append(
                    finding(
                        sc,
                        "markings",
                        "hold_line_too_close",
                        sev,
                        mid[0],
                        mid[1],
                        f"{label} is {d:.1f} m from runway {r.name} centreline; minimum "
                        f"{need:.1f} m"
                        + (
                            ""
                            if given
                            else " for the INFERRED design group: a question, not a grade "
                            "(confirm only if the photo's hold bar is farther out; pass "
                            "--rdc to grade it)"
                        ),
                        ref,
                        d,
                        need,
                        confidence=1.0 if given else 0.4,
                        runway=r.name,
                    )
                )
            if kind == "runway" and any_signs:
                ends = np.vstack([A, B])
                near = (
                    np.min(np.linalg.norm(red_pts[:, None] - ends[None], axis=2), axis=1)
                    if len(red_pts)
                    else np.zeros(0)
                )
                if not len(near) or near.min() > 30.0:
                    out.append(
                        finding(
                            sc,
                            "markings",
                            "hold_line_without_hold_sign",
                            "major",
                            mid[0],
                            mid[1],
                            f"{label} at runway {r.name} has no red mandatory sign ({{@R}}) "
                            "within 30 m",
                            regs.HOLD_SIGN_REF,
                            runway=r.name,
                        )
                    )
            if not sc.on_pavement(mid[None])[0]:
                out.append(
                    finding(
                        sc,
                        "markings",
                        "hold_line_off_pavement",
                        "minor",
                        mid[0],
                        mid[1],
                        f"{label} midpoint is not on a paved surface",
                        "Plausibility",
                    )
                )
    dsf_marks = any(
        n.lower().endswith((".lin", ".pol")) for n, _ in sc.dsf_lines + sc.drapes
    ) or any(o.kind == "ground" for o in sc.objects)
    dsf_signs = any("sign" in o.name.lower() for o in sc.objects)
    if sc.runways and not hold_feats and sc.ap.pavements and dsf_marks:
        sc.notes.append(
            "no apt.dat runway hold lines: markings are drawn in the DSF (.lin/.pol or "
            "ground objects) — judge them in the plan views"
        )
    elif sc.runways and not hold_feats and sc.ap.pavements:
        c = sc.runways[0]["mid"]
        out.append(
            finding(
                sc,
                "markings",
                "no_runway_hold_lines",
                "major",
                c[0],
                c[1],
                "The airport has taxiway pavement but no runway holding position marking "
                "(apt.dat line type 4)",
                "FAA AC 150/5340-1M §3.3; ICAO Annex 14 §5.2.10",
            )
        )
    if sc.ap.pavements and not sc.ap.signs and sc.runways and dsf_signs:
        sc.notes.append(
            "no apt.dat signs (row 20): signs are DSF objects — judge them in the views"
        )
    elif sc.ap.pavements and not sc.ap.signs and sc.runways:
        c = sc.runways[0]["mid"]
        out.append(
            finding(
                sc,
                "markings",
                "no_taxi_signs",
                "major",
                c[0],
                c[1],
                "No taxiway signs (apt.dat row 20) at an airport with taxiways",
                "FAA AC 150/5340-18H §1; ICAO Annex 14 §5.4",
            )
        )
    return out


def _edge_distance(sc, p):
    """Distance from point ``p`` to the nearest paved edge, and whether that
    edge belongs to a runway."""
    best, rw = 1e9, False
    for rings in sc.pavement:
        for r in rings:
            best = min(best, float(geo.dist_to_polyline(p[None], r, closed=True)[0]))
    for g in sc.runways:
        d = float(geo.dist_to_polyline(p[None], g["rect"], closed=True)[0])
        if d < best:
            best, rw = d, True
    return best, rw


def signs(sc) -> list:
    out = []
    for s in sc.ap.signs:
        p = sc.frame.en(s.lat, s.lon)
        size = aptdat.sign_size(s)
        d, near_rw = _edge_distance(sc, p)
        inside = sc.on_pavement(p[None])[0]
        rwy_inside = any(geo.point_in_poly(p, g["rect"])[0] for g in sc.runways)
        if rwy_inside:
            out.append(
                finding(
                    sc,
                    "markings",
                    "sign_on_runway",
                    "critical",
                    p[0],
                    p[1],
                    f"Sign '{s.text}' stands on a runway",
                    "FAA AC 150/5340-18H §1.14; Annex 14 §5.4",
                )
            )
            continue
        if inside and d > 1.0:
            out.append(
                finding(
                    sc,
                    "markings",
                    "sign_on_pavement",
                    "major",
                    p[0],
                    p[1],
                    f"Sign '{s.text}' (size {size}) stands {d:.1f} m inside a paved area",
                    "FAA AC 150/5340-18H Table 1-1 (signs sit off the usable pavement)",
                    d,
                )
            )
            continue
        band = regs.sign_offset(sc.ap, size, near_rw)
        if band is None or d > 500:
            continue
        lo, hi, ref = band
        if d < lo - 1.5:
            sev = "major" if d < 2.0 else "minor"
            out.append(
                finding(
                    sc,
                    "markings",
                    "sign_too_close_to_pavement",
                    sev,
                    p[0],
                    p[1],
                    f"Sign '{s.text}' (size {size}) is {d:.1f} m from the "
                    f"{'runway' if near_rw else 'pavement'} edge; {lo:.1f}-{hi:.1f} m expected",
                    ref,
                    d,
                    lo,
                )
            )
        elif d > hi + 15.0:
            out.append(
                finding(
                    sc,
                    "markings",
                    "sign_far_from_pavement",
                    "minor",
                    p[0],
                    p[1],
                    f"Sign '{s.text}' (size {size}) is {d:.0f} m from the nearest pavement edge; "
                    f"{lo:.1f}-{hi:.1f} m expected",
                    ref,
                    d,
                    hi,
                )
            )
    return out


def papi(sc) -> list:
    out = []
    for lo in sc.ap.light_objects:
        try:
            typ = int(lo.fields[0])
        except (ValueError, IndexError):
            continue
        if typ not in (1, 2, 3, 5, 7, 8):
            continue
        p = sc.frame.en(lo.lat, lo.lon)
        best = None
        for g in sc.runways:
            for i in (0, 1):
                axis = g["axis"] if i == 0 else -g["axis"]
                thr = g["thr"][i]
                rel = p - thr
                along = float(rel @ axis)
                lateral = float(
                    rel @ np.array([axis[1], -axis[0]])
                )  # + = right of landing direction
                if -300 < along < 1500 and abs(lateral) < 250:
                    score = abs(lateral) + 0.1 * abs(along)
                    if best is None or score < best[0]:
                        best = (score, g, i, along, lateral)
        name = aptdat.LIGHT_OBJECT_NAMES.get(typ, str(typ))
        if best is None:
            out.append(
                finding(
                    sc,
                    "markings",
                    "approach_light_orphan",
                    "major",
                    p[0],
                    p[1],
                    f"{name} is not beside any runway threshold",
                    regs.PAPI_REF,
                )
            )
            continue
        _s, g, i, along, lateral = best
        r = g["rwy"]
        end = r.ends[i].name
        edge = abs(lateral) - r.width_m / 2
        side = "right" if lateral > 0 else "left"
        if typ in (2, 7) and side == "right" or typ in (3, 8) and side == "left":
            out.append(
                finding(
                    sc,
                    "markings",
                    "papi_wrong_side",
                    "major",
                    p[0],
                    p[1],
                    f"{name} for runway {end} is placed on the {side} side",
                    regs.PAPI_REF,
                )
            )
        if typ in (2, 3, 7, 8):
            if edge < 10.0:
                out.append(
                    finding(
                        sc,
                        "markings",
                        "papi_too_close_to_runway",
                        "major",
                        p[0],
                        p[1],
                        f"{name} for runway {end}: array centre {edge:.1f} m from the runway edge "
                        "(inboard unit >= 15 m; centre ~27-30 m)",
                        regs.PAPI_REF,
                        edge,
                        15.0,
                    )
                )
            elif edge > 70.0:
                out.append(
                    finding(
                        sc,
                        "markings",
                        "papi_far_from_runway",
                        "minor",
                        p[0],
                        p[1],
                        f"{name} for runway {end}: {edge:.0f} m from the runway edge",
                        regs.PAPI_REF,
                        edge,
                        70.0,
                    )
                )
            if along < 60.0 or along > 650.0:
                out.append(
                    finding(
                        sc,
                        "markings",
                        "papi_distance_from_threshold",
                        "major" if along < 0 else "minor",
                        p[0],
                        p[1],
                        f"{name} for runway {end} sits {along:.0f} m past the landing "
                        "threshold (typically 250-450 m: D1 = TCH x cot(angle))",
                        regs.PAPI_REF,
                        along,
                    )
                )
        try:
            gs = float(lo.fields[2])
        except (ValueError, IndexError):
            gs = 0.0
        if gs and not 2.5 <= gs <= 3.75:
            out.append(
                finding(
                    sc,
                    "markings",
                    "papi_angle",
                    "minor",
                    p[0],
                    p[1],
                    f"{name} for runway {end} set to {gs:.2f} deg (standard 3.00)",
                    regs.PAPI_REF,
                    gs,
                    3.0,
                )
            )
    return out


def runway_lighting(sc) -> list:
    out = []
    for g in sc.runways:
        r = g["rwy"]
        if r.instrument and r.edge_lights == 0:
            out.append(
                finding(
                    sc,
                    "markings",
                    "instrument_runway_unlit",
                    "major",
                    *g["mid"],
                    f"Runway {r.name} has instrument markings but no edge lights",
                    regs.EDGE_LIGHT_REF,
                )
            )
        for i, end in enumerate(r.ends):
            if end.markings in (3, 5, 7) and end.approach_lights == 0:
                p = g["a"] if i == 0 else g["b"]
                out.append(
                    finding(
                        sc,
                        "markings",
                        "precision_runway_no_approach_lights",
                        "minor",
                        p[0],
                        p[1],
                        f"Runway {end.name}: precision markings but no approach lighting system",
                        "FAA AC 150/5340-30J §5 (ALS for precision approaches); Annex 14 §5.3.4.10",
                    )
                )
    return out


def centreline_ends(sc) -> list:
    """Taxiway centrelines (line type 1) that stop in the open: not at
    another centreline, a runway, a stand or the pavement edge."""
    out = []
    A, B, LN, _LT, FI = sc.segs
    if not len(LN):
        return out
    base = np.array([aptdat.base_line(c) for c in LN])
    cl = base == 1
    if not cl.any():
        return out
    CA, CB, CF = A[cl], B[cl], FI[cl]
    stands = np.array([sc.frame.en(s.lat, s.lon) for s in sc.ap.stands]).reshape(-1, 2)
    for fi in np.unique(CF):
        m = CF == fi
        a, b = CA[m], CB[m]
        starts = {tuple(np.round(x, 2)) for x in a}
        stops = {tuple(np.round(x, 2)) for x in b}
        fe = [np.array(x) for x in (starts - stops) | (stops - starts)]
        for e in fe:
            own = m & (
                (np.linalg.norm(CA - e, axis=1) < 0.05) | (np.linalg.norm(CB - e, axis=1) < 0.05)
            )
            d = geo.seg_dist(e, CA[~own], CB[~own])[0].min() if (~own).any() else 1e9
            if d < 8.0:
                continue
            if any(
                geo.dist_to_polyline(e[None], g["rect"], closed=True)[0] < 15
                or geo.point_in_poly(e, g["rect"])[0]
                for g in sc.runways
            ):
                continue
            if len(stands) and np.min(np.linalg.norm(stands - e, axis=1)) < 40:
                continue
            out.append(
                finding(
                    sc,
                    "markings",
                    "taxiway_centreline_dead_end",
                    "minor",
                    e[0],
                    e[1],
                    f"Taxiway centreline ends {d:.0f} m from any other centreline, runway or stand",
                    "FAA AC 150/5340-1M §4.2 (continuous centreline guidance)",
                    d,
                    8.0,
                )
            )
    return out


def windsock(sc) -> list:
    if sc.ap.windsocks or not sc.runways:
        return []
    c = sc.runways[0]["mid"]
    return [
        finding(
            sc,
            "markings",
            "no_windsock",
            "minor",
            c[0],
            c[1],
            "No wind direction indicator (apt.dat row 19)",
            regs.WINDSOCK_REF,
        )
    ]
