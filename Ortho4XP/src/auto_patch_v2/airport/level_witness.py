"""WHICH OF A GROUP'S LEVELS MOVE THE GROUND (spec
``beta12-seating-core-20261207`` §3.4; owner RULINGS 2026-12-07a (2)/(3),
2026-12-07d principles 7 and 10).

Owner 2026-12-07T16:14Z (12-07a (2)): ground may move up to one storey to
follow a pack on the model alone; beyond one storey only when an
independent witness agrees; otherwise the pack stays as authored and the
site is listed.  (3): an upper floor with nothing beneath raises the ground
only with a second witness.

Judged before the solve on a pre-solve zero ``z0*`` (the caller's: an
airside group's DEM under its door stations less the door line, else the
median ``ground - y`` over its root contact cells), per level:

* ``move`` = ``|z0* + y - median(DEM over the level's footprint)|``;
* the ROOT is accepted;
* a LOWER level moving the ground less than a storey is accepted on the
  model alone (witness ``none``);
* a lower level moving it a storey or more, and every UPPER level, is
  accepted only with ONE witness, the first of: ``terrain`` (the DEM median
  along the level's perimeter within ``agree_m`` of ``z0* + y``),
  ``airside`` (the level has an airside-facing stretch: an airside-facing
  cell of its footprint whose authored bottom lies within ``agree_m`` of
  the level -- the root's facade is no witness for a floor above it),
  ``connector`` (a long connector's end lands on the footprint at a height
  within ``agree_m`` of ``z0* + y``, read from the other group's ``z0*``);
  ``author`` (the pack author's own ground, a terrain model, agrees with
  the level in the pack's frame: ``airport/author_ground``; one-pad
  review 2026-12-15 §3 witness (1));
  ``pavement`` (a groundside road or lot meeting the outline) is a planar
  fact the seat reads at G2 -- never claimed here;
* otherwise not accepted (``unwitnessed``): no pad for it, the group stays
  rigid at its zero, the level listed with its place, height, area and move.

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import typing as _t

import numpy as np

__all__ = ["AGREE_M", "judge"]

#: a witness agrees within this (m; §3.4 "within 0.5 m", the ground bar)
AGREE_M = 0.5


def _median(v: np.ndarray) -> "float | None":
    v = np.asarray(v, float)
    v = v[np.isfinite(v)]
    return float(np.median(v)) if len(v) else None


def _rim(cells: np.ndarray, g: _t.Any) -> np.ndarray:
    """The footprint's own perimeter cells (indices into the group's)."""
    m = np.zeros(g.shape, dtype=bool)
    m[g.gi[cells], g.gj[cells]] = True
    p = np.pad(m, 1)
    inner = p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return g.at[m & ~inner]


def judge(level: _t.Any, z0: "float | None", c: _t.Any, g: _t.Any, dem: np.ndarray,
          airside: np.ndarray, ends: _t.Sequence[tuple[float, float, float]],
          storey: float, author: "_t.Callable[[np.ndarray, float], bool] | None" = None
          ) -> tuple[str, bool, str, "float | None"]:
    """``(witness, accepted, why, move)`` of one non-root level
    (``underside_levels._WaterLevel``; module doc).  ``dem`` the DEM per
    group cell (``nan`` unread), ``airside`` a bool per group cell, ``ends``
    ``(e, n, z)`` of every connector end the caller placed with its other
    group's pre-solve zero; ``author(cells, y)``: does the author's ground
    witness a level at ``y`` over those cells (``None``: no terrain model)."""
    cells = np.asarray(level.cells, dtype=np.int64)
    if z0 is None or not len(cells):
        return "none", False, "unread", None
    want = z0 + float(level.y)
    ground = _median(dem[cells])
    move = None if ground is None else round(abs(want - ground), 3)
    if level.kind == "lower" and move is not None and move < storey - 1e-9:
        return "none", True, "model", move
    rim = _median(dem[_rim(cells, g)])
    if rim is not None and abs(rim - want) <= AGREE_M:
        return "terrain", True, "terrain", move
    face = cells[airside[cells]]
    if bool(np.any(np.abs(c.h[face] - float(level.y)) <= AGREE_M)):
        return "airside", True, "airside", move
    if len(ends):
        e = np.array([x[0] for x in ends])
        n = np.array([x[1] for x in ends])
        on = g.covers(cells, e, n)
        if any(abs(float(ends[k][2]) - want) <= AGREE_M for k in np.nonzero(on)[0]):
            return "connector", True, "connector", move
    if author is not None and author(cells, float(level.y)):
        return "author", True, "author", move
    return "none", False, "unwitnessed", move
