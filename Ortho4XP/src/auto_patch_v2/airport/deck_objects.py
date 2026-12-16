"""ONE GENERATED DECK'S OBJECTS (spec 2123 A2; #2132, #2141, #2442): the
deck's TOP and its BODY, as OBJ8 texts at the deck's one anchor.

``generated_pack.recipe`` hands each published deck record here.  The
deck's FRAME runs its carried route along ``-z`` (the route's own chord
across the ring, so X-Plane's slabs, the tire marks and the directional
lights all run along the taxiway, #2141 (1)); then:

* the TOP (``deck_obj8.top_obj8_text``): every up-facing face -- the
  slab's top (the hard deck) and the kerbs' tops -- in ONE texture, the
  deck's paint baked top down in its plan frame (:func:`_bake_top` on
  ``deck_texture``'s canvas, #2442, as msfs2xp's decal decks): X-Plane's page for the
  pavement it carries (``deck_pavement``, ``deck_skin``), the pack
  author's pages at both ends (``deck_author_art``), every dropped apt.dat
  line, the route's centreline and the author's lines in X-Plane's own
  line art phased by the ground beside the deck (``deck_line_art``,
  phased by the ground), the expansion joints and the runway's marks
  (``deck_runway_marks``) -- and the named lights (``deck_paint``);
* the BODY (``deck_obj8.deck_obj8_text`` ``with_top=False``): the slab's
  sides and underside, the edge beam, beams, kerbs' sides and piers
  (``deck_structure``; two LODs), in the pavement page.

The top's footprint IS the ring the apt.dat lost (``apt_flatten``), so no
line beside the deck is covered and none on it is left out (lines run to
the ring's edge).  Where the install resolves nothing, the generated
atlas (``deck_texture``) and the stripes of ``deck_paint``.  Nothing here
names an airport.

Build-time impact: the object stage only -- shapely on a handful of
rings and one baked texture per deck (``deck_texture``'s canvas).

WHAT THE TOP SHOWS, IN DRAW ORDER (:func:`_bake_top`):

1. the SLAB: X-Plane's page for the pavement the deck carries
   (``deck_skin.PageArt``), repeated in plan exactly as the slab's own UVs
   repeated it (``u`` from the route's centreline, ``v`` along it) -- else
   the generated atlas's concrete (``deck_texture``);
2. the pack AUTHOR'S PAGES at both ends (``deck_author_art``, #2183 (2)),
   in X-Plane's draw order, each over the whole top at its ``SCALE``;
   then the slab page's own ``DECAL_LIB`` (``deck_skin.PageArt.decals``: the
   low-frequency dirt X-Plane lays over that pavement beside the deck,
   owner 2026-12-16T14:42Z), anchored as the slab is;
3. the PAINT: the expansion joints, each dropped apt.dat ``120`` line and
   the route's centreline (``deck_route_paint``) and the author's
   painted lines, in X-Plane's own line art (``deck_line_art``, any
   texture) -- every line's layer 0 (a ``_b`` line's black border) before
   any layer 1, so a border never crosses another line's colour -- phased
   by the ground beside the deck (``deck_line_art.phase``); where the install
   has no line art, ``deck_paint``'s stripes;
4. the RUNWAY MARKS of a deck over a runway (``deck_runway_marks``).

Grime and wear are X-Plane's and the author's: the slab page's albedo
and its ``DECAL_LIB`` dirt, the author's tire-mark pages at both ends,
the line art's own wear.  X-Plane lays no tire marks of its own on an
apt.dat taxiway (its ``rubber`` page is the runway's), so the deck adds
none the ground beside it lacks.  Nothing here names an airport.
"""
from __future__ import annotations

import math
import os
import typing as _t

from shapely.geometry import LineString, MultiPoint, Point, Polygon
from shapely.ops import transform

from . import deck_paint as _paint
from . import deck_texture as _tex
from .deck_line_art import LinePage, phase
from .deck_obj8 import (
    DeckFrame,
    DeckLight,
    DeckSkin,
    DeckStrip,
    decal_tris,
    deck_obj8_text,
    strip_tris,
    top_obj8_text,
)
from .deck_structure import Part

__all__ = ["install_art", "deck_objects", "ring_polygon", "Authored"]

GENERATED_DIR = "objects/o4_generated"
TEXTURE = "o4_deck_concrete.png"


