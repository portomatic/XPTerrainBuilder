"""#2206: THE LAST STAGES ON ONE MAP (``pipeline/late_stage.run_last_stages``).

Owner 2026-11-21: "we shouldn't be rerunning that long complex calculation
more than once per airport": every cut reads the base, the prefix runs once
on the full late classification, and each stage solves on that map with the
later stages' faces withheld (``late_view.withheld_view``).

Synthetic, no corpus: ``test_backhalf_end_to_end``'s world (a pack piece
beside the pad, the base's own, and a ramp foot's run-out)."""
from __future__ import annotations

import dataclasses as dc

from auto_patch_v2.model.planar import runout_faces
from auto_patch_v2.pipeline.late_stage import _junior_faces, late_cut, run_last_stages
from auto_patch_v2.pipeline.late_view import withheld_vertices, withheld_view
from auto_patch_v2.pipeline.prefix import Deriver
from auto_patch_v2.solve import Options, solve_design
from tests.auto_patch_v2.test_backhalf_end_to_end import _piece_world
from tests.auto_patch_v2.test_solve_late_records import INPUTS, PACK


def _arm(world):
    law, airport, cl = world()
    derive = Deriver(airport, law, INPUTS, PACK)
    pm0, cs0, strips0, hold0 = derive(cl)
    sol0, rep0 = solve_design(pm0, cs0, law, Options(), strips=strips0, hold=hold0)
    runs = derive.runs
    lines: list[str] = []
    pm, sol, rep = run_last_stages(
        cl, airport, law, derive,
        {"pm": pm0, "z": sol0.z, "pin_yield": list(rep0.pin_yield or ()),
         "hard_conflict": list(rep0.hard_conflict)},
        options=Options(), out=lines.append)
    return {"pm": pm, "sol": sol, "rep": rep, "lines": lines,
            "late_derives": derive.runs - runs}


def test_the_last_stages_derive_once_and_a_pack_piece_is_none_of_them():
    arm = _arm(_piece_world)
    assert arm["late_derives"] == 1
    assert arm["rep"]["one_map"] == {"stages": ["runouts"], "derives": 1}
    assert any("LAST STAGES ON ONE MAP" in ln for ln in arm["lines"])
    assert set(arm["rep"]["wall_s"]) == {"cut", "derive", "solve"}


def test_a_withheld_view_keeps_the_ids_and_drops_the_faces():
    law, airport, cl = _piece_world()
    derive = Deriver(airport, law, INPUTS, PACK)
    pm0, _cs, _s, _h = derive(cl)
    flat = [float(v.dem_z) + 3.0 for v in pm0.vertices.values()]
    cut = late_cut(cl, airport, law, {"pm": pm0, "z": flat}, out=lambda m: None)
    pm, _cs, _s, _h = derive(cut.cl)
    juniors = frozenset(f.id for f in runout_faces(pm))
    assert juniors                                # the strip is on the map
    view, lifted = withheld_view(pm, juniors)
    assert not juniors & set(view.faces)
    assert set(view.vertices) == set(pm.vertices)
    for v in withheld_vertices(pm, juniors) | set(lifted):
        assert view.vertices[v].incident_faces == ()
    for f in view.faces.values():                 # no lifted node on a kept ring
        for cyc in (f.ring, *f.holes):
            assert not set(view.ring_vertices(cyc)) & set(lifted)
    for e in view.edges.values():
        assert e.left_face not in juniors and e.right_face not in juniors
    assert withheld_view(pm, frozenset()) == (pm, {})
    assert _junior_faces(pm, "car_lots") == frozenset()


def test_no_ramp_foot_and_no_car_lot_is_no_last_stage():
    """A pad's roads are the base's (RULINGS 2026-12-12a): nothing follows."""
    law, airport, cl = _piece_world()
    airport = dc.replace(airport, ramp_feet=())
    pm0, _cs, _s, _h = Deriver(airport, law, INPUTS, PACK)(cl)
    z = [float(v.dem_z) for v in pm0.vertices.values()]
    assert run_last_stages(cl, airport, law, None, {"pm": pm0, "z": z},
                           out=lambda m: None) is None
