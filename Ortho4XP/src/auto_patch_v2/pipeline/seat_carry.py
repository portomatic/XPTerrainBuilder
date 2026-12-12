"""THE GROUP SEATS CARRIED ONTO THE LAST STAGES' MAP (found by lane
lb12g3b, 2026-12-08: the build's last stages dropped them).

``constraints/group_seat`` seats the groups between the BASE solve's
stages; its report (``DesignReport.reach_seed["group_seat"]``) names the
base map's vertices (a seat stage 2 placed: ``datum`` = [vertex, y_k])
and faces (``faces`` = [[face, ref, y_k]]).  The last stages solve a new
map (``pipeline/late_stage``: one derive on the full classification), so
their report has no ``group_seat`` and the base's ids name other vertices
there.  MEASURED (PHLI replay of the build's flow, ``--gap-free`` then
``--late-from``): 289 group records, 0 seated in the rebake plan.

:func:`carry_seat_report` reads the base's report onto the full map by the
canonical join (a vertex by its coordinate, ``late_stage``'s; a face by its
ref and ring, ``car_lot_stage.carry_published``'s); a datum or face the
full map lacks is dropped and counted (``lost``).

Nothing here names an airport."""
from __future__ import annotations

import typing as _t

__all__ = ["carry_seat_report"]


def _face_key(pm, f) -> tuple:
    from ..model.planar import face_cycles
    return (str(f.ref), frozenset(tuple(pm.vertices[v].xy)
                                  for cyc in face_cycles(pm, f) for v in cyc))


def carry_seat_report(report: "_t.Mapping[str, _t.Any] | None", pm_from, pm_to
                      ) -> "dict | None":
    """``report`` (the base's ``group_seat``) with its vertex and face ids
    read on ``pm_to`` (module doc); ``report["carried"]`` counts the
    datums and faces joined and lost.  ``None`` stays ``None``."""
    if not report:
        return None if report is None else dict(report)
    at = {tuple(v.xy): i for i, v in pm_to.vertices.items()}
    by_key = {_face_key(pm_to, f): f.id for f in pm_to.faces.values()}
    face_memo: dict[int, "int | None"] = {}

    def face(fid: int) -> "int | None":
        if fid not in face_memo:
            f = pm_from.faces.get(int(fid))
            face_memo[fid] = None if f is None else by_key.get(_face_key(pm_from, f))
        return face_memo[fid]
    n = {"datum": 0, "datum_lost": 0, "faces": 0, "faces_lost": 0}
    seats = []
    for r in report.get("seats") or ():
        r = dict(r)
        if r.get("datum") is not None:
            v, y = r["datum"]
            got = at.get(tuple(pm_from.vertices[int(v)].xy)) if int(v) in pm_from.vertices \
                else None
            if got is None:
                r.pop("datum")
                n["datum_lost"] += 1
            else:
                r["datum"] = [got, y]
                n["datum"] += 1
        faces = []
        for fa in r.get("faces") or ():
            got = face(int(fa[0]))
            if got is None:
                n["faces_lost"] += 1
            else:
                faces.append([got, *list(fa)[1:]])
                n["faces"] += 1
        if "faces" in r:
            r["faces"] = faces
        seats.append(r)
    return {**dict(report), "seats": seats, "carried": n}