#: apt.dat ``120`` taxiway CENTRELINE types (plain, ``_b``, wide) and lights
_CENTRE_TYPES = frozenset((1, 51, 10, 60))
_CENTRE_LIGHTS = frozenset((101, 107))

def ring_polygon(ring) -> Polygon:
    """A record's ``[[lon, lat], ...]`` ring as a valid polygon."""
    p = Polygon([tuple(q) for q in ring])
    return p if p.is_valid else p.buffer(0.0)


def _mean(pts) -> tuple[float, float]:
    """The centroid of the points ``pts`` (an end line's stations)."""
    c = MultiPoint([tuple(p) for p in pts]).centroid
    return (c.x, c.y)


def _chord(lines: _t.Sequence[_t.Sequence], R0: Polygon) -> "tuple[float, float] | None":
    """The direction of the longest piece of ``lines`` inside ``R0``,
    first point to last."""
    pieces = []
    for pts in lines:
        if len(pts) >= 2:
            g = LineString(pts).intersection(R0)
            pieces += [q for q in getattr(g, "geoms", [g])
                       if q.geom_type == "LineString" and q.length > 1.0]
    if not pieces:
        return None
    c = list(max(pieces, key=lambda q: q.length).coords)
    return (c[-1][0] - c[0][0], c[-1][1] - c[0][1])


def _deck_frame(rec: _t.Mapping, dropped=()) -> DeckFrame:
    """The placement frame: anchored at the ring's centroid, heading along
    the taxiway it carries -- the deck's own axis, else the carried route's
    chord (RULINGS 2026-11-19s (8) (b): the axis is the taxi route's
    direction at the crossing), else the longest dropped CENTRELINE across
    the ring (``dropped``: the deck's dropped apt.dat lines), else end A's
    centroid to end B's -- signed end A to end B, so the taxiway runs along
    ``-z`` (#2141 (1): X-Plane's slabs and the tire marks then run along
    it).  KBNA 1.0.566 ``o4gen_c944399b``: with no axis, a centreline
    crossing its end (a junction there) turned it 90 deg."""
    c = ring_polygon(rec["ring"]).centroid
    f0 = DeckFrame(c.x, c.y, 0.0)
    (ax, az), (bx, bz) = (f0.to_local(*_mean(rec["seats_a"])),
                          f0.to_local(*_mean(rec["seats_b"])))
    R0 = transform(lambda x, y, _z=None: f0.to_local(x, y), ring_polygon(rec["ring"]))
    centre = [[f0.to_local(lo, la) for lo, la in d.points] for d in dropped
              if int(d.line or 0) in _CENTRE_TYPES or int(d.light or 0) in _CENTRE_LIGHTS]
    route = [[f0.to_local(lo, la) for lo, la in rec.get("route") or ()]]
    axis = [f0.to_local(lo, la) for lo, la in rec.get("axis") or ()]
    # RULINGS 2026-11-19s (4) (b): the deck's own axis (its sides, along the
    # taxiway it carries) first -- a dropped line crossing the deck turned
    # KBNA's frame and its lip ran round every edge
    d = ((axis[1][0] - axis[0][0], axis[1][1] - axis[0][1]) if len(axis) == 2 else None) \
        or _chord(route, R0) or _chord(centre, R0)
    if d is not None and d[0] * (bx - ax) + d[1] * (bz - az) < 0.0:
        d = (-d[0], -d[1])
    dx, dz = d if d is not None else (bx - ax, bz - az)
    hdg = math.degrees(math.atan2(dx, -dz)) % 360.0
    return DeckFrame(c.x, c.y, hdg)


