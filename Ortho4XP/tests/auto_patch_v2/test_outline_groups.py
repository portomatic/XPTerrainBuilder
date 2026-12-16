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
from auto_patch_v2.airport.footprint_view import FREE, SHEET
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


def test_7_a_piece_far_from_its_files_building_is_its_own_group(tmp_path):
    """RULINGS 2026-12-13d (2) keeps a loose piece with its building; one
    file can also place things far apart (LGAV's approach-light file: 120
    bars over 2.9 km in one group, posts +12.5 m over their ground).
    Beyond ``stray_reach_m`` of the file's largest group a piece is its
    own group (13f (2)); two such pieces never join each other either."""
    bar = (20.0, 21.0, 0.0, 1.0, -1.0, 0.0)
    far = [(x, x + 1.0, 0.0, 1.0, -1.0, 0.0) for x in (300.0, 600.0)]
    ap, units, _w, cache = _scene(tmp_path, [("lights", [BLD, bar, *far], (), (0, 0))])
    v, _ = _groups(ap, units, cache)
    g = v.group_of()
    assert g[0] == g[1]                         # 10 m off: rides its building
    assert len({g[0], g[2], g[3]}) == 3


def test_7_the_piers_under_their_files_deck_are_one_group(tmp_path):
    """A bridge file's piers stand a span apart (KATL's road bridge: 33 m,
    beyond ``stray_reach_m``) under the file's own deck, a line over its
    zero (RAILING).  The deck is above every pier (13f (2): not alone) and
    drawn from above it spans them (13a): one group, as 13d (2) keeps it.
    The same piers with the deck in ANOTHER file stay apart."""
    piers = [(x, x + 10.0, 0.0, 15.0, -10.0, 0.0) for x in (0.0, 60.0, 120.0)]
    deck = (-5.0, 135.0, 15.0, 16.0, -5.05, -4.95)
    for files, apart in (([("bridge", [*piers, deck], (), (0, 0))], 1),
                         ([("piers", piers, (), (0, 0)), ("road", [deck], (), (0, 0))], 3)):
        ap, units, who, cache = _scene(tmp_path, files)
        g = _groups(ap, units, cache)[0].group_of()
        assert len({g[p] for p, (n, b) in who.items() if n != "road" and b < 3}) == apart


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
                                        encoding="utf-8", newline="\n")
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


# RULINGS 2026-12-14c as narrowed by the owner 2026-12-14T23:22Z: a long
# elevated deck joins the groups it meets, but a SPAN (a long free run
# between two buildings, a people mover's) is a group of its own
GUIDEWAY = (8.0, 192.0, 8.0, 9.0, -15.0, 5.0)        # 184 m x 20 m, 8 m up
BIG = (0.0, 40.0, 0.0, 10.0, -40.0, 0.0)             # 40 x 40 m: a building


