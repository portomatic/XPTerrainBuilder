"""THE GROUP SEAT'S FLOOR READS (``constraints/group_seat`` rules 1 and
3b): the floor zero each group owning rows written whole at an object
floor's cut stands on, and which frame points stand on a floor body of the
footprint view's outline.  Read here, in ``airport``, and handed to the
seat by the orchestrator: ``constraints`` may not import ``airport``
(M0 §1, ``test_dependency_direction``)."""
from __future__ import annotations

import typing as _t
from collections import Counter

import numpy as np

from . import object_floor as _of
from . import terrain_shaped as _ts
from .outline_support import reader

__all__ = ["floor_body", "floor_reads", "floor_zeros"]


def floor_reads(planar: _t.Any, airport: _t.Any, law: _t.Any) -> tuple:
    """``(floor_zeros, floor_body)`` of ``airport``'s seated (non-excepted)
    group records over ``planar``, the seat's ``floor_reads``."""
    from ..law.tables import storey_m
    seat = [r for r in getattr(airport, "group_records", None) or () if not r.excepted]
    return floor_zeros(planar, seat), floor_body(airport, storey_m(law))


def floor_zeros(planar: PlanarMap, recs: _t.Sequence[_t.Any]) -> dict[int, float]:
    """``gid -> F``: the zero the pack cut of an object floor was read from,
    ``E - offset``, of every group owning a row written whole at it (module
    doc, rule 1; a row cut between groups is its largest group's), the
    value most of its rows give."""
    floors = tuple(getattr(planar, "object_floors", ()) or ())
    if not floors:
        return {}
    at = {str(r["id"]): float(r["elevation"]) for r in _of.seat_records(floors)
          if r.get("seat") in (_ts.OBJECT_FLOOR_SEAT, _of.FRAME_SEAT)}
    best: dict[str, tuple[int, int, float]] = {}
    for rec in recs:
        for m in rec.members:
            row = str(m.row)
            if row in at and len(m.pids) > best.get(row, (-1,))[0]:
                best[row] = (len(m.pids), int(rec.gid), at[row] - float(m.offset_m))
    votes: dict[int, Counter] = {}
    for _n, gid, f in best.values():
        votes.setdefault(gid, Counter())[round(f, 3)] += 1
    return {g: max(c.items(), key=lambda kv: (kv[1], kv[0]))[0] for g, c in votes.items()}


def floor_body(airport: _t.Any, storey: float) -> "_t.Callable | None":
    """``f(e, n) -> bool`` per frame point: it stands on a body of the
    footprint view's outline that is neither a hanging line nor raised nor
    carried over ``storey`` (``airport/outline_support``, read as the link
    test reads it); ``None`` for a view drawn without the support."""
    drawn = getattr(getattr(getattr(airport, "partition", None), "footprint", None),
                    "outline", None)
    read = reader(getattr(drawn, "support", ()) or ()) if drawn is not None else None
    if read is None:
        return None
    g = drawn.grid

    def on(e: np.ndarray, n: np.ndarray) -> np.ndarray:
        rows, cols = g.cells(e, n, g.step)
        body, raised, carried = read(rows, cols)
        return body & ~(raised > storey) & ~(carried > storey)
    return on
