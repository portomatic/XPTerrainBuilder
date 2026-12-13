"""UNCLEAR WIDE PAVEMENT IS ONE SHEET (owner RULINGS 2026-12-12o (4)-(7);
spec ``wide-place-pairs-spec-20261213.md``), between the two stages.

A road's grade needs a direction, and pack pavement
``service.free_max_width_m`` across has none: the mouth of several roads, a
forecourt, a square in a road page.  Such a place is a set of the map's
vertices, found on the UNION of the connected road-graded pack pavement (a
place runs over the pages it was drawn on): every pair of them whose chord
stays inside is one hard row at the lot's cap, the same in every direction,
in place of the pages' own rows on that pair.  No face is cut and no role
changes; what lies beside the place keeps its own law and every row of it, a
mapped road's ribbon through the place included (12-12o (3)); the vertices the
two share are the join.

A fixed holder in the place (airside, a pad of record) binds it one-way.  Two
holders the cap cannot join raise the place's own grade, up to the road cap
(``constraints/pad_road_reach.wide_place_reach``); past that the empty window
is reported (``pipeline/connected_pavement.empty_windows``).

The pairs and their grades travel on the map (``PlanarMap.wide_pairs``) to the
publication (``pipeline/publication.wide_pair_bounds``)."""
from __future__ import annotations

import typing as _t

import shapely
from shapely.geometry import Point
from shapely.prepared import prep

from ..airport.user_roles import source_of
from ..classify.evidence import polygon_parts
from ..classify.neck import _dilated, _polygonal
from ..classify.rules import load_rules
from ..constraints import ceiling, pavement_cap, roads
from ..constraints.gap_follow import cap_of, connected_pavement
from ..constraints.geometry import face_cover, pairs_outside
from ..constraints.road_ramp import wall_release
from ..law import Law
from ..law.tables import road_family_roles, snap_margin_m
from ..model.constraints import ConstraintSet, Diff, Source
from ..model.lot_ground import LOT_DATUM_ROLE
from ..model.planar import PlanarMap, face_vertex_set, is_gap_ref
from .lot_neck import _polygon
from .stage_one_map import PAVEMENT_SUFFIX, stage_head

__all__ = ["GEN", "RULING", "pad_held_lines", "sheet_grades", "wide_bodies", "wide_rows"]

GEN = "wide_place"
#: under the connected pavement's head: hard, ranked below the roads' rows
RULING = (stage_head(ceiling.RULING.partition("(")[0], PAVEMENT_SUFFIX)
          + " (owner 2026-12-12o (4): unclear pavement is one sheet)")
#: whose rows a pair of the place gives up: the road pair, its twin under the
#: pavement ceiling and the road-cap fallback
_REPLACED = frozenset({roads.GEN, ceiling.GEN, pavement_cap.GEN})


class WideBody(_t.NamedTuple):
    """One wide place: its outline and the map vertices on it."""

    polygon: _t.Any
    vertices: tuple[int, ...]


def _pages(pm: PlanarMap, law: Law, hand: _t.Container[str]) -> tuple[list, list]:
    """``(the road-graded pack pavement, the other roads)`` of the connected
    pavement.  Pack pavement is a page of the pack or a gap piece; a mapped
    road's ribbon has its way's direction, and a page the user classed
    (``hand``, its source ids) keeps his class."""
    roles = frozenset(road_family_roles(law)) - {LOT_DATUM_ROLE}
    pages: list = []
    others: list = []
    for f in (f for fs in connected_pavement(pm, law) for f in fs if f.role in roles):
        src = source_of(f.ref)
        (pages if is_gap_ref(f.ref) or (src is not None and src not in hand)
         else others).append(f)
    return pages, others


def wide_bodies(pm: PlanarMap, law: Law, hand: _t.Container[str] = ()) -> list[WideBody]:
    """The wide places of ``pm``: the parts of the OPENING (``classify/neck``'s
    reading of local width) of the connected road-graded pack pavement
    (:func:`_pages`) at the free-road width, each with the pavement's vertices
    no further off it than the identity snap moves one."""
    pages = _pages(pm, law, hand)[0]
    if not pages:
        return []
    rules = load_rules()
    half, grid = 0.5 * rules.service.free_max_width_m, rules.cells.opening_grid_m
    least, tol = rules.cells.min_area_m2, snap_margin_m(law)
    whole = shapely.set_precision(shapely.union_all([_polygon(pm, f) for f in pages]), grid)
    lobes = polygon_parts(shapely.set_precision(whole.buffer(-half), grid))
    wide = shapely.union_all([_polygonal(shapely.intersection(
        _dilated(b, half, grid), whole, grid_size=grid), grid)
        for b in lobes if b.area > least], grid_size=grid)
    vs = sorted({v for f in pages for v in face_vertex_set(pm, f)})
    pts = [Point(pm.vertices[v].xy) for v in vs]
    out = []
    for body in polygon_parts(wide):
        near = prep(body.buffer(tol))
        on = tuple(v for v, p in zip(vs, pts, strict=True) if near.contains(p))
        if body.area > least and len(on) > 1:
            out.append(WideBody(body, on))
    return out


