"""THE PAINT ON A GENERATED DECK IN X-PLANE'S OWN LINE ART (#2141 items
1 and 3; owner 2026-11-17: "drape them the same way as the tire overlay
... use X-Plane line types if possible").

X-Plane drapes apt.dat ``120`` lines on the terrain mesh, never on an
object, so the deck redraws each dropped line as strips of its OWN line
page: ``lib/airport/lines/<type>_*.lin`` read from the user's install --
its ``TEXTURE`` (one atlas, ``taxilines``, for every line type), its
``TEX_WIDTH`` and ``SCALE`` (metres across the atlas, along one repeat)
and its ``S_OFFSET`` layers (left / centre / right pixel of each stripe,
layer 0 under layer 1).  A strip spans its layer's pixels across the
line (left of the line's direction of travel at the left pixel) and
repeats the atlas every ``SCALE`` along metres along it: the dashes, the
wear and the black ``_b`` border are X-Plane's, never re-drawn.

The pages are found by the folder of :data:`[deck_gen] line_lib`
(the first line page), each ``<n>_*.lin`` there re-resolved through the
library (an override in the user's install wins) -- whatever texture it
is on: the deck's top is baked into one image (``deck_objects``, #2442), so
a page on another texture than the first is drawn too.  An install that
resolves none leaves the deck on the generated paint (``deck_paint``).
Nothing here names an airport.

Build-time impact: a directory listing and a few small text reads per
object-stage write.

A DECK'S LINES CONTINUE THE GROUND'S (#2442; owner: "the markings
sometimes do not line up with the lines on the ground"). The region cut
(``apt_edit``) splits every apt.dat ``120`` line a deck crosses at the
deck's ring and writes the ground's pieces as runs of straight ``111``
nodes; the deck redraws the piece inside (``Dropped``) from the SAME
points, so its position is the ground's to the coordinate. Its DASHES
are not, unless the deck starts its texture where the ground stops:
X-Plane repeats a line page's art along a run from the run's first node
(``v`` = metres along / the page's ``SCALE`` along; ``MIRROR`` flips
every other repeat), and a run the cut starts at the deck's far end
starts its art there afresh.

So a dropped piece's art is phased by the ground on both sides
(:func:`phase`): it starts where the run ending at its entry left off,
and its repeat is stretched -- never by more than half a repeat over the
deck -- so that it ends on a whole repeat where the run leaving its exit
starts.  A piece with no ground run at an end is free there.
:class:`GroundEnds` finds those runs in the cut block.  Nothing here
names an airport.

Build-time impact of the phase: one parse of the cut airport block per
object-stage write, a linear scan of its lines per dropped piece.
"""
from __future__ import annotations

import math
import os
import typing as _t

from .deck_skin import Resolver, texture_file

__all__ = ["LinePage", "line_pages", "read_page",
           "GroundEnds", "phase"]


class LinePage(_t.NamedTuple):
    """A line page's art: ``texture`` / ``normal`` absolute paths
    (``normal`` ``""`` for none), ``tex_width`` pixels across, ``scale_m``
    ``(across, along)`` metres, ``layers`` the ``(left, centre, right)``
    pixels of each ``S_OFFSET`` in layer order, and the page's material
    rows ``decal_lib`` (verbatim) and ``weather_transparent``;
    ``mirror`` its ``MIRROR`` row (every other repeat along is flipped)."""

    texture: str
    normal: str
    tex_width: float
    scale_m: tuple[float, float]
    layers: tuple[tuple[float, float, float], ...]
    decal_lib: str = ""
    weather_transparent: bool = False
    mirror: bool = False

    def span_m(self, layer: tuple[float, float, float]) -> tuple[float, float]:
        """``(left, right)`` metres of a layer's stripe from the line."""
        k = self.scale_m[0] / self.tex_width
        return ((layer[1] - layer[0]) * k, (layer[2] - layer[1]) * k)


