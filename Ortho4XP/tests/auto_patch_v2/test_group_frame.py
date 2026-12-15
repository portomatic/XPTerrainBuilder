"""ONE HEIGHT FRAME PER GROUP (arch review 2026-12-08 §4 I1/I2),
``airport/group_frame``, and the record's contact reads (I4); the seed /
piece attach order (I6) is ``test_group_attach.py``."""
from __future__ import annotations

import types

import numpy as np
from auto_patch_v2.airport import group_frame as gf


def _unit(anchor_z, agl, pids):
    part = [types.SimpleNamespace(pid=q) for q in pids]
    return types.SimpleNamespace(anchor=(0.0, 0.0), anchor_z=anchor_z, agl_m=agl,
                                 members=[types.SimpleNamespace(parts=part)])


def test_p_is_the_anchor_ground_plus_the_authored_lift():
    units = [_unit(100.0, 0.0, [1, 2]), _unit(96.0, 1.5, [3])]
    assert gf._unit_p(None, units) == [100.0, 97.5]
    p_of, u_of = gf.pid_p(None, units)
    assert p_of == {1: 100.0, 2: 100.0, 3: 97.5}
    assert u_of == {1: 0, 2: 0, 3: 1}


def test_the_reference_is_the_family_holding_most_part_area():
    p_of = {1: 100.0, 2: 100.0, 3: 97.5}
    u_of = {1: 0, 2: 0, 3: 1}
    assert gf.reference([1, 2, 3], {1: 10.0, 2: 10.0, 3: 30.0}, p_of, u_of) == 97.5
    assert gf.reference([1, 3], {1: 30.0, 3: 30.0}, p_of, u_of) == 100.0  # tie: lowest unit
    assert gf.reference([9], {}, p_of, u_of) is None
    assert gf.references({1: 7, 3: 7, 2: 8}, {1: 1.0, 3: 5.0, 2: 1.0}, p_of, u_of) == {
        7: 97.5, 8: 100.0}


def test_a_seat_contact_is_the_bodys_own_floor_never_a_larger_underside():
    """I4 (MEASURED LDSP g9650, a pipe rack: posts at y 0, deck at 5): the
    root's ground-meeting cells, not the largest contact bin."""
    from auto_patch_v2.airport.group_record import _contact_level
    h = np.array([0.0, 0.0, 5.0, 5.0, 5.0, 5.0, np.nan])
    meets = np.array([True, True, True, True, True, True, False])
    cells, y = _contact_level(types.SimpleNamespace(h=h), meets, 0.3, 0.0)
    assert cells.tolist() == [0, 1] and y is None


def test_the_lowest_geometry_counts_a_scatter_piece_never_a_line():
    """I4 (MEASURED KMCI masts): the pole, a scatter piece, reaches the base."""
    from auto_patch_v2.airport.group_record import _base_y, _part_feet

    def part(pid, y, **kw):
        return types.SimpleNamespace(pid=pid, base_y=y, lat=1.0, lon=2.0,
                                     line=kw.get("line", False), scatter=kw.get("scatter", False))
    parts = [part(1, 17.332), part(2, -15.197, scatter=True), part(3, -20.0, line=True)]
    assert _base_y(parts, lambda q: 0.0) == -15.197
    assert [f[2] for f in _part_feet(parts, 0.5)] == [-15.197]