def _inside_pairs(pm: PlanarMap, law: Law, body: WideBody) -> list[tuple[int, int, float]]:
    """``(a, b, metres)`` for every pair of the place's vertices one emitted
    point apart or more whose chord stays inside it."""
    xy = [pm.vertices[v].xy for v in body.vertices]
    far, _n = roads.ring_pairs(xy, float(law.tables.emit.identity.min_distinct_spacing_m))
    cover = face_cover(body.polygon.exterior.coords[:-1],
                       [h.coords[:-1] for h in body.polygon.interiors], snap_margin_m(law))
    off = set(pairs_outside(cover, xy, [i for i, _j, _d in far], [j for _i, j, _d in far]))
    return [(body.vertices[i], body.vertices[j], d) for i, j, d in far if (i, j) not in off]


def wide_rows(pm: PlanarMap, law: Law, cs: ConstraintSet, fixed: _t.Container[int],
              stubs: _t.Container[int] = (), hand: _t.Container[str] = ()
              ) -> tuple[ConstraintSet, dict]:
    """``(cs with every wide place one sheet, the report)`` (module
    docstring).  One fixed foot: the row is one-way on the other.  Two: no
    row, what stands there stays.  A dead-end stub's vertex (12h) inside the
    place is the sheet's, where the stub joins it (12-12o (5)): its pairs take
    the row like any other.  A pair across a declared wall is the wall's step
    (``road_ramp.wall_release``).  The report: ``bodies``, ``cap``, the pairs
    left out, and ``stub`` the sheet pairs on a stub's vertex."""
    bodies, cap = wide_bodies(pm, law, hand), cap_of(law, LOT_DATUM_ROLE)
    rep: dict = {"bodies": bodies, "cap": cap, "pairs": 0, "two_fixed": 0, "stub": 0, "walls": 0}
    new: list[Diff] = []
    seen: set[tuple[int, int]] = set()
    for k, body in enumerate(bodies):
        for a, b, d in _inside_pairs(pm, law, body):
            free = tuple(v for v in (a, b) if v not in fixed)
            if not free:
                rep["two_fixed"] += 1
            elif (a, b) not in seen:
                seen.add((a, b))
                rep["stub"] += a in stubs or b in stubs
                new.append(Diff(a, b, cap, d, Source(GEN, RULING, (f"wide:{k}",)),
                                follows=free if len(free) == 1 else None))
    if not new:
        return cs, rep
    kept, walls = wall_release(pm, law, ConstraintSet.from_rows(new))
    rep.update(pairs=len(kept.diffs), walls=walls["released"])
    sheet = {(r.a, r.b) for r in kept.diffs}
    own = {f"face:{f.id}" for f in _pages(pm, law, hand)[1]}

    def replaced(r) -> bool:
        return (isinstance(r, Diff) and r.source.generator in _REPLACED
                and (min(r.a, r.b), max(r.a, r.b)) in sheet
                and (r.source.generator != roads.GEN or r.source.inputs[0] not in own))
    return ConstraintSet.from_rows([*(r for r in cs.rows() if not replaced(r)), *kept.diffs]), rep


def sheet_grades(cs: ConstraintSet) -> list[list]:
    """``[a, b, grade]`` of every sheet pair of ``cs``, as released."""
    return [[r.a, r.b, r.cap] for r in cs.diffs if r.source.generator == GEN]


def pad_held_lines(conflicts: _t.Iterable[_t.Mapping]) -> list[str]:
    """THE SHEET'S SHORTFALL WHERE A PAD SEAT HOLDS IT (12-12o (7)): one line
    per conflict (``hard_conflict``, the sidecar's records) in which a sheet
    row was relaxed and a pad of record stands among the holders -- the
    windows read no pad seat, so the empty-window list cannot name it.  Both
    holders: the pads, and the conflict's other relaxed rows."""
    by: dict[tuple, list] = {}
    for c in conflicts:
        by.setdefault((c.get("stage"), c.get("component", -1)), []).append(c)
    out = []
    for (stage, comp), cs in by.items():
        sheet = [c for c in cs if str((c.get("inputs") or [""])[0]).startswith("wide:")]
        pads = sorted({p for c in cs for p in c.get("pads") or ()})
        if comp == -1 or not sheet or not pads:
            continue
        w = max(sheet, key=lambda c: float(c.get("s_m", 0.0)))
        site = w.get("site") or [float("nan"), float("nan")]
        other = sorted((c for c in cs if c not in sheet), key=lambda c: -float(c.get("s_m", 0.0)))
        against = "; ".join(f"{c['row']} {' '.join(c.get('inputs') or ())} {float(c['s_m']):.2f} m"
                            for c in other[:3]) or ", ".join(w.get("against") or ())
        out.append(f"WIDE PLACE held by a pad seat (12-12o (7)): {len(sheet)} sheet row(s) of "
                   f"{w['inputs'][0]} relaxed, worst {float(w['s_m']):.2f} m at "
                   f"{float(site[0]):.6f},{float(site[1]):.6f} (stage {stage}); pads "
                   f"{', '.join(pads)} | against {against}")
    return out
