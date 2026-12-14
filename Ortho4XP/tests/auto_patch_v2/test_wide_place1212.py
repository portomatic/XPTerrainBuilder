"""Owner RULINGS 2026-12-12o (3)-(9), spec ``wide-place-pairs-spec-20261213``:
wide pack pavement with no direction is one sheet at the lot's cap, the same in
every direction; what enters it keeps its own law; two holders the cap cannot
join raise it to the grade they need, up to the road cap."""
from __future__ import annotations

import dataclasses as _dc

import pytest
from auto_patch_v2.constraints import generate, roads
from auto_patch_v2.constraints.geometry import face_cover
from auto_patch_v2.law import Law
from auto_patch_v2.law.tables import snap_margin_m
from auto_patch_v2.model.planar import face_vertex_set, is_osm_ribbon_ref
from auto_patch_v2.pipeline import connected_pavement as CP
from auto_patch_v2.pipeline import wide_place as W
from auto_patch_v2.pipeline.car_lot_stage import carry_published
from auto_patch_v2.pipeline.publication import wide_pair_bounds
from auto_patch_v2.solve.design_roles import hard_rulings, ruling_head
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union
from tests.auto_patch_v2 import test_connected_pavement1212 as CPT
from tests.auto_patch_v2.test_one_solve_closing1212 import GROUND

ROADS = {"roads", "pavement_ceiling", "pavement_road_cap"}


@pytest.fixture(scope="module")
def law():
    return Law.for_airport("ZZZZ")


def _sheet(rows):
    return {(r.a, r.b): r for r in rows.diffs if r.source.generator == W.GEN}


def _rows(law, airport, pm, fixed=(), stubs=(), hand=()):
    cs = generate(pm, law, airport)[0]
    out, rep = W.wide_rows(pm, law, cs, dict.fromkeys(fixed, GROUND), frozenset(stubs), hand)
    return cs, out, rep


def test_two_pages_side_by_side_are_one_place_and_each_alone_is_none(law):
    pages = [("service_road", "pav1", box(300, 300, 315, 400)),
             ("groundside_pavement", "pav2", box(315, 300, 330, 400))]
    for one in pages:
        _airport, pm = CPT._world(law, [one], {})
        assert W.wide_bodies(pm, law) == []
    airport, pm = CPT._world(law, pages, {})
    (body,) = W.wide_bodies(pm, law)
    assert body.polygon.area == pytest.approx(3000.0, abs=140.0)      # four rounded corners
    assert W.wide_bodies(pm, law, {"pav1"}) == []                     # the user classed one
    _cs, out, rep = _rows(law, airport, pm)
    across = [k for k in _sheet(out) if not face_vertex_set(pm, _face(pm, "pav1")) >= set(k)
              and not face_vertex_set(pm, _face(pm, "pav2")) >= set(k)]
    assert across and rep["pairs"] == len(_sheet(out))


def _face(pm, ref):
    (f,) = [f for f in pm.faces.values() if f.ref == ref]
    return f


def test_a_page_with_its_pad_taken_out_is_read_without_it(law):
    """A 60 m square with a 20 m pad in it: 20 m of pavement round the pad is
    under the width, so nothing is wide; a pad at its edge leaves 40 m."""
    page = box(300, 300, 360, 360)
    for pad, wide in ((box(320, 320, 340, 340), 0), (box(300, 320, 320, 340), 1)):
        _airport, pm = CPT._world(law, [("building", "b", pad),
                                        ("service_road", "pav1", page.difference(pad))]
                                  if wide else [("building", "b", pad), *_ring(page, pad)], {})
        got = W.wide_bodies(pm, law)
        assert len(got) == wide
        assert all(not b.polygon.buffer(-0.5).intersects(pad) for b in got)


def _ring(page, pad):
    """The page round its pad as two cells (a cell of the twin has no hole)."""
    left = page.difference(pad).intersection(box(300, 300, 330, 360))
    return [("service_road", "pav1", left),
            ("service_road", "pav2", page.difference(pad).difference(left))]


ARMS = {1: ((240.0, 330.0), (330.0, 330.0)), 2: ((330.0, 330.0), (420.0, 330.0)),
        3: ((330.0, 240.0), (330.0, 330.0)), 4: ((330.0, 330.0), (330.0, 420.0))}


@pytest.fixture(scope="module")
def plaza(law):
    """A round 60 m page with a mapped road ending on each of its four sides."""
    page = Point(330, 330).buffer(30, quad_segs=4)
    cells = [("service_road", "pav1", page)] + [
        ("service_road", f"small_roads:-{k}",
         LineString(line).buffer(4.0, cap_style=2).difference(page)) for k, line in ARMS.items()]
    return CPT._world(law, cells, ARMS)


