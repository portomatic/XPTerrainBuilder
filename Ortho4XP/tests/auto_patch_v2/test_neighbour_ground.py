"""Twins for THE GROUND OF THE AIRPORTS BESIDE THIS ONE (RULINGS
2026-12-12v; ``airport/neighbour_ground``, ``FieldRegion.foreign``): a
tunnel mouth off this airport's cover and inside another's boundary is that
airport's, never dug here (HEAZ's approach corridor over HECA's terminal)."""
from __future__ import annotations

from types import SimpleNamespace as NS

import O4_Airport_Index as INDEX
import O4_File_Names as FNAMES
import pytest
from auto_patch_v2.airport import neighbour_ground as NG
from auto_patch_v2.law import Law
from auto_patch_v2.model.airport import Boundary, OsmWay
from auto_patch_v2.planar.structure_approach import Bore, FieldRegion, mouths
from auto_patch_v2.planar.whole_tunnel import OFF_FIELD
from shapely.geometry import Point, Polygon

ROAD = {"highway": "service"}


def _rect(x0, y0, x1, y1):
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))


OTHER = (("ZZZY", (_rect(1000.0, -500.0, 2000.0, 500.0),)),)


class _Corridor:
    """An approach corridor over everything."""

    def rings(self):
        return [_rect(-9000.0, -9000.0, 9000.0, 9000.0)]


def _region(neighbours=OTHER, boundaries=()):
    return FieldRegion([Polygon(_rect(0.0, -50.0, 200.0, 50.0))], 150.0, _Corridor(), None,
                       NS(neighbours=neighbours, boundaries=boundaries))


def _mouths(region, x0, x1):
    law = Law.for_airport("ZZZZ")
    pts = ((x0, 0.0), (x1, 0.0))
    tun = OsmWay(-1, "small_roads", pts, False, {**ROAD, "tunnel": "yes"})
    osm = [tun, OsmWay(-2, "small_roads", ((x0 - 300.0, 0.0), (x0, 0.0)), False, dict(ROAD)),
           OsmWay(-3, "small_roads", ((x1, 0.0), (x1 + 300.0, 0.0)), False, dict(ROAD))]
    region.airport = None               # no terrain or portal witness asked
    return mouths([Bore([tun], list(pts))], osm, law, 200.0, region)


def test_a_tunnel_on_another_airports_ground_is_never_dug_here():
    region = _region()
    got, dropped = _mouths(region, 1300.0, 1500.0)
    assert got == [] and dropped == []
    assert [state for state, _w, _why in region.unopened.values()] == [OFF_FIELD, OFF_FIELD]
    assert all("ZZZY's ground" in line for line in region.no_portal)
    assert len(_mouths(_region(neighbours=()), 1300.0, 1500.0)[0]) == 2     # as before


def test_the_mouth_on_this_side_stays():
    got, _d = _mouths(_region(), 600.0, 1200.0)
    assert [m.xy for m in got] == [(600.0, 0.0)]


def test_this_airports_cover_and_boundary_keep_their_mouths():
    assert _region().foreign(Point(1500.0, 0.0)) == "ZZZY"
    assert _region(neighbours=(("ZZZY", (_rect(100.0, -9.0, 400.0, 9.0),)),)
                   ).foreign(Point(300.0, 0.0)) is None             # within the standoff
    own = (Boundary("own", _rect(0.0, -600.0, 1600.0, 600.0), ()),)
    assert _region(boundaries=own).foreign(Point(1500.0, 0.0)) is None
    assert _region(boundaries=own).foreign(Point(1700.0, 0.0)) == "ZZZY"


def _entry(code, lon, name="Field", category="icao_airport"):
    return NS(code=code, name=name, category=category, lat=0.5, lon=lon, runway_m=2000,
              extent=(0.49, lon - 0.005, 0.51, lon + 0.005))


@pytest.fixture
def install(tmp_path, monkeypatch):
    """Four fields on the equator, 0.02 deg apart and one far away."""
    rows = [_entry("ZZZZ", 10.0), _entry("ZZZY", 10.02), _entry("ZZZX", 10.02, name="[X] Old"),
            _entry("ZZZW", 10.02, category="heliport"), _entry("ZZZV", 11.0)]
    apt = tmp_path / "Earth nav data" / "apt.dat"
    apt.parent.mkdir()
    apt.write_text("x", encoding="utf-8", newline="\n")
    monkeypatch.setattr(FNAMES, "airport_index_cache", lambda: "index")
    monkeypatch.setattr(INDEX, "load_index_cached", lambda _f: rows)
    monkeypatch.setattr(NG._apt, "find_apt_dat", lambda _x, _c: str(apt))
    return apt


def test_the_neighbours_are_the_open_fields_within_the_corridors_reach(install):
    assert NG.neighbour_files("ZZZZ", "/xp", 5000.0) == (("ZZZY", str(install)),)
    assert NG.neighbour_files("ZZZZ", "/xp", 100.0) == ()
    assert NG.neighbour_files("ZZZZ", None, 5000.0) == ()


def test_the_stamp_moves_with_a_neighbours_apt_dat(install):
    import os
    before = NG.neighbour_stamp("ZZZZ", "/xp", 5000.0)
    os.utime(install, (1.0, 1.0))
    assert before != NG.neighbour_stamp("ZZZZ", "/xp", 5000.0) != "none"
    assert NG.neighbour_stamp("ZZZV", "/xp", 5000.0) == "none"


def test_the_stamp_is_compared():
    from auto_patch import provenance
    assert "o4_neighbours" in provenance.FRESHNESS_COMPARED_KEYS
