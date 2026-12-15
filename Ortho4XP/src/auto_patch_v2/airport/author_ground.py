"""THE AUTHOR'S OWN GROUND UNDER A LEVEL (one-pad architecture review
2026-12-15 §3 witness (1); owner RULINGS 2026-12-15b addendum 2, 2026-12-07a
(2), 2026-12-07d principle 10).

Owner 2026-12-15T05:18Z: "Compare level counts with the pack author's own
mesh around large object clusters."  A pack ships its ground as TERRAIN
MODELS (``Airport.terrain_models``: ``(id, def path, TerrainModel, lift)``;
``airport/terrain_model``): a trench, a cutting, an underpass floor the
author laid as an object.  A lower level of a group more than a storey
below our ground is accepted when the author's ground agrees with it:

* both are read in the PACK'S OWN FRAME (RULINGS 2026-12-13d, ``airport/
  group_frame``): a terrain model's surface stands at ``y + lift`` over the
  pack's ground (its authored plan surfaces, ``terrain_model.plan_grid``:
  the lowest and the highest per cell), the level at ``y + offset`` (the
  group's frame zero over the pack's ground, ``group_frame.
  reference_lift``) -- never our DEM, never a model's seat on it;
* the level's cells lie at least :data:`COVER_MIN` over terrain models, and
  over them the median distance from the level to the nearest authored
  surface is within the witness bar (``level_witness.AGREE_M``).

MEASURED (lane lonepad, LGAV capture, terrain models named): the station
group's -7.29 level (652 m2) lies wholly over the pack's trench model,
whose floor there stands at -7.76: 0.47 m, inside the 0.5 m bar.

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import typing as _t

import numpy as np

__all__ = ["COVER_MIN", "AuthorGround"]

#: the least share of a level's cells over a terrain model for the
#: author's ground to witness it
COVER_MIN = 0.5


class AuthorGround:
    """The airport's terrain models' authored surfaces, read at frame
    points (module doc); empty -- witnessing nothing -- without any."""

    def __init__(self, airport: _t.Any) -> None:
        from .terrain_model import plan_grid
        self.rows: list[tuple[_t.Any, _t.Any, float]] = []
        for row in getattr(airport, "terrain_models", ()) or ():
            m = row[2]
            if m is None:
                continue
            g = plan_grid(getattr(m, "file", "") or getattr(m, "path", ""))
            if g is not None:
                self.rows.append((m, g, float(row[3] or 0.0)))

    def __bool__(self) -> bool:
        return bool(self.rows)

    def nearest(self, e: np.ndarray, n: np.ndarray, y: float) -> np.ndarray:
        """Per frame point ``(e, n)`` the distance from height ``y`` (pack
        frame) to the nearest authored surface over it; ``nan`` over none."""
        from ..geom.place_matrix import unplace
        e, n = np.asarray(e, float), np.asarray(n, float)
        out = np.full(len(e), np.nan)
        for m, g, lift in self.rows:
            x, z = unplace(m.xy, m.heading, e, n)
            i, j, ok = g.cell_of(x, z)
            if not ok.any():
                continue
            d = np.minimum(np.abs(g.bot[i[ok], j[ok]] + lift - y),
                           np.abs(g.top[i[ok], j[ok]] + lift - y))
            out[ok] = np.fmin(out[ok], d)
        return out

    def agrees(self, e: np.ndarray, n: np.ndarray, y: float, agree_m: float) -> bool:
        """Does the author's ground witness a level at ``y`` (pack frame)
        over the points ``(e, n)`` (module doc)?"""
        if not self.rows or not len(e):
            return False
        d = self.nearest(e, n, y)
        over = np.isfinite(d)
        return bool(over.mean() >= COVER_MIN and np.median(d[over]) <= agree_m)
