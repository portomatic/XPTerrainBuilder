"""Twins of ``constraints/gap_follow`` (owner RULINGS 2026-12-12c / 12f /
12h / 12j / 12n): a pavement vertex within reach of a FIXED holder is bound to
its level at the tighter cap, from the set-back beside a pad; a pad binds only
the pavement a road enters it through or no road touches; two pavements meet
two-way across the stand-off, a dead-end stub leads one-way; two holders that
disagree keep a row each; a declared step's far side binds nothing."""
from __future__ import annotations

import types

import pytest

from auto_patch_v2.constraints import gap_follow as gf
from auto_patch_v2.law import Law
from auto_patch_v2.law.tables import role_cap, snap_margin_m
from auto_patch_v2.solve.design_roles import hard_rulings, ruling_head

LAW = Law.for_airport("HECA")


def _all(_road, _block) -> bool:
    return True


def _none(_road, _block) -> bool:
    return False


def _rows(pm, fixed, enters=_all, stubs=frozenset(), **kw):
    """``contact_rows`` and, by vertex, its one-term rows."""
    rows, rep = gf.contact_rows(pm, LAW, fixed, enters, stubs, **kw)
    one: dict = {}
    for r in rows:
        if len(r.terms) == 1:
            one.setdefault(r.terms[0][0], []).append(r)
    return rows, rep, one


def _pm(coords, faces):
    eid, ends = {}, {}

    def edge(a, b):
        k = frozenset((a, b))
        if k not in eid:
            eid[k] = 1000 + len(eid)
            ends[eid[k]] = types.SimpleNamespace(a=a, b=b)
        return eid[k]
    fs = {}
    for i, (role, ref, ring) in enumerate(faces):
        n = len(ring)
        fs[i] = types.SimpleNamespace(id=i, role=role, ref=ref, holes=(),
                                      ring=tuple(edge(ring[k], ring[(k + 1) % n]) for k in range(n)))
    return types.SimpleNamespace(
        vertices={i: types.SimpleNamespace(xy=xy, incident_faces=tuple(
            q for q, f in enumerate(faces) if i in f[2])) for i, xy in enumerate(coords)},
        faces=fs, edges=ends,
        ring_vertices=lambda cyc: tuple(v for e in cyc for v in (ends[e].a, ends[e].b)))


# a piece (4..7) 1.45 m east of a road (0..3)
COORDS = [(0.0, 0.0), (10.0, 0.0), (10.0, 40.0), (0.0, 40.0),
          (11.45, 0.0), (40.0, 0.0), (40.0, 40.0), (11.45, 40.0)]


APRON = ("apron", "pav37", (0, 1, 2, 3))
PIECE = ("groundside_pavement", "gap:7", (4, 5, 6, 7))


def test_a_piece_vertex_is_bound_to_the_fixed_ring_at_the_tighter_cap():
    pm = _pm(COORDS, [APRON, PIECE])
    fixed = {0: 96.0, 1: 96.0, 2: 100.0, 3: 100.0}
    rows, rep, one = _rows(pm, fixed)
    cap = min(role_cap(LAW, "apron").longitudinal, role_cap(LAW, "groundside_pavement").longitudinal)
    assert sorted(one) == [4, 7] and rep["rows"] == 2 == len(rows)
    assert one[4][0].lo == pytest.approx(96.0 - cap * 1.45)
    assert one[4][0].hi == pytest.approx(96.0 + cap * 1.45)
    assert one[7][0].lo == pytest.approx(100.0 - cap * 1.45)
    assert all(ruling_head(r) in hard_rulings(LAW) for r in rows)
    # an UNFIXED ring binds nothing; a solved vertex takes no row
    assert _rows(pm, {})[0] == []
    assert sorted(_rows(pm, {**fixed, 4: 96.0})[2]) == [7]


PAD = ("building", "building26", (0, 1, 2, 3))


