"""THE AGP GROUP'S DATUM, READ ONCE BETWEEN THE STAGES (#2090; spec
``2090-agp-group-groundside-spec.md`` A4 / A5).

The pack stage predicts a group's datum on the DEM (``model/agp_group.
AgpGroup.zero_pred``: the DEM at the governor's ground point plus the chain
step).  That prediction fixes GEOMETRY only — where a plate stands, which
floor a deck joins.  The exact datum is the design surface's: between the
two stages (bound last in ``road_ramp.reach_seed_rewrite``, the one stage-2
rewrite every caller binds) :func:`datum_rewrite` reads ``z_gov``, stage 1's
triangle under the governor's ground point (``face_index.FaceIndex.
terms_at``, as ``group_level.witness_terms``), and ``delta = z_gov - DEM``.
Every row a group's geometry minted — ``Source.inputs`` holding the group
id ``agp:<row>``, or the id of a deck stack whose ``datum_group`` is the
group — has its bounds moved by ``delta``.  Where the triangle is not all
stage 1's, ``delta = 0`` (noted ``agp_datum_unread``).  No second solve.

AFTER THE SOLVE :func:`final_zero` is the only reader of a group's datum or
a joined stack's zero (the graded surface's ``agp_groups``, the bridge
rows, the rebake plan's kept decks).
"""
from __future__ import annotations

import dataclasses as _dc
import math
import typing as _t

from ..law import Law
from ..model.agp_group import AgpGroup, group_of_input
from ..model.planar import PlanarMap

__all__ = ["REPORT_KEY", "datum_rewrite", "final_zero", "pad_deltas", "published_groups",
           "stack_zero"]

#: the stage-2 report's key (``DesignReport.reach_seed[REPORT_KEY]``)
REPORT_KEY = "agp_level"


def _read(fi, levels: _t.Mapping[int, float], xy) -> float | None:
    """The design surface's z at ``xy`` on stage 1's ``levels``: its
    triangle's barycentric row, every corner stage 1's; ``None`` else."""
    terms = fi.terms_at((float(xy[0]), float(xy[1])))
    if not terms or any(int(v) not in levels for v, _w in terms):
        return None
    tot = sum(float(w) for _v, w in terms)
    if tot <= 0.0:
        return None
    return sum(float(w) * float(levels[int(v)]) for v, w in terms) / tot


def _tagged(row, gid_of_stack: _t.Mapping[str, str]) -> str | None:
    """The group a row names (its inputs: the group id, or a joined
    stack's id), or ``None``."""
    for t in getattr(row.source, "inputs", ()) or ():
        g = group_of_input(t) or gid_of_stack.get(str(t))
        if g is not None:
            return g
    return None


