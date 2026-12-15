"""THE GROUP'S OUTLINE PAD AT ITS GROUP'S LEVELS (spec ``group-pads-
architecture-review-20261215`` §4 G2/G3/G5 and the channel yield; tests
T3-T6 of §4.3): an unwitnessed addition stands at its record's root level,
every piece of a group rides one zero, a lower level under an addition is
its slice, the channel never stands back from an addition, and the
leftovers inside a padded outline are absorbed or listed."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from auto_patch_v2.constraints import group_pads as gp
from auto_patch_v2.law import Law
from shapely.geometry import Polygon, box

sys.path.insert(0, str(Path(__file__).parent))


@pytest.fixture(scope="module")
def law():
    return Law.load()


class _PM:
    """A planar map stub: faces whose rings are vertex lists."""

    def __init__(self, faces):
        self.faces = {k: SimpleNamespace(ring=tuple(v), holes=(), role="building", ref=r)
                      for k, (r, v) in faces.items()}
        self.registries = SimpleNamespace(landings={}, landing_runouts={})

    def ring_vertices(self, cycle):
        return tuple(cycle)


def _owned(monkeypatch, faces, by_ref, cells, roots):
    """``owned_pads`` over stub pads: ``faces`` {fid: (ref, verts, polygon)},
    ``by_ref`` the census's pad -> cluster reading."""
    from auto_patch_v2.constraints import cluster_pad, pads
    pm = _PM({k: (r, v) for k, (r, v, _p) in faces.items()})
    monkeypatch.setattr(pads, "_pad_polys",
                        lambda _p, _l: [(k, r, v, p) for k, (r, v, p) in faces.items()])
    monkeypatch.setattr(cluster_pad, "_face_map", lambda *_a: ({}, by_ref, {}))
    monkeypatch.setattr(cluster_pad, "_base_ref", lambda r: str(r).split("#")[0])
    airport = SimpleNamespace(clusters=[SimpleNamespace(id="c1", pids=(10, 11)),
                                        SimpleNamespace(id="c2", pids=(20,))])
    groups = {10: 1, 11: 1, 20: 2}
    return gp.owned_pads(pm, Law.load(), airport, groups, (), cells, roots)


def test_t3_a_rootless_groups_addition_stands_at_its_root_level():
    # few cells over the addition read a floor a storey up: the plurality of
    # the group's cells ("group") put the pad there; the root level holds
    own = {"building2": (3.1, 6)}
    lv = gp._levels(own, {"building2": box(0, 0, 10, 10)}, {"building2": np.full(6, 3.1)},
                    0.0, {"building2"}, -0.4)
    assert lv == {"building2": (-0.4, 6, "root")}
    # without the root given (the off arm's reading) nothing changes
    assert gp._levels(own, {"building2": box(0, 0, 10, 10)},
                      {"building2": np.full(6, 3.1)})["building2"][2] == "group"
    # an addition WITH its own evidence of a lower floor still stands at
    # the root (that floor is its pit, the slicer's); with no root at all
    # it keeps its own read
    lv = gp._levels({"building2": (-4.0, 80)}, {"building2": box(0, 0, 10, 10)},
                    {"building2": np.full(80, -4.0)}, 0.0, {"building2"}, 0.0)
    assert lv["building2"] == (0.0, 80, "root")
    lv = gp._levels({"building2": (-4.0, 80)}, {"building2": box(0, 0, 10, 10)},
                    {"building2": np.full(80, -4.0)}, 0.0, {"building2"}, None)
    assert lv["building2"] == (-4.0, 80, "own")


def test_t3_owned_pads_reads_the_addition_off_the_census(monkeypatch):
    e = np.linspace(1, 9, 6)
    faces = {1: ("building2", [1, 2, 3, 4], box(0, 0, 10, 10))}
    got = _owned(monkeypatch, faces, {"building2": ["c1/+0"]},
                 {1: [(e, e, np.full(6, 3.1))]}, {1: -0.4})
    assert [(p.key, p.yk, p.how) for p in got[1]] == [("building2", -0.4, "root")]