def read_page(path: str) -> "LinePage | None":
    """The :class:`LinePage` of the ``.lin`` file at ``path``, ``None`` when
    it names no texture, width, scale or layer."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            rows = [ln.split() for ln in fh if ln.strip()]
    except OSError:
        return None
    first: dict[str, list[str]] = {}
    layers: list[tuple[int, tuple[float, float, float]]] = []
    for r in rows:
        first.setdefault(r[0], r)
        if r[0] == "S_OFFSET" and len(r) >= 5:
            try:
                layers.append((int(r[1]), (float(r[2]), float(r[3]), float(r[4]))))
            except ValueError:
                continue
    tex, nrm, tw, sc = (first.get(k) for k in ("TEXTURE", "TEXTURE_NORMAL", "TEX_WIDTH", "SCALE"))
    folder = os.path.dirname(path)
    texture = texture_file(folder, tex[1]) if tex and len(tex) >= 2 else None
    if texture is None or not tw or not sc or len(sc) < 3 or not layers:
        return None
    try:
        width, across, along = float(tw[1]), float(sc[1]), float(sc[2])
    except ValueError:
        return None
    if width <= 0 or across <= 0 or along <= 0:
        return None
    normal = texture_file(folder, nrm[-1]) if nrm and len(nrm) >= 2 else None
    dcl = first.get("DECAL_LIB")
    return LinePage(texture, normal or "", width, (across, along),
                    tuple(lay for _k, lay in sorted(layers, key=lambda t: t[0])),
                    dcl[1] if dcl and len(dcl) >= 2 else "", "WEATHER_TRANSPARENT" in first,
                    "MIRROR" in first)


def line_pages(line_lib: str, xplane_root: "str | None", resolve: "Resolver | None"
               ) -> dict[int, LinePage]:
    """``{apt.dat line type: LinePage}`` of the install's line pages
    (module doc); ``{}`` when nothing resolves."""
    if not line_lib or not xplane_root or resolve is None:
        return {}
    try:
        base = resolve(line_lib, xplane_root)
    except (OSError, ValueError):
        return {}
    if not base:
        return {}
    lib_dir, folder = line_lib.rsplit("/", 1)[0], os.path.dirname(base)
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith(".lin"))
    except OSError:
        return {}
    out: dict[int, LinePage] = {}
    for name in names:
        head = name.split("_", 1)[0]
        if not head.isdigit():
            continue
        try:
            path = resolve(f"{lib_dir}/{name}", xplane_root) or os.path.join(folder, name)
        except (OSError, ValueError):
            path = os.path.join(folder, name)
        page = read_page(path)
        if page is not None:
            out[int(head)] = page
    return out


# -- A DECK'S LINES CONTINUE THE GROUND'S (#2442): dash phase --------------
LonLat = tuple[float, float]
#: two cut points are one point within this (degrees; ~1 cm -- the cut
#: writes 8 decimals)
_SAME_DEG = 2e-7


def _metres(pts: _t.Sequence[LonLat]) -> float:
    """The length of the lon/lat polyline ``pts`` in metres (local plane)."""
    if len(pts) < 2:
        return 0.0
    k = math.cos(math.radians(pts[0][1]))
    return sum(math.hypot((b[0] - a[0]) * 111320.0 * k, (b[1] - a[1]) * 110540.0)
               for a, b in zip(pts[:-1], pts[1:], strict=True))


def _same(a: LonLat, b: LonLat) -> bool:
    return abs(a[0] - b[0]) <= _SAME_DEG and abs(a[1] - b[1]) <= _SAME_DEG


class GroundEnds:
    """The ground's ``120`` runs after the cut (``apt_dat.AptLine``s of the
    cut block): which run ends at a deck's entry, which starts at its exit."""

    def __init__(self, lines: _t.Sequence) -> None:
        self._runs = [(tuple(tuple(p) for p in ln.points), int(ln.line_type))
                      for ln in lines if len(ln.points) >= 2 and not ln.closed]

    @classmethod
    def of_block(cls, block: "_t.Sequence[str] | None") -> "GroundEnds":
        """From the cut airport block's lines; none when ``block`` is."""
        if not block:
            return cls(())
        from .apt_dat import parse_airport_block
        return cls(parse_airport_block(list(block)).lines)

    def _pick(self, found: list, line_type: int):
        same = [r for r in found if r[1] == line_type]
        return same[0] if same else (found[0] if len(found) == 1 else None)

    def before_m(self, p: LonLat, line_type: int) -> "float | None":
        """Metres along the ground run ENDING at ``p`` (where its art
        stands at ``p``), ``None`` when none does."""
        run = self._pick([r for r in self._runs if _same(r[0][-1], p)], line_type)
        return _metres(run[0]) if run is not None else None

    def starts_at(self, p: LonLat, line_type: int) -> bool:
        """Does a ground run START at ``p`` (its art from zero there)?"""
        return self._pick([r for r in self._runs if _same(r[0][0], p)], line_type) is not None


def phase(length_m: float, scale_m: float, mirror: bool, before_m: "float | None",
          bound_out: bool) -> tuple[float, float]:
    """``(v0, scale)``: the art's phase at a dropped piece's start (in
    repeats) and its stretched repeat (metres along) so the piece
    ``length_m`` long continues ``before_m`` metres of ground run at its
    entry and lands on a whole repeat (two when ``mirror``) where a run
    starts at its exit (``bound_out``; module doc)."""
    period = 2.0 if mirror else 1.0
    span = length_m / scale_m
    if before_m is None:
        t_in = (-span) % period if bound_out else 0.0
        return t_in, scale_m
    t_in = (before_m / scale_m) % period
    if not bound_out or length_m <= 0.0:
        return t_in, scale_m
    n = round((t_in + span) / period)
    if n * period - t_in <= 1e-6:
        n += 1
    return t_in, length_m / (n * period - t_in)
