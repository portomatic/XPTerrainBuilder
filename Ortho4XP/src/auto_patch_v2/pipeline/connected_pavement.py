"""CONNECTED GROUNDSIDE PAVEMENT, BETWEEN THE TWO STAGES (owner RULINGS
2026-12-12a-n; spec ``groundside-all-pavement-one-solve-spec-20261212.md``).

Stage 1 gives the airside and the pads of record their levels.  The roads, the
lots and the pack pavement pieces are then ONE network, solved together in
stage 2, and this is the one rewrite that joins them, called by the build and
the replay between the stages:

1. the rows of every contact across a stand-off (``constraints/gap_follow``),
   a pad's only where a road enters it or no road touches the pavement
   (``airport/pad_exits.road_touch``); a FREE pad's is two-way and the pad
   gives up its own level (``constraints/free_pads``); a road's own contact row
   stays one-way only where its leaders are levels this stage holds constant;
2. every older row that would weld a pavement to a pad it only passes leaves;
3. a piece's own grade caps take the pavement's head: ranked under the roads'
   rows, so a cut that must be falls in the sheet, never in a road;
4. THE WINDOWS (``constraints/pad_road_reach.pavement_windows``): the least and
   the highest level the fixed holders leave every vertex through the whole
   network.  A road's ramp ceiling under its least level is raised to it (at
   the design grade where the pavement brings the level), so the lift a pad
   sends through a piece runs on down the road, and a free pad's roads are
   opened to the level they can serve it at; a pad road between two fixed
   levels no cap-grade ramp joins is released over its run (13e,
   ``pad_grade_release``); an EMPTY window is the proof
   that no surface within the caps joins its two holders, and is reported.

Between 3 and 4 every WIDE PLACE with no direction becomes one sheet
(``pipeline/wide_place``, 2026-12-12o), released like a pad road."""
from __future__ import annotations

import dataclasses as _dc
import statistics
import time
import typing as _t

from ..airport.pad_exits import road_touch
from ..constraints.agp_level import pad_deltas
from ..constraints.free_pads import (free_groups, served_levels, touched_groups,
                                     unserved_pads)
from ..constraints.gap_follow import (BehindStep, connected_pavement, contact_rows,
                                      reach_m)
from ..constraints.pad_frontage_gs import GEN_GS
from ..constraints.pad_road_reach import (pad_grade_release, pad_road_reach,
                                          pavement_windows, wide_place_reach)
from ..constraints.road_ramp import (CONTACT_RULING, RULING, RULING_CEILING,
                                     raise_targets)
from ..emit.graded import FLOOR_ROLES
from ..law import Law
from ..law.tables import design, is_rigid_role, storey_m
from ..model.constraints import ConstraintSet, Diff, Linear
from ..model.deck_ends import way_of_ref
from ..model.level_pads import level_pads, pad_seed_id
from ..model.planar import face_vertex_set, is_gap_ref, pad_block
from ..planar.basins import WALL_ROLE
from ..solve.design_roles import hard_rulings, ruling_head
from ..solve.feasibility import SIDE_RANKED_HEADS
from .stage_one_map import PAVEMENT_SUFFIX, row_vertices, stage_head
from .wide_place import sheet_grades, wide_rows

__all__ = ["BEHIND_STEP", "REPORT_KEY", "connected_pavement_rewrite", "empty_windows",
           "join_pavement", "with_released_roads"]

REPORT_KEY = "connected_pavement"
#: THE CELLS BEHIND A DECLARED STEP (spec §60 (9) R1) — a structure's floor
#: and ramp roles and its wall void, read from their two owners: never a
#: holder of the pavement beside them (``constraints/gap_follow``).
BEHIND_STEP = BehindStep(frozenset(FLOOR_ROLES), WALL_ROLE)


def _pad_levels(pm, law: Law, levels: _t.Mapping[int, float]) -> dict[int, float]:
    """``vertex -> level`` of every pad of record stage 1 placed: the block at
    its datum column's level, each landing at its own ``y`` over it."""
    seen: dict[str, dict] = {}
    delta = pad_deltas(pm, law, levels, seen)
    return {v: float(p.level) + delta[pad_seed_id(p.block)]
            for p in level_pads(pm) if not seen[pad_seed_id(p.block)]["unread"]
            for q in p.faces for v in face_vertex_set(pm, pm.faces[q])}


