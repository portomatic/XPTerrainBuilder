"""Twins for G4, THE GROUP WRITER (spec beta12-seating-core-20261207 §5;
RULINGS 2026-12-07b/e; owner 2026-12-07T20:08Z "if they already have their
one anchor, then we just realign the anchor with the building and set the
MSL level"; architecture review 2026-12-08 I2/I3/I7, owner RULINGS
2026-12-08c): a row inside one seated body keeps its file; X-Plane's own
placement within the bar of ``z0 + Member.offset_m`` leaves it on the
ground, else it is written OBJECT_MSL there; a row spanning bodies whose
heights differ by more than the bar is cut once per partition; a
soft-only row is kept whole where it lands on its pieces' own ground, else
they leave on it (RULINGS 2026-12-10e).  Headless: synthetic plans,
one hand-built OBJ8."""
from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from auto_patch_v2.airport import group_write as G  # noqa: E402
from auto_patch_v2.airport import object_defs as OD  # noqa: E402
from auto_patch_v2.model import group_record as M  # noqa: E402
from auto_patch_v2.model.placement import PlacementPlan, Provenance  # noqa: E402
from auto_patch_v2.model.rebake import Member, Part, RebakePlan, Unit  # noqa: E402
from test_v2objsplit import _box, _write_obj  # noqa: E402

_LL = (43.5, 16.3)


def _part(pid, comp=0, *, area=10.0, line=False, feet=(), dlat=0.0):
    la, lo = _LL[0] + dlat, _LL[1]
    return Part(pid, comp, la, lo, 0.0, area, (la, lo, la + 1e-4, lo + 1e-4),
                feet=feet, line=line)


def _member(row, parts, *, zero_y=0.0, path="/nonexistent/a.obj", res="a.obj"):
    return Member(f"dsf:obj{row}", res, path, path, 0.0, tuple(parts), zero_y=zero_y)


def _rec(gid, pids, cls="building", z0=100.0, off=(), source="ground"):
    """``off``: ``(row, offset_m)`` of the record's members (default: each
    row ``dsf:obj<k>`` of ``pids`` at 0)."""
    mem = tuple(M.Member(f"dsf:obj{r}", (), "rigid", "exact", o) for r, o in off)
    return M.GroupRecord(gid, cls, tuple(pids), (), mem,
                         seat=None if z0 is None else {"z0": z0, "source": source})


def _plan(units, recs):
    return RebakePlan(icao="ZZZZ", pack_name="p", pack_root="/p", units=tuple(units),
                      skipped=(), counts={}, groups=tuple(r.to_dict() for r in recs))


def _dump(n, res="a.obj"):
    return SimpleNamespace(placements=[SimpleNamespace(def_path=res, lon=_LL[1], lat=_LL[0],
                                                       heading_deg=0.0) for _ in range(n)])


def _flat(z):
    return lambda la, lo: z


def test_unit_anchor_z_round_trips():
    u = Unit("unit:0", _LL, 8.5, (), anchor_z=302.197)
    plan = _plan([u], [])
    back = RebakePlan.from_json(plan.to_json())
    assert back.units[0].anchor_z == 302.197
    bare = _plan([Unit("unit:0", _LL, 8.5, ())], [])
    assert "anchor_z" not in json.dumps(json.loads(bare.to_json())["units"][0])
    assert RebakePlan.from_json(bare.to_json()).units[0].anchor_z is None


def test_a_row_stands_at_its_bodys_zero_plus_its_record_offset():
    """I2: the row's file origin wants ``z0 + Member.offset_m`` (the
    record's ONE frame); written OBJECT_MSL there when X-Plane would stand
    it off by more than the bar."""
    ref = Unit("unit:0", _LL, 8.5, (_member(0, [_part(1, area=90.0), _part(2, 1)]),),
               anchor_z=302.2)
    low = Unit("unit:1", _LL, 0.0, (_member(1, [_part(3)], zero_y=0.5),), anchor_z=304.2)
    off = round(304.2 - 310.7 - 0.5, 4)
    plan = _plan([ref, low], [_rec(7, (1, 2, 3), z0=310.69, off=((0, 0.0), (1, off)))])
    gw = G.write_groups(plan, _dump(2), _flat(300.0), tol_m=0.25, reach_m=50.0)
    assert not gw.splits and not gw.files and gw.taken == {0, 1}
    seats = {s.index: s for s in gw.msl}
    assert seats[0].elevation == 310.69 and seats[0].why == G.MSL_WHY
    assert seats[0].resource == "a.obj"                  # the authored file, unchanged
    assert seats[1].elevation == round(310.69 + off, 4)
    assert gw.counts["g4_rows_msl"] == 2 and gw.counts["g4_rigid"] == 2
    assert G.rest_of(plan, gw).units == ()