def test_beside_a_pad_the_distance_counts_from_the_set_back():
    """Spec §62 (3) R-D rule 1: the pad's reach covers the stand-off."""
    from auto_patch_v2.law.tables import gap_standoff_m
    ident = LAW.tables.emit.identity.min_distinct_spacing_m
    plain, pad = gf.reach_m(LAW), gf.reach_m(LAW, pad=True)
    assert pad == pytest.approx(gap_standoff_m(LAW) + snap_margin_m(LAW) + 2 * ident)
    assert plain < 2.6 < pad
    coords = COORDS[:4] + [(12.6, 0.0), (40.0, 0.0), (40.0, 40.0), (12.6, 40.0)]
    knife = LAW.tables.structures.building_pad.groundside_cutback_m + snap_margin_m(LAW)
    _r, _rep, one = _rows(_pm(coords, [PAD, PIECE]), dict.fromkeys(range(4), 90.0))
    cap = one[4][0].hi - 90.0
    assert sorted(one) == [4, 7]
    own = min(role_cap(LAW, "groundside_pavement").longitudinal, role_cap(LAW, "building").longitudinal)
    assert cap == pytest.approx(own * (2.6 - knife))
    # the same vertex 2.6 m off airside pavement takes no row
    assert _rows(_pm(coords, [APRON, PIECE]), dict.fromkeys(range(4), 90.0))[0] == []


def test_a_piece_meets_the_road_the_lot_and_the_piece_beside_it_two_ways():
    """12f: every connected pavement is an unknown of the one solve; the row
    is the same bound from either side and names no follower."""
    for other in (("service_road", "small_roads:-7"), ("parking_lot", "dsf:pol10"),
                  ("groundside_pavement", "gap:2")):
        pm = _pm(COORDS, [(*other, (0, 1, 2, 3)), PIECE])
        rows, rep, one = _rows(pm, {})
        assert rows and not one and len(rep["meets"]) == len(rows)
        cap = min(role_cap(LAW, other[0]).longitudinal,
                  role_cap(LAW, "groundside_pavement").longitudinal)
        for r in rows:
            assert not r.follows and r.source.ruling == gf.MEETS_RULING
            assert sum(w for _v, w in r.terms) == pytest.approx(0.0)
            assert r.hi == -r.lo == pytest.approx(cap * 1.45)
        assert ruling_head(rows[0]) in hard_rulings(LAW)


def test_two_lots_meet_through_the_narrow_road_between_them_never_across_it():
    """The road's far kerb is the road's own surface: no contact at a lot's
    cap binds it, nor the two lots across it."""
    coords = [(0.0, 0.0), (1.0, 0.0), (1.0, 40.0), (0.0, 40.0),
              (30.0, 0.0), (30.0, 40.0), (-30.0, 0.0), (-30.0, 40.0)]
    road = ("service_road", "small_roads:-1", (0, 1, 2, 3))
    east = ("parking_lot", "dsf:pol1", (1, 4, 5, 2))
    west = ("groundside_pavement", "gap:7", (6, 0, 3, 7))
    assert _rows(_pm(coords, [road, east, west]), {})[1]["meets"] == []


def test_a_dead_end_stub_leads_the_pavement_beside_it():
    """12h: the stub keeps its terrain; the row is the pavement's alone."""
    from auto_patch_v2.law.tables import design
    pm = _pm(COORDS, [("service_road", "small_roads:-7", (0, 1, 2, 3)), PIECE])
    rows, _rep, _one = _rows(pm, {}, stubs=frozenset(range(4)))
    assert rows and all(r.source.ruling == gf.STUB_RULING for r in rows)
    assert all(set(r.follows) <= {4, 5, 6, 7} and r.follows for r in rows)
    assert ruling_head(rows[0]) in design(LAW).one_way_rulings


# a pad (0..3), the piece (4..7) 2 m east of it, a road (5, 8, 9, 6) beyond,
# sharing the piece's far rim
WITH_ROAD = [(0.0, 0.0), (10.0, 0.0), (10.0, 40.0), (0.0, 40.0),
             (12.0, 0.0), (15.0, 0.0), (15.0, 40.0), (12.0, 40.0), (21.0, 0.0), (21.0, 40.0)]
ROAD = ("service_road", "small_roads:-7", (5, 8, 9, 6))


def test_a_pad_the_road_only_passes_holds_nothing():
    """12n: a road 5 m beside a fixed pad, a piece between them.  The road
    does not enter the pad: the piece runs alongside, no row, and the edge is
    told.  The same road entering it: the piece meets the pad."""
    pm = _pm(WITH_ROAD, [PAD, PIECE, ROAD])
    fixed = dict.fromkeys(range(4), 100.0)
    rows, rep, _one = _rows(pm, fixed, _none)
    assert rows == [] and rep["touches"] == [] and {c.v for c in rep["alongside"]} == {4, 7}
    rows, rep, one = _rows(pm, fixed, lambda road, block: (road.ref, block) == (ROAD[1], PAD[1]))
    assert sorted(one) == [4, 7] and rep["alongside"] == []
    assert {h[1] for h in rep["holds"]} == {100.0}
    # no road touches the pavement: the pad is its only neighbour, and holds it
    assert sorted(_rows(_pm(WITH_ROAD, [PAD, PIECE]), fixed, _none)[2]) == [4, 7]


