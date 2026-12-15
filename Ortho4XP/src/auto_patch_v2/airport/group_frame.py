"""ONE HEIGHT FRAME FOR EVERY GROUP (architecture review
``docs/specs/beta12-seating-arch-review-20261208.md`` §4 I1/I2; owner
RULINGS 2026-12-08c).

A placement row's authored ``y`` is a height over ITS OWN anchor: X-Plane
stands the row's ``y = 0`` at ``P = anchor_z + agl_m`` (``anchor_z`` the
ground under the row's anchor point, ``agl_m`` its authored lift; a
converted ``OBJECT_MSL`` row is read on the ground at its anchor with its
own zero lifted, ``Member.zero_y``, so the same ``P`` holds for the frame
the partition read it in).  Rows on one anchor point -- an ANCHOR FAMILY,
the partition's ``Unit`` -- share ``P`` and are exact to each other; rows
of two families are related only through the two grounds.

THE FRAME of a group is the family holding most of its part area (its
REFERENCE, ``P_ref``).  Every height the group record reads -- the water
and underside cells, its levels, door line, contacts -- is ``W - P_ref``
with ``W = P + y`` the height the cell stands at when every row sits where
X-Plane puts it: one frame, never a row's file ``y`` (I1).  A group's seat
is then ONE DISPLACEMENT ``dz = z0 - P_ref`` (I2): every row ``u`` of the
group stands its ``y = 0`` at ``P_u + dz`` -- rigid by construction, the
same on both sides of a tile edge.

``P`` is read from ``Unit.anchor_z`` where the plan carries it, else the
DEM at the unit's anchor (the reader's own ``anchor_z`` is that DEM read:
measured KMCI 42 / LDSP 6 units, within 0.5 mm of the plan's).

A SELF-PLACED family (:func:`self_placed`; review §3's pack facts, owner
RULINGS 2026-12-08c (1)) is one X-Plane already stands right on our
ground: ONE row on its anchor point, not an ``OBJECT_MSL`` conversion,
its anchor on its own geometry and its lowest geometry at its ground
line (``y`` within the ground bar of ``-agl_m``).  An object of such
families with no floor of its own (aircraft, vehicles, stairs on their
wheels or feet) is left on the ground as authored, whatever pavement it
stands on (lane lb12r2d: KMCI's 772 at 12.9 m off the routed apron took
a fuselage door line and sank 5.45 m).

THE FLAT FRAME (owner RULINGS 2026-12-13d (1), spec
``outline-groups-spec-20261213.md`` §3.4; :func:`flat_lifts`): inside a
group the heights are the PACK'S -- our ground under separate placement
points never sets an object's height.  A family's origin stands at its own
authored lift over the reference family's authored ground; the group has
ONE datum, the reference's floor zero (``Member.floor_zero``), so a row
without that zero stands its origin where the reference's origin stands
(before 12-13 each row subtracted only its OWN zero).  Where the reference
stands on two levels (a floor zero ``D``), another family's authored ground
is the reference's low ground or its floor, whichever our ground at its
anchor is nearer (``step``).  A converted ``OBJECT_MSL`` row keeps the
drawn reading (``P_u - P_ref``) on the one datum.

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import collections
import typing as _t

__all__ = ["pid_p", "reference", "references", "self_placed", "member_zeros", "flat_lifts",
           "reference_lift"]


def _dem_at(airport: _t.Any, lat: float, lon: float) -> "float | None":
    dem = getattr(airport, "dem", None)
    if dem is None:
        return None
    x, y = airport.frame.transformers()[0](float(lon), float(lat))
    try:
        z = dem.z(float(x), float(y))
    except Exception:
        return None
    return None if z is None or z != z else float(z)


def _unit_p(airport: _t.Any, units: "_t.Sequence[_t.Any] | None" = None) -> list[float]:
    """``P`` per unit of the partition (or of ``units``), in their order
    (module doc); ``agl_m`` alone where neither anchor_z nor the DEM reads."""
    if units is None:
        units = getattr(getattr(airport, "partition", None), "units", ()) or ()
    out = []
    for u in units:
        az = getattr(u, "anchor_z", None)
        if az is None and airport is not None:
            az = _dem_at(airport, u.anchor[0], u.anchor[1])
        out.append(float(az or 0.0) + float(getattr(u, "agl_m", 0.0) or 0.0))
    return out


def pid_p(airport: _t.Any, units: "_t.Sequence[_t.Any] | None" = None
          ) -> tuple[dict[int, float], dict[int, int]]:
    """``(pid -> P, pid -> unit index)`` of every part (module doc)."""
    if units is None:
        units = getattr(getattr(airport, "partition", None), "units", ()) or ()
    ps = _unit_p(airport, units)
    p_of: dict[int, float] = {}
    u_of: dict[int, int] = {}
    for ui, u in enumerate(units):
        for m in u.members:
            for p in m.parts:
                p_of[int(p.pid)] = ps[ui]
                u_of[int(p.pid)] = ui
    return p_of, u_of


def _reference_part(pids: _t.Iterable[int], area: _t.Mapping[int, float],
                    u_of: _t.Mapping[int, int]) -> "int | None":
    """A part of the family holding most of ``pids``' part area (ties: the
    lowest unit index): that family's first part; ``None`` with no part
    placed."""
    by: collections.Counter = collections.Counter()
    first: dict[int, int] = {}
    for q in pids:
        q = int(q)
        if q in u_of:
            by[u_of[q]] += max(float(area.get(q, 0.0)), 1e-6)
            first.setdefault(u_of[q], q)
    if not by:
        return None
    top = max(by.values())
    return first[min(k for k, v in by.items() if v == top)]


def reference(pids: _t.Iterable[int], area: _t.Mapping[int, float],
              p_of: _t.Mapping[int, float], u_of: _t.Mapping[int, int]) -> "float | None":
    """``P_ref`` of a set of parts: the ``P`` of the family holding most of
    their part area (ties: the lowest unit index); ``None`` with no part
    placed."""
    q = _reference_part(pids, area, u_of)
    return None if q is None else p_of[q]


def member_zeros(units: _t.Sequence[_t.Any]) -> dict[int, tuple[float, float, bool]]:
    """``pid -> (its unit's agl_m, its member's zero_y, floor_zero)``."""
    out: dict[int, tuple[float, float, bool]] = {}
    for u in units:
        agl = float(getattr(u, "agl_m", 0.0) or 0.0)
        for m in u.members:
            z = (agl, float(getattr(m, "zero_y", 0.0) or 0.0),
                 bool(getattr(m, "floor_zero", False)))
            for p in m.parts:
                out[int(p.pid)] = z
    return out


def flat_lifts(pids: _t.Iterable[int], area: _t.Mapping[int, float],
               p_of: _t.Mapping[int, float], u_of: _t.Mapping[int, int],
               zeros: _t.Mapping[int, tuple[float, float, bool]],
               steps: "dict | None" = None) -> dict[int, float]:
    """THE FLAT FRAME of one group (module doc): ``pid -> lift``, the move
    of the part's ``y`` (over its member's ``zero_y``) into the group's
    frame, whose zero is the reference's floor.  A row's file origin then
    stands at ``z0 + lift - zero_y``.  ``steps`` (optional) collects
    ``unit -> (step, margin_m)`` for every family the datum's two levels
    were chosen for (the margin: how much nearer the chosen level is)."""
    pids = [int(q) for q in pids]
    r = _reference_part(pids, area, u_of)
    if r is None:
        return {}
    ru = u_of[r]
    agl_ref, datum = _reference_zero(pids, area, u_of, zeros, r)
    low = p_of[r] - datum                         # the reference's low ground + its lift
    step_of: dict[int, float] = {}
    out: dict[int, float] = {}
    for q in pids:
        if q not in u_of:
            continue
        agl, zy, fl = zeros.get(q, (0.0, 0.0, False))
        if zy and not fl:                         # a converted OBJECT_MSL row
            out[q] = p_of[q] - p_of[r] - datum
            continue
        u = u_of[q]
        if u not in step_of:
            step_of[u] = 0.0
            if datum and u != ru:
                want = (p_of[q] - agl) - (low - agl_ref)
                step_of[u] = datum if abs(want - datum) < abs(want) else 0.0
                if steps is not None:
                    steps[u] = (step_of[u], round(abs(abs(want) - abs(want - datum)), 3))
        out[q] = agl - agl_ref + zy - datum + step_of[u]
    return out


def _reference_zero(pids: _t.Sequence[int], area: _t.Mapping[int, float],
                    u_of: _t.Mapping[int, int], zeros: _t.Mapping[int, tuple[float, float, bool]],
                    r: int) -> tuple[float, float]:
    """``(agl_ref, datum)`` of the reference family of ``r`` (its largest
    part's authored lift and floor zero): the flat frame's zero over the
    pack's ground is their sum."""
    ru = u_of[r]
    ref = max((q for q in pids if u_of.get(q) == ru), key=lambda q: (area.get(q, 0.0), -q))
    agl_ref, zy_ref, fl_ref = zeros.get(ref, (0.0, 0.0, False))
    return float(agl_ref), float(zy_ref if fl_ref else 0.0)


def reference_lift(pids: _t.Iterable[int], area: _t.Mapping[int, float],
                   u_of: _t.Mapping[int, int],
                   zeros: _t.Mapping[int, tuple[float, float, bool]]) -> float:
    """THE FLAT FRAME'S ZERO OVER THE PACK'S GROUND (module doc): a height
    ``y`` in the group's frame stands ``y + reference_lift`` over the
    ground the pack author laid (``airport/author_ground``); ``0.0`` with
    no part placed."""
    pids = [int(q) for q in pids]
    r = _reference_part(pids, area, u_of)
    return 0.0 if r is None else sum(_reference_zero(pids, area, u_of, zeros, r))


def references(groups: _t.Mapping[int, int], area: _t.Mapping[int, float],
               p_of: _t.Mapping[int, float], u_of: _t.Mapping[int, int]) -> dict[int, float]:
    """``gid -> P_ref`` of every group of ``groups`` (``pid -> gid``)."""
    pids: dict[int, list[int]] = collections.defaultdict(list)
    for q, g in groups.items():
        pids[int(g)].append(int(q))
    out = {}
    for g, qs in pids.items():
        r = reference(qs, area, p_of, u_of)
        if r is not None:
            out[g] = r
    return out


def self_placed(units: _t.Sequence[_t.Any], box: _t.Mapping[int, tuple],
                to_xy: _t.Callable, *, reach_m: float, bar_m: float) -> frozenset:
    """The indices of the SELF-PLACED units (module doc): one row, no
    ``zero_y``, the anchor within ``reach_m`` of its parts' plan boxes
    (``box``: pid -> ``(e0, n0, e1, n1)`` in the frame of ``to_xy(lon,
    lat)``) and the lowest solid part's ``base_y`` within ``bar_m`` of
    ``-agl_m``."""
    import numpy as np
    out = set()
    for ui, u in enumerate(units):
        if len(u.members) != 1:
            continue
        m = u.members[0]
        parts = list(m.parts)
        if not parts or float(getattr(m, "zero_y", 0.0) or 0.0) != 0.0:
            continue
        solid = [p for p in parts if not getattr(p, "line", False)] or parts
        low = min(float(p.base_y) for p in solid)
        if abs(low + float(getattr(u, "agl_m", 0.0) or 0.0)) > bar_m:
            continue
        bs = [box[int(p.pid)] for p in parts if int(p.pid) in box]
        if not bs:
            continue
        x, y = (float(np.ravel(v)[0]) for v in to_xy(np.array([float(u.anchor[1])]),
                                                    np.array([float(u.anchor[0])])))
        gap = min(max(b[0] - x, 0.0, x - b[2]) ** 2 + max(b[1] - y, 0.0, y - b[3]) ** 2
                  for b in bs) ** 0.5
        if gap <= reach_m:
            out.add(ui)
    return frozenset(out)