def _top_fn(rec: _t.Mapping, frame: DeckFrame):
    """``top_y(x, z)``: the deck's top in the object frame, plus
    ``top_lift_m`` over the deck's zero: the published SURFACE (RULINGS
    2026-11-19s (1): the pavement stage 1 solved over the ring, a Coons
    patch exact on every edge, ``geom/coons_patch``), else one plane --
    level across the A->B line, ``top_a`` at end A rising to ``top_b``."""
    sf = rec.get("surface")
    if sf:
        from ..geom.coons_patch import CoonsPatch
        o = frame.to_local(*sf["o"])
        ou, ow = frame.to_local(*sf["ou"]), frame.to_local(*sf["ow"])
        patch = CoonsPatch(o, (ou[0] - o[0], ou[1] - o[1]), (ow[0] - o[0], ow[1] - o[1]),
                           *(tuple((float(q), float(zz)) for q, zz in sf[k])
                             for k in ("a", "b", "s0", "s1")))
        zero, lift_s = float(rec["zero_m"]), float(rec.get("top_lift_m", 0.02))
        return lambda x, z: patch.z(x, z) - zero + lift_s
    a = frame.to_local(*_mean(rec["seats_a"]))
    b = frame.to_local(*_mean(rec["seats_b"]))
    dx, dz = b[0] - a[0], b[1] - a[1]
    n2 = dx * dx + dz * dz or 1.0
    ta, tb, lift = float(rec["top_a"]), float(rec["top_b"]), float(rec.get("top_lift_m", 0.02))

    def top_y(x: float, z: float) -> float:
        t = ((x - a[0]) * dx + (z - a[1]) * dz) / n2
        return ta + t * (tb - ta) + lift
    return top_y


class _Art(_t.NamedTuple):
    """What the install draws decks with: ``slab(page) -> PageArt | None``
    (cached), the ``lines`` pages by apt.dat type, ``links`` (pack path ->
    install file) filled as art is linked, ``marks(page) -> marking atlas
    | None`` (cached: a runway page's marking art), ``files`` (pack path
    -> bytes) filled with each deck's baked top, and ``tex`` the decoded
    textures (``deck_texture.Textures``, read once per write)."""

    slab: _t.Callable[[str], _t.Any]
    lines: dict
    links: dict
    marks: _t.Callable[[str], _t.Any]
    files: dict
    tex: _t.Any = None


def install_art(g, root: "str | None", resolve) -> _Art:
    """The install's art for decks (``deck_skin``, ``deck_line_art``);
    nothing resolves when ``root`` is falsy."""
    from . import deck_line_art as _lines
    from . import deck_runway_marks as _marks
    from . import deck_skin as _skin
    resolve = _skin.laminar_first(resolve) if root else resolve
    cache: dict = {}
    mcache: dict = {}

    def slab(page: str):
        if page not in cache:
            cache[page] = _skin.page_art(page, root, resolve) if root else None
        return cache[page]

    def marks(page: str):
        if page not in mcache:
            try:
                pol = resolve(page, root) if root and resolve is not None else None
            except (OSError, ValueError):
                pol = None
            mcache[page] = _marks.read_atlas(pol)
        return mcache[page]
    return _Art(slab, _lines.line_pages(str(g.line_lib), root, resolve) if root else {}, {},
                marks, {}, _tex.Textures())


def _link(art: _Art, path: str) -> str:
    """The pack name of an install file, recorded in ``art.links``."""
    from .deck_skin import link_name
    if not path:
        return ""
    name = link_name(path)
    art.links[f"{GENERATED_DIR}/{name}"] = path
    return name


def _pieces(dropped, R: Polygon, frame: DeckFrame, ground=None) -> list[_LinePiece]:
    """The dropped apt.dat ``120`` pieces on the deck, in its frame, to
    its very edge, each with what phases its art (``deck_line_art.phase``):
    the ground run ending at its entry and the one starting at its exit
    (``ground``: ``GroundEnds``; ``None`` -- the art from zero)."""
    out = []
    for d in dropped:
        full = LineString([frame.to_local(lo, la) for lo, la in d.points])
        if full.length < 0.2:
            continue
        before = ground.before_m(tuple(d.points[0]), int(d.line or 0)) if ground else None
        bound = bool(ground and ground.starts_at(tuple(d.points[-1]), int(d.line or 0)))
        g = full.intersection(R)
        for piece in getattr(g, "geoms", [g]):
            if not piece.is_empty and piece.geom_type == "LineString" and piece.length >= 0.2:
                s0 = full.project(Point(piece.coords[0]))
                out.append(_LinePiece(piece, int(d.line or 0), s0, full.length, before, bound))
    return out


def _lights(dropped, R: Polygon, frame: DeckFrame, step: float) -> list[DeckLight]:
    """The named lights of the dropped pieces' light codes, every ``step``."""
    out = []
    for d in dropped:
        names = _paint.light_names(int(d.light)) if d.light else ()
        if not names:
            continue
        g = LineString([frame.to_local(lo, la) for lo, la in d.points]).intersection(R)
        for p in getattr(g, "geoms", [g]):
            if p.is_empty or p.geom_type != "LineString" or p.length < 0.2:
                continue
            s = step / 2.0
            while s < p.length:
                q = p.interpolate(s)
                out += [DeckLight(n, q.x, q.y) for n in names]
                s += step
    return out


