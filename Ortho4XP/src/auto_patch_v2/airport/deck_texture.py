"""THE GENERATED DECK TEXTURE (spec 2123 §A2): one deterministic 256 x 256
PNG painted here -- the paint fallback a deck's baked top
(``deck_objects._bake_top``) crops its slab from, and the BODY's texture
only where the user's X-Plane install does not resolve the concrete
page (#2132: the slab is drawn in X-Plane's own pavement art, linked
from the install, ``airport/deck_skin``).

The atlas is four regions, each a rectangle in UV space (u right, v up,
OBJ8 convention: v = 0 is the image's BOTTOM row):

* :data:`CONCRETE_UV` -- the deck top: light grey concrete, mottled;
* :data:`FASCIA_UV`   -- the side faces and the underside: darker, with a
  rain-streak band near the top edge;
* :data:`YELLOW_UV` / :data:`WHITE_UV` -- flat taxiway paint, sampled at a
  region's centre by the painted-line quads.

The same ``seed`` always paints the same pixels (``random.Random`` and a
NumPy ``default_rng``), so the PNG's bytes are a function of the seed and
the Pillow version only.  Build-time impact: one 256 x 256 encode
(~5 ms) per generated deck, at write time only.

THE BAKED TOP (#2442; owner 2026-12-16T13:45Z, as msfs2xp's
``ground_bake.decal_decks``, 9fd9d0b): everything painted on a generated
deck is composited TOP DOWN, in the deck's own plan frame
(``deck_obj8.DeckFrame``: x east, z south), into one RGB image that the
deck's up-facing faces carry (``deck_obj8.top_obj8_text``): the paint
is part of the top, so it cannot float, sink, z-fight, sort under the
slab or be covered by it -- the film stack it replaces (one overlay OBJ
per page, 1 mm over the top, ordered by ``ATTR_layer_group``) could do
all four.

A :class:`Canvas` covers the top's plan box at :func:`resolution` metres
per pixel (the slab page's own texel, so the deck reads as sharp as the
pavement beside it; capped at :data:`MAX_PX` on the long side).  Layers
go on in draw order, each alpha-blended over what is there:

* :meth:`Canvas.tile` -- a page repeated in plan (the slab's pavement
  page, the pack author's pages), its ``u`` / ``v`` an affine function of
  ``(x, z)`` exactly as the slab's own UVs were;
* :meth:`Canvas.mesh` -- textured triangles ``(x, z, u, v)`` (a line's
  strip built by ``deck_obj8.strip_tris``, a runway mark by
  ``decal_tris``): the geometry X-Plane would have drawn, rasterised with
  its UVs interpolated.

Textures are read once per object-stage write (:class:`Textures`: DDS
through the engine's own decoder, else Pillow).  A texture that does not
decode leaves its layer out and is counted, never a failure.  Nothing
here names an airport.

Build-time impact of the bake: per deck one canvas of at most 4096 px on its long
side (a 60 x 30 m deck at 2.15 cm/px: ~2800 x 1400) -- numpy sampling per
layer and one PNG encode; measured per deck in the object stage's line
(``bake_s``).
"""
from __future__ import annotations

import io
import math
import typing as _t

import numpy as np
from PIL import Image

__all__ = ["SIZE", "CONCRETE_UV", "FASCIA_UV", "YELLOW_UV", "WHITE_UV", "BLACK_UV",
           "PAINT_RGB", "deck_texture_png",
           "MAX_PX", "Canvas", "Textures", "texture_pixels", "resolution"]

SIZE = 256

#: ``(u0, v0, u1, v1)`` per region
CONCRETE_UV = (0.0, 0.0, 0.5, 1.0)
FASCIA_UV = (0.5, 0.0, 0.75, 1.0)
YELLOW_UV = (0.75, 0.5, 0.875, 1.0)
WHITE_UV = (0.875, 0.5, 1.0, 1.0)
BLACK_UV = (0.75, 0.0, 1.0, 0.5)
_BLACK_UV = BLACK_UV

_CONCRETE = (172, 170, 164)
_FASCIA = (128, 126, 121)
#: the paint colours: the MEAN of X-Plane's own taxi-line paint where its
#: alpha is solid (``apt_lines/taxilines.dds`` read 2026-11-16 for spec
#: 2123's lines answer: yellow 214,169,42; white 216,217,216; black
#: 38,38,38) -- a colour value, never the art
_YELLOW = (214, 169, 42)
_WHITE = (216, 217, 216)
_BLACK = (38, 38, 38)


#: the paint colours by name (``deck_paint``: the fallback stripes)
PAINT_RGB = {"yellow": _YELLOW, "white": _WHITE, "black": _BLACK}


