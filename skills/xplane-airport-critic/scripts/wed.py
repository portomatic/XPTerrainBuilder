"""WED input: the painted lines and light strings of an ``earth.wed.xml``,
so a layout can be reviewed straight from the WED file, before it is ever
exported (proposal from XPAirportBuilder, 2026-12-11; recipe of its
``layout.apt_lines``).

The pack still supplies the apt.dat (runways, pavement, signs, stands) and
the DSFs.  Every 120 linear feature of the pack's airport is dropped, the
line and light codes are cut from its 110 pavement nodes, and every VISIBLE
``WED_AirportChain`` that carries paint or lights is written as a 120
feature instead: a 111 node every metre along the drawn bezier, the last
115.  Codes come from the WED marking names (``X (Black)`` = code + 50).
``WED_LinePlacement`` art, hatches and red lines have no apt.dat code the
reader knows and are left out.  A review copy only: WED's export stays the
real one.

``paint_points`` gives the same lines as points (lat, lon) for scoring a
review against a reference file (``critic.py ingest --reference``).
"""

from __future__ import annotations

import math
import os
import re
import xml.etree.ElementTree as ET

import numpy as np

LINE = {
    "Solid Yellow": 1,
    "Single Taxi Wide": 1,
    "Broken Yellow": 2,
    "Double Solid Yellow": 3,
    "Runway Hold": 4,
    "Double Hold Wide": 4,
    "Other Hold": 5,
    "Other Hold Wide": 5,
    "Taxi Hold Wide": 5,
    "ILS Hold": 6,
    "Ils Hold Wide": 6,
    "ILS Critical Centerline": 7,
    "Wide Broken Single Yellow": 8,
    "Wide Broken Double Yellow": 9,
    "Solid White (Roadway)": 20,
    "Road Edge Wide": 20,
    "Road Edge": 20,
    "Chequered White": 21,
    "Broken White (Roadway)": 22,
    "Road Dash Wide": 22,
    "Road Dash": 22,
}
LIGHT = {
    "Taxiway Centerline Lights (Green)": 101,
    "Taxiway Edge Lights (Blue)": 102,
    "Hold Short Lights (Amber)": 103,
    "Hold Short Flashing Lights (Amber)": 104,
    "Hold Short Centerline Lights (Amber/Green)": 105,
    "Boundary Edge Lights (Red)": 106,
}
M_PER_DEG = 111_320.0


def codes(marks: list[str]) -> tuple[int, int]:
    """``(line, light)`` apt.dat codes of a node's WED marking names (0 = none)."""
    ln = lt = 0
    for m in marks:
        m = re.sub(r"^(Line|Light)\s+", "", m.strip())
        if m in LIGHT:
            lt = LIGHT[m]
            continue
        black = m.endswith(" (Black)")
        b = m[: -len(" (Black)")] if black else m
        if b in LINE:
            ln = LINE[b] + (50 if black and LINE[b] < 20 else 0)
    return ln, lt


class Chain:
    def __init__(self, oid, name, closed, nodes, airport):
        self.id, self.name, self.closed, self.nodes, self.airport = (
            oid,
            name,
            closed,
            nodes,
            airport,
        )

    def nseg(self) -> int:
        return len(self.nodes) if self.closed else len(self.nodes) - 1

    def dense(self, step: float = 1.0):
        """``(lat, lon)`` points about ``step`` m apart along the drawn curve and
        the index of the segment each lies on (whose first node's codes style it)."""
        P, K = [], []
        lat0 = self.nodes[0]["p"][0]
        kx = M_PER_DEG * math.cos(math.radians(lat0))
        for k in range(self.nseg()):
            a, b = self.nodes[k], self.nodes[(k + 1) % len(self.nodes)]
            q = (
                [a["p"]]
                + ([a["hi"]] if a["hi"] else [])
                + ([b["lo"]] if b["lo"] else [])
                + [b["p"]]
            )
            q = np.array(q)
            L = sum(
                math.hypot((q[i + 1][0] - q[i][0]) * M_PER_DEG, (q[i + 1][1] - q[i][1]) * kx)
                for i in range(len(q) - 1)
            )
            m = max(2, int(L / step) + 1)
            d = len(q) - 1
            for t in np.linspace(0, 1, m)[(0 if k == 0 else 1) :]:
                w = np.array([math.comb(d, i) * (1 - t) ** (d - i) * t**i for i in range(d + 1)])
                P.append(w @ q)
                K.append(k)
        return np.array(P).reshape(-1, 2), np.array(K, int)


def _hidden(objs, i) -> bool:
    while i in objs:
        h = objs[i].find("hierarchy")
        if h is not None and h.get("hidden") == "1":
            return True
        i = objs[i].get("parent_id")
    return False


def _airport_of(objs, i):
    """``(icao, name)`` of the WED_Airport above object ``i`` (None if none)."""
    while i in objs:
        o = objs[i]
        if o.get("class") == "WED_Airport":
            icao = ""
            for el in o:
                for k, v in el.attrib.items():
                    if k.lower() == "icao":
                        icao = v
            h = o.find("hierarchy")
            return (icao.upper(), h.get("name", "") if h is not None else "")
        i = o.get("parent_id")
    return None


