"""AT A RAMP LANDING THE MAPPED ROAD IS THE RUN-OUT (owner RULINGS
2026-10-14i; architecture review lrampsarch Q4 (b)), through
``planar.build``: the claim is decided in ``overlay._claiming_region``, so a
helper's answer proves nothing (rounds 1 and 2 stopped at ``landing_cut``).

The fixture: a held pad cut out of an apron's north edge; a viaduct deck
north of it comes down northward to a LANDING at the pad's datum + 0 (6 m
over the ground), its lip at y = 340; a lot runs north from the pad.  With a
mapped road leaving the lip northward over the lot: no ``runout:`` face, the
faces under the road ahead of the lip are the lot's, never a bank's, and
the lot shares the lip's vertices with the landing.  Without the road the
foot keeps its strip."""
from __future__ import annotations

import dataclasses as _dc
import types

import pytest
from shapely.geometry import LineString, Polygon, box

from auto_patch_v2.airport import bridge_family as BF
from auto_patch_v2.airport.ramp_feet import RampFoot
from auto_patch_v2.classify.roles import Cell, Classification
from auto_patch_v2.law import Law
from auto_patch_v2.model.airport import OsmWay
from auto_patch_v2.model.planar import is_collar_ref
from auto_patch_v2.planar import landing as LD
from auto_patch_v2.planar.build import build
from test_v2frontage import HALF_W, RUN_LEN, Y0, _rect
from test_v2frontage import _airport as _frontage_airport

PAD = _rect(-60.0, 200.0, 60.0, 260.0)
LIP_Y, HALF = 340.0, 4.0
ROAD = LineString([(0.0, LIP_Y - 1.0), (0.0, 470.0)])


class _Dem:
    provenance = {"synthetic": "flat 700 m"}

    def z(self, x: float, y: float) -> float:
        return 700.0

    def bounds(self):
        return (-5000.0, -5000.0, 5000.0, 5000.0)


@pytest.fixture(scope="module")
def law():
    return Law.for_airport("ZZZZ")


def _cells():
    return [Cell(0, "runway", "09/27", _rect(-RUN_LEN / 2, -HALF_W, RUN_LEN / 2, HALF_W),
                 (), 3, "D", "airside", "runway", {}),
            Cell(1, "apron", "apronA", _rect(-260.0, Y0, 260.0, 260.0), (PAD,),
                 None, None, "airside", "apron", {}),
            Cell(2, "building", "padA", PAD, (), None, None, "airside", "pad", {}),
            Cell(3, "parking_lot", "lot", _rect(-60.0, 262.0, 60.0, 480.0), (), None,
                 None, "groundside", "lot", {})]


def _deck(to_ll) -> BF.DeckPrint:
    """8 m wide, x -4..4: a flat foot y 330..340 (authored 0), the ramp
    climbing south to 5 m at y 270."""
    def ll(x, y):
        return tuple(to_ll(x, y))
    a, b, c, d = ll(-HALF, 330.0), ll(HALF, 330.0), ll(HALF, LIP_Y), ll(-HALF, LIP_Y)
    e, f = ll(-HALF, 270.0), ll(HALF, 270.0)
    tris = ((a, b, c), (a, c, d), (e, f, b), (e, b, a))
    ys = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (5.0, 5.0, 0.0), (5.0, 0.0, 0.0))
    lats = [q[0] for t in tris for q in t]
    lons = [q[1] for t in tris for q in t]
    p = BF.DeckPrint(key="T/ramp.obj", unit=0, member=0, under_y=0.0,
                     box=(min(lats), min(lons), max(lats), max(lons)), tris=tris, ys=ys)
    p.index()
    return p


def _build(law, monkeypatch, roads):
    airport = _frontage_airport(law, _Dem())
    to_ll = airport.frame.transformers()[1]
    p = _deck(to_ll)
    deck = types.SimpleNamespace(resource=p.key, parts=(), deck_kind="flag",
                                 elevated_deck=False, live_path=None)
    part = types.SimpleNamespace(units=[types.SimpleNamespace(members=[deck], id="u")])
    foot = RampFoot("u", p.key, (0.0, LIP_Y), (0.0, 1.0), 2 * HALF, 0.0, 5.0)
    ways = tuple(OsmWay(-7 - k, "small", tuple(q.coords), False, {"highway": "service"})
                 for k, q in enumerate(roads))
    airport = _dc.replace(airport, partition=part, ramp_feet=(foot,), osm_ways=ways)
    monkeypatch.setattr(LD, "_prints", lambda _part: [p])
    monkeypatch.setattr(BF, "viaduct_units", lambda *_a, **_k: {p.key: ("padA", 3, None, p)})
    real = LD.landing_regions

    def regions(out, split_units, air_polys, airport_, law_, grid, collar_m, counts, **kw):
        # the conforming pad is held with no predicted datum: give it one,
        # 6 m over the ground, so the foot asks for a run-out
        kw["reg"].held.get("padA", {})["datum_pred"] = 706.0
        return real(out, split_units, air_polys, airport_, law_, grid, collar_m, counts, **kw)
    monkeypatch.setattr(LD, "landing_regions", regions)
    pm, _st = build(airport, Classification(tuple(_cells()), (), {}, ()), law)
    return pm


