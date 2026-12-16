"""Twin of ``planar/piece_lows`` and ``planar/ramp_shade`` (pads review
2026-12-15 §4 stage 2; RULINGS 2026-12-15f): a level cut with its sheet
gives the sheet its plan (and the level's crumbs beside it), and a
floorless ramp's footprint leaves every pad outline through the one
``pad_shade_extra`` union."""
from __future__ import annotations

from types import SimpleNamespace

from shapely.geometry import Point, box

from auto_patch_v2.geom import pad_shade_extra
from auto_patch_v2.planar.piece_lows import TableLow, split_sheets


def _low(sheet, plan):
    return TableLow(-4.0, 0.0, (), -4.0, ((sheet, 0.0, -4.0),), plan)


def test_a_sheet_leaves_its_level_with_its_plan():
    L = box(0, 0, 60, 10)                     # landing 0..20, ramp 20..60
    lv = _low(box(20, 0, 60, 10), box(0, 0, 20, 10))
    (got,), sheets = split_sheets([(lv, L, None, None, None)])
    assert abs(got[1].area - 200.0) < 1e-6
    (part, up, lo), = sheets
    assert (up, lo) == (0.0, -4.0) and abs(part.area - 400.0) < 1e-6


def test_the_level_off_its_own_plan_beside_the_sheet_is_the_sheets():
    # the cut's closing left a 2 m band of the level along the ramp (100 m2,
    # over the crumb size) that is not on the level's own plan
    L = box(0, 0, 60, 12)
    lv = _low(box(20, 0, 60, 10), box(0, 0, 20, 12))
    (got,), ((part, _u, _l),) = split_sheets([(lv, L, None, None, None)])
    assert abs(got[1].area - 240.0) < 1e-6 and abs(part.area - 480.0) < 1e-6


def test_a_level_with_no_sheet_is_untouched():
    L = box(0, 0, 20, 10)
    lv = TableLow(-4.0, 200.0, ())
    (got,), sheets = split_sheets([(lv, L, None, None, None)])
    assert got[1].equals(L) and sheets == []


def test_the_floorless_ramps_join_the_shade_extra():
    ramp = Point(100.0, 100.0).buffer(5.0)
    ap = SimpleNamespace(ramp_shade=ramp)
    assert pad_shade_extra(ap).equals(ramp)
    ap.sunken_ramps = Point(0.0, 0.0).buffer(2.0)
    both = pad_shade_extra(ap)
    assert both.contains(Point(100.0, 100.0)) and both.contains(Point(0.0, 0.0))


def test_a_member_pad_in_its_group_level_is_the_group_pad():
    """One pad, cut per level (owner 2026-12-16T02:04Z): the member pads
    of a group holding a level piece join the group's largest pad."""
    import types

    from shapely.geometry import box

    from auto_patch_v2.model.group_record import Piece
    from auto_patch_v2.planar.piece_lows import level_members
    ring = ((0.0, 0.0), (0.0, 0.5), (0.5, 0.5), (0.5, 0.0), (0.0, 0.0))     # lat/lon
    rec = types.SimpleNamespace(pieces=(Piece("level", -7.7, -7.7, 1.0, (ring,), (0, 0)),))
    to_xy = lambda lo, la: (lo * 100.0, la * 100.0)
    keys = ["b34", "b162", "b163", "b9"]
    polys = [box(0, 0, 200, 200), box(5, 5, 20, 20), box(30, 30, 45, 45), box(100, 100, 120, 120)]
    got = level_members(keys, polys, [7, 7, 7, 7], {7: rec}, to_xy, 10.0)
    assert got == {"b162": "b34", "b163": "b34", "b9": "b34"}
    assert level_members(keys, polys, [7, 8, 7, None], {7: rec}, to_xy, 10.0) == {"b163": "b34"}
    assert level_members(keys, polys, [8, 8, 8, 8], {7: rec}, to_xy, 10.0) == {}
