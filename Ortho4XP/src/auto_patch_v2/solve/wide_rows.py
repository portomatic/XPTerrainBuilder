"""THE WIDE ONE-SIDED ROWS ARE BORDERED, NEVER MULTIPLIED OUT (#2440).

A one-sided row with ``k`` entries adds a dense ``k × k`` block to the
normal matrix ``AᵀA`` of every round it is active in.  The pad-level rows
(a level stated as the MEAN of a pad's vertices, a pair of one-sided rows
with ``1/k`` on each) are ``k`` wide: MEASURED, LGAV stage 2 at lonepad6,
one active 2,166-vertex mean row took the normal matrix from 413,218 to
5,209,822 entries and each linear solve from ~20 ms to ~300 ms (OMDB, with
more and wider pads, ~1.5 s), with the active-set rounds unchanged.

Such a row ``a`` is an exact rank-one term ``aᵀa`` — the SAME shape as the
per-body datum ``U`` that ``linear._bordered`` already carries beside the
normal matrix (``[[M, Uᵀ], [U, −I]]``, whose Schur complement onto ``x`` is
``M + UᵀU``).  So the wide rows join that border: every wide row of ``A1``
has ONE border row for the whole QP, carrying ``√w·a`` and its target
``√w·(b − shift)`` while the row is active and explicit zeros while it is
not (its border unknown is then ``0``: the row adds nothing).  The border's
STRUCTURE is the same in every round, so the QP's one fill order
(``solve/fill_order``) holds across rounds.

The matrix solved is ``M + UᵀU + Σ_active wᵢaᵢᵀaᵢ`` exactly as before; only
the order its terms are summed and eliminated in changes, so a solve moves
at rounding level (RULINGS 2026-11-23e/24e, the ``fill_order`` bar).
"""
from __future__ import annotations

import numpy as np
import scipy.sparse as sp

__all__ = ["WIDE_ROW_MIN", "WideRows"]

#: a one-sided row with MORE entries than this is bordered.  A structural
#: constant, not a tuned one: an ordinary row (a grade, a step, a cross
#: section) has 2-24 entries and its ``k²`` block is local mesh fill; a
#: bordered row costs one border column whatever its width.
WIDE_ROW_MIN = 64


class WideRows:
    """The wide rows of one QP's ``A1`` and, per round, their border."""

    def __init__(self, A1: sp.csr_matrix, sw: np.ndarray, bb: np.ndarray) -> None:
        A1 = A1.tocsr()
        width = np.diff(A1.indptr)
        self.rows = rows = np.flatnonzero(width > WIDE_ROW_MIN)
        self.is_wide = np.zeros(int(A1.shape[0]), dtype=bool)
        self.is_wide[rows] = True
        Aw = A1[rows]
        Aw.sort_indices()
        self._ptr, self._idx = Aw.indptr, Aw.indices
        self._data = Aw.data * np.repeat(sw[rows], np.diff(Aw.indptr))
        self._t = sw[rows] * bb[rows]
        self._w = np.diff(Aw.indptr)
        self.n = int(A1.shape[1])

    def __bool__(self) -> bool:
        return bool(self.rows.size)

    def narrow(self, sel: np.ndarray) -> np.ndarray:
        """The active rows multiplied into the normal matrix."""
        return sel[~self.is_wide[sel]] if sel.size else sel

    def border(self, sel: np.ndarray, U: sp.csr_matrix | None,
               c: np.ndarray | None) -> tuple[sp.csr_matrix, np.ndarray]:
        """``(U ; the wide rows)`` and ``(c ; their targets)`` for the round
        whose active rows are ``sel`` — an inactive wide row's border row
        is explicit zeros (the same structure every round)."""
        on = np.isin(self.rows, sel).astype(float)
        B = sp.csr_matrix((self._data * np.repeat(on, self._w), self._idx, self._ptr),
                          shape=(int(self.rows.size), self.n))
        t = self._t * on
        if U is None or not int(U.shape[0]):
            return B, t
        return sp.vstack([U.tocsr(), B], format="csr"), np.concatenate([np.asarray(c, float), t])