def test_a_pad_stage_one_did_not_solve_is_touched_without_a_row():
    rows, rep, _one = _rows(_pm(WITH_ROAD, [PAD, PIECE, ROAD]), {}, _all)
    assert rows == [] and {c.v for c in rep["touches"]} == {4, 7}


def test_two_fixed_holders_that_disagree_keep_a_row_each():
    """Never split between them: the conflict is the solve's to name."""
    coords = COORDS + [(11.45, -5.0), (20.0, -5.0), (20.0, -1.45), (11.45, -1.45)]
    pm = _pm(coords, [APRON, PIECE, ("apron", "pav38", (8, 9, 10, 11))])
    _r, _rep, one = _rows(pm, {**dict.fromkeys(range(4), 96.0), **dict.fromkeys(range(8, 12), 92.0)})
    lo, hi = sorted(one[4], key=lambda r: r.lo)
    assert lo.hi < 92.1 and hi.lo > 95.9
    _r, _rep, one = _rows(pm, {**dict.fromkeys(range(4), 96.0), **dict.fromkeys(range(8, 12), 96.02)})
    assert len(one[4]) == 1


def test_no_contact_crosses_a_declared_walls_line():
    pm = _pm(COORDS, [("service_road", "small_roads:-7", (0, 1, 2, 3)), PIECE])
    pm.road_terrace = {"wall": {"w": {"line": [(10.4, -5), (10.8, -5), (10.8, 45), (10.4, 45)]}}}
    assert _rows(pm, {})[0] == []


def test_a_piece_beside_a_basin_follows_the_rim_never_the_floor_or_the_wall_foot():
    """Spec §60 (9) R1: the cells behind a declared step (the floor / ramp
    roles and the wall void) are never follow neighbours; the wall void's rim
    edge at ground binds.  A floor 13 m down, 1.9 m from the piece."""
    from auto_patch_v2.emit import graded
    from auto_patch_v2.pipeline.connected_pavement import BEHIND_STEP
    from auto_patch_v2.planar import basins
    # the rewrite reads the two existing sets, no list of its own
    assert BEHIND_STEP == (frozenset(graded.FLOOR_ROLES), basins.WALL_ROLE)
    assert basins.WALL_ROLE == graded.VOID_ROLE
    # floor 0..3 | wall void 1,8,9,2 (two parts, split at 12,13) | piece 4..7
    # stands 1.2 m off the rim 8-9 and 1.7 m off the foot 1-2
    coords = [(0.0, 0.0), (10.0, 0.0), (10.0, 40.0), (0.0, 40.0),
              (11.7, 0.0), (40.0, 0.0), (40.0, 40.0), (11.7, 40.0),
              (10.5, 0.0), (10.5, 40.0), (10.0, 20.0), (10.5, 20.0)]
    faces = [("tunnel_trench", "basin_floor:4", (0, 1, 10, 2, 3)),
             ("retaining_wall", "basin_wall:4", (1, 8, 11, 10)),
             ("retaining_wall", "basin_wall:4#1", (10, 11, 9, 2)),
             ("groundside_pavement", "gap:1", (4, 5, 6, 7))]
    floor, ground = -9.68, 3.96
    fixed = {0: floor, 1: floor, 2: floor, 3: floor, 10: floor, 8: ground, 9: ground, 11: ground}
    _r, _rep, one = _rows(_pm(coords, faces), fixed, behind_step=BEHIND_STEP)
    assert sorted(one) == [4, 7]
    cap = role_cap(LAW, "groundside_pavement").longitudinal
    for v in (4, 7):                       # the rim's level, the rim's ring alone
        (r,) = one[v]
        assert (r.lo, r.hi) == (pytest.approx(ground - cap * 1.2), pytest.approx(ground + cap * 1.2))
        assert set(r.source.inputs) == {"retaining_wall:basin_wall:4"}
    # every floor role is behind the step: a piece beside a ramp alone takes no row
    for role in graded.FLOOR_ROLES:
        pm = _pm(COORDS, [(role, "ramp:0", (0, 1, 2, 3)), PIECE])
        assert _rows(pm, {0: -3.0, 1: -3.0, 2: 0.0, 3: 0.0}, behind_step=BEHIND_STEP)[0] == []
