"""THE GROUP OUTLINE'S ADDITIONS (spec ``group-pads-respec-20261214`` §2
R1-R8, §7 tests T1, T2; owner RULINGS 2026-12-13b, 2026-12-14a/b).

Synthetic clusters through ``geom.cluster_outline.cluster_outlines`` -- the
one derivation the mint (``classify/evidence.cluster_pad_pieces``) and the
census (``constraints/cluster_pad.cluster_polys``) both call.  The ROOT pads
are exactly the unarmed ones (R1); what the outline adds is appended as
``<id>/+<k>`` pieces of the same cluster, K off the airside (R3), less the
shades that are no deck of the group's own (14a (1)), dropped under the
least piece (R2).  Kept from lpads round 1 (0b10a5b7b): its synthetic
clusters and the ``aloft`` reading."""
from __future__ import annotations

import os
import sys
import types

from shapely.geometry import Polygon, box
from shapely.ops import unary_union

sys.path.insert(0, os.path.dirname(__file__))

from auto_patch_v2.model import outline_pad as ARM  # noqa: E402
from auto_patch_v2.geom import cluster_outline as CO  # noqa: E402
from auto_patch_v2.geom.outline_pads import (COVER, GroupOutline, OutlineArm,  # noqa: E402
                                             is_addition, keep_off_cells, outline_polygon)

from test_v2padcluster import _Cl, _sq  # noqa: E402


def ident(lo, la):
    return (float(lo), float(la))


def _drawn(cid, rings, outline, area=20000.0, walled=None):
    """A cluster with its member rings and its group's outline (a tuple of
    polygons of ``(lat, lon)`` rings, exterior first)."""
    c = _Cl(cid, rings, area=area, walled=walled)
    c.outline = outline
    return c


def _arm(clusters, groups=None, cls=None, **kw):
    """The arm with each drawn cluster its own view group (``groups``: a
    list of ``(outline, cluster ids)`` instead; ``cls``: gid -> class)."""
    if groups is None:
        groups = [(c.outline, (c.id,)) for c in clusters if getattr(c, "outline", ())]
    return OutlineArm(groups=tuple(
        GroupOutline(gid=i, rings=o, cids=tuple(ids), cls=(cls or {}).get(i, "building"),
                     excepted=(cls or {}).get(i, "building") != "building")
        for i, (o, ids) in enumerate(groups)), **kw)


def _poly_ll(x0, y0, x1, y1, holes=()):
    return (tuple((y, x) for x, y in box(x0, y0, x1, y1).exterior.coords),) + tuple(
        tuple((y, x) for x, y in box(*h).exterior.coords) for h in holes)


def _split(got):
    return ([(i, g) for i, _c, g in got if not is_addition(i)],
            [(i, g) for i, _c, g in got if is_addition(i)])


K = 4.0     # pad_frontage_m 3.0 + frontage_near_miss_m 1.0


def test_t1_the_roots_are_the_unarmed_roots():
    """T1 (R1): every root polygon and id is the same with the arm on and
    off, and ``pads`` counts the roots alone."""
    rings = [_sq(0, 0, 40, 30), _sq(43, 0, 80, 30)]
    c = _drawn("unit:0#1", rings, (_poly_ll(-10, -10, 90, 40),))
    air = box(60, 45, 200, 100)
    off, n_off = CO.cluster_outlines([c], ident, 0.5)
    on, n_on = CO.cluster_outlines([c], ident, 0.5,
                                   outline=_arm([c], keep_off=air.buffer(K), min_m2=50.0))
    roots, adds = _split(on)
    assert [(i, g.wkb) for i, _c, g in off] == [(i, g.wkb) for i, g in roots]
    assert n_on["pads"] == n_off["pads"] == len(off)
    assert adds and all(i.startswith("unit:0#1/+") for i, _g in adds)
    whole = sum(g.area for _i, g in roots) + sum(g.area for _i, g in adds)
    assert abs(whole - 100.0 * 50.0) < 1.0      # the outline, all of it
    assert n_on["outline_pads"] == len(adds)