def test_a_row_x_plane_already_stands_right_is_left_on_the_ground():
    """I7: landing (surface + AGL lift) within the bar of wanted -- not
    rewritten; a body on the airside (``isolated``) never; an OBJECT_MSL row
    always."""
    plan = _plan([Unit("unit:0", _LL, 0.0, (_member(0, [_part(1)]), _member(1, [_part(2)]),
                                             _member(2, [_part(3)])))],
                 [_rec(1, (1,), z0=100.3, off=((0, 0.0),)),
                  _rec(2, (2,), cls="isolated", z0=97.0, off=((1, 0.0),), source="isolated"),
                  _rec(3, (3,), z0=100.0, off=((2, 0.0),))])
    dump = _dump(3)
    dump.placements[2].kind = "OBJECT_MSL"
    gw = G.write_groups(plan, dump, _flat(100.0), tol_m=0.25, reach_m=50.0)
    assert sorted((k.index, k.reason) for k in gw.kept) == [(0, "g4_on_ground"),
                                                            (1, "g4_on_ground")]
    assert [(i, land, want) for i, land, want in gw.landed] == [(0, 100.0, 100.3),
                                                               (1, 100.0, 97.0)]
    assert [s.index for s in gw.msl] == [2] and gw.taken == {2}
    # past the bar the row is written
    gw = G.write_groups(plan, _dump(3), _flat(99.0), tol_m=0.25, reach_m=50.0)
    assert sorted(s.index for s in gw.msl) == [0, 2]


def test_a_row_inside_a_group_is_never_left_on_its_own_ground():
    """RULINGS 2026-12-13f: every row inside a group's outline moves with
    the group (a car on a garage deck), so it is written at ``z0 + offset``
    even where X-Plane's own placement stands it within the bar; a lone
    object (its group's only row) sits on the ground (13f (2))."""
    plan = _plan([Unit("unit:0", _LL, 0.0, (_member(0, [_part(1, area=90.0)]),
                                             _member(1, [_part(2)])))],
                 [_rec(1, (1, 2), z0=100.3, off=((0, 0.0), (1, 0.0)))])
    gw = G.write_groups(plan, _dump(2), _flat(100.0), tol_m=0.25, reach_m=50.0)
    assert not gw.kept and sorted((s.index, s.elevation) for s in gw.msl) == [(0, 100.3),
                                                                             (1, 100.3)]
    assert gw.counts["g4_rows_in_group"] == 2


def test_soft_only_row_is_one_row_seat_never_cut():
    """LDSP's approach-light row: one anchor, kept whole as authored."""
    parts = [_part(i, i) for i in range(1, 6)]
    plan = _plan([Unit("unit:0", _LL, 0.0, (_member(0, parts),))],
                 [_rec(9, (1, 2, 3, 4, 5), cls="soft", z0=None)])
    gw = G.write_groups(plan, _dump(1), _flat(20.0), tol_m=0.25, reach_m=50.0)
    assert not gw.splits and not gw.msl and not gw.taken
    assert [(k.index, k.reason) for k in gw.kept] == [(0, "g4_row_seat")]
    assert gw.counts["g4_authored"] == 1 and G.rest_of(plan, gw).units == ()


def _slope(la, lo):
    """30 m of fall over 1.5 km north of the anchor (2 %)."""
    return 100.0 - (la - _LL[0]) * 111_195.0 * 0.02


