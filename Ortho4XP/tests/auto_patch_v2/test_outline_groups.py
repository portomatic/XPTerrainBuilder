"""OBJECT GROUPS ARE DRAWN FROM ABOVE (owner RULINGS 2026-12-13a, 13d;
spec ``outline-groups-spec-20261213.md`` §7.1 tests 1-5, 7-9): synthetic
packs read through the derivation the pack stage runs
(``outline_groups.labels`` at the partition, ``split_links`` on the DEM)."""
from __future__ import annotations

import dataclasses as _dc
import types

import numpy as np
import pytest
from auto_patch_v2.airport import outline_groups as og
from auto_patch_v2.airport.footprint_view import FREE
from auto_patch_v2.airport.obj8 import ResourceCache
from auto_patch_v2.law import Law
from auto_patch_v2.model.airport import DsfObject
from auto_patch_v2.model.frame import Frame
from auto_patch_v2.model.rebake import Member, Part, Unit

LAT0, LON0 = 43.68, -79.63
FACES = [(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1),
         (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)]


def _obj(path, boxes, lights=()):
    """An OBJ8 of boxes ``(x0, x1, y0, y1, z0, z1)`` (x east, z SOUTH)."""
    vs, ts = [], []
    for x0, x1, y0, y1, z0, z1 in boxes:
        k = len(vs)
        vs += [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
        ts += [(a + k, b + k, c + k) for a, b, c in FACES]
    vt = "".join(f"VT {x} {y} {z} 0 1 0 0 0\n" for x, y, z in vs)
    idx = "".join(f"IDX {a} {b} {c}\n" for a, b, c in ts)
    lt = "".join(f"LIGHT_NAMED airplane_beacon {x} {y} {z}\n" for x, y, z in lights)
    tris = f"TRIS 0 {3 * len(ts)}\n" if ts else ""
    path.write_text(f"I\n800\nOBJ\n\nTEXTURE x.png\nPOINT_COUNTS {len(vs)} 0 0 {3 * len(ts)}\n"
                    f"{vt}{idx}{lt}{tris}", encoding="utf-8", newline="\n")
    return str(path)


class _Dem:
    """Ground ``f(x, y)`` in the frame."""

    def __init__(self, f):
        self.f = f

    def z(self, x, y):
        return float(self.f(np.asarray(x), np.asarray(y)))

    def z_many(self, xs, ys):
        return np.asarray(self.f(np.asarray(xs, float), np.asarray(ys, float)), dtype=float)


def _scene(tmp_path, objs, ground=lambda x, y: 0.0 * x, parted=None, decks=(), kind="flag"):
    """``objs``: ``(name, boxes, lights, (east, north) of the anchor)``, each
    one file, one DSF row, one unit; every component of a file with boxes
    a part (``parted`` names the files that are partition members: all by
    default; ``decks`` the files the object stage calls a deck of verdict
    ``kind``, a member with or without parts).  Returns
    ``(airport, units, pid -> (name, box index))``."""
    frame = Frame("TEST", (LAT0, LON0), 7)
    to_xy, to_ll = frame.transformers()
    place_at = frame.placer()
    cache = ResourceCache(0.0)
    rows, units, who = [], [], {}
    pid = 0
    for i, (name, boxes, lights, (e, n)) in enumerate(objs):
        path = _obj(tmp_path / f"{name}.obj", boxes, lights)
        lat, lon = to_ll(e, n)
        rows.append(DsfObject(f"dsf:obj{i}", f"{name}.obj", place_at(lon, lat), 0.0, None,
                              False, None, 0.0, path, "OBJECT"))
        if name in decks and parted is not None and name not in parted:
            units.append(Unit(f"unit:{len(units)}", (lat, lon), 0.0, (Member(
                f"dsf:obj{i}", f"{name}.obj", path, path, 0.0, parts=(), origin=(lat, lon),
                deck_kind=kind),)))
            continue
        if parted is not None and name not in parted or not boxes:
            continue
        comps = cache.components(path)
        ps = []
        for ci, c in enumerate(comps):
            v = cache.geometry(path).vertices[np.unique(np.asarray(c.tris))]
            x0, x1, z0, z1 = v[:, 0].min(), v[:, 0].max(), v[:, 2].min(), v[:, 2].max()
            ring = tuple(to_ll(e + x, n - z) for x, z in ((x0, z0), (x1, z0), (x1, z1), (x0, z1)))
            la, lo = zip(*ring, strict=True)
            ps.append(Part(pid, ci, sum(la) / 4, sum(lo) / 4, float(v[:, 1].min()),
                           float((x1 - x0) * (z1 - z0)),
                           (min(la), min(lo), max(la), max(lo)), (), False, (ring,),
                           float(v[:, 1].max() - v[:, 1].min())))
            who[pid] = (name, int(np.argmin([abs(b[0] - x0) + abs(b[4] - z0) for b in boxes])))
            pid += 1
        m = Member(f"dsf:obj{i}", f"{name}.obj", path, path, 0.0, parts=tuple(ps),
                   origin=(lat, lon), deck_kind=kind if name in decks else "")
        units.append(Unit(f"unit:{len(units)}", (lat, lon), 0.0, (m,)))
    airport = types.SimpleNamespace(frame=frame, dsf_objects=tuple(rows), dem=_Dem(ground))
    return airport, tuple(units), who, cache


def _groups(airport, units, cache, law=None, split=False):
    law = law or Law.load()
    v = og.labels(airport, units, (), cache, law)
    verdicts = ()
    if split:
        v, verdicts = og.split_links(airport, v, law)
    return v, verdicts


def _same(v, a, b):
    g = v.group_of()
    return g[a] == g[b] and g[a] != FREE


BLD = (0.0, 10.0, 0.0, 10.0, -10.0, 0.0)


def test_1_a_deck_over_a_building_is_one_group(tmp_path):
    deck = (5.0, 25.0, 6.0, 7.0, -8.0, -2.0)
    ap, units, _w, cache = _scene(tmp_path, [("bld", [BLD], (), (0, 0)),
                                             ("deck", [deck], (), (0, 0))])
    v, _ = _groups(ap, units, cache)
    assert _same(v, 0, 1)


def test_2_a_fence_between_two_buildings_links_nothing(tmp_path):
    fence = (10.0, 50.0, 0.0, 2.0, -5.05, -4.95)
    ap, units, _w, cache = _scene(tmp_path, [("a", [BLD], (), (0, 0)),
                                             ("b", [BLD], (), (40, 0)),
                                             ("fence", [fence], (), (0, 0))])
    v, _ = _groups(ap, units, cache)
    g = v.group_of()
    assert g[0] != g[1] and g[2] == FREE


def test_3_a_ground_sheet_between_two_buildings_links_nothing(tmp_path):
    sheet = (10.0, 40.0, 0.0, 0.05, -8.0, -2.0)
    ap, units, _w, cache = _scene(tmp_path, [("a", [BLD], (), (0, 0)),
                                             ("b", [BLD], (), (30, 0)),
                                             ("sheet", [sheet], (), (0, 0))])
    v, _ = _groups(ap, units, cache)
    g = v.group_of()
    assert g[0] != g[1]


def _linked(tmp_path, gap_m, step_m, third=False):
    """Two 40 x 40 m buildings ``gap_m`` apart joined by a 10 m wide link;
    our ground under the second ``step_m`` higher than under the first."""
    a = (0.0, 40.0, 0.0, 10.0, -40.0, 0.0)
    link = (40.0, 40.0 + gap_m, 4.0, 6.0, -25.0, -15.0)
    b = (40.0 + gap_m, 80.0 + gap_m, 0.0, 10.0, -40.0, 0.0)
    objs = [("a", [a], (), (0, 0)), ("link", [link], (), (0, 0)), ("b", [b], (), (0, 0))]
    if third:
        objs.append(("link2", [(40.0, 40.0 + gap_m, 4.0, 6.0, -38.0, -28.0)], (), (0, 0)))
    half = 40.0 + gap_m / 2.0

    def ground(x, y):
        return np.where(x > half, step_m, 0.0)
    return _scene(tmp_path, objs, ground)


def test_4_a_link_splits_two_buildings_a_storey_apart(tmp_path):
    ap, units, _w, cache = _linked(tmp_path, 60.0, 5.0)
    v, verdicts = _groups(ap, units, cache, split=True)
    g = v.group_of()
    assert len({g[0], g[1], g[2]}) == 3
    assert len(verdicts) == 1 and verdicts[0].pids == (1,) and not verdicts[0].solid
    assert not verdicts[0].walled            # a linear structure: no pad


@pytest.mark.parametrize("gap,step,third", [(60.0, 2.0, False), (25.0, 5.0, False)])
def test_4_a_link_joins_within_a_storey_or_a_short_gap(tmp_path, gap, step, third):
    ap, units, _w, cache = _linked(tmp_path, gap, step, third)
    v, verdicts = _groups(ap, units, cache, split=True)
    assert _same(v, 0, 2) and _same(v, 0, 1) and not verdicts


def test_4_a_second_path_keeps_the_buildings_joined(tmp_path):
    # the second path is a SHORT link (a 5 m wide plate between the two
    # cores, 60 m long but under a storey for the half the ground reads)
    ap, units, _w, cache = _linked(tmp_path, 60.0, 5.0, third=True)
    v, _verdicts = _groups(ap, units, cache, split=True)
    assert len(v.outline.links) >= 2


def _decks(tmp_path, law):
    d1 = (0.0, 20.0, 3.0, 4.0, -10.0, 0.0)
    d2 = (20.5, 40.0, 3.0, 4.0, -10.0, 0.0)
    rail = (5.0, 35.0, 4.0, 5.0, -5.05, -4.95)
    ap, units, _w, cache = _scene(tmp_path, [("d1", [d1], (), (0, 0)),
                                             ("d2", [d2], (), (0, 0)),
                                             ("rail", [rail], (), (0, 0))])
    return _groups(ap, units, cache, law)[0]


def test_5_a_railing_across_two_decks_links_nothing_by_default(tmp_path):
    law = Law.load()
    v = _decks(tmp_path, law)
    g = v.group_of()
    assert g[0] != g[1] and g[2] in (g[0], g[1])


def test_5_railing_links_true_reads_the_railing_as_a_body(tmp_path):
    law = Law.load()
    st = law.tables.structures
    law = _dc.replace(law, tables=_dc.replace(law.tables, structures=_dc.replace(
        st, outline_groups=_dc.replace(st.outline_groups, railing_links=True))))
    v = _decks(tmp_path, law)
    assert _same(v, 0, 1) and _same(v, 0, 2)


@pytest.mark.parametrize("side", [2.0, 7.0])
def test_7_a_loose_piece_of_a_file_rides_its_building(tmp_path, side):
    """RULINGS 2026-12-13d (2): everything of a building's own model stays
    together, whatever the loose piece's area (4 and 49 m2 here)."""
    piece = (30.0, 30.0 + side, 0.0, 2.0, -side, 0.0)
    ap, units, _w, cache = _scene(tmp_path, [("bld", [BLD, piece], (), (0, 0))])
    v, _ = _groups(ap, units, cache)
    assert _same(v, 0, 1)


def test_7_a_loose_file_of_its_own_stays_its_own_group(tmp_path):
    ap, units, _w, cache = _scene(tmp_path, [("bld", [BLD], (), (0, 0)),
                                             ("cone", [(0.0, 1.0, 0.0, 1.0, -1.0, 0.0)], (),
                                              (30, 0))])
    v, _ = _groups(ap, units, cache)
    g = v.group_of()
    assert g[0] != g[1]


def test_8_a_light_object_inside_an_outline_rides_it(tmp_path):
    ap, units, _w, cache = _scene(tmp_path, [("bld", [BLD], (), (0, 0)),
                                             ("lamp", [], [(0.0, 12.0, 0.0)], (5, 5)),
                                             ("far", [], [(0.0, 12.0, 0.0)], (60, 60))])
    v, _ = _groups(ap, units, cache)
    assert v.riders == (("dsf:obj1", int(v.group_of()[0])),)


def test_9_draped_hidden_and_empty_objects_are_no_node(tmp_path):
    (tmp_path / "empty.obj").write_text("I\n800\nOBJ\n\nPOINT_COUNTS 0 0 0 0\n",
                                        encoding="utf-8")
    ap, units, _w, cache = _scene(tmp_path, [("a", [BLD], (), (0, 0)),
                                             ("b", [BLD], (), (12, 0))])
    rows = ap.dsf_objects + (DsfObject("dsf:obj9", "empty.obj", ap.dsf_objects[0].xy, 0.0,
                                       None, False, None, 0.0, str(tmp_path / "empty.obj"),
                                       "OBJECT"),)
    ap = types.SimpleNamespace(**{**vars(ap), "dsf_objects": rows})
    v, _ = _groups(ap, units, cache)
    g = v.group_of()
    assert g[0] != g[1]


def test_the_outline_is_the_groups_plan(tmp_path):
    ap, units, _w, cache = _scene(tmp_path, [("bld", [BLD], (), (0, 0))])
    v, _ = _groups(ap, units, cache)
    poly = v.outline.polygon(int(v.group_of()[0]))
    assert 100.0 <= poly.area <= 150.0


# RULINGS 2026-12-14c: a long elevated deck (a people mover's) never joins two
# groups; one meeting ONE group joins it (a road deck at its terminal)
GUIDEWAY = (8.0, 192.0, 8.0, 9.0, -15.0, 5.0)        # 184 m x 20 m, 8 m up


@pytest.mark.parametrize("kind", ["flag", "signature", None])
def test_a_people_mover_deck_does_not_join_two_buildings(tmp_path, kind):
    """The author's hard-deck object cuts; a building the signature pass
    found a deck plate in is a building and joins (outline_decks doc)."""
    ap, units, _w, cache = _scene(tmp_path, [("a", [BLD], (), (0, 0)),
                                             ("b", [BLD], (), (190, 0)),
                                             ("apm", [GUIDEWAY], (), (0, 0))],
                                  parted={"a", "b"}, decks={"apm"} if kind else (),
                                  kind=kind or "flag")
    v, _ = _groups(ap, units, cache)
    g = v.group_of()
    assert (g[0] != g[1]) is (kind == "flag")


def test_a_deck_meeting_one_building_rides_it(tmp_path):
    ap, units, _w, cache = _scene(tmp_path, [("a", [BLD], (), (0, 0)),
                                             ("apm", [GUIDEWAY], (), (0, 0))],
                                  decks={"apm"})
    v, _ = _groups(ap, units, cache)
    assert _same(v, 0, 1)


# RULINGS 2026-12-14d (spec station-rule-spec-20261214.md §5): a deck meeting
# two or more groups rides its station; only a span between stations is a link
STATION_A = (0.0, 40.0, 0.0, 10.0, -40.0, 0.0)       # 40 x 40 m: a station
STATION_B = (80.0, 120.0, 0.0, 10.0, -40.0, 0.0)


def _who(who, name):
    return sorted(p for p, (n, _b) in who.items() if n == name)


def test_t1_a_deck_along_a_station_that_grazes_another_rides_the_first(tmp_path):
    a = (0.0, 80.0, 0.0, 10.0, -40.0, 0.0)
    b = (82.0, 122.0, 0.0, 10.0, -40.0, 0.0)
    deck = (5.0, 85.0, 8.0, 9.0, -22.0, -18.0)
    ap, units, who, cache = _scene(tmp_path, [("a", [a], (), (0, 0)), ("b", [b], (), (0, 0)),
                                              ("plat", [deck], (), (0, 0))], decks={"plat"})
    v, _ = _groups(ap, units, cache)
    g = v.group_of()
    pa, pb, pd = _who(who, "a")[0], _who(who, "b")[0], _who(who, "plat")[0]
    assert g[pd] == g[pa] and g[pb] != g[pa]


def _spanned(tmp_path):
    span = (30.0, 90.0, 8.0, 9.0, -22.0, -18.0)        # 10 m at each, 40 m free
    piers = [(50.0, 52.0, 0.0, 7.0, -21.0, -19.0), (68.0, 70.0, 0.0, 7.0, -21.0, -19.0)]
    return _scene(tmp_path, [("a", [STATION_A], (), (0, 0)), ("b", [STATION_B], (), (0, 0)),
                             ("rail", [span] + piers, (), (0, 0))], decks={"rail"})


def test_t2_a_span_between_two_stations_is_its_own_group_with_its_piers(tmp_path):
    ap, units, who, cache = _spanned(tmp_path)
    v, _ = _groups(ap, units, cache)
    g = v.group_of()
    pa, pb = _who(who, "a")[0], _who(who, "b")[0]
    rail = _who(who, "rail")
    assert len(rail) == 3 and len({g[p] for p in rail}) == 1
    assert len({g[pa], g[pb], g[rail[0]]}) == 3
    # T6: the masks follow the relabelled raster: the span's own outline
    poly = v.outline.polygon(int(g[rail[0]]))
    assert 200.0 <= poly.area <= 320.0


def test_t3_absorb_beats_the_loose_piece_rule(tmp_path):
    """A lamp of a file whose larger group stands far away meets the
    platform: it rides the platform's station, not its file's group."""
    deck = (5.0, 70.0, 8.0, 9.0, -22.0, -18.0)
    lamp = (60.0, 62.0, 0.0, 12.0, -21.0, -19.0)
    far = (300.0, 320.0, 0.0, 5.0, -20.0, 0.0)
    ap, units, who, cache = _scene(tmp_path, [("a", [STATION_A], (), (0, 0)),
                                              ("lamp", [lamp, far], (), (0, 0)),
                                              ("plat", [deck], (), (0, 0))], decks={"plat"})
    v, _ = _groups(ap, units, cache)
    g = v.group_of()
    pa, pd = _who(who, "a")[0], _who(who, "plat")[0]
    pl, pf = sorted(_who(who, "lamp"), key=lambda p: who[p][1])
    assert g[pd] == g[pa] == g[pl] and g[pf] != g[pa]
    # T6: the station's outline holds the platform past its building
    assert v.outline.polygon(int(g[pa])).area >= 1600.0 + 25.0 * 4.0


def test_t4_small_groups_are_never_stations(tmp_path):
    """A deck between two 20 m2 groups meets no station: round 3 (its own)."""
    small = (0.0, 4.0, 0.0, 3.0, -5.0, 0.0)
    deck = (2.0, 80.0, 8.0, 9.0, -4.0, -1.0)
    ap, units, who, cache = _scene(tmp_path, [("s1", [small], (), (0, 0)),
                                              ("s2", [small], (), (76, 0)),
                                              ("plat", [deck], (), (0, 0))], decks={"plat"})
    v, _ = _groups(ap, units, cache)
    g = v.group_of()
    p1, p2, pd = _who(who, "s1")[0], _who(who, "s2")[0], _who(who, "plat")[0]
    assert len({g[p1], g[p2], g[pd]}) == 3


@pytest.mark.parametrize("objs", ["one", "none"])
def test_t5_one_or_no_group_is_round_3(tmp_path, monkeypatch, objs):
    from auto_patch_v2.airport import outline_decks as od
    scene = [("apm", [GUIDEWAY], (), (0, 0))]
    if objs == "one":
        scene.insert(0, ("a", [STATION_A], (), (0, 0)))
    ap, units, _w, cache = _scene(tmp_path, scene, decks={"apm"})
    v, _ = _groups(ap, units, cache)
    monkeypatch.setattr(od, "ride", lambda nd, deck, ras, final, *a, **k: (ras, final))
    v3, _ = _groups(ap, units, cache)
    assert np.array_equal(v.gids, v3.gids)
    assert v.outline.masks == v3.outline.masks