def test_a_self_placed_family_is_one_row_on_its_own_geometry_at_its_ground_line():
    """Review §3's pack facts (12-08c (1)): X-Plane already stands such a
    row on its feet -- an aircraft alone on its anchor; a row sharing its
    anchor, an MSL conversion, an origin off its geometry or a body
    authored off its ground line is not one."""
    def unit(anchor, base_y, *, rows=1, zero_y=0.0, agl=0.0, pid=1):
        parts = [types.SimpleNamespace(pid=pid, base_y=base_y, line=False)]
        mem = types.SimpleNamespace(parts=parts, zero_y=zero_y)
        return types.SimpleNamespace(anchor=anchor, agl_m=agl, members=[mem] * rows)
    box = {k: (0.0, 0.0, 60.0, 60.0) for k in range(1, 8)}

    def to_xy(lon, lat):
        return np.asarray(lon, float), np.asarray(lat, float)
    units = [unit((30.0, 30.0), -0.12, pid=1),                 # on its wheels
             unit((30.0, 30.0), -0.12, rows=2, pid=2),         # a shared anchor
             unit((30.0, 30.0), -0.12, zero_y=4.0, pid=3),     # an MSL conversion
             unit((70.0, 70.0), -0.12, pid=4),                 # origin off its body
             unit((30.0, 30.0), -3.0, pid=5),                  # authored below its line
             unit((30.0, 61.5), 2.4, agl=-2.5, pid=6)]         # AGL lift, 1.5 m off
    assert gf.self_placed(units, box, to_xy, reach_m=2.0, bar_m=0.5) == {0, 5}


def _fam(anchor_z, agl, pids, zero_y=0.0, floor=False):
    part = [types.SimpleNamespace(pid=q) for q in pids]
    return types.SimpleNamespace(anchor=(0.0, 0.0), anchor_z=anchor_z, agl_m=agl,
                                 members=[types.SimpleNamespace(parts=part, zero_y=zero_y,
                                                                floor_zero=floor)])


def test_the_flat_frame_keeps_the_authors_heights_on_one_datum():
    """Spec outline-groups §3.4 test 6 (owner RULINGS 2026-12-13d (1)), the
    KATL wall as a synthetic: a reference with a floor zero of 15.0, a plate
    family at lift -4.572 on low ground and one at -19.812 on high ground.
    Offsets (``lift - zero_y``) -15.000, -19.572 (step 0) and -19.812 (step
    15.0): both plates (y = 20) stand 0.43 and 0.19 over the airside floor;
    our ground under the anchors (299.101 / 290.517 / 301.080) sets none."""
    units = [_fam(299.101, 0.0, [1], zero_y=15.0, floor=True),
             _fam(290.517, -4.572, [2]), _fam(301.080, -19.812, [3])]
    p_of, u_of = gf.pid_p(None, units)
    area = {1: 1000.0, 2: 10.0, 3: 10.0}
    steps: dict = {}
    lift = gf.flat_lifts([1, 2, 3], area, p_of, u_of, gf.member_zeros(units), steps)
    off = {q: round(lift[q] - (15.0 if q == 1 else 0.0), 3) for q in lift}
    assert off == {1: -15.0, 2: -19.572, 3: -19.812}
    assert {u: s for u, (s, _m) in steps.items()} == {1: 0.0, 2: 15.0}
    assert round(20.0 + off[2], 2) == 0.43 and round(20.0 + off[3], 2) == 0.19


def test_one_datum_for_every_row_of_a_group():
    """A row of the reference family without the floor zero stands its
    origin where the floor-zero rows stand theirs (one datum: before
    2026-12-13 it subtracted only its own zero and stood 15 m higher); two
    families on ground 5 m apart, both on the ground, share one height."""
    units = [types.SimpleNamespace(anchor=(0.0, 0.0), anchor_z=100.0, agl_m=0.0, members=[
        types.SimpleNamespace(parts=[types.SimpleNamespace(pid=1)], zero_y=15.0,
                              floor_zero=True),
        types.SimpleNamespace(parts=[types.SimpleNamespace(pid=2)], zero_y=0.0,
                              floor_zero=False)])]
    p_of, u_of = gf.pid_p(None, units)
    lift = gf.flat_lifts([1, 2], {1: 9.0, 2: 1.0}, p_of, u_of, gf.member_zeros(units))
    assert lift[1] - 15.0 == lift[2] - 0.0 == -15.0
    units = [_fam(309.0, 0.0, [1]), _fam(304.0, 0.0, [2])]
    p_of, u_of = gf.pid_p(None, units)
    lift = gf.flat_lifts([1, 2], {1: 9.0, 2: 1.0}, p_of, u_of, gf.member_zeros(units))
    assert lift == {1: 0.0, 2: 0.0}
