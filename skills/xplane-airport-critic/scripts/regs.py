"""Regulation numbers the deterministic checks use (FAA for US airports,
ICAO Annex 14 elsewhere).  Values and citations mirror
``references/regulations.md``; items marked UNVERIFIED there are marked
here too.  Where apt.dat does not carry a design parameter (RDC, code
number, approach visibility) it is INFERRED and the finding says so.
"""

from __future__ import annotations

FT = 0.3048

PAVED_SLOPE_REF = (
    "FAA AC 150/5300-13B §5 aprons 0.5-1% / taxiways <=1.5%; ICAO Annex 14 §3.9, "
    "§3.13.4 [UNVERIFIED: from memory]"
)


def code_number(length_m: float) -> int:
    """ICAO aerodrome reference code number, approximated from runway length
    (the real one comes from the aeroplane reference field length)."""
    return 4 if length_m >= 1800 else 3 if length_m >= 1200 else 2 if length_m >= 800 else 1


def faa_group(width_m: float) -> str:
    """Inferred FAA RDC family from runway width: 'CD' (>=150 ft),
    'B2' (>=75 ft), 'B1' otherwise."""
    return "CD" if width_m >= 44.0 else "B2" if width_m >= 22.0 else "B1"


def runway_grade_limit(ap, rwy) -> dict:
    """Max longitudinal / transverse grade (fractions) + references."""
    if ap.is_faa:
        cd = faa_group(rwy.width_m) == "CD"
        return {
            "long": 0.015 if cd else 0.02,
            "trans": 0.015 if cd else 0.02,
            "ref_long": "FAA AC 150/5300-13B §3.? runway gradient (1.5% C/D/E, 2% A/B) "
            "[UNVERIFIED]",
            "ref_trans": "FAA AC 150/5300-13B transverse grade 1.0-1.5% C/D/E, 1.0-2.0% "
            "A/B [UNVERIFIED]",
        }
    cn = code_number(rwy.length_m)
    lon = {4: 0.0125, 3: 0.015}.get(cn, 0.02)
    return {
        "long": lon,
        "trans": 0.015 if rwy.width_m >= 30 else 0.02,
        "ref_long": f"ICAO Annex 14 §3.1.14 (code {cn}: {lon * 100:.2f}% max in any "
        "portion) [UNVERIFIED]",
        "ref_trans": "ICAO Annex 14 §3.1.18 (1.5% code letter C-F, 2% A/B) [UNVERIFIED]",
    }


#: design parameters the reviewer GIVES (``prepare --rdc``): runway name, either
#: end ("09", "09/27") or "*" -> FAA group ("B1", "B2", "CD") or ICAO code
#: number ("1".."4").  Without one the parameter is inferred and a hold-distance
#: finding is only a question (an inferred RDC gave false findings at holds
#: sitting on their painted bars, 2026-12-11).
DESIGN: dict = {}


def given_design(rwy) -> str | None:
    names = {rwy.name, *(e.name for e in getattr(rwy, "ends", []))}
    for k, v in DESIGN.items():
        if k == "*" or k in names or set(k.split("/")) & names:
            return str(v).upper()
    return None


def hold_distance_given(rwy) -> bool:
    return given_design(rwy) is not None


def hold_distance(ap, rwy) -> tuple[float, str]:
    """Minimum runway centreline -> runway holding position distance (m)."""
    given = given_design(rwy)
    if ap.is_faa:
        grp = given if given in ("B1", "B2", "CD") else faa_group(rwy.width_m)
        how = "given" if given in ("B1", "B2", "CD") else "inferred"
        ft = {"CD": 250.0, "B2": 200.0, "B1": 125.0}[grp]
        if grp == "CD":
            ft += max(0.0, ap.elev_ft) / 100.0  # note 8: +1 ft per 100 ft elevation
        return ft * FT, (
            f"FAA AC 150/5300-13B App G (RDC {how} {grp}"
            f"{' from width' if how == 'inferred' else ''}; "
            f"{ft:.0f} ft incl. elevation note 8)"
        )
    cn = int(given) if given in ("1", "2", "3", "4") else code_number(rwy.length_m)
    how = "given" if given in ("1", "2", "3", "4") else "inferred from length"
    if rwy.precision:
        m = 90.0 if cn >= 3 else 60.0
        kind = "CAT I"
    elif rwy.instrument:
        m = 75.0 if cn >= 3 else 40.0
        kind = "non-precision"
    else:
        m = {4: 75.0, 3: 55.0, 2: 40.0, 1: 30.0}[cn]
        kind = "non-instrument"
    return m, f"ICAO Annex 14 Table 3-2 ({kind}, code {cn} {how})"


