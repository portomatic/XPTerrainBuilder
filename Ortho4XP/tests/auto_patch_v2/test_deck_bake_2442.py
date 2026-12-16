"""Twins of #2442 (owner 2026-12-16T13:45Z): a generated deck's paint is
baked into ONE texture on its top (``airport/deck_objects._bake_top``),
its lines continuing the ground's beside it -- position and dash phase
(``deck_line_art.phase``) -- and every line page drawn, whatever its texture
(``deck_line_art``).  Headless: ``tmp_path``, synthetic art."""
from __future__ import annotations

import math

import numpy as np
import pytest
from auto_patch_v2.airport import apt_flatten, deck_line_art
from auto_patch_v2.airport.deck_line_art import GroundEnds, LinePage, phase
from auto_patch_v2.airport.deck_objects import _bake_top, _LinePiece
from PIL import Image
from shapely.geometry import LineString, box

SCALE = 3.0                       # metres along one repeat of the dash art
BEFORE = 7.3                      # the ground run ending at the deck's south end
R = box(-5.0, -20.0, 5.0, 20.0)   # the deck: 40 m along -z (north)


def _dash_page(tmp_path, name="dash.png", rgb=(230, 190, 30)) -> LinePage:
    """A line page whose art is painted on the first half of each repeat
    (``v`` < 0.5), 0.5 m wide."""
    px = np.zeros((64, 64, 4), np.uint8)
    px[32:, 16:48, :3] = rgb
    px[32:, 16:48, 3] = 255                      # rows top first: v < 0.5 is the bottom half
    path = tmp_path / name
    Image.fromarray(px, "RGBA").save(path)
    return LinePage(str(path), "", 64.0, (1.0, SCALE), ((16.0, 32.0, 48.0),))