def _faces(pm):
    def ring(c):
        return [pm.vertices[v].xy for v in pm.ring_vertices(c)]
    return {fid: (str(f.ref), f.role, Polygon(ring(f.ring), [ring(h) for h in f.holes]))
            for fid, f in pm.faces.items()}


#: a road that passes 20 m beside the foot and never meets its lip
BESIDE = LineString([(HALF + 20.0, 300.0), (HALF + 20.0, 470.0)])


@pytest.mark.parametrize("roads", [(), (BESIDE,)])
def test_a_foot_with_no_mapped_road_keeps_its_strip(law, monkeypatch, roads):
    pm = _build(law, monkeypatch, roads)
    refs = {ref for ref, _r, _q in _faces(pm).values()}
    assert any(r.startswith("padA/landing") and not is_collar_ref(r) for r in refs)
    assert any(r.startswith("runout:") for r in refs)


def test_the_mapped_road_that_leaves_the_lip_is_the_run_out(law, monkeypatch):
    pm = _build(law, monkeypatch, (ROAD,))
    faces = _faces(pm)
    refs = {ref for ref, _r, _q in faces.values()}
    landing = {fid for fid, (ref, _r, _q) in faces.items()
               if ref.startswith("padA/landing") and not is_collar_ref(ref)}
    assert landing, "the fixture must mint the landing"
    # (1) no run-out strip and no strip bank at a foot a mapped road leaves
    assert not any(r.startswith("runout:") for r in refs)
    # (2) under the road AHEAD of the lip, through the bank's reach: the lot,
    # never a bank
    ahead = ROAD.buffer(HALF).intersection(box(-HALF, LIP_Y, HALF, LIP_Y + 40.0))
    under = [(ref, role, q.intersection(ahead).area) for ref, role, q in faces.values()
             if q.is_valid and q.intersection(ahead).area > 0.01]
    # (the landing itself reaches the object stage's foot band past the lip)
    assert under and all(role == "parking_lot" or ref == "padA/landing0"
                         for ref, role, _a in under), under
    assert not any(is_collar_ref(ref) for ref, _r, _a in under)
    assert sum(a for *_x, a in under) == pytest.approx(ahead.area, rel=0.02)
    # (3) the lot shares the lip's vertices with the landing
    lot = {fid for fid, (_ref, role, _q) in faces.items() if role == "parking_lot"}
    shared = [v for v, vx in pm.vertices.items()
              if LIP_Y <= vx.xy[1] <= LIP_Y + 2.0 and abs(vx.xy[0]) <= HALF + 0.05
              and set(vx.incident_faces) & landing and set(vx.incident_faces) & lot]
    assert len(shared) >= 2
    # the landing keeps its bank where no road leaves it
    assert any(is_collar_ref(r) and r.startswith("padA/landing") for r in refs)


def test_the_landing_holds_the_road_that_leaves_it(law, monkeypatch):
    """(4) through ``join_pavement`` on that map: the landing is the floor's
    holder of the lot's first vertices past the lip, its level less the road
    grade times the run (lrampsarch G2; probeA, the strip alone dropped, read
    85.2 m there against 101.6 m on the landing)."""
    from auto_patch_v2.pipeline import connected_pavement as CP
    from tests.auto_patch_v2.test_connected_pavement1212 import _join
    from tests.auto_patch_v2.test_one_solve_closing1212 import _ramped
    pm = _build(law, monkeypatch, (ROAD,))
    airport = _dc.replace(_frontage_airport(law, _Dem()), osm_ways=(OsmWay(
        -7, "small", tuple(ROAD.coords), False, {"highway": "service"}),))
    pm, _rep = _ramped(law, airport, pm)
    land = {v for f in pm.faces.values() if str(f.ref) == "padA/landing0"
            for cyc in (f.ring, *f.holes) for v in pm.ring_vertices(cyc)}
    _got, rep, _target = _join(law, airport, pm, dict.fromkeys(land, 706.0))
    grade = float(law.tables.emit.road_contact.ramp_grade)
    past = [(pm.vertices[v].xy[1] - LIP_Y, rep["windows"][v]) for v in rep["windows"]
            if v not in land and abs(pm.vertices[v].xy[0]) <= HALF
            and LIP_Y < pm.vertices[v].xy[1] <= LIP_Y + 20.0]
    assert past, "the lot must carry vertices on the road past the lip"
    for run, w in past:
        assert CP.holder_name(pm, rep, w.lo_at) == "building:padA/landing0"
        assert w.lo == pytest.approx(706.0 - grade * run, abs=grade * 2.0 + 0.05)