def test_t2_no_addition_lies_within_k_of_the_airside():
    """T2 (R3): an addition never comes within K of the airside it is handed,
    and the apron wins under the outline (14a (2))."""
    rings = [_sq(0, 0, 40, 30)]
    c = _drawn("unit:0#2", rings, (_poly_ll(0, 0, 120, 30),))
    apron = box(80, -20, 200, 60)
    got, n = CO.cluster_outlines([c], ident, 0.5,
                                 outline=_arm([c], keep_off=apron.buffer(K), min_m2=50.0))
    _roots, adds = _split(got)
    assert len(adds) == 1
    assert adds[0][1].distance(apron) >= K - 1e-6
    assert abs(adds[0][1].area - (80.0 - K - 40.0) * 30.0) < 1.0


def test_t2_fronting_counts_a_planned_addition():
    """T2 (R8): ``fronting`` counts the additions the block planner held or
    planned -- a block ``<ref>/b<k>`` reads as its unit."""
    cells = [types.SimpleNamespace(role="building", ref="building7",
                                   evidence={ARM.OUTLINE_PAD_KEY: 1.0}),
             types.SimpleNamespace(role="building", ref="building3", evidence={})]
    reg = types.SimpleNamespace(held={"building3": {}}, platforms=[])
    assert ARM.fronting(cells, reg) == []
    reg = types.SimpleNamespace(held={"building7/b0": {}}, platforms=[])
    assert ARM.fronting(cells, reg) == ["building7"]


def test_a_leaf_group_gets_its_whole_outline():
    """R6: a group with no root (a leaf the mint pads none of) gets its
    whole outline as additions, never held; under the least piece nothing."""
    c = _drawn("unit:0#3", [_sq(0, 0, 20, 20)], (_poly_ll(0, 0, 20, 20),), walled=0)
    got, n = CO.cluster_outlines([c], ident, 0.5, walled_only=True,
                                 outline=_arm([c], min_m2=50.0))
    roots, adds = _split(got)
    assert not roots and len(adds) == 1 and abs(adds[0][1].area - 400.0) < 1e-6
    got, n = CO.cluster_outlines([c], ident, 0.5, walled_only=True,
                                 outline=_arm([c], min_m2=500.0))
    assert not got and n["outline_dropped"] == 1


def test_an_excepted_group_takes_no_addition():
    """B4: a cluster of an EXCEPTED group (bridge, connector, soft, pit,
    isolated) takes no addition and is counted."""
    c = _drawn("unit:0#4", [_sq(0, 0, 20, 20)], (_poly_ll(0, 0, 60, 20),))
    got, n = CO.cluster_outlines([c], ident, 0.5,
                                 outline=_arm([c], cls={0: "bridge"}, min_m2=50.0))
    assert not _split(got)[1] and n["outline_excepted"] == 1


def test_t1_a_group_a_deck_cut_parted_mints_its_outline_once():
    """T1 (G1, spec ``group-pads-architecture-review-20261215``): a group a
    deck cut parted into three clusters under new ids -- a walled hall, a
    second walled hall, a leaf deck -- mints its outline ONCE, less every
    root, named on the cluster with the largest root; no cluster carries
    the outline."""
    hall, wing = _Cl("unit:0#901", [_sq(0, 0, 40, 30)]), _Cl("unit:0#902", [_sq(60, 0, 80, 30)])
    deck = _Cl("unit:0#903", [_sq(40, 10, 60, 20)], walled=0)
    arm = _arm([], groups=[((_poly_ll(-10, -10, 90, 40),), ("unit:0#903", "unit:0#902",
                                                             "unit:0#901"))], min_m2=50.0)
    got, n = CO.cluster_outlines([hall, wing, deck], ident, 0.5, walled_only=True, outline=arm)
    roots, adds = _split(got)
    assert sorted(i for i, _g in roots) == ["unit:0#901", "unit:0#902"]
    assert adds and all(i.startswith("unit:0#901/+") for i, _g in adds)
    whole = sum(g.area for _i, g in roots) + sum(g.area for _i, g in adds)
    assert abs(whole - 100.0 * 50.0) < 1.0
    cover = n["outline_cover_m2"]
    assert abs(cover["root_own"] - (40.0 * 30.0 + 20.0 * 30.0)) < 1.0
    assert abs(cover["total"] - 100.0 * 50.0) < 1e-6 and not n["outline_listed"]