def datum_rewrite(planar: PlanarMap, law: Law, cs: _t.Any,
                  levels: _t.Mapping[int, float]) -> "tuple[_t.Any, dict]":
    """``(cs with every group-tagged Band / Pin moved by its delta,
    report)`` (module doc).  The report is ``{"groups": {gid: {"z_gov",
    "delta", "unread", "stage1": [member rows on stage 1's faces],
    "moved": n}}}``."""
    groups = [g for g in getattr(planar, "agp_groups", ()) or () if g.governor]
    rep: dict[str, dict] = {}
    delta: dict[str, float] = pad_deltas(planar, law, levels, rep)
    if not groups:
        linears, bands = _ramp_rewrite(planar, law, cs.linears, cs.bands, delta, rep)
        if not any(v.get("ramp_moved") for v in rep.values()):
            return cs, {"groups": rep}
        return _dc.replace(cs, bands=bands, linears=linears), {"groups": rep}
    from .face_index import FaceIndex
    fi = FaceIndex(planar, law)
    for g in groups:
        gm = g.member(g.governor)
        z = _read(fi, levels, gm.ground_xy)
        unread = z is None or g.dem_gov is None
        d = 0.0 if unread else float(z) - float(g.dem_gov)
        delta[g.id] = d
        rep[g.id] = {"z_gov": None if unread else round(float(z), 4),
                     "dem_gov": None if g.dem_gov is None else round(float(g.dem_gov), 4),
                     "delta": round(d, 4), "unread": bool(unread),
                     "why": "agp_datum_unread: the governor's triangle is not all stage 1's"
                     if unread else "",
                     "stage1": sorted(m.row for m in g.members if m.row != g.governor
                                      and _read(fi, levels, m.ground_xy) is not None),
                     "moved": 0}
    stacks = {str(st.id): str(st.datum_group)
              for st in getattr(planar, "bridge_stacks", None) or ()
              if getattr(st, "datum_group", None)}

    def _move(rows, shift):
        out = []
        for r in rows:
            g = _tagged(r, stacks)
            if g is None or g not in delta or delta[g] == 0.0:
                out.append(r)
                continue
            rep[g]["moved"] += 1
            out.append(shift(r, delta[g]))
        return tuple(out)
    bands = _move(cs.bands, lambda r, d: _dc.replace(
        r, lo=None if r.lo is None else r.lo + d, hi=None if r.hi is None else r.hi + d))
    pins = _move(cs.pins, lambda r, d: _dc.replace(r, z=r.z + d))
    linears, bands = _ramp_rewrite(planar, law, cs.linears, bands, delta, rep)
    if not any(v.get("moved") or v.get("ramp_moved") for v in rep.values()):
        return cs, {"groups": rep}
    return _dc.replace(cs, bands=bands, pins=pins, linears=linears), {"groups": rep}


def pad_deltas(planar, law, levels: _t.Mapping[int, float], rep: dict) -> dict[str, float]:
    """RULINGS 2026-12-11c (1): ``{pad seed id: delta}`` of every pad of
    record's block (``model/level_pads``) -- its stage-1 level at its datum
    column less its ``datum_pred`` (the level its exits' ramps were seeded
    from).  A block whose column stage 1 does not solve reads 0."""
    from ..model.level_pads import level_pads, pad_seed_id
    from ..model.platform import datum_vertices
    blocks = {p.block for p in level_pads(planar)}
    if not blocks:
        return {}
    dv = datum_vertices(planar, law)
    held = planar.registries.held
    out: dict[str, float] = {}
    for b in sorted(blocks):
        v = dv.get(b)
        d = (float(levels[v]) - float(held[b]["datum_pred"])
             if v is not None and v in levels else 0.0)
        out[pad_seed_id(b)] = d
        rep[pad_seed_id(b)] = {"delta": round(d, 4), "unread": v is None or v not in levels}
    return out


def _ramp_rewrite(planar, law, linears, bands, delta: _t.Mapping[str, float], rep: dict):
    """#2090 B8 (census row 13): ``(linears, bands)`` with the §37 (6)
    target of every vertex of ``PlanarMap.road_ramp_group`` moved to
    ``max(floor, t + delta)`` and its hard ceiling to that plus ``[cockpit]
    visual_m``.  For ``delta > 0`` the ramp's foot is short by at most
    ``delta`` (listed ``agp_ramp_foot_m``)."""
    from .road_ramp import GEN, RULING, RULING_CEILING
    grp = getattr(planar, "road_ramp_group", None) or {}
    if not grp:
        return linears, bands
    vis = float(law.tables.emit.cockpit.visual_m)

    def _vertex(r, ruling: str) -> "int | None":
        if r.source.generator != GEN or r.source.ruling != ruling or not r.source.inputs:
            return None
        tag = str(r.source.inputs[0])
        return int(tag[7:]) if tag.startswith("vertex:") and int(tag[7:]) in grp else None
    new_t: dict[int, float] = {}
    out_l = []
    for r in linears:
        v = _vertex(r, RULING)
        g = grp[v][0] if v is not None else None
        if g is None or not delta.get(g) or r.lo is None:
            out_l.append(r)
            continue
        t = max(float(grp[v][1]), float(r.lo) + float(delta[g]))
        new_t[v] = t
        out_l.append(_dc.replace(r, lo=t, hi=t))
        rep[g]["ramp_moved"] = rep[g].get("ramp_moved", 0) + 1
        if delta[g] > 0.0:
            rep[g]["agp_ramp_foot_m"] = round(float(delta[g]), 4)
    out_b = [(_dc.replace(r, hi=new_t[v] + vis) if (v := _vertex(r, RULING_CEILING)) in new_t
              else r) for r in bands]
    return tuple(out_l), tuple(out_b)


