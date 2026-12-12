"""THE WIDTH OF A PAVED SHAPE at its widest place.

* :func:`inscribed_width_m` — the face's WIDTH, the diameter of its maximum
  inscribed circle (RULINGS 2026-09-14g item 4: never ``2 A / P``).  Moved
  down from ``planar/overlay`` so ``classify`` can read it; ``overlay``
  re-exports it under its old name."""
from __future__ import annotations

import shapely
from shapely.geometry import Polygon

from .item_memo import ItemMemo

__all__ = ["inscribed_width_m"]

def inscribed_width_m(poly: Polygon, tol: float = 0.01) -> float:
    """THE WIDTH OF A FACE: twice the radius of its MAXIMUM INSCRIBED
    CIRCLE — the diameter of the largest disc the shape holds, i.e. how
    wide it is at its WIDEST place.

    Deliberately NOT ``2 A / P``, which is a mean-width proxy: a shape
    with one fat end and a long tail reads narrow under the proxy while
    holding a wide disc, and on the owner's 1.0.331 HECA patch the proxy
    called 153 zone faces narrower than 3 m where the inscribed circle
    calls 42 (RULINGS 2026-09-14g item 4 — "use the INSCRIBED circle")."""
    if poly is None or poly.is_empty or poly.area <= 0.0:
        return 0.0
    # #2206: one answer per shape across the build's prefix runs (a face the
    # late map shares with the main pass is the same WKB)
    return _WIDTHS.get((shapely.to_wkb(poly), float(tol)),
                       lambda: _inscribed_width(poly, tol))


def _inscribed_width(poly: Polygon, tol: float) -> float:
    try:
        return 2.0 * float(shapely.maximum_inscribed_circle(poly, tol).length)
    except Exception:                                      # pragma: no cover
        return 0.0


#: the widths answered, by the shape's WKB (``geom/item_memo``)
_WIDTHS = ItemMemo("proportions.inscribed_width_m")