def test_t2_the_roots_are_equal_with_the_arm_on_and_off_for_a_parted_group():
    """T2 (G1): with the group keyed by the view, the roots of every
    cluster of a parted group are byte-equal arm on and off."""
    cl = [_Cl("unit:0#911", [_sq(0, 0, 40, 30)]), _Cl("unit:0#912", [_sq(60, 0, 80, 30)])]
    arm = _arm([], groups=[((_poly_ll(-10, -10, 90, 40),), ("unit:0#911", "unit:0#912"))],
               keep_off=box(85, -50, 200, 100), min_m2=50.0)
    off, n_off = CO.cluster_outlines(cl, ident, 0.5)
    on, n_on = CO.cluster_outlines(cl, ident, 0.5, outline=arm)
    assert [(i, g.wkb) for i, _c, g in off] == [(i, g.wkb) for i, g in _split(on)[0]]
    assert n_on["pads"] == n_off["pads"]


def test_the_coverage_sums_to_the_outlines_and_lists_what_is_not_minted():
    """Coverage row: every outline's area is minted or listed by reason --
    another group's root, the airside keep-off, an excepted group, a group
    that forms no cluster -- and the classes sum to the outlines' area."""
    a = _Cl("unit:0#921", [_sq(0, 0, 20, 20)])
    b = _Cl("unit:0#922", [_sq(200, 0, 220, 20)])
    groups = [((_poly_ll(0, 0, 60, 20),), ("unit:0#921",)),
              ((_poly_ll(100, 0, 110, 10),), ()),                     # no cluster
              ((_poly_ll(200, 0, 260, 20),), ("unit:0#922",)),        # excepted
              ((_poly_ll(300, 0, 330, 20),), ("unit:0#999",))]        # not minted
    arm = _arm([], groups=groups, cls={2: "soft"}, keep_off=box(40, -5, 400, 30), min_m2=50.0)
    cl = [a, b, _Cl("unit:0#999", [_sq(300, 0, 301, 1)], walled=0)]
    got, n = CO.cluster_outlines(cl, ident, 0.5, walled_only=True, outline=arm)
    cover = n["outline_cover_m2"]
    assert set(cover) == set(COVER) | {"total"}
    assert abs(cover["total"] - (60 * 20 + 10 * 10 + 60 * 20 + 30 * 20)) < 1e-6
    assert abs(sum(v for k, v in cover.items() if k != "total") - cover["total"]) < 1e-6
    assert abs(cover["excepted"] - 1200.0) < 1e-6 and abs(cover["no_cluster"] - 100.0) < 1e-6
    assert {(r["gid"], r["reason"]) for r in n["outline_listed"]} == {(1, "no_cluster"),
                                                                      (3, "airside")}


def test_a_groups_own_deck_keeps_its_ground_another_shade_does_not():
    """14a (1): under the group's own deck the addition keeps its ground;
    a shade that is no deck of the group (a sunken ramp) leaves it."""
    rings = [_sq(0, 0, 20, 30)]
    c = _drawn("unit:0#5", rings, (_poly_ll(0, 0, 80, 30),))
    deck, ramp = box(30, 0, 50, 30), box(70, 0, 80, 30)
    got, n = CO.cluster_outlines([c], ident, 0.5, shades=deck.union(ramp),
                                 outline=_arm([c], aloft=deck, min_m2=50.0))
    adds = _split(got)[1]
    assert abs(sum(g.area for _i, g in adds) - (70.0 - 20.0) * 30.0) < 1.0
    assert n["aloft_kept_m2"] == 600.0