def test_soft_row_anchored_far_off_its_plates_goes_to_their_own_ground():
    """RULINGS 2026-12-10e (HECA's ground plates anchored ~1.5 km off and
    6-37 m over their ground): a soft row X-Plane would stand off its
    pieces' own ground by more than the bar is not kept whole -- pieces
    that agree are one OBJECT_MSL seat, the authored file unchanged."""
    far = 0.0135                                     # ~1.5 km north
    parts = [_part(1, 0, dlat=far), _part(2, 1, dlat=far + 1e-4)]
    plan = _plan([Unit("unit:0", _LL, 0.0, (_member(0, parts),))],
                 [_rec(8, (1,), cls="soft", z0=None), _rec(9, (2,), cls="soft", z0=None)])
    gw = G.write_groups(plan, _dump(1), _slope, tol_m=0.3, reach_m=100.0, storey_m=3.0,
                        touch_m=0.1, write=False)
    assert not gw.kept and not gw.splits and gw.taken == {0}
    (seat,) = gw.msl
    assert abs(seat.elevation - _slope(_LL[0] + far, _LL[1])) < 0.3
    assert seat.elevation < 100.0 - 29.0 and seat.resource == "a.obj"
    assert gw.counts["g4_authored_off_ground"] == 1
    # one plate at the anchor, one 1.5 km off: two own grounds, cut
    parts = [_part(1, 0), _part(2, 1, dlat=far)]
    plan = _plan([Unit("unit:0", _LL, 0.0, (_member(0, parts),))],
                 [_rec(8, (1,), cls="soft", z0=None), _rec(9, (2,), cls="soft", z0=None)])
    gw = G.write_groups(plan, _dump(1), _slope, tol_m=0.3, reach_m=100.0, storey_m=3.0,
                        touch_m=0.1, write=False)
    (s,) = gw.splits
    assert sorted(round(b.msl_z) for b in s.bodies) == [70, 100]
    assert {G.reason_of(b.anchor_reason) for b in s.bodies} == {"terrain_differs"}
    # a sign's text panel, its bottom 0.28 m up and its feet spread up its
    # face, on level ground: kept as authored (KDEN's taxi sign text)
    text = dataclasses.replace(_part(1, feet=((_LL[0], _LL[1], 0.275), (_LL[0], _LL[1], 0.578),
                                              (_LL[0], _LL[1], 1.062))), base_y=0.275)
    plan = _plan([Unit("unit:0", _LL, 0.0, (_member(0, [text]),))],
                 [_rec(8, (1,), cls="soft", z0=None)])
    gw = G.write_groups(plan, _dump(1), _flat(20.0), tol_m=0.3, reach_m=100.0,
                        storey_m=3.0, touch_m=0.1, write=False)
    assert [(k.index, k.reason) for k in gw.kept] == [(0, "g4_row_seat")] and not gw.msl
    # a level authored 4 m under the zero on ground 4 m down: its feet are
    # on the ground (PHLI's terminal)
    low = dataclasses.replace(_part(1, dlat=0.001, feet=((_LL[0] + 0.001, _LL[1], -4.0),)),
                              base_y=-4.0)
    plan = _plan([Unit("unit:0", _LL, 0.0, (_member(0, [low]),))],
                 [_rec(8, (1,), cls="soft", z0=None)])

    def step(la, lo):
        return 20.0 if la < _LL[0] + 5e-4 else 16.0
    gw = G.write_groups(plan, _dump(1), step, tol_m=0.3, reach_m=100.0,
                        storey_m=3.0, touch_m=0.1, write=False)
    assert [(k.index, k.reason) for k in gw.kept] == [(0, "g4_row_seat")] and not gw.msl


