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

sys.path.insert(0, os.path.dirname(__file__))

from auto_patch_v2.model import outline_pad as ARM  # noqa: E402
from auto_patch_v2.geom import cluster_outline as CO  # noqa: E402
from auto_patch_v2.geom.outline_pads import (OutlineArm, is_addition,  # noqa: E402
                                             outline_polygon)

from test_v2padcluster import _Cl, _sq  # noqa: E402


def ident(lo, la):
    return (float(lo), float(la))


def _drawn(cid, rings, outline, area=20000.0, walled=None):
    """A cluster with its member rings and its group's outline (a tuple of
    polygons of ``(lat, lon)`` rings, exterior first)."""
    c = _Cl(cid, rings, area=area, walled=walled)
    c.outline = outline
    return c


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
                                   outline=OutlineArm(keep_off=air.buffer(K), min_m2=50.0))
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
                                 outline=OutlineArm(keep_off=apron.buffer(K), min_m2=50.0))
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
    assert ARM.fronting(cells, reg) == 0
    reg = types.SimpleNamespace(held={"building7/b0": {}}, platforms=[])
    assert ARM.fronting(cells, reg) == 1


def test_a_leaf_group_gets_its_whole_outline():
    """R6: a group with no root (a leaf the mint pads none of) gets its
    whole outline as additions, never held; under the least piece nothing."""
    c = _drawn("unit:0#3", [_sq(0, 0, 20, 20)], (_poly_ll(0, 0, 20, 20),), walled=0)
    got, n = CO.cluster_outlines([c], ident, 0.5, walled_only=True,
                                 outline=OutlineArm(min_m2=50.0))
    roots, adds = _split(got)
    assert not roots and len(adds) == 1 and abs(adds[0][1].area - 400.0) < 1e-6
    got, n = CO.cluster_outlines([c], ident, 0.5, walled_only=True,
                                 outline=OutlineArm(min_m2=500.0))
    assert not got and n["outline_dropped"] == 1


def test_an_excepted_group_takes_no_addition():
    """B4: a cluster of an EXCEPTED group (bridge, connector, soft, pit,
    isolated) takes no addition and is counted."""
    c = _drawn("unit:0#4", [_sq(0, 0, 20, 20)], (_poly_ll(0, 0, 60, 20),))
    got, n = CO.cluster_outlines([c], ident, 0.5,
                                 outline=OutlineArm(min_m2=50.0, skip=frozenset({"unit:0#4"})))
    assert not _split(got)[1] and n["outline_excepted"] == 1


def test_a_groups_own_deck_keeps_its_ground_another_shade_does_not():
    """14a (1): under the group's own deck the addition keeps its ground;
    a shade that is no deck of the group (a sunken ramp) leaves it."""
    rings = [_sq(0, 0, 20, 30)]
    c = _drawn("unit:0#5", rings, (_poly_ll(0, 0, 80, 30),))
    deck, ramp = box(30, 0, 50, 30), box(70, 0, 80, 30)
    got, n = CO.cluster_outlines([c], ident, 0.5, shades=deck.union(ramp),
                                 outline=OutlineArm(aloft=deck, min_m2=50.0))
    adds = _split(got)[1]
    assert abs(sum(g.area for _i, g in adds) - (70.0 - 20.0) * 30.0) < 1.0
    assert n["aloft_kept_m2"] == 600.0


def test_the_outline_keeps_its_holes_and_two_groups_never_share_ground():
    """A courtyard the outline leaves open stays open; a second group's
    outline overlapping the first (simplified rings) takes only the rest."""
    o = _poly_ll(0, 0, 100, 100, holes=((40, 40, 60, 60),))
    a = _drawn("unit:0#6", [_sq(0, 0, 10, 10)], (o,))
    assert abs(outline_polygon(a, ident).area - 9600.0) < 1.0
    b = _drawn("unit:0#7", [_sq(150, 0, 160, 10)], (_poly_ll(95, 0, 160, 10),))
    got, _n = CO.cluster_outlines([a, b], ident, 0.5, outline=OutlineArm(min_m2=10.0))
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
