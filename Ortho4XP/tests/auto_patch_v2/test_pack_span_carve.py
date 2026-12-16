"""A pack road deck over an open cutting is carved by the existing deck
carve (owner RULINGS 2026-12-16a (1)); railways are profiled in the patch
(16a (2)).  A road deck from abutment (0, -40) to (0, 40) over a rail along
y = 0 in flat ground at 77.5: the floor under it stands the clearance under
its underside, the rail ramps out at 1.25 %, a sunken platform holds the
floor at its level, the pad and the airside are never levelled.  Headless,
synthetic."""
from __future__ import annotations

import types
from types import SimpleNamespace as NS

import numpy as np
import pytest

Z0, LOW, GROUND = 77.4, -1.8, 77.5


def _law():
    from auto_patch_v2.law import Law
    return Law.load()


def _map():
    """The deck's underside map: low -1.8, top 0.9 over x -20..20, y -50..50."""
    shape = (100, 40)
    layers = NS(e0=-20.0, n0=-50.0, step=1.0, low=np.full(shape, LOW),
                top=np.full(shape, 0.9))
    return NS(unit="unit:1#1", layers=layers)


def _airport(extra=()):
    ways = [NS(id=-1, points=[(0.0, -40.0), (0.0, 40.0)],
               tags={"highway": "tertiary", "bridge": "yes", "layer": "1"}),
            NS(id=-2, points=[(-400.0, 0.0), (400.0, 0.0)], tags={"railway": "rail"}),
            *extra]
    return NS(osm_ways=ways, undersides={("dsf:obj1",): _map()},
              dem=NS(z=lambda x, y: GROUND), road_bridges=(), group_records=(
                  NS(gid=3, under_keys=(("dsf:obj1",),)),))


def _span(law, decks=()):
    from auto_patch_v2.planar.deck_pack_span import span_decks
    got, _notes = span_decks(_airport(), law, decks)
    return got


def test_a_road_deck_over_a_rail_is_a_witnessed_pack_span():
    from auto_patch_v2.geom.walled_trench import deck_polygon
    from auto_patch_v2.model.structures import is_generated, is_pack_span
    law = _law()
    (d,) = _span(law)
    assert is_pack_span(d) and not is_generated(d)
    assert d.bottom_y == pytest.approx(LOW) and d.members == ("dsf:obj1",)
    assert [w for w, _t, _c in d.covered] == ["-2"]
    # the ring is the span's footprint, abutment to abutment
    assert deck_polygon(d).bounds[1] == pytest.approx(-40.0)
    assert deck_polygon(d).bounds[3] == pytest.approx(40.0)


def test_a_span_a_deck_of_the_map_stands_over_keeps_that_decks_floor():
    law = _law()
    (d,) = _span(law)
    assert _span(law, decks=(d,)) == ()


def _carved(law):
    import dataclasses as dc

    from auto_patch_v2.planar.deck_carve import _deck_paths
    (d,) = _span(law)
    return dc.replace(d, carve=_deck_paths(d, [d], _airport(), law))


def _pm():
    """A 4 m grid over the cut; the vertices from y = 60 up are airside."""
    verts, air = {}, set()
    faces = {0: NS(ref="deck_carve:span:-1:floor#0", role="graded_strip")}
    k = 0
    for x in np.arange(-200.0, 201.0, 4.0):
        for y in np.arange(-80.0, 81.0, 4.0):
            verts[k] = types.SimpleNamespace(xy=(float(x), float(y)), dem_z=GROUND,
                                             incident_faces=(0,))
            if y >= 60.0:
                air.add(k)
            k += 1
    return NS(vertices=verts, faces=faces, structures=()), air


def test_the_floor_stands_the_clearance_under_the_underside_and_the_rail_ramps_at_its_cap():
    from auto_patch_v2.constraints.deck_carve import carve_levels
    from auto_patch_v2.constraints.span_carve import _flat_top
    law = _law()
    d = _carved(law)
    p = d.carve.paths[0]
    assert p.kind == "rail" and p.cap == pytest.approx(0.0125)
    slab = float(law.tables.structures.deck_gen.thickness_m)
    top = _flat_top(d, Z0 + LOW + slab)
    pm, air = _pm()
    pad = {v for v, vx in pm.vertices.items() if vx.xy[1] <= -60.0}
    held = {v: 0.0 for v in pad}
    got, rep = carve_levels(pm, [d], {d.object_id: top}, air, {v: GROUND for v in air}, held,
                            law, landings=False)
    assert got and not (set(got) & air) and not (set(got) & pad)
    under = Z0 + LOW - 5.0
    centre = next(v for v, vx in pm.vertices.items() if vx.xy == (0.0, 0.0))
    assert got[centre] <= under + 1e-6
    line = sorted((vx.xy[0], got.get(v, GROUND)) for v, vx in pm.vertices.items()
                  if vx.xy[1] == 0.0)
    g = [abs(b[1] - a[1]) / (b[0] - a[0]) for a, b in zip(line, line[1:], strict=False)]
    assert max(g) <= 0.0125 + 1e-6
    assert rep[d.object_id]["paths"][0]["max_grade"] <= 0.0125 + 1e-6