def test_the_middle_of_four_roads_is_one_sheet_and_the_roads_keep_their_rows(law, plaza):
    airport, pm = plaza
    cs, out, rep = _rows(law, airport, pm)
    (body,) = rep["bodies"]
    assert len({pm.road_route_frame[v][0] for v in body.vertices
                if v in pm.road_route_frame}) == 4
    n = len(body.vertices)
    sheet = _sheet(out)
    assert n >= 16 and set(sheet) == {(a, b) for i, a in enumerate(body.vertices)
                                      for b in body.vertices[i + 1:]}
    assert {r.cap for r in sheet.values()} == {0.05}
    assert ruling_head(next(iter(sheet.values()))) in hard_rulings(law)
    ribbons = {f"face:{f.id}" for f in pm.faces.values() if is_osm_ribbon_ref(f.ref)}
    for r in out.diffs:                     # no road row of the page is left on the place
        if (min(r.a, r.b), max(r.a, r.b)) in sheet and r.source.generator in ROADS:
            assert r.source.generator == roads.GEN and r.source.inputs[0] in ribbons
    was, now = ([r for r in c.rows() if r.source.generator == roads.GEN
                 and r.source.inputs[0] in ribbons] for c in (cs, out))
    assert was == now and was


def test_a_chord_that_leaves_the_place_and_a_fixed_pair_take_no_row_a_stub_takes_one(law):
    page = unary_union([box(300, 300, 400, 340), box(300, 300, 340, 400)])
    page = page.buffer(-15.0).buffer(15.0, quad_segs=4)         # an L with round corners
    airport, pm = CPT._world(law, [("service_road", "pav1", page)], {})
    (body,) = W.wide_bodies(pm, law)
    cover = face_cover(body.polygon.exterior.coords[:-1], (), snap_margin_m(law))
    vs = sorted(body.vertices)
    _cs, out, rep = _rows(law, airport, pm)
    sheet = _sheet(out)
    inside = {(a, b) for i, a in enumerate(vs) for b in vs[i + 1:]
              if cover.covers(LineString([pm.vertices[a].xy, pm.vertices[b].xy]))}
    assert set(sheet) == inside and len(inside) < len(vs) * (len(vs) - 1) // 2
    a, b, c = (*next(iter(sorted(sheet))), None)
    _cs, one, _rep = _rows(law, airport, pm, fixed=(a,))
    assert {r.follows for k, r in _sheet(one).items() if a in k} == {
        (next(v for v in k if v != a),) for k in sheet if a in k}
    assert all(r.follows is None for k, r in _sheet(one).items() if a not in k)
    _cs, two, rep = _rows(law, airport, pm, fixed=(a, b))
    assert (a, b) not in _sheet(two) and rep["two_fixed"] == 1
    # a stub's vertex inside the place is the sheet's: its pairs take the row,
    # one-way where the stub's end is fixed
    _cs, stub, rep = _rows(law, airport, pm, stubs=(a,))
    assert set(_sheet(stub)) == set(sheet) and rep["stub"] == len([k for k in sheet if a in k])
    _cs, held, _rep = _rows(law, airport, pm, fixed=(a,), stubs=(a,))
    assert {r.follows for k, r in _sheet(held).items() if a in k} == {
        (next(v for v in k if v != a),) for k in sheet if a in k}


@pytest.mark.parametrize("grade, low, high, listed", [
    (0.03, 0.0, 0.0, False), (0.08, 0.08, 0.10, False), (0.12, 0.08, 0.081, True),
    (0.30, 0.0585, 0.06, True)])