def _entering(pm, touch) -> _t.Callable[[_t.Any, str], bool]:
    """``(road face, pad block)``: does that road enter the pad?  A mapped
    one by its way; one no map carries where its ribbon shares the rim."""
    rim: dict[str, set[int]] = {}

    def enters(road, block: str) -> bool:
        way = way_of_ref(road.ref)
        if way in touch.mapped:
            return block in touch.enters.get(way, ())
        if not rim:
            for f in pm.faces.values():
                if f.role == "building":
                    rim.setdefault(pad_block(f.ref), set()).update(face_vertex_set(pm, f))
        return not face_vertex_set(pm, road).isdisjoint(rim.get(block, ()))
    return enters


def _drop_passing(pm, law: Law, cs: ConstraintSet, enters) -> tuple[ConstraintSet, int]:
    """``cs`` without the rows that tie a pavement to a pad it only passes: a
    pad|pavement frontage row of a road that does not enter the pad or of a
    lot (its contacts are the generator's), and a ceiling pair between a
    piece and a pad that share no face."""
    roads = {f.id for f in connected_pavement(pm, law)[2]}
    piece = {v for f in pm.faces.values() if is_gap_ref(f.ref) for v in face_vertex_set(pm, f)}
    pad = {v for f in pm.faces.values() if is_rigid_role(law, f.role)
           for v in face_vertex_set(pm, f)}

    def passes(r) -> bool:
        if r.source.generator == GEN_GS and len(r.source.inputs) == 4:
            fid, ref = int(r.source.inputs[0].split(":")[1]), r.source.inputs[3]
            return fid not in roads or not enters(pm.faces[fid], pad_block(ref))
        if isinstance(r, Diff) and ((r.a in piece and r.b in pad) or (r.b in piece and r.a in pad)):
            fa, fb = (set(pm.vertices[v].incident_faces) for v in (r.a, r.b))
            return not (fa & fb)
        return False
    rows = [r for r in cs.rows() if not passes(r)]
    n = len(cs.rows()) - len(rows)
    return (ConstraintSet.from_rows(rows) if n else cs), n


def _contacts_two_way(cs: ConstraintSet, held: _t.Container[int]) -> tuple[ConstraintSet, int]:
    """A road's contact row (``road_ramp.road_contact_rows``) follows its
    leaders one-way so that a road never moves the airside it meets; a leader
    this stage solves (not in ``held``) is no such level, and the lagged row
    closes a loop with the rows that tie it back: it is read two-way."""
    rows, n = [], 0
    for r in cs.rows():
        if isinstance(r, Linear) and r.follows and r.source.ruling == CONTACT_RULING \
                and any(v not in held for v, _c in r.terms if v not in r.follows):
            r = _dc.replace(r, follows=None)
            n += 1
        rows.append(r)
    return (ConstraintSet.from_rows(rows) if n else cs), n


def _ranked_under_roads(pm, cs: ConstraintSet) -> tuple[ConstraintSet, int]:
    """Every grade cap between vertices that share a piece and no other
    pavement face under the pavement's own head (step 3)."""
    piece = {f.id for f in pm.faces.values() if is_gap_ref(f.ref)}
    if not piece:
        return cs, 0
    rows, n = [], 0
    for r in cs.rows():
        if ruling_head(r) in SIDE_RANKED_HEADS:
            at = [set(pm.vertices[v].incident_faces) for v in row_vertices(r)]
            both = set.intersection(*at) if at else set()
            if both and both <= piece or (not both and any(q <= piece for q in at)):
                r = _dc.replace(r, source=_dc.replace(
                    r.source, ruling=stage_head(r.source.ruling, PAVEMENT_SUFFIX)))
                n += 1
        rows.append(r)
    return (ConstraintSet.from_rows(rows) if n else cs), n


def _lot_targets(pm, law: Law, rep: _t.Mapping, target: _t.Mapping[int, float]
                 ) -> dict[int, float]:
    """A PIECE THAT IS A LOT LIES AT ITS ROAD'S LEVEL (owner RULINGS
    2026-10-06d): the published target of a lot piece no pad touches is its
    nearest road's own target, flat across."""
    from scipy.spatial import cKDTree
    near: dict[int, set[int]] = {}
    for c in rep["meets"]:
        for f, j, vs in ((c.face, c.other, (c.a, c.b)), (c.other, c.face, (c.v,))):
            near.setdefault(f, set()).update(v for v in vs if v in target)
    held = {c.face for c in rep["touches"]}
    out: dict[int, float] = {}
    for f in pm.faces.values():
        if not is_gap_ref(f.ref) or f.role != "parking_lot" or f.id in held:
            continue
        vs = sorted(face_vertex_set(pm, f))
        led = sorted(near.get(f.id, set()) | {v for v in vs if v in target})
        if not led:
            continue
        _d, k = cKDTree([pm.vertices[v].xy for v in led]).query(
            [pm.vertices[v].xy for v in vs])
        out.update({v: target[led[int(i)]] for v, i in zip(vs, k) if v not in target})
    return out