def load(path: str, icao: str | None = None) -> list[Chain]:
    """Visible WED_AirportChains of ``path`` (of airport ``icao`` when the file
    holds several and one of them matches)."""
    root = ET.parse(path).getroot()
    objs = {o.get("id"): o for o in root.iter("object")}
    chains = []
    for i, o in objs.items():
        if o.get("class") != "WED_AirportChain" or _hidden(objs, i):
            continue
        kids = [c.get("id") for c in o.findall("children/child") if c.get("id") in objs]
        nodes = []
        for nid in kids:
            p = objs[nid].find("point")
            if p is None:
                continue
            g = lambda k, p=p: float(p.get(k) or 0.0)  # noqa: E731
            la, lo = g("latitude"), g("longitude")
            lo_h = (la + g("ctrl_latitude_lo"), lo + g("ctrl_longitude_lo"))
            hi_h = (la + g("ctrl_latitude_hi"), lo + g("ctrl_longitude_hi"))
            has_lo = bool(g("ctrl_latitude_lo") or g("ctrl_longitude_lo"))
            has_hi = bool(g("ctrl_latitude_hi") or g("ctrl_longitude_hi"))
            marks = [m.get("value", "") for m in objs[nid].iter("marking")]
            nodes.append(
                {
                    "p": (la, lo),
                    "lo": lo_h if has_lo else None,
                    "hi": hi_h if has_hi else None,
                    "codes": codes(marks),
                }
            )
        if len(nodes) < 2:
            continue
        ac = o.find("airport_chain")
        h = o.find("hierarchy")
        chains.append(
            Chain(
                i,
                (h.get("name") if h is not None else "") or "line",
                ac is not None and ac.get("closed") == "1",
                nodes,
                _airport_of(objs, i),
            )
        )
    if icao:
        mine = [c for c in chains if c.airport and c.airport[0] == icao.upper()]
        if mine:
            return mine
    return chains


def painted(chains: list[Chain]) -> list[Chain]:
    return [c for c in chains if any(a or b for a, b in (n["codes"] for n in c.nodes))]


def feature_rows(chains: list[Chain], step: float = 1.0) -> list[str]:
    """apt.dat 120 features of the painted / lit chains."""
    rows = []
    for c in painted(chains):
        P, K = c.dense(step)
        rows.append(f"120 {c.name}")
        for j, (p, k) in enumerate(zip(P, K, strict=False)):
            last = j == len(P) - 1
            ln, lt = c.nodes[min(int(k), len(c.nodes) - 1)]["codes"]
            tail = "" if last else (f" {ln}" if ln else "") + (f" {lt}" if lt else "")
            rows.append(f"{115 if last else 111} {p[0]:.9f} {p[1]:.9f}{tail}")
    return rows


def apt_with_wed_lines(apt_path: str, wed_path: str, icao: str | None, out_dir: str) -> str:
    """Write ``out_dir/Earth nav data/apt.dat``: the pack's apt.dat with the
    WED file's lines in place of its own.  Returns the path."""
    chains = load(wed_path, icao)
    rows = feature_rows(chains)
    src = open(apt_path, encoding="utf-8", errors="replace").read().splitlines()
    keep, blk, cur, placed = [], None, None, False
    want = icao.upper() if icao else None
    mine = want is None

    def put():
        nonlocal placed
        if mine and not placed:
            keep.extend(rows)
            placed = True

    for s in src:
        t = s.split()
        code = t[0] if t else ""
        if code in ("1", "16", "17"):  # a new airport: flush rows into the previous one
            if cur is not None:
                put()
            cur = t[4].upper() if len(t) > 4 else ""
            mine = want is None or cur == want
            if not mine:
                placed = placed  # rows go to the wanted airport only
        if code == "99":
            put()
        if code in ("110", "120", "130"):
            blk = code
        elif code not in ("111", "112", "113", "114", "115", "116"):
            blk = None
        if mine and blk == "120":
            continue
        if mine and blk == "110" and code in ("111", "113", "115"):
            s = " ".join(t[:3])
        elif mine and blk == "110" and code in ("112", "114", "116"):
            s = " ".join(t[:5])
        keep.append(s)
    if not placed:
        keep.extend(rows)
    d = os.path.join(out_dir, "Earth nav data")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "apt.dat")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(keep) + "\n")
    return path


def paint_points(wed_path: str, icao: str | None = None, step: float = 0.25) -> np.ndarray:
    """``(n, 2)`` lat/lon samples, ``step`` m apart, of every painted line
    (line code, not lights only) of a WED file."""
    out = []
    for c in load(wed_path, icao):
        if not any(n["codes"][0] for n in c.nodes):
            continue
        P, K = c.dense(step)
        has = np.array([bool(c.nodes[min(int(k), len(c.nodes) - 1)]["codes"][0]) for k in K])
        out.append(P[has])
    return np.vstack(out) if out else np.zeros((0, 2))
