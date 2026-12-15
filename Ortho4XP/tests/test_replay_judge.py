"""Twin of ``tools/replay_judge.py`` (issue #2440, the judge read): the
seat table splits stage-1 seats from stage-2 ones, the comparison finds
movers, part-set and source changes, the stage-2 constants are stage 1's
levels less the freed plus the fixed, the airside cut keeps only faces
whose every vertex is known, and the stop leaves ``solve_design`` before
stage 2.  Synthetic, no corpus."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from auto_patch_v2.emit.surface import (GradedSurface, SurfaceBreakline, SurfaceFace,
                                        SurfaceVertex)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import replay_judge as J  # noqa: E402

SEATS = [
    {"gid": 7, "z0": 12.3456, "source": "airside", "stations": 4, "pids": [3, 1]},
    {"gid": 9, "z0": 5.0, "source": "groundside", "stations": 0, "pids": [2],
     "datum": [11, 0.5]},
    {"gid": 4, "z0": 8.0, "source": "ground", "stations": 0, "pids": [5], "read": "floor"},
    {"gid": 2, "z0": 3.0, "source": "held", "stations": 2, "pids": [8]},
]


def test_seat_table_stage_split():
    t = J.seat_table(SEATS)
    assert [s["gid"] for s in t] == [2, 4, 7, 9]
    by = {s["gid"]: s for s in t}
    assert by[7]["stage"] == 1 and by[7]["z0"] == 12.346 and by[7]["pids"] == [1, 3]
    assert by[9]["stage"] == 2 and by[9]["z0"] is None and by[9]["estimate"] == 5.0
    assert by[4]["stage"] == 2                       # read at publication
    assert by[2]["stage"] == 1 and by[2]["source"] == "held"
    assert "stage 1" in J.seat_lines("XXXX", t)[0]


def test_compare_seats_identical_and_movers():
    t = J.seat_table(SEATS)
    plan = [{"gid": 7, "z0": 12.346, "source": "airside", "stations": 4, "pids": [1, 3]},
            {"gid": 9, "z0": 6.1, "source": "groundside", "stations": 0, "pids": [2]},
            {"gid": 4, "z0": 7.2, "source": "ground", "stations": 0, "pids": [5]},
            {"gid": 2, "z0": 3.0, "source": "held", "stations": 2, "pids": [8]}]
    rep = J.compare_seats(t, plan)
    assert rep["identical"] and rep["stage1"] == 2 and rep["stage2"] == 2
    plan[0] = {**plan[0], "z0": 12.9}
    plan[3] = {**plan[3], "pids": [8, 9], "source": "airside"}
    plan[2] = {**plan[2], "source": "isolated"}            # publication's own
    plan.append({"gid": 30, "z0": 1.0, "source": "airside", "stations": 1, "pids": [40]})
    rep = J.compare_seats(t, plan)
    assert not rep["identical"]
    assert rep["movers"] == [[7, 12.346, 12.9, 0.554]]
    assert rep["parts"] == [2] and rep["source"] == [[2, "held", "airside"]]
    assert rep["only_full"] == [30] and rep["only_judge"] == []
    assert rep["republished"] == [[4, "ground", "isolated"]]


def test_known_heights_free_and_fixed():
    got = J.known_heights({1: 1.0, 2: 2.0, 3: 3.0},
                          {"stage2_free": [2], "stage2_fixed": {4: 4.5, 3: 3.25}})
    assert got == {1: 1.0, 3: 3.25, 4: 4.5}


def _surface(zs):
    verts = tuple(SurfaceVertex(i, (10.0 + i * 1e-5, 20.0), z) for i, z in enumerate(zs))
    faces = (SurfaceFace(0, "apron", "a", (0, 1, 2), (), "airside"),
             SurfaceFace(1, "apron", "b", (1, 2, 3), (), "airside"),
             SurfaceFace(2, "service_road", "r", (2, 3, 4), (), "groundside"))
    bls = (SurfaceBreakline(0, "runway_profile", "x", (0, 1)),
           SurfaceBreakline(1, "runway_profile", "y", (3, 4)))
    return GradedSurface("XXXX", "icao", (10.0, 20.0), "", 11, verts, faces, bls, {})


def test_airside_cut_and_compare():
    s = _surface([1.0, 2.0, 3.0, 4.0, 5.0])
    air = J.airside_surface(s, {0, 1, 2})
    assert [f.id for f in air.faces] == [0]               # face 1 reads vertex 3
    assert [b.id for b in air.breaklines] == [0]
    assert [v.id for v in air.vertices] == [0, 1, 2]
    rep = J.compare_surface(air, s)
    assert rep["identical"] and rep["vertices"] == 3
    rep = J.compare_surface(air, J.with_heights(s, {0: 1.0, 1: 2.02, 2: 3.0, 3: 0, 4: 0}))
    assert not rep["identical"] and rep["moved"] == 1 and rep["worst_m"] == 0.02
    assert J.census_diff({"a": 1, "b": 2}, {"a": 1, "c": 1}) == {"b": [2, 0], "c": [0, 1]}


def test_stopping_raises_after_the_rewrite():
    seen = []

    def rewrite(lv):
        seen.append(dict(lv))
        return "cs2", {"group_seat": {"seats": SEATS}}
    with pytest.raises(J.StageOneDone) as got:
        J.stopping(rewrite)({1: 2.0})
    assert seen == [{1: 2.0}] and got.value.levels == {1: 2.0}
    assert got.value.report["group_seat"]["seats"] is SEATS


def test_validity_lines_name_both_lists():
    lines = J.validity_lines("XXXX")
    assert any("VALID WITHOUT STAGE 2" in ln for ln in lines)
    assert any("NEEDS THE FULL REPLAY" in ln for ln in lines)
    assert len(lines) == 2 + len(J.VALID) + len(J.NEEDS_FULL)