def _joints(R: Polygon, ends, g) -> list[tuple[tuple[float, float], ...]]:
    """The expansion joints: each end edge, ``joint_inset_m`` inside the ring."""
    from .deck_structure import end_edges
    out = []
    for a, b in end_edges(R, ends, float(g.end_tol_m), float(g.end_angle_deg)):
        edge = LineString([a, b])
        for side in ("left", "right"):
            ln = edge.parallel_offset(float(g.joint_inset_m), side)
            if not ln.is_empty and R.contains(ln.interpolate(0.5, normalized=True)):
                ln = ln.intersection(R.buffer(-0.05))
                out += [tuple(q.coords) for q in getattr(ln, "geoms", [ln])
                        if q.geom_type == "LineString" and q.length > 0.2]
                break
    return out


class Authored(_t.NamedTuple):
    """The pack author's art a deck carries (``deck_author_art``):
    ``films`` the pages on the taxiway at both ends (``deck_skin.PageArt``,
    draw order), ``lines`` ``(LinePage, lon/lat points)`` the author's
    painted lines inside the ring."""

    films: tuple = ()
    lines: tuple = ()


def _author_lines(lines, R: Polygon, frame: DeckFrame) -> list[_LinePiece]:
    """The author's painted lines on the deck, each in its own page
    (#2183 (3)); their art from zero at the piece's start."""
    out = []
    for page, pts in lines:
        g = LineString([frame.to_local(lo, la) for lo, la in pts]).intersection(R)
        out += [_LinePiece(q, 0, page=page) for q in getattr(g, "geoms", [g])
                if not q.is_empty and q.geom_type == "LineString" and q.length >= 0.2]
    return out


def _structure(R: Polygon, rec: _t.Mapping, frame: DeckFrame, ends, g) -> "list[Part]":
    from .deck_structure import Road, structure_parts
    roads = [Road(tuple(frame.to_local(lo, la) for lo, la in r["line"]), float(r["half_m"]))
             for r in rec.get("roads") or () if len(r.get("line") or ()) >= 2]
    floor = rec.get("floor_m")
    floor_y = (min(float(rec["top_a"]), float(rec["top_b"])) - float(floor)
               if floor is not None else None)
    if rec.get("ground_m") is not None and rec.get("zero_m") is not None:
        # every pier reaches the deepest solved ground under the deck, the
        # rest buried (owner 2026-11-20T14:50Z; lane lcross20): a floor read
        # off the planar estimate left them floating over a lidar trench
        low = float(rec["ground_m"]) - float(rec["zero_m"])
        floor_y = low if floor_y is None else min(floor_y, low)
    return structure_parts(R, ends, g, roads=roads, floor_y=floor_y)


def _slab_page(rec: _t.Mapping, art: _Art, g, surface_code):
    """X-Plane's page for the carried pavement's surface (``deck_pavement``),
    else ``[deck_gen] concrete_pol``; ``None`` when the install resolves
    neither."""
    from .deck_pavement import surface_page
    page = surface_page(surface_code, str(rec.get("family") or "")) \
        if surface_code is not None else None
    return (art.slab(page) if page else None) or art.slab(str(g.concrete_pol))


def _body_skin(pa, art: _Art, origin_x: float) -> "DeckSkin | None":
    """The body's skin: the slab page's own art, linked (``deck_skin``)."""
    if pa is None:
        return None
    return DeckSkin(_link(art, pa.albedo), pa.scale_m, _link(art, pa.normal),
                    _link(art, pa.weather), "", pa.surface or "concrete", origin_x)


