"""RULINGS 2026-12-15e: a pad stops at a span's abutments; the span is read
on the group's underside (water) map; the mapped bridge names its road deck."""
from types import SimpleNamespace as NS

import numpy as np
from auto_patch_v2.classify.pad_span_cut import SPAN_TRIMMED, trim_spans
from shapely.geometry import box


def _law():
    tn = NS(admitted_values=["yes"], lane_width_m=3.5, default_lanes=2)
    return NS(tables=NS(structures=NS(tunnel=tn, basin=NS(contact_band_m=0.3))))


class _Water:
    """A 100 x 100 m map on a 1 m grid centred on the origin: a deck 6 m
    wide (x -3..3) from abutment y -30 to abutment y 30, its underside
    ``lifted`` over its posts' base; elsewhere a floor resting on its base."""

    step = 1.0

    def __init__(self, lifted: float = 6.0):
        c = np.arange(-50, 50) + 0.5
        self.e, self.n = np.meshgrid(c, c[::-1])
        deck = (np.abs(self.e) < 3.0) & (np.abs(self.n) < 30.0)
        self.under = np.zeros(self.e.shape)
        self.ubase = np.where(deck, -lifted, 0.0)
        self.edge = np.full(self.e.shape, np.nan)

    def centres(self, ii, jj):
        return self.e[ii, jj], self.n[ii, jj]


def _deck_way(tags=None):
    return NS(points=[(0.0, -30.0), (0.0, 30.0)],
              tags=tags or {"highway": "tertiary", "bridge": "yes", "layer": "1"})


def _below(tags=None):
    """A way crossing under the deck at grade."""
    return NS(points=[(-100.0, 0.0), (100.0, 0.0)], tags=tags or {"railway": "rail"})


def _trim(ways, water=None):
    ap = NS(osm_ways=list(ways), water={("k",): water or _Water()})
    return trim_spans([box(-50, -50, 50, 50)], ap, _law())


def test_a_raised_road_deck_a_rail_passes_under_is_cut_from_abutment_to_abutment():
    out = _trim([_below(), _deck_way()])
    assert len(out) == 1
    assert abs(out[0].area - (100 * 100 - 6.0 * 60)) < 1e-6
    # the pad's edge stands at each abutment: whole beyond them
    assert out[0].contains(box(-3.0, 31.0, 3.0, 49.0))
    assert out[0].contains(box(-3.0, -49.0, 3.0, -31.0))
    assert not out[0].intersects(box(-2.9, -29.0, 2.9, 29.0))
    assert SPAN_TRIMMED["spans"] == 1


def test_a_raised_part_with_nothing_under_it_keeps_its_pad():
    for ways, water in (((_deck_way(),), None),
                        ((_below(),), None),                    # a canopy: no road on it
                        ((_deck_way(), _below({"railway": "rail", "bridge": "yes"})), None),
                        ((_deck_way(), _below({"railway": "rail", "tunnel": "yes"})), None),
                        ((_deck_way(), _below({"aeroway": "taxiway"})), None),
                        ((_deck_way(), _below()), _Water(lifted=0.1))):   # resting
        out = _trim(ways, water)
        assert len(out) == 1 and abs(out[0].area - 10000.0) < 1e-6, ways
