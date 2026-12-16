"""A LOT ONLY ON EVIDENCE; GROUNDSIDE PAVEMENT DEFAULTS TO ROAD (owner
2026-11-26T23:48Z, #2283 EKVG: "Probably we should default to road, and
only go to the more strict lot grading when we have more evidence to be
sure an area is a lot"; spec ``Ortho4XP/docs/specs/lot-evidence-default-road-20261126.md``).

A groundside face is graded under the LOT law (``parking_lot``, 5 %) only
when something says cars park on it.  The witnesses, strongest first:

* ``E1`` a mapped car park: OSM ``amenity=parking`` over at least
  ``[lot] parking_cover_fraction`` of the source page (``sources``);
* ``E2`` a mapped parking aisle inside the page (``sources``);
* ``E3`` parked cars: at least ``[car_lots] min_cars`` of the pack's
  parked-car objects seated on the ground inside the face (owner RULINGS
  2026-11-16p "use cars to identify lots"; ``car_lot.seated_cars``).

A road reaching a page, a road centreline inside it, or no reading at all
(§110) is NOT a witness: those faces are the DEFAULT ROAD
(``open_default.unclassified_groundside_role``) -- a ribbon by its
proportions is ``service_road``, any other shape the road-law plate
``groundside_pavement`` (10 %, 2 % across).  MEASURED EKVG ``dsf:pol23``
(the access road and its roundabout, 324 m over DEM 78.8-93.4 m, no car,
no OSM parking): §110 made it a 5 % lot that could not meet its ground."""
from __future__ import annotations

import numpy as np
import shapely

from .rules import Rules

__all__ = ["LotCars", "cars_evidence", "mapped_evidence", "class_gap_pieces"]


class LotCars:
    """The pack's ground-seated parked cars, read once per classification."""

    def __init__(self, anchors: np.ndarray, min_cars: int) -> None:
        self.anchors = np.asarray(anchors, dtype=float).reshape(-1, 2)
        self.min_cars = max(int(min_cars), 1)

    @classmethod
    def of(cls, airport, rules: Rules) -> "LotCars":
        """The cars of ``airport`` (``car_lot.seated_cars``)."""
        from .car_lot import seated_cars
        return cls(seated_cars(airport, rules), rules.car_lots.min_cars)

    def on(self, face) -> int:
        """How many of the cars stand inside ``face``."""
        if not len(self.anchors) or face is None or face.is_empty:
            return 0
        return int(shapely.contains_xy(face, self.anchors[:, 0], self.anchors[:, 1]).sum())


def mapped_evidence(parking_cover: float, aisle_m: float, road_m: float, half_perim_m: float,
                    rules: Rules) -> str:
    """``E1`` / ``E2``: the witness string of mapped parking (OSM) over a
    face -- the fraction under ``amenity=parking``; a parking aisle inside
    it, where ``road_m`` of mapped road and aisle runs through it -- or ``""``."""
    lot = rules.lot
    if parking_cover >= lot.parking_cover_fraction:
        return f"E1: amenity=parking covers {parking_cover:.0%}"
    if aisle_m > 0.0 and road_m >= lot.min_road_fraction * half_perim_m:
        return f"E2: OSM parking aisle {aisle_m:.0f} m inside"
    return ""


def class_gap_pieces(cells: list, airport, ev, rules: Rules) -> dict[str, int]:
    """PACK PAVEMENT THAT IS NOT AIRSIDE IS ROAD OR PARKING LOT, AND IS
    GRADED AS ONE (owner RULINGS 2026-12-12b): every §53 gap piece of
    ``cells`` takes, in place, the role THE ONE CLASSIFIER gives it
    (``open_default.unclassified_groundside_role``) on the witnesses above
    read over the piece itself -- ``parking_lot`` on one, the default road's
    plate without.  It stays a piece (its ref and kind): never re-kinded a
    ribbon by its shape, and not marked :data:`~.open_default.
    DEFAULT_ROAD_KEY`, whose arrangement plate is a main-map lot's."""
    import dataclasses as _dc

    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from shapely.strtree import STRtree

    from ..model.planar import is_gap_ref
    from .open_default import DEFAULT_ROAD_KEY, LOT_ROLE, unclassified_groundside_role
    from .sources import _inside_length
    idx = [i for i, c in enumerate(cells) if is_gap_ref(c.ref)]
    stats = {"gap_pieces_lot": 0, "gap_pieces_default_road": 0}
    if not idx:
        return stats
    parking = unary_union([p for _i, p in ev.parking_polys]) if ev.parking_polys else Polygon()
    aisles = [c.line for c in ev.road_chains if c.aisle]
    roads = [c.line for c in ev.road_chains]
    aisle_tree = STRtree(aisles) if aisles else None
    road_tree = STRtree(roads) if roads else None
    cars = LotCars.of(airport, rules)
    for i in idx:
        c = cells[i]
        face = Polygon(c.ring, c.holes)
        road_m = sum(p.length for p in _inside_length(face, road_tree, roads))
        witness = mapped_evidence(
            face.intersection(parking).area / face.area if not parking.is_empty else 0.0,
            sum(p.length for p in _inside_length(face, aisle_tree, aisles)), road_m,
            0.5 * face.length, rules) or cars_evidence(face, cars)
        role, why = unclassified_groundside_role(
            face, rules, road_reached=road_m > 0.0, lot_evidence=witness, shape=False)
        why.pop(DEFAULT_ROAD_KEY, None)
        # the mint's §59 (2) verdict stands: ``road_evidence`` is the road
        # BY EVIDENCE an apron-touching piece was minted on, never the
        # classifier's "a road reaches it" (which read 0.0 over it)
        if "road_evidence" in c.evidence:
            why.pop("road_evidence", None)
        cells[i] = _dc.replace(c, role=role, evidence={**c.evidence, **why})
        stats["gap_pieces_lot" if role == LOT_ROLE else "gap_pieces_default_road"] += 1
    return stats


def cars_evidence(face, cars: "LotCars | None") -> str:
    """``E3``: the witness string when at least ``min_cars`` parked cars
    stand on ``face``, else ``""``."""
    if cars is None:
        return ""
    n = cars.on(face)
    return f"E3: {n} parked cars on it" if n >= cars.min_cars else ""
