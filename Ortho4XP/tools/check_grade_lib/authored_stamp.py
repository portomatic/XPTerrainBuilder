"""RULE H: THE PACK'S AUTHORED GROUND IS COUNTED APART (hybrid spec
msfs-authored-ground-hybrid-spec-20261216 §3.3, owner yes 2026-12-16T23:21Z).

A census row is stamped :data:`AUTHORED_OUT_OF_SCOPE` when every vertex it
names is one of the pack's kept authored hard pins (sidecar
``authored_pins``, ``[lat, lon, order, cut]``), or when it joins such a pin
to a vertex (an edge step: a point on an edge) inside the SAME feature's
falloff band, which holds its core (sidecar
``authored_falloff``, ``{order: [[lat, lon], ...]}``).  A row with a runway
on either side is never stamped (CIFP wins; a runway vertex takes no
authored row).  Stamped rows stay in their family and leave the acceptance
count; :func:`notes_table` is the "pack grade notes" table.  The join is by
the emitted node identity projected through the census's own ``ll_to_m``,
as ``stamp_relaxed_rows``.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Tuple

AUTHORED_OUT_OF_SCOPE = "authored_pack_ground"
_RUNWAY_ROLES = frozenset({"runway", "runway_crossing"})


def _key(x: float, y: float) -> Tuple[int, int]:
    return (int(round(x * 1000.0)), int(round(y * 1000.0)))


def _runway_row(v: Any) -> bool:
    roles = {getattr(v, "role_a", None), getattr(v, "role_b", None)}
    for k in ("way_a", "way_b", "way_v", "way_e"):
        roles.add(getattr(getattr(v, k, None), "role", None))
    return bool(roles & _RUNWAY_ROLES)


def stamp_authored(rows: List[Any], pins_ll: list, falloff_ll: Dict[str, list],
                   ll_to_m: Callable) -> Dict[Tuple[int, bool], List[float]]:
    """Stamp Rule H's rows (module doc); ``{(order, cut): [count, worst
    excess %]}`` of the rows stamped."""
    from shapely.geometry import Point, Polygon
    pins: Dict[Tuple[int, int], Tuple[int, bool]] = {}
    for rec in pins_ll or ():
        try:
            pins[_key(*ll_to_m(float(rec[0]), float(rec[1])))] = (int(rec[2]), bool(rec[3]))
        except (TypeError, ValueError, IndexError):
            continue
    if not pins:
        return {}
    bands = {}
    for k, ring in (falloff_ll or {}).items():
        pts = [ll_to_m(float(a), float(b)) for a, b in ring]
        if len(pts) >= 3:
            bands[int(k)] = Polygon(pts).buffer(0.0)
    out: Dict[Tuple[int, bool], List[float]] = {}
    for v in rows:
        if getattr(v, "out_of_scope", None) is not None or _runway_row(v):
            continue
        hit = None
        # an edge step names its vertex and a point on an edge (``vert_pt``
        # / ``proj_pt``): that point is never a pin, so it reads the band
        a0, b0 = ((v.vert_pt, v.proj_pt) if hasattr(v, "vert_pt") else (v.pt_a, v.pt_b))
        for pa, pb in ((a0, b0), (ll_to_m(*a0), ll_to_m(*b0))):
            ka, kb = _key(*pa), _key(*pb)
            a, b = pins.get(ka), pins.get(kb)
            if a is not None and b is not None:
                hit = a
            elif (a or b) is not None:
                pin, other = (a, pb) if a is not None else (b, pa)
                band = bands.get(pin[0])
                if band is not None and band.covers(Point(other)):
                    hit = pin
            if hit is not None:
                break
        if hit is None:
            continue
        v.out_of_scope = AUTHORED_OUT_OF_SCOPE
        got = out.setdefault(hit, [0, 0.0])
        got[0] += 1
        got[1] = max(got[1], float(getattr(v, "excess_pct", 0.0) or 0.0))
    return out


def notes_table(stamped: Dict[Tuple[int, bool], List[float]]) -> List[str]:
    """The pack grade notes: one line per feature (module doc)."""
    return [f"    feature {order:>4} class {2 if cut else 1}: {n:>5} row(s), "
            f"worst excess {worst:.2f} %"
            for (order, cut), (n, worst) in sorted(stamped.items())]