def test_detached_piece_far_below_leaves_on_its_own_ground():
    """RULINGS 2026-12-10e / 12-08l: a piece of another group 20 m under its
    row's building with a visible gap to it is a separate object on its own
    ground; a piece of no group authored a storey up is held however far."""
    def ground(la, lo):
        return 50.0 if la < _LL[0] + 5e-4 else 30.0

    def plan(dlat):
        plate = _part(2, 1, dlat=dlat, feet=((_LL[0] + dlat, _LL[1], 0.0),))
        return _plan([Unit("unit:0", _LL, 0.0,
                           (_member(0, [_part(1, area=90.0), plate]),))],
                     [_rec(1, (1,), z0=50.0, off=((0, 0.0),)),
                      _rec(2, (2,), cls="soft", z0=None)])
    kw = dict(tol_m=0.3, reach_m=100.0, storey_m=3.0, touch_m=0.1, write=False)
    gw = G.write_groups(plan(0.001), _dump(1), ground, **kw)       # ~110 m off
    (s,) = gw.splits
    assert [b.msl_z for b in s.bodies] == [50.0, 30.0]
    assert "g4_pieces_carried" not in gw.counts

    def low(la, lo):                 # the touching piece's own ground 20 m down
        return 30.0 if lo > _LL[1] + 5e-5 else 50.0

    def touching(height_m):
        side = dataclasses.replace(
            _part(2, 1), box=(_LL[0], _LL[1] + 1e-4, _LL[0] + 1e-4, _LL[1] + 2e-4),
            feet=((_LL[0], _LL[1] + 1.5e-4, 0.0),), height_m=height_m)
        return _plan([Unit("unit:0", _LL, 0.0, (_member(0, [
            dataclasses.replace(_part(1, area=90.0), height_m=5.0), side]),))],
            [_rec(1, (1,), z0=50.0, off=((0, 0.0),)), _rec(2, (2,), cls="soft", z0=None)])
    # another group's piece (a soft group) is never held by touching: two
    # outlines that touch are one group (RULINGS 2026-12-13a), so a piece
    # still in another group stands on its own ground
    gw = G.write_groups(touching(2.0), _dump(1), low, **kw)
    assert [b.msl_z for b in gw.splits[0].bodies] == [50.0, 30.0]
    gw = G.write_groups(touching(0.2), _dump(1), low, **kw)        # a sheet
    (s,) = gw.splits
    assert [b.msl_z for b in s.bodies] == [50.0, 30.0]
    # authored a storey up (an upper floor of the row), it is held however far
    up = dataclasses.replace(_part(2, 1, dlat=0.001, feet=((_LL[0] + 0.001, _LL[1], 6.0),)),
                             base_y=6.0, height_m=0.3)
    gw = G.write_groups(_plan([Unit("unit:0", _LL, 0.0, (_member(0, [_part(1, area=90.0), up]),))],
                              [_rec(1, (1,), z0=50.0, off=((0, 0.0),))]),
                        _dump(1), ground, **kw)
    assert not gw.splits and gw.counts["g4_pieces_carried"] == 1


def test_unseated_line_and_connector_rows_stay_on_the_chain():
    plan = _plan([Unit("unit:0", _LL, 0.0, (
        _member(0, [_part(1)]), _member(1, [_part(2, line=True)]), _member(2, [_part(3)])))],
        [_rec(1, (1,), z0=None), _rec(3, (3,), cls="long_connector", z0=None)])
    gw = G.write_groups(plan, _dump(3), _flat(20.0), tol_m=0.25, reach_m=50.0)
    assert not gw.taken_ids and not gw.msl and not gw.splits
    assert gw.counts["g4_chain_unseated"] == gw.counts["g4_chain_excepted"] == 1
    assert gw.counts["g4_chain_line"] == 1
    assert G.rest_of(plan, gw) is plan


def test_a_pack_cuts_frame_row_stays_on_the_chain():
    """#2432: a row the patch half seats by its frame (``object floor
    frame``: the ground was cut to that frame's zero) is the chain's, class
    pit (12-04a (6)), even where its parts are building groups -- LGAV's
    trench floor plates read the taxiway deck over them as their door line
    and were written 10 m up; another row of the same groups is G4's."""
    plan = _plan([Unit("unit:0", _LL, 0.0, (
        _member(0, [_part(1), _part(2, 1)]), _member(1, [_part(3)])))],
        [_rec(1, (1,), z0=88.25, source="airside", off=((0, 0.0),)),
         _rec(2, (2, 3), z0=78.6, off=((0, 0.0), (1, 0.0)))])
    plan = dataclasses.replace(plan, authored_seats=(
        {"id": "dsf:obj0", "resource": "a.obj", "datum": "object_floor",
         "seat": "object floor frame", "elevation": 77.352},))
    gw = G.write_groups(plan, _dump(2), _flat(66.1), tol_m=0.25, reach_m=50.0)
    assert gw.counts["g4_chain_frame"] == 1 and gw.taken_ids == {"dsf:obj1"}
    assert [m.index for m in gw.msl] == [1] and not gw.splits
    assert [m.id for u in G.rest_of(plan, gw).units for m in u.members] == ["dsf:obj0"]


