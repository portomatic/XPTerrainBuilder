"""THE GROUND OF THE AIRPORTS BESIDE THIS ONE (RULINGS 2026-12-12v, HECA
site 5).

A mouth is admitted anywhere in the airport's 5 km approach corridor
(``planar/structure_approach.FieldRegion``), and a corridor can cross
another airport.  MEASURED: HEAZ's reached HECA's terminal, so HEAZ's patch
dug the mapped tunnel -3949 -- 3.07 km outside HEAZ's boundary, inside
HECA's -- through HECA's level pad: two pits of 7-9 m that HECA's own patch
knew nothing of.  Ground inside another airport's boundary is that
airport's; ``FieldRegion.foreign`` reads it.

The neighbours are the land airports of the offline apt.dat index whose
extent meets this airport's grown by the corridor's length; each is read
from the apt.dat that serves it (``apt_dat.find_apt_dat``).  Closed fields
and heliports hold no ground, nor does a row whose extent is implausible
for its runways (``O4_Airport_Apt_Identity._extent_box``).  The index is
read as it stands: the tile build refreshed it before any airport loads.
"""
from __future__ import annotations

import contextlib
import hashlib
import math

from . import apt_dat as _apt
from .apt_flatten import read_mtime

__all__ = ["neighbour_files", "neighbour_grounds", "neighbour_stamp"]


def neighbour_files(icao: str, xplane_root: str | None, reach_m: float
                    ) -> tuple[tuple[str, str], ...]:
    """``((code, the apt.dat serving it), ...)``: the airports whose extent
    stands within ``reach_m`` of ``icao``'s, by code."""
    import O4_Airport_Apt_Identity as _ident
    import O4_Airport_Index as _index
    import O4_File_Names as _names
    if not xplane_root:
        return ()
    entries = _index.load_index_cached(_names.airport_index_cache())
    mine = next((e for e in entries if e.code.upper() == icao.upper()), None)
    box = None if mine is None else _ident._extent_box(mine)
    if box is None:
        return ()
    x0, y0, x1, y1 = box.bounds
    dy = reach_m / 111320.0
    dx = dy / max(0.05, math.cos(math.radians(mine.lat)))
    out = []
    for e in entries:
        code = e.code.upper()
        if (code == icao.upper() or e.category not in _ident.IDENTITY_CATEGORIES
                or _ident.is_closed(e) or not e.extent):
            continue
        la0, lo0, la1, lo1 = e.extent
        if lo0 > x1 + dx or lo1 < x0 - dx or la0 > y1 + dy or la1 < y0 - dy \
                or _ident._extent_box(e) is None:
            continue
        path = _apt.find_apt_dat(xplane_root, code)
        if path:
            out.append((code, path))
    return tuple(sorted(set(out)))


def neighbour_grounds(icao: str, xplane_root: str | None, to_xy, reach_m: float) -> tuple:
    """``((code, (exterior ring, ...)), ...)``: each neighbour's own ground
    (``object_pack.region_in``: row 130, else its pavement and runways) in
    the caller's ``to_xy`` frame."""
    from .object_pack import region_in
    out = []
    for code, path in neighbour_files(icao, xplane_root, reach_m):
        block = _apt.read_airport_block(path, code)
        try:
            region = region_in(_apt.parse_airport_block(block), to_xy) if block else None
        except Exception:           # an unparsable neighbour claims nothing
            region = None
        rings = tuple(tuple((round(x, 2), round(y, 2)) for x, y in g.exterior.coords)
                      for g in getattr(region, "geoms", [region])
                      if g is not None and g.geom_type == "Polygon")
        if rings:
            out.append((code, rings))
    return tuple(out)


def neighbour_stamp(icao: str, xplane_root: str | None, reach_m: float) -> str:
    """The patch's freshness stamp of what :func:`neighbour_grounds` reads:
    one digest of each neighbour's code, apt.dat and shipped date, ``"none"``
    for none.  Stat only."""
    rows = []
    for code, path in neighbour_files(icao, xplane_root, reach_m):
        with contextlib.suppress(OSError):
            rows.append(f"{code}\n{path}\n{read_mtime(path):.6f}")
    return hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()[:16] if rows else "none"