def final_zero(group: AgpGroup, report: "_t.Mapping | None") -> dict[str, _t.Any]:
    """AFTER THE SOLVE, the one reader of a group's datum (A5): ``{"z_gov",
    "delta", "unread", "datum": {row: z}}`` — each member's datum is its
    predicted zero plus the group's delta.  An unpredicted group (no
    governor) reads ``None`` throughout."""
    r = ((report or {}).get("groups") or {}).get(group.id) or {}
    d = float(r.get("delta") or 0.0)
    datum = {}
    for m in group.members:
        z = group.zero_pred(m.row)
        datum[m.row] = None if z is None else round(z + d, 4)
    z_gov = r.get("z_gov")
    if z_gov is None and group.governor is not None:
        z_gov = datum.get(group.governor)
    return {"z_gov": z_gov, "delta": round(d, 4), "unread": bool(r.get("unread", True)),
            "datum": datum, "stage1": list(r.get("stage1") or ())}


def stack_zero(st: _t.Any, groups: _t.Sequence[AgpGroup], report: "_t.Mapping | None"
               ) -> float:
    """A joined deck stack's final zero (its predicted zero plus its
    group's delta, A5); any other stack's own zero."""
    gid = getattr(st, "datum_group", None)
    g = next((g for g in groups if g.id == gid), None) if gid else None
    if g is None:
        return float(st.zero_z)
    return float(st.zero_z) + float(final_zero(g, report)["delta"])


def published_groups(groups: _t.Sequence[AgpGroup], report: "_t.Mapping | None"
                     ) -> list[dict[str, _t.Any]]:
    """The graded surface's ``agp_groups`` (A5): per group its id, governor,
    ``z_gov``, ``delta``, per member its row, index, resource, ground point,
    datum and whether it reads as airside or stands on stage 1's faces
    (A7: never moved), the joins with their votes, the deck joins and the
    plates."""
    out = []
    for g in groups:
        fz = final_zero(g, report)
        out.append({
            "id": g.id, "governor": g.governor, "why": g.why,
            "z_gov": fz["z_gov"], "delta": fz["delta"], "unread": fz["unread"],
            "members": [{"row": m.row, "index": m.index, "resource": m.resource,
                         "ground": [m.ground_ll[0], m.ground_ll[1]],
                         "step": m.step, "datum": fz["datum"].get(m.row),
                         "airside": m.row in g.airside,
                         "stage1": m.row in fz["stage1"],
                         "airside_m": None if not math.isfinite(m.airside_m)
                         else m.airside_m} for m in g.members],
            "joins": [{"a": j.a, "b": j.b, "step": j.step, "votes": j.votes,
                       "rival": j.rival, "contact": list(j.contact_ll)} for j in g.joins],
            "deck_joins": [dict(d) if isinstance(d, _t.Mapping) else _record(d, fz)
                           for d in g.deck_joins],
            "plates": [dict(p) if isinstance(p, _t.Mapping) else _record(p, fz)
                       for p in g.plates]})
    return out


def _record(x: _t.Any, fz: _t.Mapping) -> dict:
    """A deck join's / plate's published record (its own ``published``)."""
    pub = getattr(x, "published", None)
    return pub(float(fz["delta"])) if callable(pub) else {}
