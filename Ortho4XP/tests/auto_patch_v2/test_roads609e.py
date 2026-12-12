"""13e of issue #609 (lane roads609e), between the two stages since RULINGS
2026-12-12c: a stretch no cap-grade ramp fits on is released over its run to
the grade it needs, and published as a lifted cap on its own faces."""
from __future__ import annotations

import pytest

from auto_patch_v2.classify import load_rules
from auto_patch_v2.classify.roles import Cell, Classification, _cut_back_groundside
from auto_patch_v2.law import Law
from auto_patch_v2.planar import build

from tests.auto_patch_v2.test_pad_touch import _Dem, _airport, _rect
from tests.auto_patch_v2.test_roads609 import _ribbon_cells


@pytest.fixture(scope="module")
def law():
    return Law.for_airport("ZZZZ")


def _road(i, ref, ring):
    return Cell(i, "service_road", ref, ring, (), None, None, "groundside",
                "service_road", {"osm_ribbon": 1.0, "pad_road": 1.0})


def _map(law, cells, only, dem=None):
    airport = _airport(law, dem or _Dem())
    cells, _n = _cut_back_groundside(cells, law, load_rules(), airport, only=only, hold=False)
    pm, _st = build(airport, Classification(tuple(cells), (), {}, ()), law)
    return airport, pm


class _StepDem(_Dem):
    """700 m on and north of y = 80, ``drop`` lower south of it: the lot's
    ground stands under the pad's."""

    def __init__(self, drop: float):
        super().__init__()
        self.drop = drop

    def z(self, x: float, y: float) -> float:
        return 700.0 - (self.drop if y < 80.0 else 0.0)


def _short_road(law, lot: bool):
    """The pad, a 20 m road off its south edge and — ``lot`` — a lot the
    road ends on; else a second pad there, so that both pads stand free."""
    far = Cell(2, "parking_lot", "lot1", _rect(100.0, 40.0, 200.0, 80.0), (),
               None, None, "groundside", "pavement", {}) if lot else \
        Cell(2, "building", "padB", _rect(100.0, 0.0, 200.0, 80.0), (),
             None, None, "airside", "pad", {})
    road = _road(3, "small_roads:-1", _rect(140.0, 80.0, 160.0, 100.0))
    cells = [c for c in _ribbon_cells() if c.role != "service_road"] + [far, road]
    return _map(law, cells, only=[3], dem=_StepDem(5.0))


def _face_vs(pm, ref):
    return {v for f in pm.faces.values() if str(f.ref).split("#")[0] == ref
            for v in pm.ring_vertices(f.ring)}


def test_a_road_that_cannot_reach_is_released_and_published(law):
    """A 20 m road from a pad's rim down to a lot 5 m below, both fixed
    (25 %): its longitudinal rows and its DEM ceilings leave, its faces carry
    the lifted cap the census reads; where a cap-grade ramp fits nothing is
    released."""
    from auto_patch_v2.constraints import generate
    from auto_patch_v2.constraints.pad_road_reach import pad_grade_release, pad_road_reach
    from auto_patch_v2.constraints.road_ramp import RULING, RULING_CEILING
    from auto_patch_v2.model.constraints import Band, ConstraintSet, Source
    from auto_patch_v2.pipeline.connected_pavement import with_released_roads
    from auto_patch_v2.pipeline.publication import LIFTED_CAP_TAG, face_tags, lifted_caps
    airport, pm = _short_road(law, lot=True)
    road = _face_vs(pm, "small_roads:-1")
    (v0, *_rest) = sorted(road - _face_vs(pm, "padA") - _face_vs(pm, "lot1"))
    cs = ConstraintSet.from_rows([*generate(pm, law, airport)[0].rows(), Band(
        v0, None, 690.0, Source("road_ramp", RULING_CEILING, ()))])

    def read(drop):
        fixed = {**dict.fromkeys(_face_vs(pm, "padA"), 700.0),
                 **dict.fromkeys(_face_vs(pm, "lot1"), 700.0 - drop)}
        out, rel = pad_grade_release(pm, cs, pad_road_reach(pm, law, fixed),
                                     {RULING, RULING_CEILING})
        return out, {"released": rel}
    same, rep = read(1.0)
    assert rep["released"] == [] and len(list(same.rows())) == len(list(cs.rows()))
    out, rep = read(5.0)
    (rel,) = rep["released"]
    assert rel["pad"] == "padA" and rel["grade"] > 0.10 and rel["rows"] > 0
    assert not any(r.source.ruling == RULING_CEILING for r in out.bands)
    steep = {(r.a, r.b) for r in out.diffs if r.cap > 0.10} - {
        (r.a, r.b) for r in cs.diffs if r.cap > 0.10}
    assert steep and all({a, b} <= road for a, b in steep)
    pm1 = with_released_roads(pm, rep)
    caps = lifted_caps(pm1)
    assert set(caps) == set(rel["faces"]) and all(g == rel["grade"] for g in caps.values())
    tags = face_tags(pm1, law, airport)
    assert all(LIFTED_CAP_TAG in tags[f] for f in rel["faces"])
    assert not lifted_caps(with_released_roads(pm, {"released": []}))
