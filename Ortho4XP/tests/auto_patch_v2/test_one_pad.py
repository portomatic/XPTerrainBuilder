"""Twins for the one-pad cleanup (spec ``one-pad-architecture-20261215`` §5
tests (a), (c), (d); owner RULINGS 2026-12-15b and addenda): the replay
names the terrain models, a level beyond a storey is accepted on the
author's ground and refused without it, an accepted level no pad holds is
minted as a pad piece, and no road or lot stands on a pad."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import box

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from auto_patch_v2.airport import author_ground as AG  # noqa: E402
from auto_patch_v2.airport import level_witness as LW  # noqa: E402
from auto_patch_v2.geom.terrain_deck import DeckGrid  # noqa: E402
from test_group_record import _grid, _level  # noqa: E402


def test_a_replay_names_the_captured_terrain_models():
    """(a): ``v2_solve_replay`` hands the outline groups the captured
    terrain models as the build does (``pack_partition._footprint``)."""
    from v2_solve_replay import terrain_model_objects
    tm = SimpleNamespace(name="trench")
    ap = SimpleNamespace(terrain_models=(("dsf:obj1", "a.obj", tm, 0.0),
                                         ("dsf:obj2", "b.obj", None, 0.0)))
    got = terrain_model_objects(ap)
    assert [(o.id, o.terrain_model) for o in got] == [("dsf:obj1", tm)]
    assert terrain_model_objects(SimpleNamespace()) == ()


def _author(floor_y: float, lift: float = 0.0) -> AG.AuthorGround:
    """An author's ground of one flat terrain model over 0..10 x 0..10 at
    ``floor_y`` (placed at the frame origin, heading 0)."""
    from auto_patch_v2.geom.terrain_deck import CELL_M
    n = int(round(24.0 / CELL_M)) + 1
    surf = np.full((n, n), floor_y)
    g = DeckGrid(x0=-1.0, z0=-11.0, bot=surf, top=surf)
    m = SimpleNamespace(xy=(0.0, 0.0), heading=0.0)
    a = AG.AuthorGround(SimpleNamespace())
    a.rows = [(m, g, lift)]
    return a


def test_c_a_level_beyond_a_storey_needs_the_authors_ground():
    """(c): -5 m is beyond one storey; with no terrain, airside or connector
    witness it is refused -- and accepted when the author's ground under
    it stands within 0.5 m, in the pack's frame."""
    c, g = _grid(np.zeros((10, 10)))
    dem = np.full(len(c.h), 100.0)
    lv = _level("lower", -5.0, np.arange(len(c.h)))
    none = np.zeros(len(c.h), bool)
    assert LW.judge(lv, 101.0, c, g, dem, none, (), 3.0)[:3] == ("none", False, "unwitnessed")
    for floor, lift, ok in ((-5.3, 0.0, True), (-6.0, 0.0, False), (-6.0, 1.0, True)):
        a = _author(floor, lift)

        def author(cells, y, a=a):
            return a.agrees(c.e[cells], c.n[cells], y, LW.AGREE_M)
        got = LW.judge(lv, 101.0, c, g, dem, none, (), 3.0, author)
        assert got[:2] == (("author", True) if ok else ("none", False)), (floor, lift)


def test_c_the_authors_ground_must_lie_under_the_level():
    a = _author(-5.0)
    far = np.array([50.0, 51.0, 52.0]), np.array([-50.0, -50.0, -50.0])
    assert not a.agrees(*far, -5.0, 0.5)
    assert not AG.AuthorGround(SimpleNamespace()).agrees(*far, -5.0, 0.5)


def _rec(rings, accepted=True, kind="lower", cls="building", witness="author", lift=0.0):
    from auto_patch_v2.model.group_record import Level
    lv = Level(kind, -7.3, 600.0, 1, rings, lift, 0.0, 0.0, witness, accepted, witness, 7.3,
               rings[0][0])
    return SimpleNamespace(gid=7, cls=cls, levels=(lv,))


@pytest.fixture(scope="module")
def law():
    from auto_patch_v2.law import Law
    return Law.load()