def test_groups_within_the_bar_share_a_body():
    """I3: a row is cut only between bodies whose heights differ by more
    than the visibility bar (0.05 m when both seats are on pavement)."""
    def plan(z2, source="ground"):
        return _plan([Unit("unit:0", _LL, 0.0, (_member(0, [_part(1), _part(2, 1)]),))],
                     [_rec(1, (1,), z0=50.0, off=((0, 0.0),), source=source),
                      _rec(2, (2,), z0=z2, off=((0, 0.0),), source=source)])
    gw = G.write_groups(plan(50.4), _dump(1), _flat(0.0), tol_m=0.25, reach_m=50.0)
    assert [s.elevation for s in gw.msl] == [50.0] and not gw.splits and not gw.cuts
    gw = G.write_groups(plan(50.4, "airside"), _dump(1), _flat(0.0), tol_m=0.25,
                        reach_m=50.0, write=False)
    assert not gw.msl and gw.cuts == ((0, (50.0, 50.4)),)


def test_a_piece_on_its_bodys_plan_moves_with_it_one_off_it_leaves():
    """RULINGS 2026-12-13a/d/f: a piece of the row in no group whose plan
    lies on the body's is IN it, whatever its own ground (nothing inside a
    group is cut from it); one off every body's plan on its own lower
    ground leaves (R2 review §4: held only a storey or more up)."""
    hang = dataclasses.replace(_part(2, 1, feet=((43.5, 16.3, 0.0),)), height_m=2.0)
    plan = _plan([Unit("unit:0", _LL, 0.0, (_member(0, [_part(1, area=90.0), hang]),))],
                 [_rec(1, (1,), z0=50.0, off=((0, 0.0),))])
    for z in (40.0, 49.0):
        gw = G.write_groups(plan, _dump(1), _flat(z), tol_m=0.25, reach_m=50.0,
                            storey_m=3.0, write=False)
        assert [s.elevation for s in gw.msl] == [50.0] and not gw.splits
        assert gw.counts["g4_pieces_inside"] == 1
    off = dataclasses.replace(_part(2, 1, dlat=0.001, feet=((43.501, 16.3, 0.0),)),
                              height_m=2.0)
    plan = _plan([Unit("unit:0", _LL, 0.0, (_member(0, [_part(1, area=90.0), off]),))],
                 [_rec(1, (1,), z0=50.0, off=((0, 0.0),))])
    gw = G.write_groups(plan, _dump(1), _flat(49.0), tol_m=0.25, reach_m=50.0,
                        storey_m=3.0, write=False)
    (s,) = gw.splits
    assert [b.msl_z for b in s.bodies] == [50.0, 49.0]
    assert [G.reason_of(b.anchor_reason) for b in s.bodies] == ["terrain_differs"] * 2


def test_a_buried_piece_on_its_bodys_plan_moves_with_it():
    """#2420 under RULINGS 2026-12-13d: a piece drawn wholly under the row's
    zero (an LOD file's cube 51 m down) on its body's plan is in the body,
    buried as authored, never a file of its own; so is the same piece drawn
    at its zero on ground a storey up."""
    cube = dataclasses.replace(_part(2, 1, feet=((43.5, 16.3, -51.0),)),
                               base_y=-51.0, height_m=2.0)
    up = dataclasses.replace(cube, base_y=0.0, feet=((43.5, 16.3, 0.0),))
    for piece, z in ((cube, 40.0), (up, 54.0)):
        plan = _plan([Unit("unit:0", _LL, 0.0, (_member(0, [_part(1, area=90.0), piece]),))],
                     [_rec(1, (1,), z0=50.0, off=((0, 0.0),))])
        gw = G.write_groups(plan, _dump(1), _flat(z), tol_m=0.25, reach_m=50.0,
                            storey_m=3.0, write=False)
        assert [s.elevation for s in gw.msl] == [50.0] and not gw.splits
        assert gw.counts["g4_pieces_inside"] == 1