def _marks(runway, R: Polygon, frame: DeckFrame, art: _Art, stats: dict):
    """``(decals, atlas pixels)`` of the runway marks that fall on the deck
    (``deck_runway_marks``); ``([], None)`` when none falls or the install
    has no art."""
    from . import deck_runway_marks as _rm
    from .deck_pavement import surface_page
    if runway is None:
        return [], None
    page = surface_page(int(runway.surface), "runway")
    atlas = art.marks(page) if page else None
    if atlas is None:
        return [], None
    (_d0, la0, lo0, disp0, _o0), (_d1, la1, lo1, disp1, _o1) = runway.ends
    e0, e1 = frame.to_local(lo0, la0), frame.to_local(lo1, la1)
    length = math.hypot(e1[0] - e0[0], e1[1] - e0[1])
    marks = _rm.runway_marks(float(runway.width_m), length, (float(disp0), float(disp1)),
                             tuple(int(c) for c in runway.markings))
    decals = _rm.deck_decals(marks, e0, e1, R)
    stats["runway_marks"] = len(decals)
    return decals, atlas.rgba


def deck_objects(rec: _t.Mapping, dropped, art: _Art, g, *, surface_code: "int | None" = None,
                 runway=None, authored: "Authored | None" = None, ground=None
                 ) -> tuple[list[tuple[str, str]], dict]:
    """``([(pack path, OBJ8 text)], stats)`` of one deck (module doc):
    ``dropped`` its dropped apt.dat lines (``apt_flatten``), ``art`` the
    install's (:func:`install_art`; the baked top lands in ``art.files``),
    ``g`` the ``[deck_gen]`` law, ``surface_code`` the apt.dat surface it
    carries, ``runway`` the row-100 runway under it
    (``apt_dat.AptRunway``) or ``None``, ``authored`` the pack author's
    art on it (:class:`Authored`), ``ground`` the ground's runs after the
    cut (``deck_line_art.GroundEnds``) or ``None``."""
    import time

    from .deck_obj8 import surface_of
    frame = _deck_frame(rec, dropped)
    R = transform(lambda x, y, _z=None: frame.to_local(x, y), ring_polygon(rec["ring"]))
    # the slab and every marking on it read ONE drawn top (lane lcross20)
    top_y = surface_of(R, _top_fn(rec, frame))
    rel = str(rec["resource"])
    thick, lod = float(rec.get("thickness_m", 1.0)), (0.0, float(g.lod_m))
    comments = [f"{rec['object_id']} spec 2123 A2: zero {float(rec['zero_m']):.3f} m heading "
                f"{frame.heading_deg:.3f}"]
    route = [frame.to_local(lo, la) for lo, la in rec.get("route") or ()]
    route_in = LineString(route).intersection(R) if len(route) >= 2 else None
    route_xy = list(getattr(route_in, "coords", ())) if route_in is not None and \
        route_in.geom_type == "LineString" else []
    ends = [[frame.to_local(lo, la) for lo, la in rec[k]] for k in ("seats_a", "seats_b")]
    stats: dict = {"frame": frame, "top_y": top_y}
    lights = _lights(dropped, R, frame, float(g.light_spacing_m))
    stats["lights"] = len(lights)
    parts = _structure(R, rec, frame, ends, g)
    stats["parts"] = len(parts)
    stats["piers"] = sum(1 for p in parts if p.name == "column")
    pa = _slab_page(rec, art, g, surface_code)
    xs = [p[0] for p in route_xy] or [R.centroid.x]
    origin_x = sum(xs) / len(xs)
    skin = _body_skin(pa, art, origin_x)
    if pa is not None:
        stats["slab"] = os.path.basename(pa.albedo)
    authored = authored or Authored()
    films = [p for p in authored.films if p is not None]
    stats["films"] = [os.path.basename(p.albedo) for p in films]
    decals, atlas = _marks(runway, R, frame, art, stats)
    t0 = time.perf_counter()
    pieces = _pieces(dropped, R, frame, ground)
    canvas, bst = _bake_top(R, slab=pa, origin_x=origin_x, films=films,
                           lines=pieces + _author_lines(authored.lines, R, frame),
                           joints=_joints(R, ends, g), joint_m=float(g.joint_m),
                           line_pages=art.lines, marks=decals, mark_atlas=atlas,
                           tex=art.tex if art.tex is not None else _tex.Textures())
    name = os.path.basename(rel)[:-4] + "_top.png"
    art.files[f"{GENERATED_DIR}/{name}"] = canvas.png()
    stats.update(bst)
    stats["bake_s"] = round(time.perf_counter() - t0, 3)
    stats["canvas"] = canvas
    near = float(g.near_lod_m)
    kerbs = [p for p in parts if p.name == "kerb"]
    surface = (pa.surface if pa is not None and pa.surface else "concrete")
    out = [(rel, top_obj8_text(R, top_y, texture=name, uv=canvas.uv, kerbs=kerbs, lights=lights,
                               surface=surface, material=["GLOBAL_specular 1"], lod_m=lod,
                               near_lod_m=near, comments=comments)),
           (rel[:-4] + "_body.obj",
            deck_obj8_text(R, top_y, thickness_m=thick, texture=TEXTURE, lod_m=lod,
                           comments=comments, skin=skin, parts=parts, near_lod_m=near,
                           with_top=False))]
    return out, stats


