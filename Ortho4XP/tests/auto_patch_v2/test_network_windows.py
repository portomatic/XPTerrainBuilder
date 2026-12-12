"""Twins of ``constraints/pad_road_reach.network_windows`` (spec
``groundside-all-pavement-one-solve-spec-20261212.md`` 3.3, 8 F1 / F4): the
window between two fixed levels is empty exactly when the caps cannot join
them."""
from __future__ import annotations

import pytest

from auto_patch_v2.constraints.pad_road_reach import network_windows


def _line(n: int, step: float, cap: float) -> dict:
    adj: dict = {i: [] for i in range(n)}
    for i in range(n - 1):
        adj[i].append((i + 1, step, cap))
        adj[i + 1].append((i, step, cap))
    return adj


def test_two_levels_the_cap_joins_leave_a_window():
    """20 m apart, 1 m of drop at 10 %: every vertex between has room."""
    win = network_windows(_line(5, 5.0, 0.10), {0: 100.0, 4: 101.0})
    assert set(win) == {1, 2, 3}
    assert all(w.short_m < 0.0 for w in win.values())
    assert (win[2].lo, win[2].hi) == pytest.approx((100.0, 101.0))


def test_two_levels_the_cap_cannot_join_are_proven_apart():
    """20 m apart, 3 m of drop at 10 %: empty everywhere, by the same 1 m,
    with both holders and the whole run named."""
    win = network_windows(_line(5, 5.0, 0.10), {0: 100.0, 4: 103.0})
    for w in win.values():
        assert w.short_m == pytest.approx(1.0)
        assert (w.lo_at, w.hi_at) == (4, 0)
        assert w.lo_run + w.hi_run == pytest.approx(20.0)


def test_a_holder_is_never_walked_through_and_an_unreached_vertex_has_no_window():
    """Vertex 2's level is given: beyond it only its own level counts."""
    adj = _line(5, 5.0, 0.10)
    adj[9] = []
    win = network_windows(adj, {0: 100.0, 2: 150.0})
    assert (win[4].lo, win[4].hi) == pytest.approx((149.0, 151.0))
    assert 9 not in win