def safety_areas(ap, rwy) -> dict:
    """RSA / OFA (FAA) or graded strip / strip (ICAO) half-widths and the
    length beyond each runway end, metres."""
    if ap.is_faa:
        grp = faa_group(rwy.width_m)
        rsa_w, rsa_l, ofa_w, ofa_l = {
            "CD": (500, 1000, 800, 1000),
            "B2": (150, 300, 500, 300),
            "B1": (120, 240, 250, 240),
        }[grp]
        return {
            "inner_hw": rsa_w * FT / 2,
            "inner_len": rsa_l * FT,
            "outer_hw": ofa_w * FT / 2,
            "outer_len": ofa_l * FT,
            "inner": "RSA",
            "outer": "ROFA",
            "ref": f"FAA AC 150/5300-13B App G (RDC inferred {grp}, visual/>=3/4 mi column)",
        }
    cn = code_number(rwy.length_m)
    graded = 75.0 if cn >= 3 else 40.0
    strip = (
        (140.0 if cn >= 3 else 70.0) if rwy.instrument else {4: 75.0, 3: 75.0, 2: 40.0, 1: 30.0}[cn]
    )
    return {
        "inner_hw": graded,
        "inner_len": 60.0 + (90.0 if (cn >= 3 or rwy.instrument) else 0.0),
        "outer_hw": strip,
        "outer_len": 60.0,
        "inner": "graded strip + RESA",
        "outer": "runway strip",
        "ref": f"ICAO Annex 14 §3.4-3.5 (code {cn} inferred; graded half-width {graded:.0f} m, "
        "RESA >= 90 m)",
    }


def sign_offset(ap, size: int, near_runway: bool) -> tuple[float, float, str] | None:
    """(min, max) distance pavement edge -> sign, metres."""
    if ap.is_faa:
        band = {1: (10, 20), 2: (20, 35), 3: (35, 60), 4: (50, 75), 5: (20, 35)}.get(size)
        if band is None:
            return None
        return band[0] * FT, band[1] * FT, f"FAA AC 150/5340-18H Table 1-1/2-1 (size {size})"
    if size in (4, 5):
        return None
    big = size >= 2
    if near_runway:
        lo, hi = (8.0, 15.0) if big else (3.0, 10.0)
    else:
        lo, hi = (11.0, 21.0) if big else (5.0, 11.0)
    return lo, hi, "ICAO Annex 14 Table 5-5 (code 3/4 for sign sizes 2-3, 1/2 for size 1)"


#: ICAO Annex 14 Table 3-1 col 13 (stand taxilane CL to object), metres
TAXILANE_OBJECT = {"A": 12.0, "B": 16.5, "C": 22.5, "D": 33.5, "E": 40.0, "F": 47.5}
HOLD_SIGN_REF = (
    "FAA AC 150/5340-18H §1.14.6 / §1.5 (left side, abeam the hold line); ICAO Annex 14 §5.4.2.9"
)
PAPI_REF = (
    "FAA AC 150/5340-30J §7.5.4 (left side; inboard unit >=50 ft from edge; D1 per TCH); "
    "ICAO Annex 14 §5.3.5.24-25 (inner unit 15 m from edge, 9 m spacing)"
)
MARKING_REF = "FAA AC 150/5340-1M Table 2-1; ICAO Annex 14 §5.2"
EDGE_LIGHT_REF = "FAA AC 150/5340-30J §2.3; ICAO Annex 14 §5.3.9.1"
WINDSOCK_REF = "ICAO Annex 14 §5.1.1 (at least one wind direction indicator); FAA AC 150/5345-27"
STAND_REF = "ICAO Annex 14 §3.13.7 (stand wingtip clearance 3/3/4.5/7.5 m by code letter)"