@pytest.mark.parametrize("kind", ["flag", "signature", None])
def test_a_people_mover_deck_does_not_join_two_buildings(tmp_path, kind):
    """The author's hard-deck object spanning 150 m between two buildings
    cuts; a building the signature pass found a deck plate in is a building
    and joins (outline_decks doc)."""
    ap, units, _w, cache = _scene(tmp_path, [("a", [BIG], (), (0, 0)),
                                             ("b", [BIG], (), (190, 0)),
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


@pytest.mark.parametrize("b_at, deck", [
    (60.0, (30.0, 70.0, 8.0, 9.0, -15.0, 5.0)),      # a platform: free run 20 m < 30 m
    (80.0, (0.0, 85.0, 8.0, 9.0, -15.0, 5.0)),       # free run 40 m, not over its 40 m stretch
])
def test_a_platform_between_two_buildings_joins_them(tmp_path, b_at, deck):
    """No span: the deck joins every group it meets (the owner: the station
    is part of the main terminal group)."""
    ap, units, _w, cache = _scene(tmp_path, [("a", [BIG], (), (0, 0)),
                                             ("b", [BIG], (), (b_at, 0)),
                                             ("apm", [deck], (), (0, 0))],
                                  decks={"apm"})
    v, _ = _groups(ap, units, cache)
    assert _same(v, 0, 1) and _same(v, 0, 2)


def test_a_deck_between_two_small_groups_joins_them(tmp_path):
    """Only groups passing the building test bound a span."""
    ap, units, _w, cache = _scene(tmp_path, [("a", [BLD], (), (0, 0)),
                                             ("b", [BLD], (), (190, 0)),
                                             ("apm", [GUIDEWAY], (), (0, 0))],
                                  decks={"apm"})
    v, _ = _groups(ap, units, cache)
    assert _same(v, 0, 1)


def test_a_span_keeps_its_supports(tmp_path):
    """A post under the span's free run, meeting nothing else, is the
    span's; the span is neither building's."""
    post = (99.0, 101.0, 0.0, 8.0, -6.0, -4.0)
    ap, units, _w, cache = _scene(tmp_path, [("a", [BIG], (), (0, 0)),
                                             ("b", [BIG], (), (190, 0)),
                                             ("apm", [GUIDEWAY], (), (0, 0)),
                                             ("post", [post], (), (0, 0))],
                                  decks={"apm"})
    v, _ = _groups(ap, units, cache)
    g = v.group_of()
    assert _same(v, 2, 3) and g[2] != g[0] and g[2] != g[1] and g[0] != g[1]


def _cells(out, gid):
    r0, c0, m = out.mask(gid)
    r, c = np.nonzero(m)
    return set(zip((r + r0).tolist(), (c + c0).tolist(), strict=True))


def test_4_each_split_piece_keeps_its_mask(tmp_path):
    # spec pack-pads-beyond-gate-20261215 S1: masks_of kept labels > 0 and
    # the split numbers its pieces from -1, so every piece lost its outline
    ap, units, _w, cache = _linked(tmp_path, 60.0, 5.0)
    v, _verdicts = _groups(ap, units, cache, split=True)
    g = v.group_of()
    out = v.outline
    assert g[0] in out.masks and g[2] in out.masks
    parent = next(iter(out.unsplit[2]))
    whole = _cells(_dc.replace(out, masks=out.unsplit[2]), parent)
    a, b = _cells(out, g[0]), _cells(out, g[2])
    assert a and b and not (a & b)
    assert (a | b) < whole                   # the parent less the cut cells
    assert out.area[g[0]] > 0 and out.area[g[2]] > 0
    # the cut link is a group of its own with no outline: no pad on it
    assert g[1] not in (g[0], g[2]) and g[1] not in out.masks


def test_a_sunk_link_is_a_trench_and_keeps_its_buildings_one_group(tmp_path):
    # owner RULINGS 2026-12-12m (1)/(2), 2026-12-15T13:15Z: a link whose
    # level hangs a storey under our ground is a trench shell, dropped
    # before the terrain is shaped: it cuts nothing (the station stays with
    # its terminal) and its cells leave the outline
    a = (0.0, 40.0, 0.0, 10.0, -40.0, 0.0)
    link = (40.0, 100.0, -10.0, -1.0, -25.0, -15.0)
    b = (100.0, 140.0, 0.0, 10.0, -40.0, 0.0)
    ap, units, _w, cache = _scene(tmp_path, [("a", [a], (), (0, 0)), ("link", [link], (), (0, 0)),
                                             ("b", [b], (), (0, 0))],
                                  lambda x, y: np.where(x > 70.0, 5.0, 0.0))
    v, verdicts = _groups(ap, units, cache, split=True)
    g = v.group_of()
    assert _same(v, 0, 2) and g[1] == g[0] and not verdicts
    out = v.outline
    whole = _cells(_dc.replace(out, masks=out.unsplit[2]), next(iter(out.unsplit[2])))
    assert _cells(out, g[0]) < whole           # the trench's cells left the outline


def _carried(tmp_path, link, foot_y, top_y):
    """Two 40 x 40 m buildings 60 m apart, our ground under the second 5 m
    higher (a storey apart), joined by ``link`` (a box ``(x0, x1, y0, y1,
    z0, z1)``) standing on 1 x 1 m feet down to ``foot_y`` every 5 m in two
    rows: the pack's level under the link is its feet's (pads review
    2026-12-15 §4 stage 1 (1))."""
    a = (0.0, 40.0, 0.0, 10.0, -40.0, 0.0)
    b = (100.0, 140.0, 0.0, 10.0, -40.0, 0.0)
    feet = [(x, x + 1.0, foot_y, top_y, z, z + 1.0)
            for x in np.arange(45.0, 96.0, 5.0) for z in (-8.0, -3.0)]
    return _scene(tmp_path, [("a", [a], (), (0, 0)), ("link", [link, *feet], (), (0, 0)),
                             ("b", [b], (), (0, 0))],
                  lambda x, y: np.where(x > 70.0, 5.0, 0.0))


def _unsupported(airport, v, law):
    """``v`` split again with the link test blind to what carries a link
    (the rule before the review): which links read sunk then."""
    out = _dc.replace(v.outline, support=())
    if out.split:
        g0, r0, m0, a0 = out.unsplit
        v = _dc.replace(v, gids=g0, riders=r0)
        out = _dc.replace(out, masks=m0, area=a0, links=(), split=False, unsplit=())
    w, _verdicts = og.split_links(airport, _dc.replace(v, outline=out), law)
    return [q for _g, q in w.outline.links]


def test_a_deck_carried_on_piers_over_its_zero_is_no_trench(tmp_path):
    # the OMDB viaduct: its piers hang 10 m under its zero (its lowest
    # bottom reads sunk), its plate 12.5 m over it (elevated_deck, plate
    # over a storey): it stands over our ground and cuts by the storey
    law = Law.load()
    ap, units, _w, cache = _carried(tmp_path, (40.0, 100.0, 2.0, 12.5, -10.0, -1.0), -10.0, 2.0)
    v, verdicts = _groups(ap, units, cache, law, split=True)
    g = v.group_of()
    assert len({g[0], g[1], g[max(g)]}) == 3 and len(verdicts) == 1
    q = next(q for _g, q in v.outline.links if q.split)
    assert q.need > 3.0 and q.body_m2[2] > q.body_m2[0] / 2 and not q.sunk
    assert any(q.sunk for q in _unsupported(ap, v, law))   # the old rule joined it


def test_a_raised_walkway_is_no_trench(tmp_path):
    # the KATL walkway: its bottom 6.7 m over its zero, its posts 4 m under
    law = Law.load()
    ap, units, _w, cache = _carried(tmp_path, (40.0, 100.0, 6.7, 9.0, -10.0, -1.0), -4.0, 6.7)
    v, verdicts = _groups(ap, units, cache, law, split=True)
    g = v.group_of()
    assert len({g[0], g[1], g[max(g)]}) == 3 and len(verdicts) == 1
    q = next(q for _g, q in v.outline.links if q.split)
    assert q.body_m2[1] > q.body_m2[0] / 2 and not q.sunk
    assert any(q.sunk for q in _unsupported(ap, v, law))


def test_a_trench_whose_floor_reads_as_a_deck_is_still_a_trench(tmp_path):
    # the LGAV Trench_08 shape: its floor slab reads as a deck on its posts,
    # the plate within a storey of its zero: not carried, the link is sunk
    law = Law.load()
    ap, units, _w, cache = _carried(tmp_path, (40.0, 100.0, -1.0, 1.0, -10.0, -1.0), -8.0, -1.0)
    v, verdicts = _groups(ap, units, cache, law, split=True)
    g = v.group_of()
    assert _same(v, 0, max(g)) and not verdicts
    assert any(q.sunk for _g, q in v.outline.links)
    out = v.outline
    whole = _cells(_dc.replace(out, masks=out.unsplit[2]), next(iter(out.unsplit[2])))
    assert _cells(out, g[0]) < whole           # the trench's cells left the outline


def test_a_link_at_grade_is_no_trench_on_a_high_airport(tmp_path):
    # a need is our ground (MSL) less a level in the pack's own frame: on an
    # airport 300 m up every need reads ~300.  A link at its buildings'
    # level is no trench (KATL g0 / g4226 read sunk under the absolute test):
    # the buildings join within a storey and the link keeps its cells
    a = (0.0, 40.0, 0.0, 10.0, -40.0, 0.0)
    link = (40.0, 100.0, 0.0, 3.0, -10.0, -1.0)
    b = (100.0, 140.0, 0.0, 10.0, -40.0, 0.0)
    ap, units, _w, cache = _scene(tmp_path, [("a", [a], (), (0, 0)), ("link", [link], (), (0, 0)),
                                             ("b", [b], (), (0, 0))],
                                  lambda x, y: 300.0 + 0.0 * x)
    v, verdicts = _groups(ap, units, cache, split=True)
    assert _same(v, 0, 2) and _same(v, 0, 1) and not verdicts
    assert not any(q.sunk for _g, q in v.outline.links)
    assert all(q.need > 290.0 for _g, q in v.outline.links)


def test_a_line_hanging_under_its_ground_rides_its_group(tmp_path):
    # a fence stands on its ground; a line hanging 8 m under its zero (a
    # sunk station's platform edge) is a member of the group it stands in
    slab = (2.0, 8.0, -8.0, -7.5, -5.05, -4.95)
    ap, units, _w, cache = _scene(tmp_path, [("a", [BLD], (), (0, 0)),
                                             ("slab", [slab], (), (0, 0))])
    v, _ = _groups(ap, units, cache)
    g = v.group_of()
    assert g[1] != FREE and g[0] == g[1]


def test_a_line_hanging_beyond_its_files_body_rides_its_files_group(tmp_path):
    # owner 2026-12-15T13:15Z: the station's pad takes its platforms -- a
    # platform slab hanging 8 m under the zero OUTSIDE the hall's cells is in
    # the hall's group, never a group of its own
    far = (0.0, 30.0, -8.0, -7.5, -25.05, -24.95)
    ap, units, _w, cache = _scene(tmp_path, [("hall", [BLD, far], (), (0, 0))])
    v, _ = _groups(ap, units, cache)
    g = v.group_of()
    assert g[1] != FREE and g[0] == g[1]
    assert v.kind[1] != SHEET                  # a line, read as thin: it keeps its floor


def test_a_hanging_line_no_group_takes_is_free(tmp_path):
    far = (0.0, 30.0, -8.0, -7.5, -60.05, -59.95)
    ap, units, _w, cache = _scene(tmp_path, [("a", [BLD], (), (0, 0)), ("slab", [far], (), (0, 0))])
    v, _ = _groups(ap, units, cache)
    assert v.group_of()[1] == FREE