def test_an_accepted_level_no_pad_holds_is_a_pad_piece(law):
    """§3: an accepted lower level outside every named pad is minted as a
    piece; a refused level, a non-building group or a level under a pad
    mints none."""
    from auto_patch_v2.classify.level_pieces import level_pieces

    def ll(x, y):            # an identity frame: lat = y, lon = x
        return (y, x)
    ring = tuple(ll(x, y) for x, y in ((0, 0), (40, 0), (40, 30), (0, 30)))
    ap = SimpleNamespace(frame=SimpleNamespace(entry=lambda: (lambda lo, la: (lo, la))),
                         group_records=(_rec((ring,)),))
    got = level_pieces(ap, law, [box(-100, -100, -50, -50)])
    assert len(got) == 1 and got[0][0].area == pytest.approx(1200.0)
    assert got[0][1:] == (7, -7.3)               # its group and level, for the seat
    # under a pad already: nothing new; half under it: the other half
    assert level_pieces(ap, law, [box(-1, -1, 41, 31)]) == []
    half = level_pieces(ap, law, [box(-1, -1, 20, 31)])
    assert len(half) == 1 and half[0][0].area == pytest.approx(600.0)
    # a refused level, a soft group, a level within a storey (the slicer's)
    for rec in (_rec((ring,), accepted=False), _rec((ring,), cls="soft"),
                _rec((ring,), witness="none")):
        ap.group_records = (rec,)
        assert level_pieces(ap, law, []) == []


def test_a_level_piece_stands_at_its_levels_ground_line(law):
    """C1 per level (lane lonepad2, LGAV station): a floor raised less than
    a storey over its own base pins the piece at the base (where the posts
    stand), never at the floor surface; a lift of a storey or more, or
    none, keeps the floor's ``y``."""
    from auto_patch_v2.classify.level_pieces import level_ground, level_pieces
    from auto_patch_v2.law.tables import storey_m
    storey = storey_m(law)
    assert level_ground(-7.293, 0.673, storey) == pytest.approx(-7.966)
    assert level_ground(-7.3, 0.0, storey) == -7.3
    assert level_ground(-7.3, storey, storey) == -7.3
    ring = ((0.0, 0.0), (0.0, 40.0), (30.0, 40.0), (30.0, 0.0))
    ap = SimpleNamespace(frame=SimpleNamespace(entry=lambda: (lambda lo, la: (lo, la))),
                         group_records=(_rec((ring,), lift=0.67),))
    got = level_pieces(ap, law, [])
    assert len(got) == 1 and got[0][1:] == (7, -7.97)


def _cell(i, role, ref, b):
    from auto_patch_v2.classify.roles import Cell
    return Cell(i, role, ref, tuple(b.exterior.coords)[:-1], (), None, None, "groundside",
                "building" if role == "building" else "cell", {})


def test_no_road_or_lot_stands_on_a_pad():
    """RULINGS 2026-12-15b (2): the classification's own check."""
    from auto_patch_v2.classify.outline_cells import roads_in_pads
    cells = [_cell(0, "building", "building1", box(0, 0, 50, 50)),
             _cell(1, "service_road", "road1", box(50, 0, 60, 50)),       # beside: fine
             _cell(2, "parking_lot", "lot1", box(60, 0, 90, 50))]
    assert roads_in_pads(cells)[:2] == (0, 0.0)
    cells.append(_cell(3, "service_road", "road2", box(40, 0, 70, 10)))  # 100 m2 on the pad
    n, m2, sites = roads_in_pads(cells)
    assert (n, m2) == (1, 100.0) and sites == [("road2", 100.0)]


def test_b_each_pad_is_stamped_with_its_group(monkeypatch):
    """(b): a pad an outline holds takes that view group's record; a pad no
    outline holds is unstamped (the seat votes it, counted)."""
    from auto_patch_v2.classify import pad_stamp as PS
    from auto_patch_v2.model import outline_pad as OP
    from auto_patch_v2.geom import outline_pads as GO
    ring = ((0.0, 0.0), (0.0, 50.0), (50.0, 50.0), (50.0, 0.0))
    monkeypatch.setattr(OP, "group_outlines", lambda ap: [SimpleNamespace(gid=3, rings=(ring,))])
    monkeypatch.setattr(GO, "outline_polygon", lambda rings, to_xy: box(0, 0, 50, 50))
    view = SimpleNamespace(outline=True, group_of=lambda: {1: 3, 2: 3, 5: 9})
    ap = SimpleNamespace(partition=SimpleNamespace(footprint=view),
                         group_records=(SimpleNamespace(gid=70, pids=(1, 2)),
                                        SimpleNamespace(gid=71, pids=(5,))),
                         frame=SimpleNamespace(entry=lambda: None))
    got = PS.pad_groups(ap, [("building1", box(10, 10, 40, 40)),
                             ("building1#1", box(45, 10, 60, 20)),
                             ("building2", box(100, 100, 120, 120))])
    assert got == {"building1": 70}
    # a pad no outline holds takes the record of the mint's piece under it
    got = PS.pad_groups(ap, [("building2", box(100, 100, 120, 120))],
                        [((5,), box(95, 95, 125, 125)), ((1,), box(119, 100, 140, 120))])
    assert got == {"building2": 71}
