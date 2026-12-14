"""THE ONE PAD OF A GROUP IS ITS OUTLINE (owner RULINGS 2026-12-13b,
2026-12-14a (1)/(2), 2026-12-14b; spec ``outline-groups-spec-20261213``
section 4, test 10, lane L3).

Synthetic clusters through ``geom.cluster_outline.cluster_outlines`` -- the
one mint ``classify/evidence.cluster_pad_pieces`` calls: a cluster carrying
its group's outline mints that outline whole (holes kept, nothing closed);
its own decks keep their ground in the pad; a runway or the airside union
still cuts it; a cluster with no outline keeps the closed footprint rings."""
from __future__ import annotations

import os
import sys

from shapely.geometry import Polygon, box

sys.path.insert(0, os.path.dirname(__file__))

from auto_patch_v2.geom import cluster_outline as CO  # noqa: E402
from auto_patch_v2.geom.sunk_cluster import closed_outline, outline_polygon  # noqa: E402

from test_v2padcluster import _Cl, _sq  # noqa: E402


def ident(lo, la):
    return (float(lo), float(la))


def _drawn(cid, rings, outline, area=20000.0):
    """A cluster with its member rings and its group's outline (a tuple of
    polygons of ``(lat, lon)`` rings, exterior first)."""
    c = _Cl(cid, rings, area=area)
    c.outline = outline
    return c


def _poly_ll(x0, y0, x1, y1, holes=()):
    return (tuple((y, x) for x, y in box(x0, y0, x1, y1).exterior.coords),) + tuple(
        tuple((y, x) for x, y in box(*h).exterior.coords) for h in holes)


def test_the_outline_is_the_pad_not_the_member_rings():
    """Two buildings 3 m apart joined by a deck over the gap (one group,
    13a): the rings close at 0.5 m and stay two pieces; the outline is one
    pad over the gap too."""
    rings = [_sq(0, 0, 40, 30), _sq(43, 0, 80, 30)]
    plain = _Cl("unit:0#1", rings)
    got, _n = CO.cluster_outlines([plain], ident, 0.5)
    assert len(got) == 2
    drawn = _drawn("unit:0#1", rings, (_poly_ll(0, 0, 80, 30),))
    got, n = CO.cluster_outlines([drawn], ident, 0.5)
    assert len(got) == 1 and abs(got[0][2].area - 2400.0) < 1.0
    assert n["outline_pads"] == 1


def test_the_outline_keeps_its_holes():
    """A courtyard the outline leaves open stays open (holes kept)."""
    o = _poly_ll(0, 0, 100, 100, holes=((40, 40, 60, 60),))
    rings = [_sq(0, 0, 100, 40), _sq(0, 60, 100, 100), _sq(0, 40, 40, 60), _sq(60, 40, 100, 60)]
    c = _drawn("unit:0#2", rings, (o,))
    p = outline_polygon(c, ident)
    assert abs(p.area - (10000.0 - 400.0)) < 1.0
    assert abs(closed_outline(c, ident, 0.5).area - p.area) < 1.0


def test_a_member_beyond_the_outline_keeps_its_pad():
    """MEASURED KATL: a cluster's rings can reach past its group's outline
    mask (a garage split off at a link); the pad is the outline AND the
    rings, never less than the rings alone."""
    rings = [_sq(0, 0, 40, 30), _sq(60, 0, 100, 30)]
    c = _drawn("unit:0#6", rings, (_poly_ll(0, 0, 50, 30),))
    assert abs(closed_outline(c, ident, 0.5).area - 2700.0) < 1.0


def test_a_groups_own_deck_keeps_its_ground_in_the_pad():
    """14a (1): no hole in a group's pad under its raised deck; a cluster
    with no outline still loses the deck's shade (rule 8)."""
    deck = box(30, 0, 50, 30)
    rings = [_sq(0, 0, 80, 30)]
    drawn = _drawn("unit:0#3", rings, (_poly_ll(0, 0, 80, 30),))
    got, n = CO.cluster_outlines([drawn], ident, 0.5, shades=deck, aloft=deck)
    assert len(got) == 1 and abs(got[0][2].area - 2400.0) < 1.0
    assert n["aloft_kept_m2"] == 600.0
    plain = _Cl("unit:0#3", rings)
    got, n = CO.cluster_outlines([plain], ident, 0.5, shades=deck, aloft=deck)
    assert abs(sum(g.area for _i, _c, g in got) - 1800.0) < 1.0
    assert n["deck_trimmed"] == 1


def test_another_shade_still_leaves_the_outline():
    """A sunken ramp (a shade that is no deck of the group) still leaves it."""
    ramp = box(0, 0, 10, 30)
    drawn = _drawn("unit:0#4", [_sq(0, 0, 80, 30)], (_poly_ll(0, 0, 80, 30),))
    got, _n = CO.cluster_outlines([drawn], ident, 0.5, shades=ramp, aloft=box(40, 0, 50, 30))
    assert abs(got[0][2].area - 2100.0) < 1.0


def test_the_airside_wins_under_an_outline():
    """14a (2): where the outline reaches over the airside it is cut there."""
    air = Polygon([(60, -10), (120, -10), (120, 40), (60, 40)])
    drawn = _drawn("unit:0#5", [_sq(0, 0, 80, 30)], (_poly_ll(0, 0, 80, 30),))
    got, n = CO.cluster_outlines([drawn], ident, 0.5, airside=air)
    assert abs(got[0][2].area - 1800.0) < 1.0 and n["clipped"] == 1


def test_the_outline_additions_yield_to_the_pavement():
    """14a (2): what the outline adds beyond the rings keeps off the
    pavement it is handed (the mint hands the airport's pavement grown by
    the design's frontage); the rings themselves keep their pad."""
    rings = [_sq(0, 0, 40, 30)]
    c = _drawn("unit:0#7", rings, (_poly_ll(0, 0, 100, 30),))
    pave = box(70, -10, 120, 40)
    assert abs(closed_outline(c, ident, 0.5).area - 3000.0) < 1.0
    assert abs(closed_outline(c, ident, 0.5, yield_to=pave).area - 2100.0) < 1.0
    over = box(20, -10, 120, 40)          # pavement under a member too
    assert abs(closed_outline(c, ident, 0.5, yield_to=over).area - 1200.0) < 1.0