# -- WHAT THE TOP SHOWS, IN DRAW ORDER (#2442) -----------------------------
class _LinePiece(_t.NamedTuple):
    """A line to paint on the deck: ``line`` in the deck frame (a piece
    of the dropped line inside the ring), its apt.dat ``line_type``, and
    its phase inputs (``deck_line_art.phase``): ``s0`` metres from the
    dropped line's start to this piece's, ``length_m`` the dropped line's
    length, ``before_m`` the ground run ending at its entry (``None``:
    none) and ``bound_out`` (a ground run starts at its exit).  ``page``
    a line page of its own (an author's line), else the install's page
    for ``line_type``."""

    line: LineString
    line_type: int
    s0: float = 0.0
    length_m: float = 0.0
    before_m: "float | None" = None
    bound_out: bool = False
    page: LinePage | None = None


def _phased(p: _LinePiece, scale_m: float, mirror: bool) -> tuple[float, float]:
    """``(v0, scale)`` of piece ``p`` for art repeating every ``scale_m``."""
    t0, sc = phase(p.length_m or p.line.length, scale_m, mirror, p.before_m, p.bound_out)
    return t0 + p.s0 / sc, sc


def _art_strips(p: _LinePiece, page: LinePage) -> list[tuple[int, str, DeckStrip]]:
    """``(layer, texture, strip)`` of each layer of ``page`` along ``p``."""
    v0, sc = _phased(p, page.scale_m[1], page.mirror)
    out = []
    for k, lay in enumerate(page.layers):
        left, right = page.span_m(lay)
        out.append((k, page.texture,
                    DeckStrip(tuple(p.line.coords), left, right,
                              (lay[0] / page.tex_width, lay[2] / page.tex_width),
                              sc, page.mirror, v0)))
    return out


def _stripe_strips(p: _LinePiece, tex: _tex.Textures) -> list[tuple[int, str, DeckStrip]]:
    """The fallback (no line art): ``deck_paint``'s stripes along ``p``."""
    out = []
    for k, (off, w, colour, dash) in enumerate(_paint.stripes_of(p.line_type)):
        key = f"stripe:{colour}:{dash}"
        px, period = _paint.stripe_pixels(colour, dash)
        tex.put(key, px)
        v0, sc = _phased(p, period, False)
        out.append((0 if colour == "black" else 1 + k, key,
                    DeckStrip(tuple(p.line.coords), off + w / 2.0, w / 2.0 - off,
                              (0.5, 0.5), sc, False, v0)))
    return out


def _slab(cv: _tex.Canvas, slab, origin_x: float, tex: _tex.Textures, box) -> None:
    """Layer 1 (module doc)."""
    if slab is not None and cv.tile(tex.get(slab.albedo),
                                    lambda X, Z: (X - origin_x) / slab.scale_m[0],
                                    lambda X, Z: -Z / slab.scale_m[1]):
        return
    from .deck_texture import CONCRETE_UV
    from .deck_texture import SIZE as _S
    atlas = tex.get("generated:concrete")
    if atlas is None:
        import io

        import numpy as np
        from PIL import Image

        from .deck_texture import deck_texture_png
        with Image.open(io.BytesIO(deck_texture_png())) as im:
            full = np.asarray(im.convert("RGBA"))
        u0, v0, u1, v1 = CONCRETE_UV
        atlas = full[round((1 - v1) * _S):round((1 - v0) * _S), round(u0 * _S):round(u1 * _S)]
        tex.put("generated:concrete", atlas)
    x0, z0, x1, z1 = box
    cv.tile(atlas, lambda X, Z: (X - x0) / max(x1 - x0, 1e-9),
            lambda X, Z: (Z - z0) / max(z1 - z0, 1e-9))


