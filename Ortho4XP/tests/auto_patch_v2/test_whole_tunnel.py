"""Twins for A MAPPED TUNNEL IS DUG WHOLE OR NOT AT ALL (owner RULINGS
2026-12-12v (b); ``planar/whole_tunnel``), which took over 2026-11-16h's
one-mouthed short bore (#2079).

Law values are read from the tables, never retyped."""
from __future__ import annotations

import dataclasses
from types import SimpleNamespace as NS

import pytest
from auto_patch_v2.classify.roles import Cell, Classification
from auto_patch_v2.law import Law
from auto_patch_v2.model.airport import OsmWay
from auto_patch_v2.planar.structure_approach import Bore, Mouth
from auto_patch_v2.planar.structures import build_structures
from auto_patch_v2.planar.whole_tunnel import (
    NO_TUNNEL,
    OFF_FIELD,
    ON_DECK,
    UNDER,
    bore_end,
    one_ended_refusals,
)
from test_mouth_profile1028 import _airport, _Dem, _rect

TUN = {"highway": "service", "tunnel": "yes"}


@pytest.fixture(scope="module")
def law():
    return Law.for_airport("ZZZZ")


def _bore(wid, x0, x1, tags=None) -> Bore:
    pts = ((x0, 0.0), (x1, 0.0))
    return Bore([OsmWay(wid, "small_roads", pts, False, dict(tags or TUN))], list(pts))


def _mouth(b: Bore, end: int) -> Mouth:
    x = b.points[0 if end == 0 else -1]
    return Mouth(b, x, (1.0 if end == 0 else -1.0, 0.0), 7.0, [x], (b.ways[0].id,))


def _group(*mouths, corridor=None):
    return NS(corridor=corridor, members=list(mouths))


def _ask(law, bores, built, unopened=None, stated=(), why=None, taken=()):
    opened = set(taken) | {bore_end(m) for g in built.values() for m in g.members}
    return one_ended_refusals(built, bores, law, opened, unopened or {}, stated, why or {})


def test_a_tunnel_open_at_both_ends_stands(law):
    b = _bore(-1, 0.0, 300.0)
    assert _ask(law, [b], {"t@0": _group(_mouth(b, 0)), "t@1": _group(_mouth(b, 1))}) == {}


def test_one_refused_end_leaves_nothing_dug_whatever_the_length(law):
    tn = law.tables.structures.tunnel
    for length in (30.0, 3.0 * tn.mouth_depth_m / tn.ramp_max_grade):
        b = _bore(-1, 0.0, length)
        got = _ask(law, [b], {"t@0": _group(_mouth(b, 0))}, why={(id(b), 1): "stopped at a road"})
        assert set(got) == {"t@0"}
        assert "stopped at a road" in got["t@0"] and "2026-12-12v" in got["t@0"]


def test_a_chain_going_on_below_is_one_tunnel_with_two_ends(law):
    a, b = _bore(-1743, 0.0, 100.0), _bore(-1758, 100.0, 200.0)
    under = {(id(a), 1): (UNDER, b.ways[0], "goes on as -1758"),
             (id(b), 0): (UNDER, a.ways[0], "goes on as -1743")}
    near, far = _group(_mouth(a, 0)), _group(_mouth(b, 1))
    assert _ask(law, [a, b], {"a@0": near, "b@1": far}, under) == {}
    got = _ask(law, [a, b], {"a@0": near}, under, why={(id(b), 1): "crossing road osm:-1765"})
    assert set(got) == {"a@0"} and "crossing road osm:-1765" in got["a@0"]


def test_an_end_not_ours_to_judge_is_no_refusal(law):
    b = _bore(-1, 0.0, 300.0)
    other = OsmWay(-9, "small_roads", ((300.0, 0.0), (900.0, 0.0)), False, dict(TUN))
    g = {"t@0": _group(_mouth(b, 0))}
    assert _ask(law, [b], g, {(id(b), 1): (OFF_FIELD, None, "off the field by 400 m")}) == {}
    assert _ask(law, [b], g, {(id(b), 1): (UNDER, other, "goes on as -9")}) == {}
    for state in (ON_DECK, NO_TUNNEL):
        assert set(_ask(law, [b], g, {(id(b), 1): (state, None, "why")})) == {"t@0"}


def test_a_mouth_more_than_the_tag_states_stands(law):
    b = _bore(-1, 0.0, 300.0)
    g = {"t@0": _group(_mouth(b, 0))}
    assert _ask(law, [b], g, stated={"t@0"}) == {}                 # a pack portal, the survey
    assert _ask(law, [b], g, taken={(id(b), 1)}) == {}             # a pack object took the end
    assert _ask(law, [b], {"t@0": _group(_mouth(b, 0), corridor=object())}) == {}
    u = _bore(-2, 0.0, 30.0, {"highway": "service", "tunnel": "yes", "o4_underpass": "-5"})
    assert _ask(law, [u], {"t@0": _group(_mouth(u, 0))}) == {}     # a mapped bridge's bore


def test_a_dual_ramp_stands_while_one_carriageway_is_whole(law):
    a, b = _bore(-1, 0.0, 300.0), _bore(-2, 0.0, 300.0)
    both = _group(_mouth(a, 0), _mouth(b, 0))
    assert _ask(law, [a, b], {"t@0": both, "t@1": _group(_mouth(a, 1))}) == {}
    assert set(_ask(law, [a, b], {"t@0": both})) == {"t@0"}


def test_nothing_is_cut_for_a_tunnel_stopped_at_one_end(law):
    """The whole pass: a road crossing the east approach refuses that mouth,
    so the west one is not dug either and no cell is a structure's."""
    cells = Classification((
        Cell(0, "runway", "09/27", _rect(-600, 800, 600, 845), (), 3, "D", "airside",
             "runway", {}),
        Cell(1, "stub", "twy", _rect(-40, -40, 40, 40), (), None, "D", "airside", "taxiway",
             {})), (), {}, ())

    def build(x):
        ap = _airport(law, _Dem(), 60.0)
        cross = OsmWay(-301, "small_roads", ((x, -80.0), (x, 80.0)), False,
                       {"highway": "tertiary", "lanes": "2"})
        return build_structures(dataclasses.replace(ap, osm_ways=(*ap.osm_ways, cross)),
                                cells, law)
    cl, tunnels, st = build(400.0)
    assert len(tunnels) == 2, st.refused
    cl, tunnels, st = build(110.0)
    assert tunnels == () and any("tunnel:-101@0" in r and "ONE-ENDED TUNNEL" in r
                                 and "osm:-301" in r for r in st.refused), st.refused
    assert not [c for c in cl.cells if c.kind == "structure"]
