"""emit.toml ``[terrace]`` — the SCHEMA of the SHAPES (owner RULINGS
2026-09-08k; ``planar/shapes.py``), split from ``model.py`` by the
1,000-line file law and re-exported there.  A frozen dataclass and the
table's own validation; no numeric value appears here (the values live
in the TOML).  Imports nothing from v2.
"""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

__all__ = ["Terrace", "check_terrace"]


@_dc.dataclass(frozen=True)
class Terrace:
    """The shapes: the pavement roles whose union forms them, the gap
    under which pavement is one shape, the mouth width under which a
    connection does not join two bodies, the roles whose non-station
    vertices lose their hop-derived reach band."""

    separation_m: float
    narrow_mouth_max_m: float
    shape_roles: tuple[str, ...]
    band_roles: tuple[str, ...]
    #: 08d change 4 (a): the sliver-merge area factor the planar build reads
    #: (``planar/shapes.py``) — moved here from ``[yield]`` with the yielding
    #: machinery's deletion (RULINGS 2026-09-08t); it never was yield law.
    sliver_area_factor: float
    #: 08d change 4 (b): the grade at which the apron edge RAMPS to the
    #: groundside ring across the stand-off (``constraints/groundside.py``).
    groundside_ramp_max: float
    #: §41 (4) (owner RULINGS 2026-09-14c item 4): a zone strip under this
    #: area, or narrower than ``strip_min_width_m`` at its widest place
    #: (the INSCRIBED circle's diameter), carries no lawful transition and
    #: is dissolved into the pavement it borders
    #: (``planar/overlay.dissolve_sliver_zones``).
    strip_min_m2: float
    strip_min_width_m: float
    #: RULINGS 2026-09-14g item 5: the slack on "the faces inside this hole
    #: already constrain it" — the AREA test that replaced the ring-EDGE
    #: superset one in ``emit/osm_adapter.render_patch``.
    hole_cover_eps: float
    #: 28b THE PAD|APRON TERRACE FLOOR (owner RULINGS 2026-09-30i, issue
    #: #11): a pad and a touching apron at another level split into a
    #: declared terrace (``planar/pad_terrace``) only at a level gap of at
    #: least this; under it they weld.
    pad_terrace_floor_m: float
    #: OWNER RULINGS 2026-09-30bk (Q-152 (a)): ONE CONNECTED APRON IS ONE
    #: SHAPE — a narrow mouth whose two sides are the SAME role of this list
    #: (two parts of one apron body) mints no contour joint: its two bodies
    #: weld (``planar/shapes._weld_same_role_mouths``).  A mouth whose sides
    #: differ in role (apron -> service road / lot / taxiway: where a road
    #: leaves an apron) keeps its separation.  Role-based, never DEM-based.
    one_shape_roles: tuple[str, ...]
    #: THE STRADDLE WINDOW of a declared line (flip-readiness v2 §3(b)): a
    #: pair of vertices speaks for the line's step only when both stand
    #: within ``straddle_perp_m`` of it and within ``straddle_pair_m`` of
    #: each other — the census's ``terrace_actual_step`` and the declarer
    #: of the band's wall against a road (``pipeline/band_road_wall``)
    #: read the same window.
    straddle_perp_m: float
    straddle_pair_m: float
    #: #2114 round 2 P3 (owner RULINGS 2026-11-16p read with 16t): a car lot
    #: meets a standing ring with no step only where its own ground is within
    #: ``cap x d`` plus this of the ring's level; otherwise the stand-off is a
    #: declared terrace (``constraints/car_lot_follow``)
    car_lot_weld_step_m: float = 0.5


def check_terrace(tr: Terrace, roles: _t.Container[str], err: type[Exception]) -> None:
    """Every role registered; a shape role stated; the separation and the
    mouth width positive, the mouth wider than the separation (a gap the
    separation closes cannot also be a mouth)."""
    for r in (*tr.shape_roles, *tr.band_roles, *tr.one_shape_roles):
        if r not in roles:
            raise err(f"emit.terrace: unknown role {r!r}")
    if not tr.shape_roles:
        raise err("emit.terrace.shape_roles: empty")
    if tr.separation_m <= 0.0 or tr.narrow_mouth_max_m <= 0.0:
        raise err("emit.terrace: separation_m and narrow_mouth_max_m must be positive")
    if tr.narrow_mouth_max_m <= tr.separation_m:
        raise err("emit.terrace: narrow_mouth_max_m must exceed separation_m")
    if tr.sliver_area_factor <= 0.0 or not 0.0 < tr.groundside_ramp_max < 1.0:
        raise err("emit.terrace: sliver_area_factor must be positive and "
                  "groundside_ramp_max a grade fraction in (0, 1)")
    if tr.strip_min_m2 < 0.0 or tr.strip_min_width_m < 0.0:
        raise err("emit.terrace: strip_min_m2 and strip_min_width_m must "
                  "not be negative (0 disarms §41 (4))")
    if not 0.0 <= tr.hole_cover_eps < 1.0:
        raise err("emit.terrace: hole_cover_eps must be a fraction in [0, 1)")
    if tr.pad_terrace_floor_m <= 0.0:
        raise err("emit.terrace: pad_terrace_floor_m must be positive")
    if tr.straddle_perp_m <= 0.0 or tr.straddle_pair_m <= 0.0:
        raise err("emit.terrace: straddle_perp_m and straddle_pair_m must be positive")
    if tr.car_lot_weld_step_m < 0.0:
        raise err("emit.terrace: car_lot_weld_step_m must not be negative")
