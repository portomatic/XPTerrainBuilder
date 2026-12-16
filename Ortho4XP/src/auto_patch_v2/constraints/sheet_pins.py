"""THE GROUND UNDER A GRADED LEVEL FOLLOWS THE SHEET (owner RULINGS
2026-12-09l Q1; spec ``docs/specs/ldsp-wall-foot-review-20261209.md`` §3,
§4.4).

A graded level (``planar/sheet_cut``: ``<root>/p<k>#sheet``, its record in
``registries.landings`` of kind ``airport/sheet_level.SHEET_KIND``) is
pinned BETWEEN THE STAGES with its group's seat, as the seat pins a pad
(``constraints/group_seat.pin_pads``), but per vertex: at ``z0 + max(y(v),
y_join) - terrain_deck.UNDER_M``, ``y(v)`` the sheet's height at the vertex
(``SheetGrid.at``), ``y_join`` the level of the root pad it borders as the
seat reads it (its ``y_k``; the slicer's read without one).

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import typing as _t

import numpy as np

__all__ = ["sheet_pins"]


def _root_yk(seat: _t.Any, block: str) -> "float | None":
    """The seat's ``y_k`` for the root pad ``block``."""
    from ..model.planar import level_pad_ref
    return next((float(yk) for _f, ref, yk in seat.faces if level_pad_ref(ref) == block), None)


def sheet_pins(planar: _t.Any, law: _t.Any, seats: _t.Sequence[_t.Any],
               skip: _t.Container[int]) -> dict[int, tuple[_t.Any, float, str]]:
    """``vertex -> (its seat, y_k, ref)`` over every graded level's faces
    whose group has a seat (module doc), the vertices ``skip`` left out (an
    airside vertex, a stage-1 constant, a vertex another pin holds) and
    every vertex a face of another kind carries -- a road, a lot: it keeps
    its own law (a road is level across and benches into the sheet's
    bank, spec §6), the sheet's own vertices beside it hold the sheet."""
    from .pads import rigid_roles
    from ..geom.terrain_deck import UNDER_M
    from ..model.planar import SHEET_KIND, SHEET_SUFFIX, face_vertex_set, is_bank_ref
    lands = getattr(planar.registries, "landings", None) or {}
    recs = {ref + SHEET_SUFFIX: rec for ref, rec in lands.items()
            if rec.get("kind") == SHEET_KIND}
    if not recs:
        return {}
    by_gid = {int(s.gid): s for s in seats}
    rigid = frozenset(rigid_roles(law))

    def own(v: int) -> bool:
        # a vertex a flat pad of the group shares (a ramp's landing, 15f
        # (1)) is the pad's: its plane holds it, the sheet meets it
        fs = [planar.faces[q] for q in planar.vertices[v].incident_faces]
        return v not in skip and v not in out and all(f.role in rigid for f in fs) and all(
            str(f.ref) in recs or is_bank_ref(str(f.ref)) for f in fs)
    out: dict[int, tuple[_t.Any, float, str]] = {}
    for f in sorted(planar.faces.values(), key=lambda f: f.id):
        rec = recs.get(str(f.ref))
        s = by_gid.get(int(rec["gid"])) if rec is not None else None
        if s is None:
            continue
        yj = _root_yk(s, str(rec["block"]))
        yj = float(rec["y_join"]) if yj is None else yj
        vs = sorted(v for v in face_vertex_set(planar, f) if own(v))
        if not vs:
            continue
        xy = np.array([planar.vertices[v].xy for v in vs], dtype=float)
        # a RAMP (15f (1)) runs down to its lower level, never clamped up
        fl = rec.get("y_floor")
        lo = yj if fl is None else yj - (float(rec["y_join"]) - float(fl))
        y = np.maximum(rec["grid"].at(xy[:, 0], xy[:, 1]), lo) - UNDER_M
        out.update((v, (s, round(float(z), 3), str(f.ref))) for v, z in zip(vs, y, strict=True))
    return out