def test_the_outline_keeps_its_holes_and_two_groups_never_share_ground():
    """A courtyard the outline leaves open stays open; a second group's
    outline overlapping the first (simplified rings) takes only the rest."""
    o = _poly_ll(0, 0, 100, 100, holes=((40, 40, 60, 60),))
    a = _drawn("unit:0#6", [_sq(0, 0, 10, 10)], (o,))
    assert abs(outline_polygon(a.outline, ident).area - 9600.0) < 1.0
    b = _drawn("unit:0#7", [_sq(150, 0, 160, 10)], (_poly_ll(95, 0, 160, 10),))
    got, _n = CO.cluster_outlines([a, b], ident, 0.5, outline=_arm([a, b], min_m2=10.0))
    adds = _split(got)[1]
    for j, (_i, g) in enumerate(adds):
        for _k, h in adds[j + 1:]:
            assert g.intersection(h).area < 1e-6


def test_the_arm_is_none_when_the_knob_is_off():
    """R7: ``[outline_groups] pad_outline = false`` builds no arm."""
    law = types.SimpleNamespace(tables=types.SimpleNamespace(
        structures=types.SimpleNamespace(outline_groups=types.SimpleNamespace(pad_outline=False))))
    assert ARM.outline_arm(None, law, Polygon(), ident) is None
    assert not ARM.armed(law)


def test_t6_a_post_at_an_upper_height_off_that_levels_plan_is_not_judged():
    """T6 (spec §5): a two-level group -- the root at 0, one accepted upper
    level at +4.35 over a small plan -- reads as posts the uprights standing
    on the root anywhere and those at +4.35 on the upper level's own plan;
    an upright at +4.35 200 m away stands on the group's own deck and is no
    post (KATL g116142's "float +4.82")."""
    import numpy as np

    from auto_patch_v2.airport.group_record import _posts
    e = np.array([0.0, 50.0, 10.0, 11.0, 210.0, 60.0])
    n = np.zeros(6)
    h = np.array([0.0, 0.02, 4.35, 4.35, 4.36, 9.0])
    surf = np.array([False, False, True, False, False, False])
    c = types.SimpleNamespace(e=e, n=n, h=h, surf=surf)
    upper = types.SimpleNamespace(cells=np.array([2]), touch=4.35)
    rd = types.SimpleNamespace(root=0.0, levels=[upper])
    got = _posts(c, types.SimpleNamespace(s=0.25), rd,
                 [types.SimpleNamespace(accepted=True)], 0.5, 3.0)
    assert got.tolist() == [0, 1, 3]
    got = _posts(c, types.SimpleNamespace(s=0.25), rd,
                 [types.SimpleNamespace(accepted=False)], 0.5, 3.0)
    assert got.tolist() == [0, 1]


def test_r3_an_addition_keeps_off_every_classified_airside_cell():
    """R3 at classify: an addition is cut K off an airside cell the
    evidence never saw (an OSM taxiway's width, a gap apron); a root is
    never cut; a piece under the least area is dropped."""
    pads = [("building1", box(0, 0, 50, 30)), ("building2", box(60, 0, 120, 30))]
    taxi = [box(100, -50, 140, 80)]
    got, dropped = keep_off_cells(pads, {"building2"}, taxi, K, 50.0)
    assert got[0] == pads[0]
    assert got[1][0] == "building2" and got[1][1].distance(taxi[0]) >= K - 1e-6
    got, dropped = keep_off_cells(pads, {"building2"}, [box(61, -50, 140, 80)], K, 50.0)
    assert len(got) == 1 and dropped == 1