def test_a_sunken_platform_on_the_path_holds_the_floor_at_its_level():
    from auto_patch_v2.constraints.deck_carve import _profiles
    from auto_patch_v2.constraints.span_carve import _flat_top, _holds
    from shapely.geometry import box
    law = _law()
    d = _carved(law)
    slab = float(law.tables.structures.deck_gen.thickness_m)
    tops = {d.object_id: _flat_top(d, Z0 + LOW + slab)}
    station = 69.7
    holds = _holds([(box(60.0, -10.0, 140.0, 10.0), station),
                    (box(-300.0, -10.0, -250.0, 10.0), GROUND - 0.1)])   # not sunken
    profs, _rep, _fl = _profiles([d], tops, law, holds)
    (_p, frame, s, z, _band) = profs[0]
    xs = np.array([frame.at(float(q))[0][0] for q in s])
    on = (xs >= 62.0) & (xs <= 138.0)
    assert np.allclose(z[on], station, atol=0.01)
    g = np.abs(np.diff(z)) / np.diff(s)
    assert g.max() <= 0.0125 + 1e-6               # the rail reaches it at its cap
    # a pad standing at the survey is no platform: no stretch of its own
    got = holds(_p, frame)
    assert [round(h, 2) for _a, _b, h in got] == [station]


def test_the_span_reads_its_groups_zero():
    from auto_patch_v2.constraints.span_carve import _zeros
    got = _zeros(_airport(), [{"gid": 3, "z0": Z0}, {"gid": 4, "z0": None}])
    assert got == {("dsf:obj1",): (3, Z0)}


def test_railways_are_profiled_and_never_answer_a_road_vertex():
    from auto_patch_v2.airport.road_profile import _osm_levelled
    rail = {"rail", "tram"}
    assert _osm_levelled(NS(points=[(0, 0), (1, 0)], tags={"railway": "rail"}), rail)
    assert not _osm_levelled(NS(points=[(0, 0), (1, 0)], tags={"railway": "platform"}), rail)
    assert not _osm_levelled(NS(points=[(0, 0), (1, 0)],
                                tags={"railway": "rail", "bridge": "yes"}), rail)
    assert not _osm_levelled(NS(points=[(0, 0), (1, 0)], tags={"railway": "rail"}))
    assert _osm_levelled(NS(points=[(0, 0), (1, 0)], tags={"highway": "service"}))


def test_a_sheet_laid_on_the_ground_is_no_deck_over_the_way():
    """A map with no deck slab over the crossing (low within the law's slab of its top) witnesses no
    underside: no span (LGAV's -35 over a pack trench sheet)."""
    from auto_patch_v2.planar.deck_pack_span import span_decks
    law = _law()
    ap = _airport()
    m = ap.undersides[("dsf:obj1",)]
    m.layers.top = m.layers.low + 0.5      # under the 1.0 m slab
    got, _notes = span_decks(ap, law)
    assert got == ()


def test_a_pack_span_keeps_its_own_floor_in_one_cut_with_a_deeper_neighbour():
    """Two decks one cut joins (a rail cap's reach): a generated pair takes
    the deepest floor, a pack span keeps its own (RULINGS 2026-12-16a)."""
    from auto_patch_v2.constraints.deck_carve import _one_cut
    from auto_patch_v2.model.structures import PACK_SPAN_WITNESS
    p = NS(stretches=((0.0, 20.0, "a"), (300.0, 320.0, "b")), cap=0.0125,
           terrain=tuple((float(s), GROUND) for s in range(0, 321, 10)),
           stations=None)
    path = NS(paths=(p,))

    def deck(oid, witness):
        return NS(object_id=oid, carve=path, witness=witness)
    floors = {"a": 66.4, "b": 70.5}
    import auto_patch_v2.constraints.deck_carve as dc
    real = dc._path_stations
    dc._path_stations = lambda q: (np.array([s for s, _z in q.terrain]),
                                   np.array([z for _s, z in q.terrain]))
    try:
        gen = _one_cut([deck("a", "generated"), deck("b", "generated")], dict(floors))
        own = _one_cut([deck("a", PACK_SPAN_WITNESS), deck("b", PACK_SPAN_WITNESS)],
                       dict(floors))
    finally:
        dc._path_stations = real
    assert gen == {"a": 66.4, "b": 66.4}
    assert own == floors


def test_a_map_no_record_names_seats_with_the_callers_group():
    from auto_patch_v2.constraints.span_carve import _zeros
    got = _zeros(NS(group_records=()), [{"gid": 7, "z0": Z0}], {("dsf:obj9",): 7})
    assert got == {("dsf:obj9",): (7, Z0)}