def test_t4_two_disjoint_pieces_of_one_group_share_one_zero(monkeypatch):
    # a witnessed root pad at -1.5 and two additions far apart: both stand
    # at the root PAD's level, never the record's root (LGAV g4576: an
    # upper floor 5.95 m up) nor what lies nearest each
    e = np.linspace(1, 9, 60)
    faces = {1: ("building1", [1, 2, 3, 4], box(0, 0, 10, 10)),
             2: ("building5", [5, 6, 7, 8], box(100, 0, 110, 10)),
             3: ("building6", [9, 10, 11, 12], box(-100, 0, -90, 10))}
    got = _owned(monkeypatch, faces,
                 {"building1": ["c1"], "building5": ["c1/+0"], "building6": ["c1/+1"]},
                 {1: [(e, e, np.full(60, -1.5))]}, {1: 5.95})
    lv = {p.key: (p.yk, p.how) for p in got[1]}
    assert lv == {"building1": (-1.5, "own"), "building5": (-1.5, "root"),
                  "building6": (-1.5, "root")}


def test_t4_an_addition_sharing_a_vertex_with_its_root_is_one_level(monkeypatch):
    e = np.linspace(1, 9, 60)
    faces = {1: ("building1", [1, 2, 3, 4], box(0, 0, 10, 10)),
             2: ("building5", [4, 3, 7, 8], box(10, 0, 20, 10))}
    got = _owned(monkeypatch, faces, {"building1": ["c1"], "building5": ["c1/+0"]},
                 {1: [(e, e, np.full(60, 0.3))]}, {1: -0.2})
    lv = {p.key: p.yk for p in got[1]}
    assert lv["building1"] == lv["building5"]


def test_t5_a_lower_level_under_an_addition_is_its_slice(law):
    # the slicer reads every pad region of its group, an addition with them:
    # a group whose root stands elsewhere and whose addition holds a level
    # 6 m down gets that level cut out of the addition (the pit)
    from test_low_slices import _airport, _seat

    from auto_patch_v2.model.registries import Registries
    from auto_patch_v2.planar.low_slices import slice_pads
    from auto_patch_v2.planar.overlay import Region
    jj, ii = np.meshgrid(np.arange(80), np.arange(60))
    tread = np.where(jj + 0.5 > 50.0, -6.0, 0.0)
    pads = [Region("building", "building9", box(0, 0, 80, 60), None, None, "groundside",
                   "cell")]
    reg = Registries()
    out = slice_pads(pads, [], _airport(tread), law, 0.5, {}, reg=reg, seat=_seat())
    lows = {k: v for k, v in reg.landings.items() if v.get("source") == "underside"}
    assert list(lows) == ["building9/p1"] and lows["building9/p1"]["y_lo"] == -6.0
    assert "building9/p1" in {r.ref for r in out}


def test_the_channel_runs_under_an_addition_and_cuts_it():
    from auto_patch_v2.classify.roles import Cell, Classification
    from auto_patch_v2.model.outline_pad import OUTLINE_PAD_KEY
    from auto_patch_v2.planar.structures import build_structures
    from test_channel_building_standoff2266 import _BUILDING, _channel
    from test_v2channel import _cells
    law = Law.for_airport("ZZZZ")
    ap, _cl, chans = _channel(law)
    b = Polygon(_BUILDING)

    def run(evidence):
        cells = [*_cells(), Cell(9, "building", "building0", _BUILDING, (), None, None,
                                 "groundside", "building", evidence)]
        out, _t, _s = build_structures(ap, Classification(tuple(cells), (), {}, ()), law,
                                       channels=chans)
        floor = [Polygon(c.ring, c.holes) for c in out.cells if c.role == "tunnel_trench"]
        pad = [Polygon(c.ring, c.holes) for c in out.cells if c.role == "building"]
        return floor, pad
    floor, pad = run({})
    assert floor and all(f.intersection(b).area < 1e-6 for f in floor)
    floor, pad = run({OUTLINE_PAD_KEY: 1.0})
    # an addition is no object's floor: the channel runs under its ground
    assert sum(f.intersection(b).area for f in floor) > 1.0
    # and the channel's knife takes that ground out of the addition
    assert all(p.intersection(f).area < 1e-3 for p in pad for f in floor)
    assert sum(p.area for p in pad) < b.area - 1.0


