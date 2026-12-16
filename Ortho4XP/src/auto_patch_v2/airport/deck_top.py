"""WHAT A GENERATED DECK'S TOP SHOWS, IN DRAW ORDER (#2442): the layers
``deck_bake`` composites into the one texture the top carries.

1. the SLAB: X-Plane's page for the pavement the deck carries
   (``deck_skin.PageArt``), repeated in plan exactly as the slab's own UVs
   repeated it (``u`` from the route's centreline, ``v`` along it) -- else
   the generated atlas's concrete (``deck_texture``);
2. the pack AUTHOR'S PAGES at both ends (``deck_author_art``, #2183 (2)),
   in X-Plane's draw order, each over the whole top at its ``SCALE``;
3. the PAINT: the expansion joints, each dropped apt.dat ``120`` line and
   the route's centreline (``deck_route_paint``) and the author's
   painted lines, in X-Plane's own line art (``deck_line_art``, any
   texture) -- every line's layer 0 (a ``_b`` line's black border) before
   any layer 1, so a border never crosses another line's colour -- phased
   by the ground beside the deck (``deck_line_phase``); where the install
   has no line art, ``deck_paint``'s stripes;
4. the RUNWAY MARKS of a deck over a runway (``deck_runway_marks``).

Grime and wear are the pages' own (the slab page's dirt, the author's
tire-mark pages, the line art's wear); nothing here adds any.  Nothing
here names an airport.

Build-time impact: see ``deck_bake`` (one canvas per deck).
"""
from __future__ import annotations

import typing as _t

from shapely.geometry import LineString, Polygon

from . import deck_bake as _bake
from . import deck_paint as _paint
from .deck_line_art import LinePage
from .deck_line_phase import phase
from .deck_obj8 import DeckStrip, decal_tris, strip_tris

__all__ = ["LinePiece", "bake_top"]


class LinePiece(_t.NamedTuple):
    """A line to paint on the deck: ``line`` in the deck frame (a piece
    of the dropped line inside the ring), its apt.dat ``line_type``, and
    its phase inputs (``deck_line_phase.phase``): ``s0`` metres from the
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


def _phased(p: LinePiece, scale_m: float, mirror: bool) -> tuple[float, float]:
    """``(v0, scale)`` of piece ``p`` for art repeating every ``scale_m``."""
    t0, sc = phase(p.length_m or p.line.length, scale_m, mirror, p.before_m, p.bound_out)
    return t0 + p.s0 / sc, sc


def _art_strips(p: LinePiece, page: LinePage) -> list[tuple[int, str, DeckStrip]]:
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


def _stripe_strips(p: LinePiece, tex: _bake.Textures) -> list[tuple[int, str, DeckStrip]]:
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


def _slab(cv: _bake.Canvas, slab, origin_x: float, tex: _bake.Textures, box) -> None:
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


def bake_top(R: Polygon, *, slab, origin_x: float, films: _t.Sequence = (),
             lines: _t.Sequence[LinePiece] = (), joints: _t.Sequence = (), joint_m: float = 0.08,
             line_pages: "dict[int, LinePage] | None" = None, marks: _t.Sequence = (),
             mark_atlas=None,
             tex: "_bake.Textures | None" = None) -> tuple[_bake.Canvas, dict]:
    """The deck top ``R`` (deck frame) baked (module doc): ``slab`` its
    ``PageArt`` (``None``: the atlas), ``origin_x`` the slab's ``u = 0``,
    ``films`` the author's pages, ``lines`` the :class:`LinePiece`\\ s,
    ``joints`` the expansion joints (polylines) ``joint_m`` wide,
    ``line_pages`` the install's line art by type (``{}``: the fallback
    stripes), ``marks`` the runway marks (``DeckDecal``) on ``mark_atlas``
    (``deck_runway_marks``).  Returns ``(canvas, stats)``."""
    tex = tex or _bake.Textures()
    box = R.bounds
    texel = None
    if slab is not None and (px := tex.get(slab.albedo)) is not None:
        texel = slab.scale_m[0] / px.shape[1]
    cv = _bake.Canvas(box, _bake.resolution(texel, max(box[2] - box[0], box[3] - box[1])))
    stats = {"lines": 0, "unpainted": 0}
    _slab(cv, slab, origin_x, tex, box)
    for page in films:                                           # layer 2
        cv.tile(tex.get(page.albedo), lambda X, Z, _w=page.scale_m[0]: X / _w,
                lambda X, Z, _h=page.scale_m[1]: -Z / _h)
    pages = line_pages or {}
    strips: list[tuple[int, str, DeckStrip]] = []
    black = next((p for t, p in sorted(pages.items()) if t > 50 and len(p.layers) > 1), None)
    for j in joints:                                             # layer 3
        piece = LinePiece(LineString(j), 0)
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
