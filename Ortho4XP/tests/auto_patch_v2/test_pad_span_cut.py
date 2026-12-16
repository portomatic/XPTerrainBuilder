"""RULINGS 2026-12-15e: a pad stops at a span's abutments."""
from types import SimpleNamespace as NS

from auto_patch_v2.classify.pad_span_cut import SPAN_TRIMMED, trim_spans
from shapely.geometry import box


def _law():
    tn = NS(admitted_values=["yes"], lane_width_m=3.5, default_lanes=2)
    return NS(tables=NS(structures=NS(tunnel=tn)))


def _deck(tags=None):
    """A road bridge from abutment (0, -30) to abutment (0, 30)."""
    return NS(points=[(0.0, -30.0), (0.0, 30.0)],
              tags=tags or {"highway": "tertiary", "bridge": "yes", "layer": "1"})


def _below(tags=None):
    """A way crossing the bridge at grade."""
    return NS(points=[(-100.0, 0.0), (100.0, 0.0)], tags=tags or {"railway": "rail"})


def _trim(*ways):
    return trim_spans([box(-50, -50, 50, 50)], NS(osm_ways=list(ways)), _law())


def test_a_bridge_over_a_rail_cuts_the_pad_from_abutment_to_abutment():
    out = _trim(_deck(), _below())
    assert len(out) == 1
    assert abs(out[0].area - (100 * 100 - 7.0 * 60)) < 1e-6
    # the pad's edge stands at each abutment: whole beyond them
    assert out[0].contains(box(-3.0, 31.0, 3.0, 49.0))
    assert out[0].contains(box(-3.0, -49.0, 3.0, -31.0))
    assert not out[0].intersects(box(-3.4, -29.0, 3.4, 29.0))
    assert SPAN_TRIMMED["spans"] == 1 and SPAN_TRIMMED["parts"] == 1


def test_a_raised_deck_with_nothing_under_it_keeps_its_pad():
    for ways in ((_deck(),),
                 (_deck(), _below({"railway": "rail", "bridge": "yes"})),
                 (_deck(), _below({"aeroway": "taxiway"})),
                 (_deck({"aeroway": "jet_bridge", "highway": "footway", "bridge": "yes"}),
                  _below()),
                 (_deck({"highway": "tertiary"}), _below())):
        out = _trim(*ways)
        assert len(out) == 1 and abs(out[0].area - 10000.0) < 1e-6, ways


def test_one_detection_names_the_bridge_and_the_ways_under_it():
    """RULINGS 2026-12-16a: the span the pad trim reads is the one the
    pack-span carve reads (``planar/deck_pack_span``): its bridge way and
    the at-grade ways under it."""
    from auto_patch_v2.classify.pad_span_cut import spans
    ways = [NS(id=-1, points=[(0.0, -30.0), (0.0, 30.0)],
               tags={"highway": "tertiary", "bridge": "yes"}),
            NS(id=-2, points=[(-100.0, 0.0), (100.0, 0.0)], tags={"railway": "rail"}),
            NS(id=-3, points=[(-100.0, 80.0), (100.0, 80.0)], tags={"railway": "rail"})]
    sp = spans(NS(osm_ways=ways), _law())
    assert [(s.bridge, s.under) for s in sp] == [(-1, (-2,))]
    assert abs(sp[0].footprint.area - 7.0 * 60.0) < 1e-6
