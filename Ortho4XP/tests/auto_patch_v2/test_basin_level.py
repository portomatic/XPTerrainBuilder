"""planar/basin_level: a pit lying in a group's level piece stands under that
level, or it is no pit (pads review 2026-12-15 stage 2)."""
import types

from shapely.geometry import box

from auto_patch_v2.model.group_record import Piece
from auto_patch_v2.planar.basin_level import level_refusal


def _airport(y: float):
    ring = ((0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0))   # lat/lon
    piece = Piece("level", y, y, 1.0, (ring,), (0.5, 0.5))
    frame = types.SimpleNamespace(entry=lambda: (lambda lo, la: (lo * 100.0, la * 100.0)))
    rec = types.SimpleNamespace(gid=7, pieces=(Piece("root", 0.0, 0.0, 1.0, (), (0, 0)), piece))
    return types.SimpleNamespace(group_records=(rec,), frame=frame)


LAW = types.SimpleNamespace(tables=types.SimpleNamespace(structures=types.SimpleNamespace(
    basin=types.SimpleNamespace(admission_depth_m=1.0))))


def test_a_floor_over_the_level_it_lies_in_is_no_pit():
    why = level_refusal("basin:1", box(10, 10, 20, 20), 72.2, 78.0, _airport(-7.7), LAW, "s")
    assert why is not None and "+1.90 m over the level piece" in why and "g7" in why


def test_a_floor_under_its_level_stays_a_pit():
    assert level_refusal("basin:1", box(10, 10, 20, 20), 68.0, 78.0, _airport(-7.7), LAW,
                         "s") is None


def test_a_pit_outside_every_level_is_not_read():
    assert level_refusal("basin:1", box(150, 150, 160, 160), 72.2, 78.0, _airport(-7.7), LAW,
                         "s") is None