def test_t5_a_road_crossing_an_addition_is_clipped_at_its_edge_and_shares_the_rim():
    """T5 (B1/B2): a road drawn across an outline addition on a hillside
    (the DEM 6 m lower south of the pad) is clipped at the pad's footprint
    and shares its rim -- the hillside hold that knifes a root's road never
    stands at an addition (``unheld``)."""
    from shapely.geometry import Polygon

    from auto_patch_v2.classify import load_rules
    from auto_patch_v2.classify.roles import Cell, _cut_back_groundside
    from auto_patch_v2.law import Law
    from tests.auto_patch_v2.test_pad_touch import _airport, _rect
    from tests.auto_patch_v2.test_pad_touch import _Dem

    class _Hill(_Dem):
        def z(self, x: float, y: float) -> float:
            return 700.0 - (6.0 if y < 100.0 else 0.0)
    law = Law.for_airport("ZZZZ")
    pad = Cell(0, "building", "building7", _rect(100.0, 100.0, 200.0, 200.0), (), None, None,
               "airside", "pad", {ARM.OUTLINE_PAD_KEY: 1.0})
    road = Cell(1, "service_road", "small_roads:-1", _rect(140.0, 40.0, 160.0, 150.0), (),
                None, None, "groundside", "service_road", {"osm_ribbon": 1.0})
    got, _n = _cut_back_groundside([pad, road], law, load_rules(), _airport(law, _Hill()),
                                   unheld={"building7"})
    p = Polygon(pad.ring)
    r = [Polygon(c.ring, c.holes) for c in got if c.role == "service_road"]
    assert r and all(q.intersection(p).area < 1e-6 for q in r)
    assert min(q.distance(p) for q in r) < 1e-6           # the weld: the rim is shared


def test_t3_stage_one_reads_the_roots_alone():
    """T3 (R1/R3): the stage-1 pad set (``Evidence.base_pads``) is the
    roots alone -- an addition is stage 2's ground, so a held root's rim
    in the stage-1 map carries no node of an addition beside it and the
    airside face vertex set is the OFF arm's."""
    from auto_patch_v2.classify import evidence as EV
    root, add = box(0, 0, 50, 50), box(50, 0, 80, 50)
    EV._OUTLINE_POLYS[:] = [add]
    try:
        assert EV._roots_only([("building1", root), ("building2", add)]) == [("building1", root)]
        assert EV.outline_refs([("building1", root), ("building2", add)]) == {"building2"}
    finally:
        EV._OUTLINE_POLYS.clear()


def test_r5_an_addition_keeps_apart_from_another_groups_root():
    """R5: an addition never welds to ANOTHER group's root (one rim, one
    level, would carry the neighbour to this group's height); it keeps the
    knife's gap off it, while its own root's rim is shared."""
    from auto_patch_v2.geom.outline_pads import outline_additions
    a, b = _Cl("A", [box(0, 0, 100, 40)]), _Cl("B", [box(100, 0, 140, 40)])
    a.outline = [[[(y, x) for x, y in box(0, 0, 100, 40).exterior.coords]]]
    root_a, root_b = box(0, 0, 40, 40), box(100, 0, 140, 40)
    got = outline_additions([a, b], [0, 1], [root_a, root_b], lambda lo, la: (lo, la),
                            _arm([a], apart_m=1.5), owners=["A", "B"])
    (pid, _c, g), = got
    assert pid == "A/+0" and g.distance(root_a) < 1e-6
    assert g.distance(root_b) >= 1.5 - 1e-6


def test_r5_an_addition_is_one_plane_with_its_root():
    """R5: ``_plane_groups`` folds ``<cid>/+<k>`` into its cluster's entry,
    the plain root ``<cid>`` included."""
    from auto_patch_v2.constraints import cluster_pad as CP
    faces = {"unit:1#2": [0], "unit:1#2/+0": [1], "unit:3#4/+0": [2]}
    planar = types.SimpleNamespace(faces={0: types.SimpleNamespace(ref="building1"),
                                          1: types.SimpleNamespace(ref="building9"),
                                          2: types.SimpleNamespace(ref="building10")})
    groups = [(0, "building1", [0, 1, 2]), (1, "building9", [2, 3, 4]),
              (2, "building10", [5, 6, 7])]
    orig = CP.cluster_pad_faces
    CP.cluster_pad_faces = lambda *_a, **_k: faces
    try:
        out = CP._plane_groups(planar, None, object(), groups)
    finally:
        CP.cluster_pad_faces = orig
    fids = sorted(q for _f, _r, _g, q in out)
    assert fids == [(0, 1), (2,)]


