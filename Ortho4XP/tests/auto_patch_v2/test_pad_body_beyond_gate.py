"""A PACK PIECE OUTSIDE THE AIRPORT IS ITS GROUP'S BODY, NEVER A DOOR PIECE
(owner RULINGS 2026-12-15c with 15b's order of operations; lane lonepad2).

Every group in the pack gets its pads regardless of the airport boundary,
and the airside is solved first and HELD: only the airport's own part of a
pack piece is a root (what stage 1 solves with the airside); the rest is
named with the outline additions (stage 2's ground, kept off the airside),
so ``evidence.outline_refs`` names it and stage 1's ``base_pads`` never
holds it.  The body is what a BUILDING group's outline holds of the piece
(a cluster piece also carries the tunnels it welded, no group's pad).  A
fallback footprint (no pack cluster holds it) keeps the gate."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

from shapely.geometry import Polygon, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from auto_patch_v2.classify import evidence as E  # noqa: E402
from auto_patch_v2.classify import pad_gate_clip as G  # noqa: E402


class _Routes:
    def __init__(self, _airport):
        pass

    def read(self, _p):
        return None, 0.0


def _mint(monkeypatch, cluster_pads, additions=(), buildings=(), held=box(-1e4, -1e4, 1e4, 1e4)):
    """``_pads`` over a stub airport whose clusters mint ``cluster_pads``
    (and ``additions``), the building groups' outlines ``held``; the gate
    is box(0, 0, 100, 100)."""
    def fake(_ap, _law, _air, _slope, adds):
        adds.extend(additions)
        return list(cluster_pads)
    monkeypatch.setattr(E, "_cluster_pads", fake)
    monkeypatch.setattr(E, "_agp_followed", lambda *_a: {})
    monkeypatch.setattr(E, "RouteWitness", _Routes)
    monkeypatch.setattr(G, "building_outlines", lambda _ap: held)
    ap = SimpleNamespace(buildings=list(buildings), entrance_shade=None, stack_shade=None,
                         group_records=(), dsf_objects=())
    rules = SimpleNamespace(buildings=SimpleNamespace(sources=("dsf:",), pad_gate_near_m=0.0))
    pads, _dropped, _sk = E._pads(ap, rules, 10.0, box(0, 0, 100, 100), Polygon(),
                                  Polygon(), law=None)
    return pads, E.outline_refs(pads)


def test_a_pack_piece_wholly_outside_the_airport_is_a_body_piece(monkeypatch):
    out = box(300, 0, 400, 100)
    pads, adds = _mint(monkeypatch, [box(10, 10, 50, 50), out])
    roots = [q for r, q in pads if r not in adds]
    body = [q for r, q in pads if r in adds]
    assert len(roots) == 1 and roots[0].equals(box(10, 10, 50, 50))
    assert len(body) == 1 and body[0].equals(out)


def test_a_straddling_piece_keeps_no_door_part_outside_the_airport(monkeypatch):
    """The gate's own verdict on the airport part is unchanged (a 15 % share
    fails the area gate and ``airport_part`` is disarmed without a law): the
    whole piece is body, none of it a root."""
    piece = box(85, 10, 185, 60)            # 15 % inside the gate
    pads, adds = _mint(monkeypatch, [piece])
    assert not [r for r, _q in pads if r not in adds]
    assert abs(unary_union([q for _r, q in pads]).area - piece.area) < 1e-6


def test_the_roots_are_the_gated_roots(monkeypatch):
    """Stage 1's pad set (the roots) is the gate's alone, as before 15c."""
    inside, outside = box(10, 10, 50, 50), box(300, 0, 400, 100)
    pads, adds = _mint(monkeypatch, [inside, outside], additions=[box(500, 0, 600, 50)])
    assert [q.bounds for r, q in pads if r not in adds] == [inside.bounds]
    assert len(adds) == 2


def test_only_a_building_groups_outline_is_body(monkeypatch):
    """A pack piece's run no building outline holds (a tunnel the cluster
    welded) is no pad; with no outline drawn the gate stands alone."""
    piece = box(300, 0, 500, 100)
    pads, adds = _mint(monkeypatch, [piece], held=box(300, 0, 350, 100))
    assert len(pads) == 1 and pads[0][1].equals(box(300, 0, 350, 100))
    assert _mint(monkeypatch, [piece], held=None)[0] == []


def test_beyond_is_the_piece_less_its_door_part():
    piece, every = box(0, 0, 100, 10), box(-1, -1, 101, 11)
    got = G.body_beyond(piece, [box(0, 0, 40, 10)], every, 50.0)
    assert len(got) == 1 and abs(got[0].area - 600.0) < 1e-6
    assert G.body_beyond(piece, [], every, 50.0)[0].equals(piece)
    assert G.body_beyond(piece, [box(0, 0, 98, 10)], every, 50.0) == []


def test_a_groups_pieces_are_one_pad_to_the_cluster_census(monkeypatch):
    """15b (1): the door piece and the body cut from one cluster piece are
    the group's ONE pad -- ``pad_cluster_mismatch`` reads the stamp; two
    groups' pads under one cluster are still a row."""
    from auto_patch_v2.constraints import cluster_pad as CP
    polys = [(1, "building1", None, box(0, 0, 10, 10)), (2, "building9", None, box(10, 0, 20, 10))]
    monkeypatch.setattr(CP, "_pad_polys", lambda _pm, _law: polys)
    monkeypatch.setattr(CP, "_face_map", lambda *_a: ({"unit:0#1": [1, 2]}, {}, 0))
    law = SimpleNamespace(tables=SimpleNamespace(structures=SimpleNamespace(
        placement=SimpleNamespace(cluster_pad_min_m2=0.0))))
    one = SimpleNamespace(pad_groups={"building1": 7, "building9": 7})
    assert CP.pad_cluster_mismatch(one, law, None) == []
    two = SimpleNamespace(pad_groups={"building1": 7, "building9": 8})
    assert [r["kind"] for r in CP.pad_cluster_mismatch(two, law, None)] == ["cluster_spans_pads"]
    assert len(CP.pad_cluster_mismatch(SimpleNamespace(), law, None)) == 1