def _cell(i, role, ref, b, side="groundside", evidence=None):
    from auto_patch_v2.classify.roles import Cell
    return Cell(i, role, ref, tuple(b.exterior.coords)[:-1], (), None, None, side,
                "building" if role == "building" else "cell", evidence or {})


def test_t6_a_gap_cell_inside_an_outline_is_absorbed_and_an_apron_piece_listed(
        law, monkeypatch):
    from auto_patch_v2.classify import outline_cells as oc
    from auto_patch_v2.geom.outline_pads import GroupOutline
    from auto_patch_v2.model.outline_pad import OUTLINE_PAD_KEY
    # one group outline 0..100 x 0..100: its addition holds the west half;
    # a gap piece, a road of its own and an apron-origin piece stand in
    # the east half, a lot outside the outline, and a taxiway 300 m off
    monkeypatch.setattr(oc, "_outlines", lambda _a: [
        (GroupOutline(7, (), ("c1",), "building"), box(0, 0, 100, 100))])
    cells = [_cell(0, "building", "building3", box(0, 0, 50, 100),
                   evidence={OUTLINE_PAD_KEY: 1.0}),
             _cell(1, "groundside_pavement", "gap:4", box(55, 0, 70, 15)),
             _cell(2, "groundside_pavement", "pav9#beyond1", box(55, 60, 100, 100),
                   evidence={"road_beyond_page": "pav9"}),
             _cell(3, "parking_lot", "lot1", box(200, 0, 240, 40)),
             _cell(4, "primary_parallel", "twy", box(400, 0, 420, 100), side="airside"),
             _cell(5, "service_road", "small_roads:-1", box(55, 20, 100, 30)),
             _cell(6, "groundside_pavement", "pav3", box(55, 32, 100, 55))]
    stats: dict = {}
    out = oc.absorb_leftovers(cells, SimpleNamespace(), law, stats)
    by = {c.ref: c for c in out}
    assert "gap:4" not in by and by["building3#1"].role == "building"
    assert by["building3#1"].evidence[OUTLINE_PAD_KEY] == 1.0
    assert by["pav9#beyond1"].role == "groundside_pavement"     # listed, kept
    assert by["lot1"].role == "parking_lot"                     # outside: untouched
    assert stats["outline_leftovers"]["absorbed"] == [1, 225.0]
    assert stats["outline_leftovers"]["apron"] == [1, 1800.0]
    # a road keeps its grade, as does pavement over the least pad area: listed
    assert stats["outline_leftovers"]["road"] == [1, 450.0]
    assert stats["outline_leftovers"]["through"] == [1, 1035.0]
    assert by["small_roads:-1"].role == "service_road" and by["pav3"].role != "building"
    # a leftover in the airside keep-off band is listed, never absorbed
    cells[4] = _cell(4, "primary_parallel", "twy", box(100.5, 0, 120, 100), side="airside")
    cells[1] = _cell(1, "groundside_pavement", "gap:4", box(97, 0, 100, 40))
    stats = {}
    out = oc.absorb_leftovers(cells, SimpleNamespace(), law, stats)
    assert stats["outline_leftovers"]["band"][0] == 1
    assert "gap:4" in {c.ref for c in out}
    # leftovers past the addition's own weight are listed (the census share)
    cells[1] = _cell(1, "groundside_pavement", "gap:4", box(55, 0, 70, 15))
    cells[4] = _cell(4, "primary_parallel", "twy", box(400, 0, 420, 100), side="airside")
    cells[0] = _cell(0, "building", "building3", box(0, 0, 2, 100),
                     evidence={OUTLINE_PAD_KEY: 1.0})
    stats = {}
    oc.absorb_leftovers(cells[:2], SimpleNamespace(), law, stats)
    assert stats["outline_leftovers"]["over_host"][0] == 1