# spec pack-pads-beyond-gate-20261215 R2-R4 (RULINGS 2026-12-15c): the gate
# reads the roots (door pieces) alone; the body is the outline beyond what
# the gate kept, never on a structure floor's ground
GATE = box(-100, -100, 50, 100)


def _door(g):
    return [] if not g.intersects(GATE) else [g.intersection(GATE)]


def test_an_off_gate_group_gets_its_whole_outline_as_body_and_the_roots_hold():
    rings = [_sq(100, 0, 140, 30)]
    c = _drawn("unit:0#11", rings, (_poly_ll(90, -10, 150, 40),))
    off, _n = CO.cluster_outlines([c], ident, 0.5, outline=_arm([c], min_m2=50.0))
    on, n = CO.cluster_outlines([c], ident, 0.5, outline=_arm([c], min_m2=50.0, door=_door))
    assert [(i, g.wkb) for i, _c, g in off if not is_addition(i)] == \
        [(i, g.wkb) for i, g in _split(on)[0]]           # stage 1's roots: unchanged
    adds = _split(on)[1]
    assert abs(sum(g.area for _i, g in adds) - 60.0 * 50.0) < 1.0
    assert n["outline_cover_m2"]["root_other"] == 0.0


def test_a_straddling_root_keeps_its_airport_part_as_door_and_the_rest_is_body():
    rings = [_sq(0, 0, 100, 30)]
    c = _drawn("unit:0#12", rings, (_poly_ll(0, 0, 100, 30),))
    got, n = CO.cluster_outlines([c], ident, 0.5, outline=_arm([c], min_m2=50.0, door=_door))
    _roots, adds = _split(got)
    body = unary_union([g for _i, g in adds])
    assert abs(body.area - 50.0 * 30.0) < 1.0 and body.bounds[0] >= 50.0 - 1e-6
    cov = n["outline_cover_m2"]
    assert cov["root_other"] == 0.0 and abs(cov["root_own"] - 50.0 * 30.0) < 1.0


def test_the_body_never_lies_on_a_structure_floors_ground():
    rings = [_sq(0, 0, 40, 30)]
    c = _drawn("unit:0#13", rings, (_poly_ll(0, 0, 160, 30),))
    floor = box(80, -10, 120, 40)
    got, n = CO.cluster_outlines([c], ident, 0.5,
                                 outline=_arm([c], min_m2=50.0, ground=floor))
    adds = _split(got)[1]
    assert adds and all(g.intersection(floor).area < 1e-6 for _i, g in adds)
    assert abs(n["outline_cover_m2"]["ground"] - 40.0 * 30.0) < 1.0


def test_the_floor_shade_holds_each_floor_and_corridor_and_the_frame_rows():
    # planar/floor_shade (R4): footprint + wall band, a corridor's plan too;
    # frame ids are the floors' (placement, covers, seats)
    from types import SimpleNamespace as NS

    from auto_patch_v2.law import Law
    from auto_patch_v2.planar.floor_shade import floor_shade
    law = Law.load()
    fl = NS(hidden=False, footprint=box(0, 0, 10, 10), object_id="o1", covers=("o2",),
            seats=(("o3", "r", 0.0),), rim_banks=False, rim_tops=())
    cor = NS(footprint=box(50, 0, 60, 10))
    shade, ids = floor_shade(NS(dem=None), [fl], law, [cor])
    assert ids == {"o1", "o2", "o3"}
    assert shade.contains(box(0, 0, 10, 10)) and shade.contains(box(50, 0, 60, 10))
    assert floor_shade(NS(dem=None), [], law) == (None, frozenset())