def test_two_groups_one_file_cut_once_and_reused(tmp_path):
    """A trim sheet spanning two buildings: one file per group, named by
    the partition, shared by every placement cut the same way; the counter
    lists the cut as multi_group."""
    va, ta = _box(0.0, 0.0)
    vb, tb = _box(100.0, 0.0)
    path = _write_obj(tmp_path / "a.obj", va + vb,
                      [("ATTR_LOD\t0 1000", ta + [(a + 8, b + 8, c + 8) for a, b, c in tb])])
    mem = [_member(r, [_part(1 + 2 * r), _part(2 + 2 * r, 1)], path=str(path)) for r in (0, 1)]
    plan = _plan([Unit("unit:0", _LL, 0.0, tuple(mem))],
                 [_rec(1, (1, 3), z0=50.0, off=((0, 0.0), (1, 0.0))),
                  _rec(2, (2, 4), z0=53.0, off=((0, 0.0), (1, 0.0)))])
    gw = G.write_groups(plan, _dump(2), _flat(0.0), tol_m=0.25, reach_m=50.0)
    assert len(gw.splits) == 2 and len(gw.files) == 2 and not gw.msl
    names = [[b.new_resource for b in s.bodies] for s in gw.splits]
    assert names[0] == names[1] and len(set(names[0])) == 2
    assert [b.msl_z for b in gw.splits[0].bodies] == [50.0, 53.0]
    assert {G.reason_of(b.anchor_reason) for s in gw.splits for b in s.bodies} == {"multi_group"}
    plan_out = PlacementPlan("ZZZZ", "pack", "", "x.dsf", "x.dsf.anchor_bak",
                             Provenance("", "", "", {}), splits=gw.splits)
    dump = SimpleNamespace(object_defs=("a.obj",), placements=tuple(_dump(2).placements))
    od = OD.count(plan_out, dump, plan)
    assert od["written"] == 1 + 2 and od["cut"] == {"multi_group": 2}
    assert od["unmapped_by"] == {}


def test_a_neighbour_tile_reads_its_own_record_rows():
    """#2429 (KPHX on +33-112, ``KeyError(('dsf:obj1300', 2443))``): a plan
    of a two-tile airport names the NEIGHBOUR tile's rows ``dsf:obj<i>@<tile>``
    in its members AND its group records.  ``tile_rows.for_tile`` must
    narrow both, or G4 reads the bare member id against the marked record
    row; and the origin tile's bare row of the same index never answers for
    the neighbour's."""
    from auto_patch_v2.airport.tile_rows import for_tile
    east = "@+43+017"
    u = Unit("unit:0", _LL, 0.0, (Member(f"dsf:obj0{east}", "a.obj", "/nonexistent/a.obj",
                                         "/nonexistent/a.obj", 0.0, (_part(1),)),
                                  _member(0, [_part(2)])))
    recs = [M.GroupRecord(5, "building", (1,), (f"dsf:obj0{east}",),
                          (M.Member(f"dsf:obj0{east}", (1,), "rigid", "exact", 0.25),),
                          seat={"z0": 100.0, "source": "ground"}),
            _rec(6, (2,), z0=90.0, off=((0, 0.0),))]
    plan = dataclasses.replace(_plan([u], recs), origin_tile=(43, 16))
    narrowed, _ = for_tile(plan, (), (43, 17))
    # the shape of the failure: members narrowed, records not
    import pytest
    with pytest.raises(KeyError, match="dsf:obj0"):
        G.write_groups(dataclasses.replace(narrowed, groups=plan.groups), _dump(1),
                       _flat(50.0), tol_m=0.25, reach_m=50.0)
    gw = G.write_groups(narrowed, _dump(1), _flat(50.0), tol_m=0.25, reach_m=50.0)
    assert [(s.index, s.elevation) for s in gw.msl] == [(0, 100.25)]
    assert [g["rows"] for g in narrowed.groups] == [["dsf:obj0"], []]
    west, _ = for_tile(plan, (), (43, 16))
    assert [[m["row"] for m in g["members"]] for g in west.groups] == [[], ["dsf:obj0"]]
