"""THE ONE GROUP SEAT between the stages (``constraints/group_seat``; owner
RULINGS 2026-12-04a/b/c/d, spec one-seat-mechanism-20261204 B1; the door
line and the records, spec beta12-seating-core-20261207 R2)."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
from auto_patch_v2.airport import group_routing as gr
from auto_patch_v2.constraints import group_pads as gp
from auto_patch_v2.constraints import group_seat as gs
from auto_patch_v2.law import Law
from auto_patch_v2.model.constraints import ConstraintSet, Diff, Linear, Pin, Source

SRC = Source("t", "t")
PAD = Source("t", "structures.building_pad pad_slope_max ceiling (t)")


def test_pad_key_keeps_surplus_pieces_and_drops_risers():
    assert gp._pad_key("building1") == "building1"
    assert gp._pad_key("building1#2") == "building1"
    assert gp._pad_key("building1/p1") == "building1/p1"
    assert gp._pad_key("building1/p1#strip") is None
    assert gp._pad_key("building1#collar") is None


def test_levels_join_zeros_within_level_dz():
    lab = gs._levels(np.array([10.0, 10.2, 13.0, 10.1, 13.1]))
    assert lab[0] == lab[1] == lab[3] != lab[2] == lab[4]


def test_largest_contact_seats_the_group_and_others_are_reported():
    # level A: 3 stations reading z - y = 10; level B: 2 stations reading 12
    e = np.array([0.0, 1.0, 2.0, 40.0, 41.0])
    n = np.zeros(5)
    h = np.array([1.0, 1.0, 1.0, 0.0, 0.0])
    zs = {0.0: 11.0, 1.0: 11.0, 2.0: 11.0, 40.0: 12.0, 41.0: 12.0}
    got = gs._contact_seat(e, n, h, np.ones(5, bool), e, n,
                           lambda x, _y: zs[float(x)])
    assert got == (10.0, 3, [(2, 12.0)])
    assert gs._contact_seat(e, n, h, np.zeros(5, bool), e, n, lambda x, y: 0.0) is None


def test_a_contact_on_the_airside_seats_a_padded_group_and_its_pad_never_reseats_it():
    """Owner 2026-12-15T13:33Z, 12-04b (2): a group with pads and no door
    line whose contacts stand on the airside is seated by stage 1's level
    there (rule 3), never by the DEM its pad would be graded to."""
    k = gp.LEVEL_CELLS_MIN                            # a level's worth of stations
    e = np.append(np.arange(k, dtype=float) / 10.0, 50.0)
    n = np.zeros(k + 1)
    h = np.append(np.full(k, 0.2), 0.0)
    on_air = e < 10.0

    on_gs = np.zeros(k + 1, bool)

    def touching(x, y, kind):
        return (on_air if kind is AIR else on_gs), x, y
    AIR, GS = np.array([True]), np.array([False])
    surf = SimpleNamespace(air=AIR, gs=GS, touching=touching,
                           airside_z=lambda x, y: 12.5, ground=lambda x, y: 3.4)
    got = gs._seat_of(surf, [(e, n, h)], [(e, n, h)], None, [])
    assert got[1] == "airside" and got[0] == pytest.approx(12.3) and got[3] == k
    assert "airside" not in gs.FREE                   # its pads are pinned to it
    on_gs[k] = True                                   # a groundside contact reads first
    got = gs._seat_of(surf, [(e, n, h)], [(e, n, h)], None, [])
    assert got[1] == "groundside" and got[0] == pytest.approx(3.4)
    on_gs[:] = False
    on_air[:] = False                                 # nothing on the airside: the DEM
    got = gs._seat_of(surf, [(e, n, h)], [(e, n, h)], None, [])
    assert got[1] == "ground" and got[0] == pytest.approx(3.2)


def test_a_raised_part_over_an_apron_is_no_airside_contact():
    """lonepad5 fix 4 (b): only the group's OWN floor (its root level)
    meeting the airside seats it; a deck hanging 11.34 m over an apron
    (lonepad4 OMDB g1935, re-seated +12.18 m) is no contact."""
    k = gp.LEVEL_CELLS_MIN
    e = np.append(np.arange(k, dtype=float) / 10.0, 50.0)
    n = np.zeros(k + 1)
    h = np.append(np.full(k, 11.34), 0.0)
    on_air = e < 10.0

    def touching(x, y, kind):
        return (on_air if kind is AIR else np.zeros(k + 1, bool)), x, y
    AIR, GS = np.array([True]), np.array([False])
    surf = SimpleNamespace(air=AIR, gs=GS, touching=touching,
                           airside_z=lambda x, y: 12.5, ground=lambda x, y: 3.4)
    got = gs._seat_of(surf, [(e, n, h)], [(e, n, h)], None, [], floor=0.0)
    assert got[1] == "ground"
    got = gs._seat_of(surf, [(e, n, h)], [(e, n, h)], None, [], floor=11.3)
    assert got[1] == "airside" and got[0] == pytest.approx(12.5 - 11.34)


@pytest.mark.parametrize("cells", [1, 3, 60])
def test_any_floor_station_on_an_apron_seats_the_group(cells):
    """Owner 2026-12-15T22:25Z ("any building touching apron to be seated
    at the apron level"), reverting stage 1's ``LEVEL_CELLS_MIN`` gate: one
    root-level station on the airside seats the group there."""
    e = np.append(np.arange(cells, dtype=float) / 10.0, 50.0)
    n = np.zeros(cells + 1)
    h = np.zeros(cells + 1)
    on_air = e < 10.0

    def touching(x, y, kind):
        return (on_air if kind is AIR else np.zeros(cells + 1, bool)), x, y
    AIR, GS = np.array([True]), np.array([False])
    surf = SimpleNamespace(air=AIR, gs=GS, touching=touching,
                           airside_z=lambda x, y: 12.5, ground=lambda x, y: 3.4)
    got = gs._seat_of(surf, [(e, n, h)], [(e, n, h)], None, [], floor=0.0)
    assert got[1] == "airside" and got[0] == pytest.approx(12.5) and got[3] == cells


def test_a_pier_foot_on_an_apron_is_no_floor_contact():
    """Owner 2026-12-15T22:25Z: rule 3b reads the floor's stations on a
    body neither raised nor carried over a storey (``outline_support``):
    a deck's pier feet at the floor's level on an apron (OMDB g1940) do not
    seat it; the same stations on a plain body do."""
    e = np.append(np.arange(5, dtype=float), 50.0)
    n = np.zeros(6)
    h = np.zeros(6)
    on_air = e < 10.0

    def touching(x, y, kind):
        return (on_air if kind is AIR else np.zeros(6, bool)), x, y
    AIR, GS = np.array([True]), np.array([False])
    surf = SimpleNamespace(air=AIR, gs=GS, touching=touching,
                           airside_z=lambda x, y: 12.5, ground=lambda x, y: 3.4)
    carried = lambda x, y: np.zeros(len(x), bool)       # noqa: E731
    got = gs._seat_of(surf, [(e, n, h)], [(e, n, h)], None, [], floor=0.0, body=carried)
    assert got[1] == "ground"
    plain = lambda x, y: np.ones(len(x), bool)          # noqa: E731
    got = gs._seat_of(surf, [(e, n, h)], [(e, n, h)], None, [], floor=0.0, body=plain)
    assert got[1] == "airside"


def test_the_floor_body_reads_the_outline_support():
    """``group_floor._floor_body``: raised or carried over a storey, or a hanging line,
    is no floor body (``outline_support.reader``, the link test's reading)."""
    from auto_patch_v2.airport import group_floor as _gf
    from auto_patch_v2.airport.outline_decks import _key
    from auto_patch_v2.airport.outline_groups import Grid
    g = Grid(x0=0.0, y1=100.0, cell=1.0, pool=1, level=0)
    keys = np.sort(_key(np.array([10, 10, 10]), np.array([0, 1, 2])))
    support = (keys, np.array([0.0, 5.0, 0.0]), np.array([0.0, 0.0, 9.0]),
               np.array([], dtype=keys.dtype))
    ap = SimpleNamespace(partition=SimpleNamespace(footprint=SimpleNamespace(
        outline=SimpleNamespace(support=support, grid=g))))
    on = _gf._floor_body(ap, 3.0)
    got = on(np.array([0.5, 1.5, 2.5, 3.5]), np.full(4, 89.5))
    assert got.tolist() == [True, False, False, True]
    assert _gf._floor_body(SimpleNamespace(), 3.0) is None


def test_held_pad_seats_first():
    surf = SimpleNamespace()
    got = gs._seat_of(surf, [], [], None, [(18.7, 84), (15.0, 9)])
    assert got == (18.7, "held", [(9, 15.0)], 84)


def test_the_door_line_seats_before_a_held_pad():
    door = (310.7, "airside", 40, [(0.0, 0.0)])
    got = gs._seat_of(SimpleNamespace(), [], [], door, [(309.9, 84)])
    assert got == (310.7, "airside", [(84, 309.9)], 40)


def test_the_door_line_reads_stage_one_at_its_cells_less_its_y():
    """§3.1: ``z0 = A - door_line.y``, ``A`` the median of stage 1's level
    at the airside face nearest each door cell within the record's reach (a
    held block's face reads its datum ``D``)."""
    from auto_patch_v2.airport.unit_underside import AIRSIDE_NEAR_M
    from shapely.geometry import box
    assert gs._DOOR_NEAR_M == AIRSIDE_NEAR_M
    polys = [box(0, 0, 10, 10), box(10, 0, 20, 10)]
    surf = SimpleNamespace(fi=SimpleNamespace(_fids=[1, 2], _polys=polys), _near={},
                           air=np.array([True, False]),
                           airside_z=lambda x, y: 100.0 + 0.01 * x)
    surf.nearest = lambda *a: gs._Surface.nearest(surf, *a)
    rec = SimpleNamespace(door_line=SimpleNamespace(y=2.97),
                          door_xy=((1.0, 5.0), (3.0, 5.0), (12.0, 5.0), (15.0, 5.0)))
    z0, src, n, _pts = gs._door_seat(surf, rec, {})
    assert (src, n) == ("airside", 3) and z0 == pytest.approx(100.03 - 2.97)
    z0, src, n, _p = gs._door_seat(surf, rec, {2: 90.0})
    assert n == 4 and src == "airside" and z0 == pytest.approx((90.0 + 100.01) / 2 - 2.97)
    assert gs._door_seat(surf, SimpleNamespace(door_line=None, door_xy=()), {}) is None


class _PM:
    """A planar map stub: faces whose rings are vertex lists."""

    def __init__(self, faces):
        self.faces = {k: SimpleNamespace(ring=tuple(v), holes=(), role=role, ref=f"r{k}")
                      for k, (role, v) in faces.items()}

        self.registries = SimpleNamespace(landing_runouts={})

    def ring_vertices(self, cycle):
        return tuple(cycle)


def test_pins_are_hard_and_dead_rows_leave():
    pm = _PM({7: ("building", [1, 2, 3, 4]), 8: ("apron", [4, 5])})
    seat = gs.GroupSeat(5, 100.0, "held", (1, 2), ((7, "building9", -2.0),))
    cs = ConstraintSet(
        pins=(Pin(3, 50.0, SRC),),                          # a hard pin is kept
        diffs=(Diff(2, 9, 0.05, 5.0, PAD),),                # reaches ground: live
        linears=(Linear(((1, 1.0), (8, -1.0)), None, 0.0, PAD),     # 8 a constant: dead
                 Linear(((1, 1.0), (8, -1.0)), None, 0.0, SRC)))    # no pad head: live
    out, rep = gs.pin_pads(pm, Law.load(), [seat], cs, levels={8: 97.0, 4: 98.0, 5: 98.0})
    # 3 is a hard pin's, 4 an apron's: neither is pinned
    assert rep == {"pinned": 2, "rigid": 0, "addition_ties": 0, "riser_vertices": 0,
                   "dead_rows": 1,
                   "constant_off": 0, "sheet_pins": 0,
                   "unpinned": {"apron": 0, "plateau": 0, "structure": 0,
                                "runout": 0, "landing": 0, "riser": 0},
                   "datums": {}, "back": {}}
    assert [(d.a, d.b) for d in out.diffs] == [(2, 9)]
    mine = [r for r in out.linears if r.source.generator == gs.GEN]
    pins = {r.terms[0][0]: r.hi for r in mine if r.terms[0][1] > 0}
    assert pins == {1: 98.0, 2: 98.0} and len(out.linears) == len(mine) + 1
    assert all(r.source.ruling.split(" (")[0] == "structures.building_pad platform plane"
               for r in mine)


def test_a_vertex_two_levels_ask_for_is_a_riser():
    pm = _PM({1: ("building", [1, 2, 3]), 2: ("building", [3, 4, 5])})
    seat = gs.GroupSeat(5, 10.0, "ground", (), ((1, "a", 0.0), (2, "b", -3.0)))
    _cs, rep = gs.pin_pads(pm, Law.load(), [seat], ConstraintSet(), levels={})
    # no pad can stand on the riser: both faces are left to today's rows (B2)
    assert rep["pinned"] == 0 and rep["riser_vertices"] == 1
    assert rep["back"] == {5: [(1, "riser"), (2, "riser")]}


def test_a_pad_meeting_a_kept_landing_or_a_foreign_held_pad_is_a_riser():
    """A pad face sharing a vertex with a level today's rows hold (a kept
    landing; a held pad's face when the group is not seated by that held
    pad) is left to today's rows; a held-seated group's pad beside its held
    pad is pinned (one level, group_pads)."""
    pm = _PM({1: ("building", [1, 2, 3]), 2: ("building", [3, 4, 5]),
              3: ("building", [6, 7, 8]), 4: ("building", [8, 9, 10])})
    air = gs.GroupSeat(5, 10.0, "airside", (), ((1, "a", 0.0),), kept=((2, "landing"),))
    out, risers, _dev, back = gs._pins(pm, [air], set(), set(), {})
    assert out == {} and risers == 0 and back == {5: [(2, "landing"), (1, "riser")]}
    held = {8, 9, 10}                                       # face 4 is a held pad's
    on_air = gs.GroupSeat(6, 10.0, "airside", (), ((3, "c", 0.0),))
    assert gs._pins(pm, [on_air], set(), set(), {}, held_v=held)[3] == {6: [(3, "riser")]}
    on_held = gs.GroupSeat(6, 10.0, "held", (), ((3, "c", 0.0),))
    out, _r, _d, back = gs._pins(pm, [on_held], set(), set(), {}, held_v=held)
    assert set(out) == {6, 7, 8} and back == {}


def test_a_riser_strip_under_a_held_column_holds_no_level(monkeypatch):
    """A held block's datum column shared with a lower level's riser strip
    (a bank) holds the block's own face only: the strip spans down to the
    level, whose pad is then pinned, never left as a riser (KATL
    ``building131/p1`` beside ``building39``)."""
    from auto_patch_v2.model import platform
    pm = _PM({1: ("building", [1, 2, 3]), 2: ("building", [3, 4, 5]),
              3: ("building", [5, 6, 7])})
    pm.faces[1].ref, pm.faces[2].ref, pm.faces[3].ref = "b39", "b131/p1#strip", "b131/p1"
    monkeypatch.setattr(platform, "datum_vertices", lambda _pm, _law: {"b39": 3})
    held = gs._held(pm, Law.load(), {3: 301.0})
    assert held == {1: 301.0}
    held_v = {v for f in held for v in pm.faces[f].ring}
    seat = gs.GroupSeat(6, 301.0, "airside", (), ((3, "b131/p1", -11.0),))
    out, _r, _d, back = gs._pins(pm, [seat], set(), set(), {}, held_v=held_v)
    assert set(out) == {5, 6, 7} and back == {}


def test_published_carries_every_seat_and_its_parts():
    recs = gs.published([{"gid": 1, "z0": 5.0, "source": "held", "pids": [11, 10]}])
    assert recs == ({"gid": 1, "z0": 5.0, "source": "held", "pids": [10, 11]},)
    assert gs.published(()) == ()
    seat = {"gid": 1, "z0": 5.0, "source": "held", "stations": 3, "faces": [[1, "a", 0.0]],
            "multi": [], "feet": [3, 2]}
    assert gs.record_seat(seat) == {"z0": 5.0, "source": "held", "stations": 3, "multi": [],
                                    "pads": [[1, "a", 0.0]], "feet": [3, 2]}
    assert gs.record_seat(None, {"gid": 1}) == {"conflict": {"gid": 1}}
    assert gs.record_seat(None) is None


def test_a_registered_level_reads_its_y_as_the_landing_rows_hold_it():
    lands = {}
    # a ramp landing: its block's y_k + y
    assert gp._registered(lands, {"kind": "upper_level", "y": 4.1}, 0.2) == 4.3
    # a lower level with y_lo AND y_feet but no air_xy reads y_lo (R2)
    assert gp._registered(lands, {"kind": "low_level", "y_lo": -4.628,
                                  "y_feet": -10.356}, 0.0) == -4.628
    # a level whose block has no level is unread
    assert gp._registered(lands, {"kind": "low_level", "y_lo": -5.0}, None) is None


def test_six_and_four_cells_on_two_pads_are_one_level():
    from shapely.geometry import box
    own = {"b49": (0.659, 6), "b50": (-0.222, 4)}
    geom = {"b49": box(0, 0, 10, 10), "b50": box(10, 0, 20, 10)}
    over = {"b49": np.full(6, 0.659), "b50": np.full(4, -0.222)}
    lv = gp._levels(own, geom, over)
    assert lv["b49"][0] == lv["b50"][0] and {r[2] for r in lv.values()} == {"group"}
    # a witnessed pad gives its level to its unwitnessed neighbour
    own = {"big": (1.0, 80), "small": (-0.5, 6)}
    over = {"big": np.full(80, 1.0), "small": np.full(6, -0.5)}
    lv = gp._levels(own, {"big": geom["b49"], "small": geom["b50"]}, over)
    assert lv["small"] == (1.0, 6, "nearest") and lv["big"] == (1.0, 80, "own")
    # two witnessed pads sharing a vertex are one level: more evidence wins
    lv = gp._no_riser({"a": (1.0, 80, "own"), "b": (3.0, 60, "own"), "c": (5.0, 70, "own")},
                      {"a": {1, 2}, "b": {2, 3}, "c": {9}})
    assert lv == {"a": (1.0, 80, "own"), "b": (1.0, 60, "no_riser"), "c": (5.0, 70, "own")}


def test_a_pad_belongs_to_the_group_its_cluster_was_minted_for(monkeypatch):
    from auto_patch_v2.constraints import cluster_pad, pads
    from shapely.geometry import box
    pm = _PM({1: ("building", [1, 2, 3, 4])})
    pm.registries = SimpleNamespace(landings={})
    monkeypatch.setattr(pads, "_pad_polys",
                        lambda _p, _l: [(1, "building1", [1, 2, 3, 4], box(0, 0, 10, 10))])
    monkeypatch.setattr(cluster_pad, "_face_map",
                        lambda *_a: ({}, {"building1": ["c1"]}, {}))
    monkeypatch.setattr(cluster_pad, "_base_ref", lambda r: str(r))
    airport = SimpleNamespace(clusters=[SimpleNamespace(id="c1", pids=(10, 11, 12))])
    groups = {10: 1, 11: 1, 12: 1, 20: 2}        # group 2 is one part
    e = np.linspace(1, 9, 60)
    cells = {1: [(e[:10], e[:10], np.zeros(10))], 2: [(e, e, np.full(60, 2.0))]}
    got = gp.owned_pads(pm, Law.load(), airport, groups, (), cells)
    assert list(got) == [1] and got[1][0].key == "building1"
    assert got[1][0].cells == 10


def test_two_holds_a_storey_apart_the_pavement_cannot_join_are_a_seat_conflict():
    from shapely.geometry import MultiPoint, Point
    floor = (310.7, "airside", 40, [(0.0, 0.0), (1.0, 0.0)])
    near = [(306.9, 655, "held", Point(21.0, 0.0))]          # 3.8 m over 20 m: 19 %
    wits = gs._witnesses(floor, [], {}) + near
    assert isinstance(wits[0][3], MultiPoint)
    bad = gs._conflict(7, wits, 3.0, 0.05)
    assert {k: bad[k] for k in ("gid", "zeros", "gap", "dist_m", "cells", "by")} == {
        "gid": 7, "zeros": [306.9, 310.7], "gap": 3.8, "dist_m": 20.0, "cells": [655, 40],
        "by": ["held", "door"]}
    assert bad["xy"] == [[21.0, 0.0], [1.0, 0.0]]
    # the pavement joins them within its grade over 100 m: lawful (12-04e (1))
    far = [(306.9, 655, "held", Point(101.0, 0.0))]
    assert gs._conflict(7, gs._witnesses(floor, [], {}) + far, 3.0, 0.05) is None
    # less than a storey apart: lawful
    assert gs._conflict(7, gs._witnesses(floor, [], {}) + [
        (309.9, 655, "held", Point(2.0, 0.0))], 3.0, 0.05) is None
    rep = {"conflicts": [{**bad, "at": ["1.0, 2.0", "3.0, 4.0"]}]}
    (w,) = gs.warnings_of(rep)
    assert "g7" in w and "306.9" in w and "310.7" in w and "3.8 m" in w and "1.0, 2.0" in w
    assert gs.warnings_of(None) == []


def test_rows_internal_to_a_tied_body_are_dead():
    pm = _PM({1: ("building", [1, 2]), 2: ("building", [3, 4])})
    seat = gs.GroupSeat(6, 10.0, "groundside", (), ((1, "a", 0.0), (2, "b", -0.9)))
    cs = ConstraintSet(diffs=(Diff(2, 3, 0.0, 0.1, PAD),      # across the step: dead
                              Diff(3, 9, 0.0, 0.1, PAD)))     # to the ground: live
    out, rep = gs.pin_pads(pm, Law.load(), [seat], cs, levels={})
    assert rep["dead_rows"] == 1 and [(d.a, d.b) for d in out.diffs] == [(3, 9)]


def test_adapted_parts_and_soft_groups(monkeypatch):
    # RULINGS 2026-12-04k (1): a part epsilon-touching a structure-held
    # member adapts per part; its group is NOT routed out of the seat
    part = SimpleNamespace(
        units=[SimpleNamespace(members=[
            SimpleNamespace(id="ramp", resource="r.obj", parts=[SimpleNamespace(pid=1)]),
            SimpleNamespace(id="hall", resource="h.obj", parts=[SimpleNamespace(pid=2)])])],
        member_object={}, contacts=((1, 2),), adapted_frame_pids=frozenset())
    planar = SimpleNamespace(structures=[SimpleNamespace(source="door", objects=("ramp",))],
                             basins=(), object_floors=())
    airport = SimpleNamespace(partition=part, terrain_decks=())
    from auto_patch_v2.airport import soft_group
    monkeypatch.setattr(soft_group, "soft_pids", lambda plan, groups, solid: frozenset())
    assert gr._routed_groups(planar, airport, {1: 8, 2: 9, 3: 10}) == {}
    assert gr._adapted_pids(planar, airport) == frozenset({1, 2})
    # a SOFT group keeps its own ground (12-04a (6)): routed as the object stage reads it
    monkeypatch.setattr(soft_group, "soft_pids", lambda plan, groups, solid: frozenset({3}))
    assert gr._routed_groups(planar, airport, {1: 8, 2: 9, 3: 10}) == {10: "soft"}


def test_adapted_parts_leave_their_maps_and_the_seat_pids():
    """12-04k (1): a map whose parts mostly adapt is no group's; the rest
    vote without the adapted parts."""
    from auto_patch_v2.airport.underside_levels import map_groups
    clusters = [SimpleNamespace(id="u1", pids=(1, 2)), SimpleNamespace(id="u2", pids=(3, 4, 5, 6))]
    maps = {("a",): SimpleNamespace(unit="u1"), ("b",): SimpleNamespace(unit="u2")}
    airport = SimpleNamespace(clusters=clusters, undersides=maps)
    groups = {1: 7, 2: 7, 3: 7, 4: 9, 5: 9, 6: 9}
    assert map_groups(airport, groups, frozenset()) == {("a",): 7, ("b",): 9}
    assert map_groups(airport, groups, frozenset(), frozenset({1, 4})) == {("b",): 9}
    assert map_groups(airport, groups, frozenset({9}), frozenset({1, 4})) == {("b",): 7}


def test_a_groundside_seat_is_rigid_and_stage_two_places_it():
    pm = _PM({1: ("building", [1, 2]), 2: ("building", [3, 4])})
    seat = gs.GroupSeat(6, 10.0, "groundside", (), ((1, "a", 0.0), (2, "b", -3.0)))
    out, rep = gs.pin_pads(pm, Law.load(), [seat], ConstraintSet(), levels={})
    assert rep["pinned"] == 0 and rep["rigid"] == 4 and rep["datums"] == {6: (1, 0.0)}
    ties = {(r.terms, r.hi) for r in out.linears}
    assert (((3, 1.0), (1, -1.0)), -3.0) in ties and (((2, 1.0), (1, -1.0)), 0.0) in ties
    surf = SimpleNamespace(vertices=(SimpleNamespace(id=1, z=42.5),))
    got = gs.published([{"gid": 6, "z0": 10.0, "source": "groundside", "datum": [1, 0.0],
                         "pids": [10]}], surf)
    assert got == ({"gid": 6, "z0": 42.5, "source": "groundside", "pids": [10]},)


def test_a_pad_the_apron_holds_off_its_level_is_left_unpinned():
    pm = _PM({1: ("building", [1, 2, 3]), 2: ("building", [4, 5, 6]), 3: ("apron", [6, 7])})
    seat = gs.GroupSeat(5, 10.0, "airside", (), ((1, "a", 0.0), (2, "b", 0.0)))
    # face 1's vertex 3 is an apron constant 0.3 m off the seat: apron-held
    _cs, rep = gs.pin_pads(pm, Law.load(), [seat], ConstraintSet(),
                           levels={3: 10.3, 6: 10.0, 7: 10.0})
    assert rep["back"] == {5: [(1, "apron")]} and rep["pinned"] == 2
    # face 2 welds a stage-2 apron vertex (7 is no constant): a plateau
    cs = ConstraintSet(diffs=(Diff(5, 7, 0.0, 0.0, SRC),))
    _cs, rep = gs.pin_pads(pm, Law.load(), [seat], cs, levels={3: 10.0, 6: 10.0})
    assert rep["back"] == {5: [(2, "plateau")]} and rep["pinned"] == 2


def test_a_pad_welded_to_an_apron_edge_off_its_level_is_left_to_the_airside():
    pm = _PM({1: ("building", [1, 2, 3])})
    weld = (Diff(1, 9, 0.015, 1.0, SRC),)                   # a no-step pair, 1.5 cm
    seat = gs.GroupSeat(5, 10.0, "airside", (), ((1, "a", 0.0),))
    _cs, rep = gs.pin_pads(pm, Law.load(), [seat], ConstraintSet(diffs=weld), levels={9: 10.3})
    assert rep["back"] == {5: [(1, "apron")]} and rep["pinned"] == 0
    _cs, rep = gs.pin_pads(pm, Law.load(), [seat], ConstraintSet(diffs=weld), levels={9: 10.02})
    assert rep["back"] == {} and rep["pinned"] == 3
    # a seat stage 2 places has no level to hold the apron edge to
    free = gs.GroupSeat(6, 10.0, "groundside", (), ((1, "a", 0.0),))
    _cs, rep = gs.pin_pads(pm, Law.load(), [free], ConstraintSet(diffs=weld), levels={9: 10.0})
    assert rep["back"] == {6: [(1, "apron")]} and rep["rigid"] == 0


def test_a_pad_welding_a_structure_is_left_to_it():
    pm = _PM({1: ("building", [1, 2, 3]), 2: ("tunnel_ramp", [3, 4])})
    seat = gs.GroupSeat(5, 10.0, "ground", (), ((1, "a", 0.0),))
    _cs, rep = gs.pin_pads(pm, Law.load(), [seat], ConstraintSet(), levels={})
    assert rep["back"] == {5: [(1, "structure")]} and rep["pinned"] == 0


def test_a_landing_a_road_runs_out_to_is_left_to_the_landing_code():
    pm = _PM({1: ("building", [1, 2, 3])})
    pm.registries = SimpleNamespace(landing_runouts={"r#run": {"landing": "b/landing1"}})
    seat = gs.GroupSeat(5, 10.0, "held", (), ((1, "b/landing1", 0.0),))
    _cs, rep = gs.pin_pads(pm, Law.load(), [seat], ConstraintSet(), levels={})
    assert rep["back"] == {5: [(1, "runout")]} and rep["pinned"] == 0


def test_groups_are_the_object_stages_cut_view(monkeypatch):
    """A1 and GroupSeat name the same groups: a cut connector (a long thin
    one with its supports) parts out as ``footprint_view.cut_view`` parts
    it, and its own group is a connector group (never seated)."""
    from auto_patch_v2.airport import footprint_view as fv
    view = SimpleNamespace(group_of=lambda: {1: 7, 2: 7, 3: 7, 4: fv.FREE})
    cut = SimpleNamespace(solid=False, pids=(3,))
    part = SimpleNamespace(footprint=view, connectors=(cut,))
    seen = {}

    def _cut_view(plan, groups, span_m, touch_m, counts=None):
        seen.update(groups=dict(groups), span=span_m > 0.0, touch=touch_m > 0.0)
        return {1: 7, 2: 7, 3: 9, 4: fv.FREE}, frozenset({fv.group_root(9)})

    from auto_patch_v2.airport import footprint_connector as fc
    monkeypatch.setattr(fv, "cut_view", _cut_view)
    monkeypatch.setattr(fc, "verdicts_of", lambda plan: plan.connectors)
    groups, conn = gr.seat_groups(SimpleNamespace(partition=part), Law.load())
    assert seen == {"groups": {1: 7, 2: 7, 3: 7, 4: fv.FREE}, "span": True, "touch": True}
    assert groups == {1: 7, 2: 7, 3: 9} and conn == frozenset({9})
    # no cut verdict: the view's groups as they are
    part.connectors = (SimpleNamespace(solid=True, pids=(3,)),)
    got = gr.seat_groups(SimpleNamespace(partition=part), Law.load())
    assert got == ({1: 7, 2: 7, 3: 7}, frozenset())


def test_the_seats_read_at_publication_on_the_solved_surface():
    """Review beta12-r2 §4 rules 5-6 and §3: read on the solved surface
    after stage 2 -- a pad-less group at median(S - y), an aircraft on its
    feet; a refused isolated witness falls to rule 5."""
    from auto_patch_v2.constraints import group_publish as GPB

    class _Read:
        def at(self, lat, lon):
            return (100.0 + lon, True, "apron") if lat >= 0 else (100.0, False, None)

    def rec(gid, contacts=()):
        return SimpleNamespace(gid=gid, contacts=contacts)
    recs = {1: rec(1, ((0.0, 0.0, 0.5), (0.0, 0.2, 0.5), (0.0, 0.4, 0.5))),
            3: rec(3, ((0.0, 0.0, 0.0), (0.0, 0.04, 0.0), (0.0, 0.08, 0.0))),
            5: rec(5, ((-1.0, 0.0, 0.0),))}
    rows = [{"gid": 1, "z0": 0.0, "source": "ground", "read": "contacts"},
            {"gid": 3, "z0": 0.0, "source": "isolated", "read": "isolated"},
            {"gid": 5, "z0": 0.0, "source": "isolated", "read": "isolated"},
            {"gid": 6, "z0": 42.0, "source": "airside"}]
    out, counts = GPB.resolve(rows, recs, _Read(), Law.load())
    z = {r["gid"]: r for r in out}
    assert z[1]["z0"] == 99.7 and z[6]["z0"] == 42.0
    # Z = max(median r, max r - motion step): 100.04 vs 100.08 - step
    assert z[3]["z0"] == 100.04 and z[3]["source"] == "isolated"
    assert z[5]["source"] == "ground" and z[5]["refused"] == "no_surface"
    assert z[5]["z0"] == 100.0
    assert counts["isolated"] == 2 and counts["contacts"] == 1


def test_a_contact_in_a_sliver_reads_the_nearest_face_edge():
    """#2405 obj 5 (LDSP: a foot 5.5 cm off a service road whose edge
    stands 3.8 m above the bare DEM read the DEM): a point off every face
    but within the foot tolerance of one reads that face's nearest point;
    farther out it reads the DEM."""
    from auto_patch_v2.constraints import group_publish as GPB
    from auto_patch_v2.constraints.face_index import FaceIndex
    from shapely.geometry import Polygon
    from shapely.strtree import STRtree
    fi = FaceIndex.__new__(FaceIndex)
    xy = {0: (0.0, 0.0), 1: (10.0, 0.0), 2: (10.0, 10.0), 3: (0.0, 10.0)}
    fi.pm = SimpleNamespace(vertices={k: SimpleNamespace(xy=v) for k, v in xy.items()},
                            faces={7: SimpleNamespace(role="service_road")})
    fi._polys = [Polygon([xy[k] for k in range(4)])]
    fi._fids = [7]
    fi._tree = STRtree(fi._polys)
    fi._tris = {7: [(0, 1, 2), (0, 2, 3)]}
    rd = GPB.SolvedReader.__new__(GPB.SolvedReader)
    rd.fi, rd.reach = fi, 0.3
    rd.z = {0: 18.0, 1: 18.0, 2: 20.0, 3: 20.0}
    rd.to_xy = lambda lon, lat: (lon, lat)
    rd.dem = SimpleNamespace(z=lambda x, y: 14.0)
    assert rd.at(5.0, 5.0) == (19.0, True, "service_road")
    z, face, role = rd.at(10.05, 5.0)          # 5 cm past the edge y = 10
    assert abs(z - 20.0) < 1e-9 and face is False and role is None
    assert rd.at(10.5, 5.0) == (14.0, False, None)


def test_a_floor_zero_picks_the_wall_level_that_stands_the_group_on_it():
    """Rule 1 under ONE HEIGHT (owner RULINGS 2026-12-13d (1)): a group
    owning rows written whole at their cut's floor zero ``F`` reads its door
    line at the airside-facing wall level that stands ``z0`` on ``F`` (KATL's
    terminal E: the modal wall level 4.322 stood it 4.3 m under its own floor
    rows at 305.512); with no wall level within the bar the door line stands."""
    rec = SimpleNamespace(door_line=SimpleNamespace(
        y=4.322, others=((0.002, 2549), (16.523, 875), (7.0, 2))))
    door = (301.19, "airside", 249, [])
    got = gs._floor_door(door, rec, 305.512)
    assert round(got[0], 3) == 305.51 and got[1:] == door[1:]
    assert gs._floor_door(door, rec, 301.19)[0] == 301.19      # the door line itself
    assert gs._floor_door(door, rec, 298.5) is None             # 7.0 has too few cells