def test_two_holders_raise_the_place_to_what_they_need_and_no_more(law, grade, low, high, listed):
    """Two pads 44 m apart with one 40 m wide piece between that no road touches.
    Where even 10 % cannot join them the place rises only by the share of the
    shortfall the release closes (12-12o (6) "only where needed"): 12 % apart
    closes 2.0 of 3.25 m, 30 % apart 2.0 of 11.2 m."""
    airport, pm = CPT._world(law, [("building", "a", box(0, 300, 100, 400)),
                                   ("building", "b", box(144, 300, 244, 400)),
                                   ("groundside_pavement", "gap:0", box(102, 300, 142, 400))], {})
    levels = {**dict.fromkeys(CPT._of(pm, "a"), GROUND),
              **dict.fromkeys(CPT._of(pm, "b"), GROUND + grade * 44.0)}
    cs, rep, _t = CPT._join(law, airport, pm, levels)
    (body,) = rep["wide"]["bodies"]
    got = [r for r in rep["released"] if r.get("vertices") == sorted(body.vertices)]
    caps = {r.cap for r in _sheet(cs).values()}
    assert bool(got) is (low > 0.0) and len(caps) == 1
    assert max(caps) <= max(high, 0.05) + 1e-9 and max(caps) >= max(low, 0.05) - 1e-3
    assert bool(CP.empty_windows(CP.with_released_roads(pm, rep), rep)) is listed
    said = [q for q in CP._lines(pm, rep, lambda x, y: (x, y), 4.0) if "WIDE PLACE" in q]
    assert len(said) == len(got)
    if got:
        assert got[0]["pad"].startswith("building:a") and got[0]["far"].startswith("building:b")


def test_no_wide_place_leaves_the_set_as_it_is(law):
    airport, pm = CPT._beside(law, CPT.PASSING)
    cs = generate(pm, law, airport)[0]
    out, rep = W.wide_rows(pm, law, cs, {})
    assert out is cs and rep["bodies"] == [] and W.sheet_grades(out) == []
    assert wide_pair_bounds(CP.with_released_roads(pm, {"wide": {"grades": []}})) == []


@pytest.mark.parametrize("grade, fails", [(0.04, False), (0.06, True)])
def test_the_published_bound_is_what_the_verify_stage_reads(law, plaza, grade, fails):
    """A plane tilted over the plaza, read on the road page itself: four routes
    and a 2 % cross-section there, and the place's one 5 % bound before them."""
    from auto_patch_v2.verify.frame import Patch, Shape
    from auto_patch_v2.verify.within import within_shape
    airport, pm = plaza
    _cs, out, rep = _rows(law, airport, pm)
    pm = CP.with_released_roads(pm, {"released": [], "wide": {"grades": W.sheet_grades(out)}})
    assert carry_published(pm, pm).wide_pairs == pm.wide_pairs and pm.wide_pairs
    page = _face(pm, "pav1")
    ids = tuple(pm.ring_vertices(page.ring))
    ll = {v: (float(x.key[0]), float(x.key[1])) for v, x in pm.vertices.items()}
    z = {v: GROUND + grade * x.xy[0] for v, x in pm.vertices.items()}
    xy = {v: x.xy for v, x in pm.vertices.items()}
    patch = Patch(law, 0.0, 0.0, xy, z, ll, (Shape(
        page.id, page.role, page.ref, ids, tuple(xy[v] for v in ids), tuple(z[v] for v in ids)),),
        (), {"wide_place_pairs": wide_pair_bounds(pm), "road_route_frame": [
            [*ll[v], *f] for v, f in pm.road_route_frame.items()]})
    sheet = {(0.5 * (ll[a][0] + ll[b][0]), 0.5 * (ll[a][1] + ll[b][1])) for a, b in pm.wide_pairs}

    def read(p):
        return [[r for r in rows if (r["lat"], r["lon"]) in sheet]
                for rows in within_shape(p, out=lambda _m: None)]
    within, across = read(patch)
    assert across == [] and bool(within) is fails
    assert all(r["cap_pct"] == pytest.approx(5.0, abs=0.02) for r in within)
    assert read(_dc.replace(patch, publication={k: r for k, r in patch.publication.items()
                                                if k != "wide_place_pairs"}))[1]


def test_a_sheet_row_a_pad_seat_holds_is_named_with_both_holders():
    """12-12o (7): the windows read no pad seat; a relaxed sheet row whose
    conflict a pad stands in is listed with the pad and the other holder."""
    def rec(row, inputs, s, comp, pads=()):
        return {"row": row, "inputs": inputs, "s_m": s, "stage": "stage2", "component": comp,
                "pads": list(pads), "site": [30.1, 31.4], "against": {}}
    got = W.pad_held_lines([
        rec("pavement", ["wide:49"], 0.4, 3, ["building31"]),
        rec("pavement", ["wide:49"], 1.2, 3, ["building31"]),
        rec("road_cap", ["building31", "objpav394"], 3.7, 3, ["building31"]),
        rec("pavement", ["wide:7"], 0.5, 4),                     # no pad: the windows' own
        rec("road_cap", ["x"], 0.5, 5, ["building9"])])          # no sheet row
    assert len(got) == 1 and "2 sheet row(s) of wide:49" in got[0]
    assert "worst 1.20 m" in got[0] and "building31" in got[0] and "objpav394" in got[0]
