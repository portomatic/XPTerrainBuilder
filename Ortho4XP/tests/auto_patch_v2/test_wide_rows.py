"""Twin for #2440 (``solve/wide_rows``): a QP whose one-sided rows include
WIDE rows (a pad level stated as the mean of many vertices) is solved with
those rows bordered beside the normal matrix, and reaches the minimiser the
multiplied-out normal matrix reaches, at rounding level."""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp

from auto_patch_v2.solve import design_qp
from auto_patch_v2.solve.wide_rows import WIDE_ROW_MIN, WideRows


def _problem(seed: int, n: int = 400):
    rng = np.random.default_rng(seed)
    # a chain of grade rows (always on) and a weak datum per column
    D = sp.diags([np.ones(n - 1), -np.ones(n - 1)], [0, 1], shape=(n - 1, n))
    A0 = sp.vstack([D * 3.0, sp.identity(n) * 0.1], format="csr")
    b0 = np.concatenate([rng.normal(scale=0.05, size=n - 1), 0.1 * rng.normal(size=n)])
    # one-sided rows: steps capped both ways, and two mean-level pairs
    # (``k`` = 300 and 120, wider than WIDE_ROW_MIN) that bind
    caps = sp.vstack([D, -D], format="csr")
    means = []
    tg = []
    for lo, hi, level in ((0, 300, 1.5), (250, 370, -0.7)):
        row = np.zeros(n)
        row[lo:hi] = 1.0 / (hi - lo)
        means += [row, -row]
        tg += [level, -level]
    A1 = sp.vstack([caps, sp.csr_matrix(np.array(means))], format="csr")
    b1 = np.concatenate([np.full(2 * (n - 1), 0.02), tg])
    w = np.concatenate([np.full(2 * (n - 1), 300.0), np.full(len(tg), 3000.0)])
    return A0, b0, A1, b1, w, np.zeros(A1.shape[0])


def _solve(prob, monkeypatch, bordered: bool, U=None, c=None):
    if not bordered:
        monkeypatch.setattr(design_qp, "WideRows", lambda *a, **k: None)
    A0, b0, A1, b1, w, shift = prob
    return design_qp.solve_one_sided(A0, b0, A1, b1, w, shift, None, U, c,
                                     method="normal", solver_tol=1e-10,
                                     solver_max_iter=1000, low_rank="bordered",
                                     rel_tol=1e-12)


def test_wide_rows_found():
    A0, b0, A1, b1, w, shift = _problem(1)
    wr = WideRows(A1, np.sqrt(w), b1 - shift)
    assert wr.rows.size == 4
    assert all(np.diff(A1.indptr)[wr.rows] > WIDE_ROW_MIN)
    B, t = wr.border(wr.rows[:1], None, None)
    assert B.shape == (4, A1.shape[1]) and B.nnz == sum(np.diff(A1.indptr)[wr.rows])
    assert t[1:].tolist() == [0.0, 0.0, 0.0]


def test_bordered_equals_multiplied(monkeypatch):
    for seed in (1, 2, 3):
        prob = _problem(seed)
        new = _solve(prob, monkeypatch, True)
        with monkeypatch.context() as m:
            old = _solve(prob, m, False)
        # rounding level may move a backoff try across ``F``'s comparison
        # (a solve more or less); the minimiser is the same
        assert new.status == old.status == "optimal"
        assert np.abs(new.x - old.x).max() < 1e-6
        assert abs(new.objective - old.objective) <= 1e-9 * abs(old.objective)
        # the mean rows bind: the pad's level is held near its target
        assert abs(new.x[:300].mean() - 1.5) < 0.2


def test_bordered_with_datum(monkeypatch):
    prob = _problem(4)
    n = prob[0].shape[1]
    U = sp.csr_matrix((np.full(50, 0.5), (np.zeros(50, int), np.arange(100, 150))), shape=(1, n))
    c = np.array([0.3])
    new = _solve(prob, monkeypatch, True, U, c)
    with monkeypatch.context() as m:
        old = _solve(prob, m, False, U, c)
    assert np.abs(new.x - old.x).max() < 1e-6
    assert abs(new.objective - old.objective) <= 1e-9 * abs(old.objective)