def _painted(cv, x: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """``(z of each row, yellow there)`` down the column at ``x``."""
    col = int(round((x - cv.x0) / cv.res - 0.5))
    z = cv.z0 + (np.arange(cv.h) + 0.5) * cv.res
    rgb = cv.rgb[:, col] * 255
    return z, (rgb[:, 0] > 150) & (rgb[:, 2] < 100)


def _mismatch(z, got, rule, lo, hi, res) -> int:
    """Pixels in ``lo <= z <= hi`` where ``got`` differs from ``rule(z)``,
    leaving out those within one pixel of one of the rule's edges."""
    sel = (z >= lo) & (z <= hi)
    near = np.zeros_like(sel)
    for dz in (-res, 0.0, res):
        near |= rule(z + dz) != rule(z)
    return int(((got != rule(z)) & sel & ~near).sum())


def test_a_dashed_line_continues_the_ground_at_both_ends(tmp_path):
    page = _dash_page(tmp_path)
    line = LineString([(0.0, 20.0), (0.0, -20.0)])          # south to north
    # THE GROUND: the run before the deck (from z 27.3 to its entry, art from
    # its own start) and the run the cut starts at its exit (art from zero)
    ground = box(-5.0, -30.0, 5.0, 30.0)
    runs = [_LinePiece(LineString([(0.0, 20.0 + BEFORE), (0.0, 20.0)]), 1, page=page),
            _LinePiece(LineString([(0.0, -20.0), (0.0, -27.0)]), 1, page=page)]
    gcv, _ = _bake_top(ground, slab=None, origin_x=0.0, lines=runs, line_pages={1: page})
    gz, gpaint = _painted(gcv)

    def before(z):                       # the ground's art, continued over the deck
        return ((BEFORE + 20.0 - z) / SCALE) % 1.0 < 0.5

    def after(z):                        # the run leaving the exit, extended back
        return ((-20.0 - z) / SCALE) % 1.0 < 0.5
    res = gcv.res
    assert _mismatch(gz, gpaint, before, 20.0 + res, 20.0 + BEFORE - res, res) == 0
    assert _mismatch(gz, gpaint, after, -27.0 + res, -20.0 - res, res) == 0
    # THE DECK: the dropped piece, phased by both runs
    piece = _LinePiece(line, 1, 0.0, 40.0, BEFORE, True, page)
    cv, st = _bake_top(R, slab=None, origin_x=0.0, lines=[piece], line_pages={1: page})
    z, paint = _painted(cv)
    assert st["lines"] == 1 and cv.res == pytest.approx(0.04)
    # within 1 px of the ground's art over the first and last repeat's half
    assert _mismatch(z, paint, before, 20.0 - SCALE / 2, 20.0, cv.res) == 0
    assert _mismatch(z, paint, after, -20.0, -20.0 + SCALE / 2, cv.res) == 0
    # the stretch that closes both ends stays under half a repeat over the deck
    v0, sc = phase(40.0, SCALE, False, BEFORE, True)
    assert abs(40.0 / sc - 40.0 / SCALE) <= 0.5 and v0 == pytest.approx((BEFORE / SCALE) % 1)
    # the art unphased (each piece from zero, as the films drew it) does not continue
    bare, _ = _bake_top(R, slab=None, origin_x=0.0, lines=[_LinePiece(line, 1, page=page)],
                       line_pages={1: page})
    z2, p2 = _painted(bare)
    assert _mismatch(z2, p2, before, 20.0 - SCALE / 2, 20.0, bare.res) > 5
    # THE POSITION: the stripe straddles the line within one pixel, to the ring's edge
    row = int(round((-0.5 - cv.z0) / cv.res - 0.5))
    across = (cv.rgb[row] * 255)[:, 2] < 100
    xs = cv.x0 + (np.arange(cv.w) + 0.5) * cv.res
    if across.any():
        assert abs(xs[across].mean()) <= cv.res
    edge = int(round((19.99 - cv.z0) / cv.res - 0.5))
    assert paint[edge] == before(19.99)              # paint runs to the deck's very end


def test_a_mirrored_page_lands_on_a_whole_pair_of_repeats():
    v0, sc = phase(40.0, SCALE, True, BEFORE, True)
    end = v0 + 40.0 / sc
    assert abs(end / 2.0 - round(end / 2.0)) < 1e-9 and v0 == pytest.approx(BEFORE / SCALE % 2)
    v0, sc = phase(40.0, SCALE, False, None, True)        # no ground before: free there
    assert sc == SCALE and abs((v0 + 40.0 / SCALE) - round(v0 + 40.0 / SCALE)) < 1e-9
    assert phase(40.0, SCALE, False, None, False) == (0.0, SCALE)


def test_a_line_page_on_another_texture_is_drawn(tmp_path):
    """The film stack drew one texture per object and left out a page on
    another; the baked top draws both."""
    root = tmp_path / "X-Plane"
    so = root / "Resources" / "default scenery" / "sim objects" / "apt_lines"
    so.mkdir(parents=True)
    for n, tex, rgb in (("1_single_taxi.lin", "taxilines.png", (230, 190, 30)),
                        ("20_road_edge.lin", "roadlines.png", (250, 250, 250))):
        (so / n).write_text(f"A\n850\nLINE_PAINT\nTEXTURE {tex}\nTEX_WIDTH 64\nSCALE 1 3\n"
                            "S_OFFSET 0 16 32 48\nMIRROR\n", encoding="utf-8", newline="\n")
        px = np.zeros((64, 64, 4), np.uint8)
        px[:, 16:48, :3], px[:, 16:48, 3] = rgb, 255
        Image.fromarray(px, "RGBA").save(so / tex)
    (so.parent / "library.txt").write_text(
        "A\n800\nLIBRARY\nEXPORT lib/airport/lines/1_single_taxi.lin apt_lines/1_single_taxi.lin\n"
        "EXPORT lib/airport/lines/20_road_edge.lin apt_lines/20_road_edge.lin\n",
        encoding="utf-8", newline="\n")
    from auto_patch_v2.airport.deck_skin import laminar_first
    pages = deck_line_art.line_pages("lib/airport/lines/1_single_taxi.lin", str(root),
                                     laminar_first(None))
    assert sorted(pages) == [1, 20] and pages[1].texture != pages[20].texture
    assert pages[1].mirror
    lines = [_LinePiece(LineString([(-2.0, 19.0), (-2.0, -19.0)]), 1),
             _LinePiece(LineString([(2.0, 19.0), (2.0, -19.0)]), 20)]
    cv, st = _bake_top(R, slab=None, origin_x=0.0, lines=lines, line_pages=pages)
    img = cv.rgb * 255
    yellow = (img[..., 0] > 200) & (img[..., 2] < 100)
    white = (img[..., :3] > 240).all(axis=2)
    assert st["lines"] == 2 and yellow.sum() > 1000 and white.sum() > 1000


def test_the_ground_runs_come_from_the_cut_the_apt_dat_is_written_with():
    """The phase reads the runs ``apt_flatten`` writes: the dashed line
    across the region, cut, has a run ENDING at the dropped piece's entry
    (its length the art's phase there) and one STARTING at its exit."""
    block = ["1 100 0 0 TEST Test", "120 Centre",
             "111 59.00000000 17.00000000 2", "111 59.01000000 17.00000000 2",
             "115 59.02000000 17.00000000"]
    data = ("\n".join(block + ["99", ""])).encode("utf-8")
    region = box(16.999, 59.012, 17.001, 59.014)
    cut = apt_flatten.cut_airport_block(data, "TEST", [region])
    ends = GroundEnds.of_block(cut)
    _d, _r, dropped = apt_flatten._cut(data, "TEST", [region])
    (piece,) = dropped
    entry, exit_ = piece.points[0], piece.points[-1]
    assert entry[1] == pytest.approx(59.012) and exit_[1] == pytest.approx(59.014)
    got = ends.before_m(entry, 2)
    assert got == pytest.approx(0.012 * 110540.0, rel=1e-3)
    assert ends.starts_at(exit_, 2) and not ends.starts_at(entry, 2)
    assert ends.before_m((17.5, 59.5), 2) is None
    assert math.isfinite(got)


def test_the_slab_page_carries_its_decal_lib_dirt_onto_the_top(tmp_path):
    """Owner 2026-12-16T14:42Z: the deck carries the dirt X-Plane lays on the
    pavement beside it -- the slab page's ``DECAL_LIB`` (a ``.dcl`` read from
    the install by library path) baked over the slab; its close-up grain
    (finer than two canvas pixels) is left to X-Plane."""
    from auto_patch_v2.airport.deck_skin import page_art
    lib = tmp_path / "lib"
    (lib / "tex").mkdir(parents=True)
    Image.fromarray(np.full((8, 8, 4), 200, np.uint8), "RGBA").save(lib / "tex" / "slab.png")
    dirt = np.zeros((64, 64, 4), np.uint8)
    dirt[..., :3] = (90, 60, 30)
    dirt[..., 3] = 255
    dirt[:32, ..., 3] = 0                           # dirt on half of each repeat only
    Image.fromarray(dirt, "RGBA").save(lib / "tex" / "lf.png")
    Image.fromarray(np.zeros((1024, 1024, 4), np.uint8), "RGBA").save(lib / "tex" / "hf.png")
    (lib / "page.pol").write_text(
        "A\n850\nDRAPED_POLYGON\nTEXTURE tex/slab.png\nDECAL_LIB lib/test.dcl\n"
        "SURFACE concrete\nSCALE 8 8\n", encoding="utf-8", newline="\n")
    (lib / "test.dcl").write_text(
        "A\n1000\nDECAL\n"
        "DECAL_PARAMS_PROJ 3.0 3.0 0.0 0 0 0 0 0 0.0 0 0 0 0 0 0.75 tex/hf.png\n"
        "DECAL_PARAMS 0.25 0.0 0 0 0 0 0.0 0.0 0 0 0 0 0.0 0.5 tex/lf.png\n",
        encoding="utf-8", newline="\n")
    where = {"lib/page.pol": str(lib / "page.pol"), "lib/test.dcl": str(lib / "test.dcl")}
    slab = page_art("lib/page.pol", str(tmp_path), lambda p, _r: where.get(p))
    assert [round(d.repeat_m[0], 3) for d in slab.decals] == [3.0, 32.0]
    assert [d.strength for d in slab.decals] == [0.75, 0.5]
    deck = box(-5.0, -40.0, 5.0, 0.0)
    cv, st = _bake_top(deck, slab=slab, origin_x=0.0)
    bare, _ = _bake_top(deck, slab=slab._replace(decals=()), origin_x=0.0)
    assert st["decals"] == 1                        # the 3 mm grain is X-Plane's
    z = cv.z0 + (np.arange(cv.h) + 0.5) * cv.res
    col = cv.w // 2
    darker = cv.rgb[:, col, 0] < bare.rgb[:, col, 0] - 0.1
    # the dirt's repeat is the page's 8 m / 0.25 = 32 m along -z, half of it dirty
    assert 0.35 < darker[(z > -32.0)].mean() < 0.65
