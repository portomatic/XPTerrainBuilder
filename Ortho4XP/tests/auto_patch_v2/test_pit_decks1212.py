"""RULINGS 2026-12-12l (owner, OMDB's sunken road area): "There are tunnels
and walled ramps provided by the scenery pack that should be respected" -- a
walled pit's cut follows a hard road deck its frame carries out of the floor,
as far as its tunnel portal (``airport/pit_decks``)."""
from __future__ import annotations

import shapely
from auto_patch_v2.model.floor_ground import owns_ground
from test_hanging_objects1298 import _box, _write
from test_walled_pit1949 import _at, _pit, _read


def _deck(tmp_path, x0=5.0, x1=95.0, y=7.0, hard=True, roof_from=None, roof_up=5.0):
    """A road 8 m wide from over the 60 x 40 m pit floor out to ``x1``, its
    top ``y`` over that floor, and (``roof_from``) a roof 5 m over it there."""
    path = _write(tmp_path / "road.obj", [_box(x0, 16.0, x1 - x0, 8.0, 0.2, y0=y - 0.2)],
                  hard=(0,) if hard else ())
    out = [_at(path, "dsf:obj3")]
    if roof_from is not None:
        out.append(_at(_write(tmp_path / "lid.obj", [
            _box(roof_from, 14.0, x1 - roof_from, 12.0, 0.3, y0=y + roof_up)]), "dsf:obj4"))
    return out


def _cut(tmp_path, ground=112.0, **kw):
    floors, notes = _read([*_pit(tmp_path), *_deck(tmp_path, **kw)], ground)
    return floors[0], [f for f in floors if "@deck" in f.id], notes


def test_the_cut_follows_a_hard_road_deck_out_of_the_pit(tmp_path):
    """The pit's floor at 100, its rim at 112: the road leaves it at 107 and
    is cut from past the wall to its end, at its own level."""
    pit, deck, notes = _cut(tmp_path)
    assert len(deck) == 1, notes
    d = deck[0]
    assert d.object_id == "dsf:obj3" and owns_ground(d) and d.seats == ()
    assert abs(float(d.faces[:, :, 2].max()) - 107.0) < 0.05
    x0, _y0, x1, _y1 = d.footprint.bounds
    # one void band of half a wall stands between the two levels
    assert 60.9 < x0 < 61.6 and abs(x1 - 95.0) < 0.1
    # the pit itself is read as before, the road seated with its frame
    assert abs(pit.footprint.area - 2400.0) < 5.0
    assert "dsf:obj3" in {pid for pid, _r, _z in pit.seats}


def test_a_deck_mostly_outside_the_pit_is_not_seated_with_it(tmp_path):
    assert _cut(tmp_path, x0=40.0, x1=120.0)[1] == []


def test_the_cut_ends_at_the_packs_tunnel_portal(tmp_path):
    _pit_, deck, notes = _cut(tmp_path, roof_from=80.0)
    assert len(deck) == 1, notes
    assert abs(deck[0].footprint.bounds[2] - 80.0) < 1.1


def test_a_viaduct_high_over_the_rim_is_no_roof(tmp_path):
    """OMDB: an elevated railway crosses the road 8-14 m over the rim; a strip
    of ground left under it stood across the road."""
    _pit_, deck, _n = _cut(tmp_path, roof_from=80.0, roof_up=15.0)
    assert len(deck) == 1 and abs(deck[0].footprint.bounds[2] - 95.0) < 0.1


def test_a_deck_that_is_not_hard_is_no_road(tmp_path):
    assert _cut(tmp_path, hard=False)[1] == []


def test_a_deck_at_the_ground_is_not_cut(tmp_path):
    """A road leaving the pit 11 m over its floor stands 1 m under the
    ground: within the pit's own bar it is no cut."""
    assert _cut(tmp_path, y=11.0)[1] == []


def test_a_deck_inside_the_pit_adds_no_cut(tmp_path):
    assert _cut(tmp_path, x0=10.0, x1=50.0)[1] == []


def test_one_wall_and_no_crest_stands_between_the_two_levels(tmp_path):
    """OMDB: with a void band each, the outline they shared kept the ground's
    level (-0.4) and stood through the deck (-4.8)."""
    from auto_patch_v2.planar.object_floor_cells import add_object_floor_cells
    from test_hanging_objects1298 import LAW
    pit, deck, _n = _cut(tmp_path)
    cells: list = []
    add_object_floor_cells([pit, deck[0]], LAW, cells, [], [], [], [], [], [])
    def of(role, fl):
        return shapely.union_all([c[2] for c in cells if c[0] == role and c[3] == fl.id])
    low, high = of("tunnel_trench", pit), of("tunnel_trench", deck[0])
    between = shapely.box(60.0, -23.0, high.bounds[0], -17.0)
    wall = of("retaining_wall", deck[0])
    assert low.intersection(high).area < 1e-6
    assert between.difference(wall).area < 0.05 * between.area + 0.01
    assert of("retaining_wall", pit).intersection(between).area < 0.01
