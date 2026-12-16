"""The piece table (``airport/group_pieces``; pads review 2026-12-15 §4
stage 2): a station's platforms ride its level, a floored ramp is one sheet
between its two levels, a remainder enclosed by levels is no root."""
from __future__ import annotations

import types

import numpy as np
from auto_patch_v2.airport.group_pieces import ROOT, label_pieces
from auto_patch_v2.airport.underside_levels import _Grid

KW = {"split_m": 0.5, "storey": 3.0, "grade_max": 0.33, "min_m2": 50.0}


def _cells(h: np.ndarray, surf: "np.ndarray | None" = None):
    """Water-like cells of a height grid (1 m cells, row i = north)."""
    ii, jj = np.nonzero(np.isfinite(h))
    s = np.ones(len(ii), bool) if surf is None else surf[ii, jj]
    c = types.SimpleNamespace(e=jj + 0.5, n=ii + 0.5, h=h[ii, jj].astype(float), surf=s,
                              step=np.ones(len(ii)))
    return c, _Grid(c), ii, jj


def test_a_station_platform_and_skirt_ride_its_level():
    """A station 7 m under the root, a slab 1.3 m over its floor and a
    skirt 0.9 m under it: ONE level piece covering floor + slab + skirt."""
    h = np.zeros((12, 40))
    surf = np.ones_like(h, bool)
    h[:, 15], surf[:, 15] = -7.0, False          # the trench wall's foot
    h[:, 16:26] = -7.0                           # the station floor (the level)
    h[:, 26:31] = -5.7                           # a platform slab
    h[:, 31], surf[:, 31] = -7.9, False          # its skirt
    c, g, ii, jj = _cells(h, surf)
    lv = np.nonzero((jj >= 16) & (jj < 26))[0]
    lab, ps = label_pieces(c, g, 0.0, [(-7.0, lv)], KW)
    assert len(ps) == 1 and ps[0][0] == "level"
    assert set(np.unique(jj[lab == 0])) == set(range(15, 32))
    assert (lab[(jj < 15) | (jj > 31)] == ROOT).all()


def test_a_floored_ramp_is_one_sheet_between_its_two_levels():
    """Root 0, a ramp down to a landing 4 m under it: two pieces beside the
    root, the sheet reaching both levels, no root cell between ramp and
    landing."""
    ramp = np.linspace(-0.1, -3.9, 20)
    h = np.concatenate((np.zeros((12, 10)), np.tile(ramp, (12, 1)), np.full((12, 10), -4.0)),
                       axis=1)
    c, g, ii, jj = _cells(h)
    lv = np.nonzero(jj >= 30)[0]
    lab, ps = label_pieces(c, g, 0.0, [(-4.0, lv)], KW)
    assert [p[0] for p in ps] == ["level", "sheet"]
    assert (ps[1][1], ps[1][2]) == (-1, 0)       # the root over the level
    assert set(np.unique(jj[lab == 1])) == set(range(11, 30))
    assert (lab[jj == 10] == ROOT).all()         # -0.1: the root's own


def test_a_remainder_enclosed_by_two_levels_is_no_root():
    """Cells of no level enclosed by two level pieces join the one they
    share the longest edge with, never the root."""
    h = np.zeros((20, 30))
    h[2:18, 2:14] = -6.0
    h[2:18, 16:28] = -12.0
    h[2:18, 14:16] = np.nan                      # no cell (a gap the walls leave)
    h[8:12, 14:16] = -1.4                        # a bit between them: no level
    c, g, ii, jj = _cells(h)
    a = np.nonzero(h[ii, jj] == -6.0)[0]
    b = np.nonzero(h[ii, jj] == -12.0)[0]
    lab, _ps = label_pieces(c, g, 0.0, [(-12.0, b), (-6.0, a)], KW)
    assert (lab[(jj >= 14) & (jj < 16) & (ii >= 8) & (ii < 12)] != ROOT).all()


def test_a_floor_walled_off_from_its_level_is_the_levels_not_the_roots():
    """A garage floor 1.8 m over its group's lower level (-11), ringed by
    wall feet hanging past the level's storey (-15.4) and touching the root
    only through them: the remainder joins the level it reads nearest,
    never the root 9 m over it (lane llevelkatl)."""
    h = np.full((30, 40), np.nan)
    surf = np.ones_like(h, bool)
    h[:, :8] = 0.0                               # the root (the terminal)
    h[:, 8:12] = -11.0                           # the level (the curb road deck)
    h[2:28, 14:38] = -15.4                       # the garage's wall feet
    surf[2:28, 14:38] = False
    h[4:26, 16:36] = -9.2                        # its floor
    surf[4:26, 16:36] = True
    h[2:28, 12:14] = -15.4                       # the walls touch the level ...
    surf[2:28, 12:14] = False
    h[0:2, 8:40] = -15.4                         # ... and the root's cells
    surf[0:2, 8:40] = False
    c, g, ii, jj = _cells(h, surf)
    lv = np.nonzero(h[ii, jj] == -11.0)[0]
    lab, ps = label_pieces(c, g, 0.0, [(-11.0, lv)], KW)
    floor = (ii >= 4) & (ii < 26) & (jj >= 16) & (jj < 36)
    assert (lab[floor] == 0).all()
    assert (lab[jj < 8] == ROOT).all()


def test_a_remainder_reading_at_the_root_stays_the_roots():
    """A remainder 1 m under the root beside a level 11 m down joins the
    root (the nearest), as before."""
    h = np.zeros((12, 30))
    h[:, 10:20] = -1.0
    h[:, 20:] = -11.0
    c, g, ii, jj = _cells(h)
    lv = np.nonzero(jj >= 20)[0]
    lab, _ps = label_pieces(c, g, 0.0, [(-11.0, lv)], KW)
    assert (lab[(jj >= 10) & (jj < 20)] == ROOT).all()