def connected_pavement_rewrite(pm, law: Law, airport, cs: ConstraintSet,
                               levels: _t.Mapping[int, float],
                               seats: _t.Iterable[_t.Mapping] = (),
                               out: _t.Callable[[str], None] = print
                               ) -> tuple[ConstraintSet, dict[int, float], dict]:
    """:func:`join_pavement`, said line by line: ``(the set, the lot targets,
    the published counts and empty windows, with the free pads' vertices that
    carry no level of their own, ``followers``)``."""
    t0 = time.perf_counter()
    cs, lot_z, rep = join_pavement(pm, law, airport, cs, levels, seats)
    for line in _lines(pm, rep, airport.frame.transformers()[1], storey_m(law)):
        out(line)
    return cs, lot_z, {
        "rows": rep["rows"], "meets": len(rep["meets"]), "holds": len(rep["holds"]),
        "touching": len(rep["touches"]), "alongside": len(rep["alongside"]),
        "stub_vertices": len(rep["stubs"]), "raised": rep["raised"], "lot_targets": len(lot_z),
        "free_welds": len(rep["welds"]), "followers": rep["followers"],
        "served": {b: round(z, 3) for b, z in sorted(rep["served"].items())},
        "released": rep["released"],
        "wide": {"places": len(rep["wide"]["bodies"]), "grades": rep["wide"]["grades"]},
        "empty_windows": empty_windows(pm, rep), "wall_s": round(time.perf_counter() - t0, 2)}


def join_pavement(pm, law: Law, airport, cs: ConstraintSet,
                  levels: _t.Mapping[int, float], seats: _t.Iterable[_t.Mapping] = ()
                  ) -> tuple[ConstraintSet, dict[int, float], dict]:
    """``(the set, the lot targets, the report)`` (module docstring).
    ``levels``: every vertex stage 2 takes as a constant; ``seats``: the
    group-seat records (``constraints/group_seat``)."""
    touch = road_touch(pm, law, airport, reach_m(law, pad=True))
    enters = _entering(pm, touch)
    fixed = {**_pad_levels(pm, law, levels), **{int(v): float(z) for v, z in levels.items()}}
    groups = free_groups(pm, law, fixed, seats)
    rows, rep = contact_rows(pm, law, fixed, enters, BEHIND_STEP, groups)
    touched = touched_groups(pm, groups, (f for q in connected_pavement(pm, law) for f in q),
                             rep["welds"])
    rep["followers"] = frozenset(v for b in touched for v in groups[b].at)
    cs, rep["contacts_two_way"] = _contacts_two_way(cs, fixed.keys() - rep["followers"])
    cs, rep["passing_rows_dropped"] = _drop_passing(pm, law, cs, enters)
    cs, rep["caps_under_roads"] = _ranked_under_roads(pm, cs)
    cs, rep["wide"] = wide_rows(pm, law, cs, fixed, touch.stubs,
                                dict(getattr(airport, "role_overrides", ()) or ()))
    heads = hard_rulings(law)

    def hard_chords() -> list[tuple[int, int, float, float]]:
        return [(r.a, r.b, r.d, r.cap) for r in cs.diffs
                if r.source.generator != GEN_GS and ruling_head(r) in heads]
    cs, rep["released"] = pad_grade_release(pm, cs, [
        *pad_road_reach(pm, law, fixed), *wide_place_reach(
            pm, law, fixed, rep, hard_chords(), [b.vertices for b in rep["wide"]["bodies"]],
            rep["wide"]["cap"], touch.stubs)], {RULING, RULING_CEILING})
    rep["wide"]["grades"] = sheet_grades(cs)
    pm = with_released_roads(pm, rep)
    # step 4: what the pavement's contacts add to the network the base map joins
    grade = float(law.tables.emit.road_contact.ramp_grade)
    chords = hard_chords()
    alone = pavement_windows(pm, law, fixed, None, chords, stubs=touch.stubs)
    whole = pavement_windows(pm, law, fixed, rep, chords, stubs=touch.stubs)
    visual = float(law.tables.emit.cockpit.visual_m)
    target = {next(iter(r.terms))[0]: float(r.hi) for r in cs.linears
              if r.source.ruling == RULING and len(r.terms) == 1}
    served = served_levels(pm, groups, touched, target, whole)
    pads = {v: z + y for b, z in served.items() for v, y in groups[b].at.items()}
    n = len(rep["holds"])
    built = pavement_windows(pm, law, {**fixed, **pads}, {**rep, "holds": [*rep["holds"], *(
        (c.v, (1.0 - c.t) * pads[c.a] + c.t * pads[c.b], c.cap * c.d, pm.faces[c.other].ref)
        for c in rep["welds"] if c.a in pads)]}, chords, grade, touch.stubs)
    lift: dict[int, float] = {}
    for v, t in target.items():
        w, b = whole.get(v), built.get(v)
        if b is None or (w is not None and w.short_m > visual):
            continue
        lead = b.lo_at in pads or b.lo_at < -n           # a free pad's roads
        before = alone[v].lo if v in alone else float("-inf")
        z = (min(b.lo, w.hi if w is not None else b.lo)
             if lead or w.lo > before + visual else w.lo - visual)
        if z > t:
            lift[v] = z
    # a road vertex on a free pad's rim is the pad's: open to its served level
    lift.update({v: z for v, z in pads.items() if z > target.get(v, z)})
    cs, rep["raised"] = raise_targets(cs, lift, visual, touch.stubs)
    target.update(lift)
    rep["lifted"] = {v: (lift[v], whole[v].lo_at) for v in lift if v in whole}
    rep["served"] = served
    rep["windows"], rep["stubs"], rep["fixed"] = whole, touch.stubs, fixed
    rep["design_tol_m"] = float(design(law).hard_tol_m)
    rep["unserved"] = unserved_pads(
        groups, rep["followers"], rep["welds"],
        (r for r in cs.rows() if ruling_head(r) in heads), rep["design_tol_m"])
    return (ConstraintSet.from_rows([*cs.rows(), *rows]),
            _lot_targets(pm, law, rep, target), rep)


