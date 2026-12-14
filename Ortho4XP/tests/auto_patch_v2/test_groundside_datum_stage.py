"""A groundside body's datum in an airside stage is one plane per stretch of
the rim it shares, never one plane through stretches far apart (lane lraoa;
RULINGS 2026-09-30z (1) "airside is king", 30aa rule 1).

In stage 1 a road face's only columns are the airside rim vertices it
shares, so its terrain plane is fitted through THEM.  HECA: the perimeter
service road ``dsf:objpav0``, one face along 4 km once the false channel
stopped cutting it, fitted one plane through every stretch it shares; at
runway 05R/23L's end the plane stood 4 m over the ground and lifted a
junction 0.9 m (a raoa row).  Fitted per contiguous stretch, the airside
reads the same however the road is cut into faces.
"""
from __future__ import annotations

import pytest
from auto_patch_v2.classify.roles import Classification
from auto_patch_v2.law import Law
from auto_patch_v2.law.tables import airside_stage_roles
from auto_patch_v2.model.constraints import ConstraintSet
from auto_patch_v2.planar.build import build
from auto_patch_v2.solve.design import DesignReport, assemble
from auto_patch_v2.solve.design_stage import stage_split
from auto_patch_v2.solve.rows import _rim_stretches
from shapely.geometry import box
from tests.auto_patch_v2.test_one_solve_closing1212 import _cell
from tests.auto_patch_v2.test_v2roadramp import _airport, _cells

APRONS = ((0.0, 50.0), (450.0, 550.0), (950.0, 1000.0))


class _Dem:
    """A bowl along x: 22.5 m higher at the road's ends than at its middle."""
    provenance = {"synthetic": "a bowl along x"}

    def z(self, x, y):
        return 100.0 + 1e-4 * (x - 500.0) ** 2

    def bounds(self):
        return (-9000.0, -9000.0, 9000.0, 9000.0)


@pytest.fixture(scope="module")
def law():
    return Law.for_airport("ZZZZ")


@pytest.fixture(scope="module")
def planar(law):
    """ONE pack road face (no mapped way: its own terrain-plane datum) along
    x, and three aprons sharing its north edge at its ends and its middle."""
    airport, r = _airport(law, _Dem())
    cells = (_cells(r)[0],
             *(_cell(10 + i, "apron", f"apron{i}", box(x0, 348, x1, 400), side="airside")
               for i, (x0, x1) in enumerate(APRONS)),
             _cell(2, "service_road", "dsf:objpav0", box(0, 340, 1000, 348)))
    pm, _st = build(airport, Classification(cells, (), {}, ()), law)
    return pm


def _targets(pm, law, **kw):
    """``vertex -> target`` of every groundside body's datum row, and the
    bodies (stretches) they come from."""
    base = assemble(pm, ConstraintSet.from_rows([]), law, DesignReport(), **kw)
    rows, out, bodies = base.rows, {}, set()
    by_row: dict[int, list[int]] = {}
    for i, k in enumerate(rows.r):
        by_row.setdefault(k, []).append(i)
    col_v = {int(c): v for v in pm.vertices if (c := base.red.col[v]) >= 0}
    for k, own in enumerate(rows.owner):
        if own and own[0] == "detached" and isinstance(own[1], tuple) \
                and own[1][0] == "groundside":
            (i,) = by_row[k]
            out[col_v[rows.c[i]]] = rows.b[k] / rows.v[i]
            bodies.add(own[1])
    return out, bodies


def test_a_stretch_is_split_where_its_vertices_stop_following_each_other(planar):
    road = next(f for f in planar.faces.values() if f.ref == "dsf:objpav0")
    ring = list(planar.ring_vertices(road.ring))
    picked = [v for v in ring if planar.vertices[v].xy[1] > 347.0
              and (planar.vertices[v].xy[0] <= 50.0 or planar.vertices[v].xy[0] >= 950.0)]
    stretches = _rim_stretches(planar, [road.id], picked)
    assert len(stretches) == 2
    assert sorted(v for s in stretches for v in s) == sorted(picked)


def test_stage_one_fits_the_road_plane_per_shared_stretch(planar, law):
    drop, fixed = stage_split(planar, ConstraintSet.from_rows([]), law)
    target, bodies = _targets(planar, law, drop=drop, fixed=fixed,
                              stage_roles=airside_stage_roles(law))
    assert len(bodies) == len(APRONS)
    middle = [v for v in target if 450.0 <= planar.vertices[v].xy[0] <= 550.0]
    assert middle
    for v in middle:                     # the middle stretch's own ground
        assert target[v] == pytest.approx(planar.vertices[v].dem_z, abs=0.5)


def test_the_single_solve_keeps_one_plane_for_the_whole_body(planar, law):
    _target, bodies = _targets(planar, law)
    assert len(bodies) == 1