def _px(region: tuple[float, float, float, float]) -> tuple[int, int, int, int]:
    """Region -> ``(x0, y0, x1, y1)`` image rows/columns, y down."""
    u0, v0, u1, v1 = region
    return (round(u0 * SIZE), round((1.0 - v1) * SIZE),
            round(u1 * SIZE), round((1.0 - v0) * SIZE))


def _fill(img: np.ndarray, region, rgb, noise: np.ndarray | None = None) -> None:
    x0, y0, x1, y1 = _px(region)
    block = np.empty((y1 - y0, x1 - x0, 3), dtype=np.float64)
    block[:] = rgb
    if noise is not None:
        block += noise[y0:y1, x0:x1, None]
    img[y0:y1, x0:x1] = np.clip(block, 0, 255)


def _mottle(rng: np.random.Generator, amplitude: float) -> np.ndarray:
    """Low-frequency mottling plus fine grain, tile-safe (periodic)."""
    coarse = rng.normal(0.0, 1.0, (8, 8))
    up = np.kron(coarse, np.ones((SIZE // 8, SIZE // 8)))
    # a 3-tap periodic box blur, twice, so the cells do not read as squares
    for _ in range(2):
        up = (up + np.roll(up, SIZE // 16, 0) + np.roll(up, -SIZE // 16, 0)) / 3.0
        up = (up + np.roll(up, SIZE // 16, 1) + np.roll(up, -SIZE // 16, 1)) / 3.0
    grain = rng.normal(0.0, 0.5, (SIZE, SIZE))
    return amplitude * (up + grain)


def deck_texture_png(seed: int = 2123) -> bytes:
    """The atlas as PNG bytes (RGB, 8 bit)."""
    rng = np.random.default_rng(seed)
    img = np.zeros((SIZE, SIZE, 3), dtype=np.float64)
    _fill(img, CONCRETE_UV, _CONCRETE, _mottle(rng, 6.0))
    streak = _mottle(rng, 5.0)
    x0, y0, x1, y1 = _px(FASCIA_UV)
    streak[y0:y0 + (y1 - y0) // 6, x0:x1] -= 14.0      # the drip band under the deck edge
    _fill(img, FASCIA_UV, _FASCIA, streak)
    _fill(img, YELLOW_UV, _YELLOW)
    _fill(img, WHITE_UV, _WHITE)
    _fill(img, _BLACK_UV, _BLACK)
    out = io.BytesIO()
    Image.fromarray(img.astype(np.uint8), "RGB").save(out, format="PNG", optimize=False)
    return out.getvalue()


# -- THE BAKED TOP'S CANVAS (#2442; msfs2xp ground_bake.decal_decks) -------
#: the long side's cap (px): msfs2xp's, and X-Plane's largest safe texture
MAX_PX = 4096
#: the finest and coarsest pixel the bake uses (m): the slab page's own
#: texel lies between on every X-Plane pavement page read (2.1 cm/px on
#: ``concrete_2c``: 22 m over 1024 px)
_FINEST_M, _COARSEST_M = 0.02, 0.04


def texture_pixels(path: str) -> "np.ndarray | None":
    """RGBA ``uint8`` rows (top first) of the image at ``path`` (DDS
    through the engine's own decoder, else Pillow); ``None`` when it does
    not decode."""
    try:
        if path.lower().endswith(".dds"):
            import O4_DDS_Decode as _dds
            with open(path, "rb") as fh:
                return np.ascontiguousarray(_dds.decode_dds(fh.read())[0])
        from PIL import Image
        with Image.open(path) as im:
            return np.asarray(im.convert("RGBA"))
    except Exception:                    # a texture we cannot read: the layer is left out
        return None


class Textures:
    """Decoded textures by path, read once (``None``: did not decode)."""

    def __init__(self) -> None:
        self._px: dict[str, "np.ndarray | None"] = {}

    def get(self, path: str) -> "np.ndarray | None":
        if path not in self._px:
            self._px[path] = texture_pixels(path) if path else None
        return self._px[path]

    def put(self, key: str, px: np.ndarray) -> None:
        """Register pixels made here (the generated atlas, a runway
        marking atlas, a fallback stripe) under ``key``."""
        self._px[key] = px


def resolution(texel_m: "float | None", extent_m: float) -> float:
    """Metres per pixel: the slab page's texel ``texel_m`` (module doc)
    within [2 cm, 4 cm], coarser where the deck's long side ``extent_m``
    would pass :data:`MAX_PX`."""
    r = _COARSEST_M if not texel_m else min(_COARSEST_M, max(_FINEST_M, float(texel_m)))
    return max(r, extent_m / (MAX_PX - 2))


def _sample(px: np.ndarray, u, v, nearest: bool = False) -> np.ndarray:
    """Bilinear (``nearest``: nearest-texel) RGBA, 0-1 floats, of ``px``
    at OBJ8 ``(u, v)`` (``v`` up from the image's bottom row), the texture
    repeating both ways."""
    h, w = px.shape[:2]
    fx = np.asarray(u, float) * w - 0.5
    fy = (1.0 - np.asarray(v, float)) * h - 0.5
    if nearest:
        k = np.float32(1.0 / 255.0) if px.dtype == np.uint8 else np.float32(1.0)
        return px[np.rint(fy).astype(np.int64) % h,
                  np.rint(fx).astype(np.int64) % w].astype(np.float32) * k
    x0, y0 = np.floor(fx), np.floor(fy)
    ax = (fx - x0)[..., None].astype(np.float32)
    ay = (fy - y0)[..., None].astype(np.float32)
    x0 = x0.astype(np.int64) % w
    y0 = y0.astype(np.int64) % h
    x1, y1 = (x0 + 1) % w, (y0 + 1) % h
    k = np.float32(1.0 / 255.0) if px.dtype == np.uint8 else np.float32(1.0)

    def at(yy, xx):                      # only the texels read are converted
        return px[yy, xx].astype(np.float32)
    top = at(y0, x0) * (1 - ax) + at(y0, x1) * ax
    bot = at(y1, x0) * (1 - ax) + at(y1, x1) * ax
    return (top * (1 - ay) + bot * ay) * k


class Canvas:
    """The top's image: the plan box ``(x0, z0, x1, z1)`` (deck frame,
    metres) at ``res`` metres per pixel, one pixel of margin round it;
    row 0 at the north edge (smallest ``z``: OBJ8 ``v`` = 1), column 0 at
    the west.  ``rgb`` floats 0-1; ``skipped`` the layers left out."""

    def __init__(self, box: tuple[float, float, float, float], res: float) -> None:
        x0, z0, x1, z1 = box
        self.res = float(res)
        self.w = max(4, int(math.ceil((x1 - x0) / res)) + 2)
        self.h = max(4, int(math.ceil((z1 - z0) / res)) + 2)
        self.x0, self.z0 = x0 - res, z0 - res
        self.rgb = np.zeros((self.h, self.w, 3), np.float32)
        self.skipped = 0

    def uv(self, x: float, z: float) -> tuple[float, float]:
        """The OBJ8 ``(u, v)`` of the deck point ``(x, z)`` on this image."""
        return ((x - self.x0) / (self.w * self.res), 1.0 - (z - self.z0) / (self.h * self.res))

    def centres(self) -> tuple[np.ndarray, np.ndarray]:
        """``(X, Z)``: every pixel centre in the deck frame."""
        xs = self.x0 + (np.arange(self.w) + 0.5) * self.res
        zs = self.z0 + (np.arange(self.h) + 0.5) * self.res
        return np.meshgrid(xs, zs)

    def _over(self, rows: slice, cols: slice, rgba: np.ndarray) -> None:
        a = rgba[..., 3:4]
        dst = self.rgb[rows, cols]
        dst[...] = dst * (1.0 - a) + rgba[..., :3] * a

    def tile(self, px: "np.ndarray | None", u_of: _t.Callable, v_of: _t.Callable) -> bool:
        """Lay ``px`` over the whole image, ``u_of(X, Z)`` / ``v_of(X, Z)``
        (vectorised) its texture coordinates, nearest texel (a page's texel
        is about the canvas's pixel, :func:`resolution`); ``False``
        (counted) when the texture did not decode."""
        if px is None:
            self.skipped += 1
            return False
        X, Z = self.centres()
        self._over(slice(None), slice(None), _sample(px, u_of(X, Z), v_of(X, Z), True))
        return True

    def decal(self, px: "np.ndarray | None", u_of: _t.Callable, v_of: _t.Callable,
              strength: float, step: int = 1) -> bool:
        """X-Plane's pavement decal over the whole image (#2442; a page's
        ``DECAL_LIB``, ``deck_skin.PageArt.decals``), bilinear: an opaque decal
        (a grey modulator) scales the colour by ``1 + strength (2 d - 1)``
        (0.5 changes nothing), one with alpha (a dirt colour) is blended
        in by ``strength`` x its alpha.  ``False`` (counted) when the
        texture did not decode.  ``step``: sampled every ``step`` pixels
        and held between (a low-frequency decal's texel spans many)."""
        if px is None:
            self.skipped += 1
            return False
        X, Z = self.centres()
        X, Z = X[::step, ::step], Z[::step, ::step]
        d = _sample(px, u_of(X, Z), v_of(X, Z))
        d = np.repeat(np.repeat(d, step, 0), step, 1)[:self.h, :self.w]
        if px.shape[-1] < 4 or int(px[..., 3].min()) >= 250:
            self.rgb[...] = np.clip(self.rgb * (1.0 + strength * (2.0 * d[..., :3] - 1.0)), 0, 1)
        else:
            self._over(slice(None), slice(None),
                       np.concatenate([d[..., :3], d[..., 3:4] * strength], axis=-1))
        return True

    def mesh(self, px: "np.ndarray | None", tris: _t.Sequence) -> bool:
        """Lay the textured triangles ``tris`` (each three ``(x, z, u, v)``)
        of ONE piece of paint over the image: rasterised into a layer of
        their own first (a pixel two triangles share is painted once),
        then blended; ``False`` (counted) when the texture did not
        decode."""
        if px is None:
            self.skipped += 1
            return False
        if not len(tris):
            return True
        t = np.asarray(tris, float)                       # (n, 3, 4)
        cx = (t[..., 0] - self.x0) / self.res - 0.5       # pixel-centre coordinates
        cz = (t[..., 1] - self.z0) / self.res - 0.5
        c0 = max(0, int(math.floor(cx.min())))
        c1 = min(self.w - 1, int(math.ceil(cx.max())))
        r0 = max(0, int(math.floor(cz.min())))
        r1 = min(self.h - 1, int(math.ceil(cz.max())))
        if c1 < c0 or r1 < r0:
            return True
        layer = np.zeros((r1 - r0 + 1, c1 - c0 + 1, 4), np.float32)
        hit = np.zeros(layer.shape[:2], bool)
        for k in range(len(t)):
            _raster(px, cx[k], cz[k], t[k, :, 2], t[k, :, 3], (c0, r0), layer, hit)
        self._over(slice(r0, r1 + 1), slice(c0, c1 + 1), layer)
        return True

    def png(self) -> bytes:
        """The image as PNG bytes (RGB, 8 bit: the top is opaque)."""
        return png_bytes(self.rgb)


def png_bytes(img: np.ndarray) -> bytes:
    """``img`` (floats 0-1, RGB or RGBA rows) as PNG bytes."""
    from PIL import Image
    a = np.clip(img * 255.0 + 0.5, 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(a, "RGBA" if a.shape[2] == 4 else "RGB").save(buf, "PNG", compress_level=6)
    return buf.getvalue()


def _raster(px, xs, zs, us, vs, origin: tuple[int, int], layer: np.ndarray,
            hit: np.ndarray) -> None:
    """One triangle (pixel-centre coordinates ``xs`` / ``zs``) into
    ``layer`` (its top-left pixel at ``origin`` = (column, row)): every
    pixel whose centre it holds and none painted before."""
    c0, r0 = origin
    (xa, xb, xc), (za, zb, zc) = xs, zs
    det = (xb - xa) * (zc - za) - (xc - xa) * (zb - za)
    if abs(det) < 1e-12:
        return
    i0 = max(int(math.ceil(min(xs) - 1e-9)), c0)
    i1 = min(int(math.floor(max(xs) + 1e-9)), c0 + layer.shape[1] - 1)
    j0 = max(int(math.ceil(min(zs) - 1e-9)), r0)
    j1 = min(int(math.floor(max(zs) + 1e-9)), r0 + layer.shape[0] - 1)
    if i1 < i0 or j1 < j0:
        return
    X, Z = np.meshgrid(np.arange(i0, i1 + 1, dtype=float), np.arange(j0, j1 + 1, dtype=float))
    b = ((X - xa) * (zc - za) - (xc - xa) * (Z - za)) / det
    c = ((xb - xa) * (Z - za) - (X - xa) * (zb - za)) / det
    eps = 1e-9
    sub = (slice(j0 - r0, j1 - r0 + 1), slice(i0 - c0, i1 - c0 + 1))
    inside = (b >= -eps) & (c >= -eps) & (b + c <= 1.0 + eps) & ~hit[sub]
    if not inside.any():
        return
    b, c = b[inside], c[inside]
    u = us[0] + b * (us[1] - us[0]) + c * (us[2] - us[0])
    v = vs[0] + b * (vs[1] - vs[0]) + c * (vs[2] - vs[0])
    layer[sub][inside] = _sample(px, u, v)
    hit[sub] |= inside