def with_released_roads(pm, rep: _t.Mapping):
    """``pm`` with the pad roads ``rep`` released above the cap (13e), by face,
    and the wide places' pairs at their grades (12-12o)."""
    pairs = (rep.get("wide") or {}).get("grades")
    if not (rep.get("released") or pairs):
        return pm
    return _dc.replace(pm, pad_road_released={
        int(f): (r["pad"], float(r["run_m"]), float(r["grade"]))
        for r in rep["released"] for f in r["faces"]},
        wide_pairs={(int(a), int(b)): float(g) for a, b, g in pairs or ()})


def empty_windows(pm, rep: _t.Mapping) -> list[dict]:
    """One record per pair of fixed holders no surface within the caps joins:
    the worst vertex, the two levels, the run between them and the grade it
    would need (the F3 list; the proof of a flag)."""
    worst: dict[tuple, dict] = {}
    for v, w in rep["windows"].items():
        if w.short_m <= rep["design_tol_m"]:
            continue
        hi, lo = (holder_name(pm, rep, u) for u in (w.lo_at, w.hi_at))
        run = w.lo_run + w.hi_run
        z_hi, z_lo = (holder_level(rep, u) for u in (w.lo_at, w.hi_at))
        r = worst.setdefault((hi, lo), {"vertices": 0, "short_m": -1.0})
        r["vertices"] += 1
        if w.short_m > r["short_m"]:
            r.update(upper=hi, lower=lo, v=v, short_m=round(w.short_m, 3),
                     upper_m=round(z_hi, 3), lower_m=round(z_lo, 3), run_m=round(run, 2),
                     grade=round((z_hi - z_lo) / run, 4) if run > 0.0 else None)
    return sorted(worst.values(), key=lambda r: -r["short_m"])


def holder_level(rep: _t.Mapping, u: int) -> float:
    """The level of a window's holder: a fixed vertex, or (negative) the
    ``-1 - k``-th hold."""
    return rep["fixed"][u] if u >= 0 else rep["holds"][-1 - u][1]


def holder_name(pm, rep: _t.Mapping, u: int) -> str:
    """The ring a window's holder stands on."""
    if u < 0:
        return str(rep["holds"][-1 - u][3])
    fs = sorted((pm.faces[f] for f in pm.vertices[u].incident_faces if f in pm.faces),
                key=lambda f: (f.role != "building", is_gap_ref(f.ref), f.role, str(f.ref)))
    return f"{fs[0].role}:{str(fs[0].ref).split('#')[0]}" if fs else f"vertex:{u}"