def test_t5_an_addition_stands_at_its_groups_root_over_its_pit(law, monkeypatch):
    # G3: an addition is cut at its group's lower levels under its group's
    # root (here no root pad: the record's, y 0), never at the plurality of
    # its own cells (KATL g124446: -4, its -11 m pit read 7 m under it)
    from types import SimpleNamespace as NS

    from test_low_slices import _airport, _seat

    from auto_patch_v2.model.registries import Registries
    from auto_patch_v2.planar.low_slices import slice_pads
    from auto_patch_v2.planar.overlay import Region
    import auto_patch_v2.planar.sheet_cut as sc
    monkeypatch.setattr(sc, "walled_gids", lambda *_a: frozenset())
    jj, _ii = np.meshgrid(np.arange(80), np.arange(60))
    tread = np.where(jj + 0.5 > 60.0, -10.0, np.where(jj + 0.5 > 20.0, -4.0, -1.5))
    ap = _airport(tread)
    pads = [Region("building", "building9", box(0, 0, 80, 60), None, None, "groundside",
                   "cell")]

    def run(adds, levels):
        ap.group_records = [NS(gid=5, root_y=0.0, levels=levels)]
        reg = Registries()
        slice_pads(list(pads), [], ap, law, 0.5, {}, reg=reg, seat=_seat(), adds=adds)
        return sorted((v["y_lo"], round(v["area_m2"], -2)) for v in reg.landings.values()
                      if v.get("source") == "underside")
    root = [NS(kind="root", y=0.0, area_m2=600.0)]
    assert run({"building9"}, root) == [(-10.0, 1100.0), (-4.0, 2400.0)]
    # a root pad reads its own cells: its largest floor (-4) is its level,
    # its one pit 6 m under it
    assert run((), root) == [(-6.0, 1200.0)]

def test_g2_an_addition_left_to_stage_2_rides_its_groups_pad():
    # the addition shares vertices 3, 4 with its group's held root (stage-1
    # constants): left unpinned (riser), it is tied rigid to one of them
    from auto_patch_v2.constraints import group_seat as gs
    pm = _PM({7: ("building1", [1, 2, 3, 4]), 8: ("building9", [3, 4, 5, 6]),
              9: ("building2", [10, 11, 12])})
    pm.vertices = {v: SimpleNamespace(xy=(float(v), 0.0)) for v in range(1, 13)}
    seat = gs.GroupSeat(5, 100.0, "airside", (1,), ((7, "building1", 0.0),
                                                     (8, "building9", 0.0)), adds=(8,))
    ties = gs._addition_ties(pm, [seat], {5: [(8, "riser")]}, set(), {1, 2, 3, 4}, set())
    assert {v: (d, r) for v, (_s, d, r, _f) in ties.items()} == {5: (3, 0.0), 6: (3, 0.0)}
    # a face pinned or left for a reason the addition does not ride by is not tied
    assert gs._addition_ties(pm, [seat], {5: [(8, "structure")]}, set(), {3, 4}, set()) == {}
    # an addition sharing nothing with its group rides its root's nearest
    # vertex, at the two pads' y apart (KATL g4226)
    far = gs.GroupSeat(5, 100.0, "airside", (1,), ((7, "building1", 0.0),
                                                    (9, "building2", 1.5)), adds=(9,))
    ties = gs._addition_ties(pm, [far], {5: [(7, "plateau"), (9, "plateau")]}, set(), set(),
                             {1})
    assert {v: (d, r) for v, (_s, d, r, _f) in ties.items()} == {10: (4, 1.5), 11: (4, 1.5),
                                                                 12: (4, 1.5)}

def test_g2_a_nominal_root_gives_an_addition_no_level():
    # a root no cell witnesses (area 0: the group read by its contacts
    # alone) is no level for its additions (KATL g381: one contact 2.51 m up)
    from types import SimpleNamespace as NS

    from auto_patch_v2.model.group_record import GroupRecord, root_levels
    lv = lambda k, y, a: NS(kind=k, y=y, area_m2=a)        # noqa: E731
    rec = lambda g, *ls: NS(gid=g, levels=list(ls))         # noqa: E731
    recs = [rec(1, lv("root", 0.0, 0.0), lv("lower", -3.0, 900.0)),
            rec(2, lv("lower", -4.0, 50.0), lv("root", -1.5, 600.0))]
    for r in recs:
        r.root_y = GroupRecord.root_y.fget(r)
    assert root_levels(recs) == {2: -1.5}