def _dirt(cv: _tex.Canvas, slab, origin_x: float, tex: _tex.Textures) -> int:
    """Layer 2b (module doc): the slab page's own ``DECAL_LIB`` -- the
    dirt X-Plane lays over the same pavement beside the deck -- anchored
    as the slab is; a decal finer than two canvas pixels (the close-up
    grain, ~3 mm a texel) is X-Plane's to draw up close and is left out.
    The count drawn."""
    n = 0
    for d in getattr(slab, "decals", ()) or ():
        px = tex.get(d.texture)
        texel = d.repeat_m[0] / px.shape[1] if px is not None else 0.0
        if px is None or texel < 2.0 * cv.res:
            continue
        n += cv.decal(px, lambda X, Z, _w=d.repeat_m[0]: (X - origin_x) / _w,
                      lambda X, Z, _h=d.repeat_m[1]: -Z / _h, d.strength,
                      max(1, int(texel / (4.0 * cv.res))))
    return n


def _bake_top(R: Polygon, *, slab, origin_x: float, films: _t.Sequence = (),
             lines: _t.Sequence[_LinePiece] = (), joints: _t.Sequence = (), joint_m: float = 0.08,
             line_pages: "dict[int, LinePage] | None" = None, marks: _t.Sequence = (),
             mark_atlas=None,
             tex: "_tex.Textures | None" = None) -> tuple[_tex.Canvas, dict]:
    """The deck top ``R`` (deck frame) baked (module doc): ``slab`` its
    ``PageArt`` (``None``: the atlas), ``origin_x`` the slab's ``u = 0``,
    ``films`` the author's pages, ``lines`` the :class:`_LinePiece`\\ s,
    ``joints`` the expansion joints (polylines) ``joint_m`` wide,
    ``line_pages`` the install's line art by type (``{}``: the fallback
    stripes), ``marks`` the runway marks (``DeckDecal``) on ``mark_atlas``
    (``deck_runway_marks``).  Returns ``(canvas, stats)``."""
    tex = tex or _tex.Textures()
    box = R.bounds
    texel = None
    if slab is not None and (px := tex.get(slab.albedo)) is not None:
        texel = slab.scale_m[0] / px.shape[1]
    cv = _tex.Canvas(box, _tex.resolution(texel, max(box[2] - box[0], box[3] - box[1])))
    stats = {"lines": 0, "unpainted": 0}
    _slab(cv, slab, origin_x, tex, box)
    for page in films:                                           # layer 2
        cv.tile(tex.get(page.albedo), lambda X, Z, _w=page.scale_m[0]: X / _w,
                lambda X, Z, _h=page.scale_m[1]: -Z / _h)
    stats["decals"] = _dirt(cv, slab, origin_x, tex)                 # layer 2b
    pages = line_pages or {}
    strips: list[tuple[int, str, DeckStrip]] = []
    black = next((p for t, p in sorted(pages.items()) if t > 50 and len(p.layers) > 1), None)
    for j in joints:                                             # layer 3
        piece = _LinePiece(LineString(j), 0)
        if black is not None:
            lay = black.layers[0]
            strips.append((0, black.texture, DeckStrip(
                tuple(j), joint_m / 2, joint_m / 2,
                (lay[0] / black.tex_width, lay[2] / black.tex_width), black.scale_m[1])))
        elif not pages:
            px, _p = _paint.stripe_pixels("black", None)
            tex.put("stripe:black:None", px)
            strips.append((0, "stripe:black:None", DeckStrip(
                tuple(piece.line.coords), joint_m / 2, joint_m / 2, (0.5, 0.5), 1.0)))
    for p in lines:
        page = p.page if p.page is not None else pages.get(p.line_type) if p.line_type else None
        if page is not None:
            strips += _art_strips(p, page)
        elif not pages and _paint.stripes_of(p.line_type):
            strips += _stripe_strips(p, tex)
        else:
            stats["unpainted"] += 1 if p.line_type else 0
            continue
        stats["lines"] += 1
    for _k, key, st in sorted(strips, key=lambda t: t[0]):       # borders under colours
        cv.mesh(tex.get(key), strip_tris(st))
    for d in marks:                                              # layer 4
        cv.mesh(mark_atlas, decal_tris(d))
    stats["skipped"] = cv.skipped
    stats["px"] = (cv.w, cv.h)
    stats["m_per_px"] = cv.res
    return cv, stats