def _wide_lines(pm, rep: _t.Mapping, to_ll) -> _t.Iterator[str]:
    """The wide places: the counts, and every place released over its cap."""
    w = rep["wide"]
    yield (f"  wide places (12-12o): {len(w['bodies'])} of "
           f"{sum(b.polygon.area for b in w['bodies']):.0f} m2, "
           f"{sum(len(b.vertices) for b in w['bodies'])} vertices, {w['pairs']} pairs at one "
           f"grade ({w['stub']} on a stub's vertex); left out: {w['two_fixed']} between two "
           f"fixed feet, {w['walls']} across a wall")
    for r in (r for r in rep["released"] if "vertices" in r):
        lat, lon = to_ll(*pm.vertices[r["far_v"]].xy)
        yield (f"  WIDE PLACE released to {100 * r['grade']:.1f} % (12-12o (6)): {r['far']} over "
               f"{r['pad']} {r['rise_m']:+.2f} m, {r['run_m']:.1f} m apart, short "
               f"{r['remainder_m']:.2f} m at {100 * r['cap']:.0f} %, at {lat:.6f},{lon:.6f} "
               f"({len(r['vertices'])} vertices)")


def _lines(pm, rep: _t.Mapping, to_ll, storey: float) -> _t.Iterator[str]:
    """The report's lines: the counts, every empty window, every road lifted
    over 0.5 m by its holder, every podium edge over a storey."""
    yield (f"connected pavement (12-12c): {rep['rows']} rows ({len(rep['meets'])} "
           f"pavement|pavement, {len(rep['holds'])} on a fixed holder); pad contacts "
           f"{len(rep['touches'])} touching, {len(rep['alongside'])} alongside; "
           f"{len(rep['stubs'])} stub vertices; {rep['passing_rows_dropped']} rows to a pad "
           f"only passed dropped; {rep['contacts_two_way']} road contact rows two-way; "
           f"{rep['caps_under_roads']} piece caps ranked under the roads; "
           f"ramp targets raised {rep['raised']}; {len(rep['welds'])} weld rows to free pads, "
           f"{len(rep['followers'])} free-pad vertices with no level of their own, "
           f"{len(rep['served'])} groups served")
    yield f"  free pads whose roads cannot serve one level: {len(rep['unserved'])}"
    for b, lo, hi, *both in rep["unserved"]:
        yield (f"    {b}: at least {lo:.2f}, at most {hi:.2f} ("
               + " | ".join(f"{ruling_head(r)} {' '.join(r.source.inputs)}" for r in both) + ")")
    yield from _wide_lines(pm, rep, to_ll)
    for r in (r for r in rep["released"] if "vertices" not in r):
        yield (f"  PAD ROAD released above the cap (13e): {r['pad']} {r['rise_m']:+.2f} m over "
               f"{r['run_m']:.1f} m to {r['far']} = {100 * r['grade']:.1f} % "
               f"({', '.join(r['road'][:3])})")

    def at(v: int) -> str:
        return "%.6f,%.6f" % to_ll(*pm.vertices[v].xy)

    def way(v: int) -> str:
        return next((str(pm.faces[f].ref).split("#")[0] for f in sorted(
            pm.vertices[v].incident_faces)
            if pm.faces[f].role in ("service_road", "service_junction")), "?")
    for r in empty_windows(pm, rep):
        yield (f"  EMPTY window {r['upper']} {r['upper_m']:.2f} | {r['lower']} {r['lower_m']:.2f}: "
               f"short {r['short_m']:.2f} m over {r['run_m']:.1f} m at {at(r['v'])} "
               f"({way(r['v'])}; {r['vertices']} vertices)")
    by: dict[tuple, list] = {}
    for v, (z, u) in rep["lifted"].items():
        dem = pm.vertices[v].dem_z
        if dem is not None and z - float(dem) > 0.5:
            by.setdefault((holder_name(pm, rep, u), way(v)), []).append((z - float(dem), v, z))
    for (held, road), got in sorted(by.items(), key=lambda q: -max(q[1])[0]):
        off, v, z = max(got)
        yield (f"  LIFT {road} for {held}: {len(got)} vertices, worst target {z:.2f}, "
               f"{off:+.2f} m over its ground at {at(v)}")
    edge: dict[str, list] = {}
    for c in rep["alongside"]:
        if c.a in rep["fixed"] and pm.vertices[c.v].dem_z is not None:
            edge.setdefault(pad_block(pm.faces[c.other].ref), []).append(
                (abs(rep["fixed"][c.a] - float(pm.vertices[c.v].dem_z)), c.v))
    for block, got in sorted(edge.items(), key=lambda q: -max(q[1])[0]):
        h, v = max(got)
        if h > storey:
            yield (f"  PODIUM EDGE {block}: {len(got)} contacts pass it, median "
                   f"{statistics.median(q for q, _v in got):.2f}, worst {h:.2f} m off the "
                   f"ground at {at(v)}; no entrance known")
