"""§5a FEASIBILITY BEFORE THE SOLVE — an infeasible hard set is NAMED, never
solved (flat-pad spec v2 §5a; owner RULINGS 2026-09-30be, ratified 30bf).

What minted the 30ba cliffs: the promoted hard set across ``dsf:objpav402``
was a conflict between LAWS (pad holds vs the apron cap vs runway Bands),
and the augmented Lagrangian paid the infeasible relief on the two
cheapest welded pairs (7.33 / 7.13 m).  So, in ``design._solve_stage``
after ``assemble`` and before the QP, the HARD rows alone go through the
existing elastic LP (``project._relax_lp``, HiGHS ``min Σ w·s``,
``A x − s ≤ b``, ``s ≥ 0``), EVERY hard row elastic.  A row whose relaxation exceeds ``hard_tol_m`` is a LAW CONFLICT:

  * THE HIERARCHY (``[design] hard_conflict_tiers`` / ``_ranks``): runway
    (pins, K, caps, flex Bands) > taxi caps > apron cap > pad hold /
    plateau.  The LP prices a tier's relaxation ``hard_conflict_tier_ratio``
    times its lower neighbour's, so the relaxation lands on the LOWEST tier
    a conflict contains (equal rank: the fewer rows — ``min Σ s``).  The
    runway tier is the dearest; a runway row still relaxed beyond
    ``hard_tol_m`` is a §7 STOP: NAMED (``runway_conflict``) and never
    demoted — it stays hard, and the runway machinery that already owns a
    runway's own infeasibility (the projection's elastic arm, the pin
    yield) acts on it as before (lane apronhard: raising here broke five
    standing twins of that machinery — a deviation from the brief's
    "raises", reported for the spec author).  (The
    runway tier was first held INELASTIC: measured at HECA pass 1b the LP
    then read Infeasible while the all-elastic read relaxed no runway row
    beyond ``hard_tol_m`` — a sub-tolerance runway residual, not a law
    conflict.)
  * THE RELAXED ROWS (``s_i > hard_tol_m``) — and only they — are demoted
    to priced (the law's target weight) for this solve; every other hard
    row stays hard.  Each is reported (``hard_conflict``): the row's law,
    the laws it conflicts with (the LP's dual SUPPORT in its connected
    component: the rows the relaxation leans on), its site and ``s_i``.

The DEM trend is never hard, so never in a conflict (30be).  Reads only
the assembled problem; prices nothing; edits no generator.
"""
from __future__ import annotations

import dataclasses as _dc
import time
import typing as _t

import numpy as np
import scipy.sparse as sp

from ..law import Law
from ..law.tables import design as design_law
from ..law.tables import is_rigid_role
from ..model.planar import PlanarMap, pad_block
from .design_report import row_metre_scale
from .design_roles import HeadTest, ruling_head

__all__ = ["ConflictReport", "LpMemo", "tier_of", "row_tiers", "cap_seniority",
           "SIDE_RANKED_HEADS",
           "check_hard_set", "canonical_rank",
           "shipped_conflicts", "publish_stages", "demote_conflicts",
           "apron_hard_rows", "source_face", "published",
           "promote_missed", "runway_after"]

@_dc.dataclass
class ConflictReport:
    """One stage's feasibility check (§5a)."""

    rows: int = 0                      # hard rows the LP read (carrying a column)
    relaxed: int = 0                   # rows relaxed = the conflict count
    lp_wall_s: float = 0.0
    status: str = ""
    over_budget: bool = False
    by_head: dict = _dc.field(default_factory=dict)        # relaxed rows per head
    worst_by_head: dict = _dc.field(default_factory=dict)  # worst relaxation (m) per head
    by_tier: dict = _dc.field(default_factory=dict)        # relaxed rows per tier
    support_by_head: dict = _dc.field(default_factory=dict)  # opposing rows per head
    conflicts: list = _dc.field(default_factory=list)      # one record per relaxed row
    #: §7 STOP: RUNWAY rows the LP relaxed beyond ``hard_tol_m`` — never
    #: demoted (they stay hard; the runway projection / pin yield / elastic
    #: arm own a runway's infeasibility), named here and in the line
    runway_conflict: int = 0
    runway_rows: list = _dc.field(default_factory=list)
    runway_idx: list = _dc.field(default_factory=list)     # their ``one`` indices
    #: RULINGS 2026-09-30bj (1): the runway-conflict rows' worst residual
    #: AFTER the projection — > ``hard_tol_m`` is the §7 STOP, else a report
    runway_after_m: float = 0.0
    runway_stop: bool = False
    #: RULINGS 2026-09-30bj: priced strict body chords the solve missed,
    #: promoted to hard pair by pair before the multiplier rounds
    promoted_on_miss: int = 0
    #: §61 (5) THE TIE-BREAK among equal optima: what the second LP did
    #: ("canonical" = its set was taken; "" = nothing was relaxed, so there
    #: was nothing to choose) and its wall, which ``lp_wall_s`` includes
    tie_break: str = ""
    tie_wall_s: float = 0.0
    #: the tie-broken answer's tier-weighted cost minus the first LP's
    #: (zero to the LP's own precision: the optimum is untouched)
    tie_cost_delta: float = 0.0
    #: #2206 step 4: the LP's answer was an earlier stage-1 pass's, read
    #: on the identical hard set (:class:`LpMemo`); ``lp_wall_s`` is then
    #: the key's seconds
    lp_memo: bool = False

    def as_dict(self) -> dict[str, _t.Any]:
        return {"rows": self.rows, "relaxed": self.relaxed,
                "lp_wall_s": round(self.lp_wall_s, 3), "status": self.status,
                "over_budget": self.over_budget, "by_head": dict(self.by_head),
                "worst_by_head": {h: round(float(w), 4)
                                  for h, w in self.worst_by_head.items()},
                "by_tier": dict(self.by_tier),
                "support_by_head": dict(self.support_by_head),
                "runway_conflict": self.runway_conflict,
                "runway_rows": list(self.runway_rows),
                "runway_after_m": round(self.runway_after_m, 4),
                "runway_stop": self.runway_stop,
                "promoted_on_miss": self.promoted_on_miss,
                "tie_break": self.tie_break,
                "tie_wall_s": round(self.tie_wall_s, 3),
                "tie_cost_delta": float(f"{self.tie_cost_delta:.6g}"),
                "lp_memo": self.lp_memo}

    def by_head_line(self) -> str:
        """The relaxed rows BY HEAD, count and worst metre (spec §55 (5))."""
        return "; ".join(
            f"{h}: {n} (worst {self.worst_by_head.get(h, 0.0):.2f} m)"
            for h, n in sorted(self.by_head.items(), key=lambda kv: (-kv[1], kv[0]))) \
            or "none relaxed"

    def line(self) -> str:
        return (f"hard set feasibility (§5a): {self.rows} hard rows, LP "
                f"{self.lp_wall_s:.2f} s ({self.status}"
                + (f"; tie-break {self.tie_break}, {self.tie_wall_s:.2f} s"
                   if self.tie_break else "") + ")"
                + (" OVER BUDGET" if self.over_budget else "")
                + (", memo" if self.lp_memo else "")
                + f", {self.relaxed} relaxed"
                + (f" {dict(sorted(self.by_tier.items()))}" if self.relaxed else "")
                + (f"; {self.runway_conflict} RUNWAY row(s) in a law conflict, "
                   f"kept hard: {self.runway_rows[:3]}" if self.runway_conflict else "")
                + (f"; {self.promoted_on_miss} missed body chord(s) promoted"
                   if self.promoted_on_miss else ""))


def tier_of(law: Law) -> dict[str, int]:
    """Ruling HEAD -> its tier index (0 = the runway, the highest)."""
    d = design_law(law)
    return {h: t for t, heads in enumerate(d.hard_conflict_ranks) for h in heads}


#: THE PAVEMENT CEILINGS RANK BY THE SIDE THEY STAND ON (spec §63; owner
#: RULINGS 2026-10-09j (1): "apron, taxiway, and pads all take precedence
#: over roads"; 09d (1): pavement touching a pad grades inside its OWN cap).
#: ``[design] hard_conflict_ranks`` lists these heads in the TAXI tier (30bj
#: (6)) — their rank on AIRSIDE pavement.  A row of one of them standing on
#: a GROUNDSIDE vertex (a lot's or a road's own ceiling) ranks in the
#: groundside tier, below a pad's plane: measured HECA ``building59`` (lane
#: weld63, M2), a lot welded to the pad's rim relaxed the PAD's plane
#: (``pad_slope_max ceiling`` 3 -> 20 relaxed rows) instead of its own cap.
SIDE_RANKED_HEADS = ("rulesets.common.pavement_max_grade ceiling",
                     "rulesets.common.road_max_grade pavement fallback")
#: the tier of ``[design] hard_conflict_tiers`` a groundside row of a
#: :data:`SIDE_RANKED_HEADS` head takes
GROUNDSIDE_TIER = "groundside"


def row_tiers(planar: PlanarMap, law: Law, one: list, rows: np.ndarray,
              heads: _t.Sequence[str]) -> np.ndarray:
    """THE RANK OF EACH HARD ROW — the ONE derivation site (§5a): its head's
    tier in ``[design] hard_conflict_ranks`` (a head the ranks do not know,
    promoted by a register they do not list, ranks with the pads — the last
    tier), except that a :data:`SIDE_RANKED_HEADS` row with a vertex no
    AIRSIDE pavement touches (``role_side`` airside: runway, taxi, apron,
    pad) ranks in :data:`GROUNDSIDE_TIER` — and so does a two-vertex row
    ACROSS A GROUNDSIDE FACE WELDED AT BOTH ENDS: both vertices are touched
    by airside pavement (a pad's rim at one end, an apron's edge at the
    other), yet the only faces they share are groundside pavement, so the
    row is that road's or lot's own grade cap between two welds (owner
    RULINGS 2026-10-10a (2) (b): the pad keeps its seat, the ROAD takes the
    grade).  MEASURED at HECA ``building36`` (30.11685, 31.38175, lane
    padfix): a road welded to the pad's corner and to an apron 4.7 m on,
    0.49 m apart in level — read by its vertices alone the road's ceiling
    kept the taxi rank and the LP relaxed the PAD's two hold rows (0.245 /
    0.250 m) instead.  A row over airside vertices that share an airside
    face keeps its head's rank."""
    from ..law.tables import pavement_roles, role_side
    d = design_law(law)
    tiers = tier_of(law)
    n_t = len(d.hard_conflict_tiers)
    gs = list(d.hard_conflict_tiers).index(GROUNDSIDE_TIER)
    air = frozenset(r for r in pavement_roles(law) if role_side(law, r) == "airside")
    side_ranked = frozenset(SIDE_RANKED_HEADS)
    on_air: dict[int, bool] = {}

    def _airside(v: int) -> bool:
        got = on_air.get(v)
        if got is None:
            got = on_air[v] = (v in planar.vertices
                               and any(r in air for r in planar.roles_at(v)))
        return got
    pav = frozenset(pavement_roles(law))

    def _across_groundside(terms: _t.Sequence[tuple[int, float]]) -> bool:
        """The two vertices share pavement faces, none of them airside."""
        if len(terms) != 2:
            return False
        a, b = (planar.vertices[int(v)] for v, _c in terms)
        roles = [planar.faces[f].role
                 for f in set(a.incident_faces) & set(b.incident_faces)]
        shared = [r for r in roles if r in pav]
        return bool(shared) and not any(r in air for r in shared)
    out = np.empty(len(heads), dtype=np.int64)
    for i, h in enumerate(heads):
        t = tiers.get(h, n_t - 1)
        if h in side_ranked and t < gs:
            terms = one[int(rows[i])][0]
            if (not all(_airside(int(v)) for v, _c in terms)
                    or _across_groundside(terms)):
                t = gs
        out[i] = t
    return out


def cap_seniority(law: Law, heads: _t.Sequence[str], tiers: np.ndarray
                  ) -> np.ndarray:
    """THE PRICE EXPONENT EACH ROW ADDS TO ITS TIER'S (0 or one HALF tier).
    A :data:`SIDE_RANKED_HEADS` row that :func:`row_tiers` ranked in
    :data:`GROUNDSIDE_TIER` is a lot's or a road's own GRADE CAP.  It left
    the taxi tier so that it never outranks a pad (09j (1)); it did not
    thereby become the equal of the rows it has always been senior to — the
    road's ramp ceiling, its cross-section, the gap rows (``[design]
    hard_conflict_ranks``: the taxi tier above the groundside tier).
    Priced equal, the LP split a ramp's misfit between the two and let the
    ROAD exceed its cap with no pad near it (measured HECA, lane
    weldverify, ``dsf:objpav405`` at 30.1390670, 31.4100643: ramp ceiling
    5.63 m relaxed -> 4.62 m with the cap relaxed 2.28 m; census
    ``pavement_over_road_cap`` standing rows 4 -> 19, worst 5.90 m over
    55.8 m).  Half a tier (``sqrt(hard_conflict_tier_ratio)``) keeps it
    under every pad row and over its own tier's rows, with no tier added
    to the ladder (the LP's cost range is the ladder's length).

    A head of ``[design] hard_conflict_yield_first`` (owner RULINGS
    2026-11-05a; the 11-05 15:09Z yield order "runway is #1 (last to
    bend)") is priced HALF A TIER UNDER THE LAST TIER, whatever its own:
    under the runway's first hold, so the taxi centreline exceeds its grade
    before a runway is pulled off its profile to spare it."""
    d = design_law(law)
    gs = list(d.hard_conflict_tiers).index(GROUNDSIDE_TIER)
    n_t = len(d.hard_conflict_tiers)
    side_ranked = frozenset(SIDE_RANKED_HEADS)
    first = frozenset(d.hard_conflict_yield_first)
    return np.array([-(n_t - 1 - int(t)) - 0.5 if h in first
                     else 0.5 if (h in side_ranked and int(t) == gs) else 0.0
                     for h, t in zip(heads, tiers)], dtype=float)


def _site(planar: PlanarMap, terms: _t.Sequence[tuple[int, float]]) -> list[float]:
    keys = [planar.vertices[int(v)].key for v, _c in terms
            if int(v) in planar.vertices]
    if not keys:
        return []
    return [round(sum(float(k[0]) for k in keys) / len(keys), 11),
            round(sum(float(k[1]) for k in keys) / len(keys), 11)]


def canonical_rank(planar: PlanarMap, one: list, rows: np.ndarray,
                   heads: _t.Sequence[str]) -> np.ndarray:
    """Each of ``rows`` (indices into ``one``) -> its 1-based POSITION IN
    CANONICAL ORDER (spec §61 (5)): by its vertices' 11-dp lat/lon keys —
    the identity the whole engine joins on — then its ruling head, then its
    own coefficients and bound.  A function of the row, never of where it
    stands in ``one``: two rows that read the same share a rank."""
    nv = len(planar.vertices)
    keys = np.array([planar.vertices[i].key for i in range(nv)], dtype=float)
    vr = np.full(nv + 1, nv, dtype=np.int64)     # [nv]: a vertex off the map
    vr[np.lexsort((keys[:, 1], keys[:, 0]))] = np.arange(nv, dtype=np.int64)
    terms = [one[int(k)][0] for k in rows]
    lens = np.fromiter((len(t) for t in terms), dtype=np.int64, count=len(terms))
    total = int(lens.sum())
    v = vr[np.clip(np.fromiter((int(u) for t in terms for u, _c in t),
                               dtype=np.int64, count=total), 0, nv)]
    c = np.fromiter((float(w) for t in terms for _u, w in t), dtype=float,
                    count=total)
    at = np.concatenate(([0], np.cumsum(lens)[:-1]))
    head_rank = {h: i for i, h in enumerate(sorted(set(heads)))}
    cols = (np.fromiter((float(one[int(k)][1]) for k in rows), dtype=float,
                        count=len(terms)),                 # the bound
            np.add.reduceat(c * (v + 1), at),              # which way it reads
            np.fromiter((head_rank[h] for h in heads), dtype=np.int64,
                        count=len(terms)),
            np.add.reduceat(v, at), np.maximum.reduceat(v, at),
            np.minimum.reduceat(v, at))                    # primary: the site
    order = np.lexsort(cols)
    new = np.ones(order.size, dtype=bool)
    if order.size > 1:
        same = np.ones(order.size - 1, dtype=bool)
        for col in cols:
            same &= col[order[1:]] == col[order[:-1]]
        new[1:] = ~same
    rank = np.empty(order.size, dtype=np.int64)
    rank[order] = np.cumsum(new)
    return rank


class LpMemo:
    """THE §5a LP'S ANSWERS ACROSS STAGE-1 PASSES (#2206 step 4).  Stage 1
    is solved three or four times (pass 1a, the trend retarget, pass 1b,
    the hold retarget) and a retarget moves trend TARGETS only — never a
    hard row — so the LP reads the same hard set again.  An answer is
    reused only when EVERYTHING the LP and its tie-break read is the same:
    the scaled hard rows (matrix and bound), their prices and tolerances,
    and the canonical rank's inputs (each row's vertices, coefficients, raw
    bound and head, over the SAME vertex table).  The answer is then the
    one the LP would return: identical inputs, one deterministic solver.
    The rows' positions in ``one`` are never keyed: they are re-read."""

    def __init__(self) -> None:
        self._got: dict[str, tuple] = {}
        self.hits = 0

    @staticmethod
    def key(Am: sp.csr_matrix, bm: np.ndarray, cost: np.ndarray, tol: float,
            one: list, rows: np.ndarray, heads: _t.Sequence[str]) -> str:
        """The digest of everything :func:`check_hard_set`'s LP reads."""
        import hashlib
        h = hashlib.blake2b(digest_size=20)
        for arr in (np.asarray(Am.shape, np.int64), Am.indptr.astype(np.int64),
                    Am.indices.astype(np.int64), np.asarray(Am.data, float),
                    np.asarray(bm, float), np.asarray(cost, float),
                    np.asarray([tol], float)):
            h.update(np.ascontiguousarray(arr).tobytes())
            h.update(b"|")
        terms = [one[int(k)][0] for k in rows]
        h.update(np.fromiter((len(t) for t in terms), np.int64, len(terms)).tobytes())
        h.update(np.fromiter((int(u) for t in terms for u, _c in t), np.int64).tobytes())
        h.update(np.fromiter((float(c) for t in terms for _u, c in t), float).tobytes())
        h.update(np.fromiter((float(one[int(k)][1]) for k in rows), float,
                             rows.size).tobytes())
        h.update("\x00".join(heads).encode())
        return h.hexdigest()

    def get(self, key: str, vertices: _t.Any) -> "tuple | None":
        got = self._got.get(key)
        if got is None or got[0] is not vertices:
            return None
        self.hits += 1
        return got[1]

    def put(self, key: str, vertices: _t.Any, answer: tuple) -> None:
        self._got[key] = (vertices, answer)


def check_hard_set(planar: PlanarMap, law: Law, one: list, hard_i: np.ndarray,
                   A: sp.csr_matrix, b: np.ndarray, *, stage: str = "",
                   verbose: bool = False, memo: "LpMemo | None" = None
                   ) -> tuple[np.ndarray, ConflictReport]:
    """The §5a check over the hard rows ``hard_i`` (indices into ``one``)
    of the stage's one-sided stack ``A x ≤ b`` (the FULL rows — leaders
    included, unscaled — over the reduced columns).  Returns the indices of
    ``one`` to DEMOTE (the relaxed rows, never a runway row) and the
    report.  ``memo``: the stage-1 passes' :class:`LpMemo`."""
    from .project import _relax_lp
    d = design_law(law)
    rep = ConflictReport()
    tol = float(d.hard_tol_m)
    hard_i = np.asarray(hard_i, dtype=np.int64)
    if not hard_i.size:
        rep.status = "no hard rows"
        return np.zeros(0, dtype=np.int64), rep
    Ah = A[hard_i].tocsr()
    keep = np.asarray(abs(Ah).sum(axis=1)).ravel() > 0.0   # else a constant
    rows = hard_i[keep]
    Ah = Ah[keep]
    rep.rows = int(rows.size)
    if not rows.size:
        rep.status = "no hard row carries a column"
        return np.zeros(0, dtype=np.int64), rep
    sc = np.fromiter((row_metre_scale(one[int(k)][0]) for k in rows),
                     dtype=float, count=rows.size)
    Am = (sp.diags(sc) @ Ah).tocsr()
    bm = sc * np.asarray(b, float)[rows]
    n_t = len(d.hard_conflict_tiers)
    heads = [ruling_head(one[int(k)][2]) for k in rows]
    t_row = row_tiers(planar, law, one, rows, heads)
    ratio = float(d.hard_conflict_tier_ratio)
    # EVERY hard row elastic (§5a (a)), priced by its tier: the runway's
    # relaxation costs ``ratio`` times the taxi's, and so on down — a
    # runway row that still carries slack over ``hard_tol_m`` is a STOP
    cost = ratio ** ((n_t - 1 - t_row).astype(float)
                     + cap_seniority(law, heads, t_row))
    duals: list = []
    tie: dict = {}
    t0 = time.perf_counter()
    key = None if memo is None else LpMemo.key(Am, bm, cost, tol, one, rows, heads)
    got = None if key is None else memo.get(key, planar.vertices)
    if got is not None:
        s, st, duals, tie = got
        rep.lp_memo = True
    else:
        # §61 (5): among EQUAL optima the relaxation set earliest in CANONICAL
        # order is chosen — a function of the geometry, never of the row order
        s, st = _relax_lp(Am, bm, np.ones(rows.size, bool), verbose, cost=cost,
                          duals=duals, dual_form=True, tie_tol=tol,
                          tie_rank=lambda: canonical_rank(planar, one, rows, heads),
                          info=tie)
        if key is not None:
            memo.put(key, planar.vertices, (s, st, list(duals), dict(tie)))
    rep.lp_wall_s = time.perf_counter() - t0
    rep.status = st
    rep.tie_break = str(tie.get("tie", ""))
    rep.tie_wall_s = 0.0 if rep.lp_memo else float(tie.get("tie_wall_s", 0.0))
    rep.tie_cost_delta = float(tie.get("tie_cost_delta", 0.0))
    rep.over_budget = rep.lp_wall_s > float(d.hard_conflict_lp_budget_s)
    if st != "optimal":                 # named, nothing demoted
        return np.zeros(0, dtype=np.int64), rep
    bad = np.flatnonzero((s > tol) & (t_row == 0))
    rep.runway_conflict = int(bad.size)
    rep.runway_rows = [f"{heads[i]} at {_site(planar, one[int(rows[i])][0])} "
                       f"s={s[i]:.3f} m" for i in bad[:8]]
    rep.runway_idx = [int(rows[i]) for i in bad]
    rel = np.flatnonzero((s > tol) & (t_row > 0))
    rep.relaxed = int(rel.size)
    if not rel.size:
        return np.zeros(0, dtype=np.int64), rep
    # THE CONFLICT'S SUPPORT: the rows the optimum leans on (non-zero dual)
    # plus the relaxed rows, grouped by shared columns — each relaxed row's
    # opposing laws are the support rows of its own component
    y = duals[0] if duals else np.zeros(rows.size)
    sup = np.flatnonzero((np.abs(y) > 1e-9) | (s > tol))
    sub = Am[sup]
    inc = sp.csr_matrix((np.ones(sub.nnz), sub.indices, sub.indptr),
                        shape=sub.shape)
    from scipy.sparse.csgraph import connected_components
    adj = (inc @ inc.T).tocsr()
    _nc, lab = connected_components(adj, directed=False)
    comp_of = {int(sup[j]): int(lab[j]) for j in range(sup.size)}
    by_comp: dict[int, dict[str, int]] = {}
    for j in range(sup.size):
        i = int(sup[j])
        if s[i] > tol:
            continue
        c = by_comp.setdefault(int(lab[j]), {})
        c[heads[i]] = c.get(heads[i], 0) + 1
        rep.support_by_head[heads[i]] = rep.support_by_head.get(heads[i], 0) + 1
    names_t = list(d.hard_conflict_tiers)
    pads = _component_pads(planar, law, one, rows, sup, lab)
    for i in rel:
        i = int(i)
        k = int(rows[i])
        terms, _hi, row = one[k]
        h = heads[i]
        rep.by_head[h] = rep.by_head.get(h, 0) + 1
        rep.worst_by_head[h] = max(rep.worst_by_head.get(h, 0.0), float(s[i]))
        tn = names_t[int(t_row[i])]
        rep.by_tier[tn] = rep.by_tier.get(tn, 0) + 1
        against = by_comp.get(comp_of.get(i, -1), {})
        rep.conflicts.append({
            "row": h, "ruling": row.source.ruling[:120], "tier": tn,
            "against": dict(sorted(against.items(), key=lambda kv: -kv[1])[:6]),
            "site": _site(planar, terms), "s_m": round(float(s[i]), 4),
            "stage": stage,
            "vertices": [list(planar.vertices[int(v)].key) for v, _c in terms
                         if int(v) in planar.vertices][:4],
            "inputs": [str(t) for t in (row.source.inputs or ())][:3],
            "component": comp_of.get(i, -1), "pads": pads.get(comp_of.get(i, -1), [])})
    return rows[rel], rep


def _component_pads(planar: PlanarMap, law: Law, one: list, rows: np.ndarray,
                    sup: np.ndarray, lab: np.ndarray) -> dict[int, list[str]]:
    """``{component: the pad blocks its rows stand on}``: the rigid pads
    (a seat of record) among a conflict's holders, so a relaxed row is named
    with the pad that held it (``pipeline/wide_place.pad_held_lines``)."""
    rigid: dict[str, bool] = {}
    out: dict[int, set[str]] = {}
    faces = getattr(planar, "faces", None) or {}
    for j in range(sup.size):
        for v, _c in one[int(rows[int(sup[j])])][0]:
            q = planar.vertices.get(int(v))
            for f in (faces.get(k) for k in getattr(q, "incident_faces", ())):
                if f is not None and f.role not in rigid:
                    rigid[f.role] = _rigid(law, f.role)
                if f is not None and rigid[f.role]:
                    out.setdefault(int(lab[j]), set()).add(pad_block(getattr(f, "ref", "")))
    return {c: sorted(b)[:8] for c, b in out.items()}


def _rigid(law: Law, role: str) -> bool:
    try:
        return is_rigid_role(law, role)
    except (KeyError, AttributeError):
        return False


def shipped_conflicts(*reps: _t.Any) -> list[dict[str, _t.Any]]:
    """The SHIPPED surface's ``hard_conflict`` records (the sidecar key) —
    every conflict of the final stages' reports, in stage order, copied.
    ``solve_design`` returns them as ``DesignReport.hard_conflict``
    (v2-stage-cache spec §3b: a record field, no module global).

    A relaxed RUNWAY-FIRST hold (``solve/runway_first``, RULINGS 2026-11-02a
    (4)) is not a law conflict: it is the bend the owner allows where the
    network needs it, reported as the runway's bend (``stages["stage0"]``)."""
    from .runway_first import HOLD_RULING
    feas = [getattr(r, "hard_feasibility", None) for r in reps]
    return [dict(c) for f in feas if f is not None for c in f.conflicts
            if c.get("row") != HOLD_RULING]


def publish_stages(*reps: _t.Any, pass1a: "dict | None" = None,
                   law: Law | None = None) -> "dict | None":
    """Judge the SHIPPED surface's stages — the final stage 1's and stage
    2's reports (pass 1a's stay in its own stage record) — and return the
    first report's ``as_dict`` (the stage-1 record); their conflicts are
    :func:`shipped_conflicts`.  With ``pass1a``
    (its record) and ``law``, every stage-1 LP is judged against §5a's
    budget, min(``hard_conflict_lp_budget_s``, ``_share`` x pass 1a's wall)
    (RULINGS 2026-09-30bj)."""
    feas = [getattr(r, "hard_feasibility", None) for r in reps]
    if pass1a is not None and law is not None:
        d = design_law(law)
        budget = min(float(d.hard_conflict_lp_budget_s),
                     float(d.hard_conflict_lp_budget_share) * float(pass1a.get("wall_s", 0.0)))
        pass1a["lp_budget_s"] = round(budget, 3)
        hf = pass1a.get("hard_feasibility") or {}
        if hf:
            hf["over_budget"] = float(hf.get("lp_wall_s", 0.0)) > budget
        if feas and feas[0] is not None:
            feas[0].over_budget = feas[0].lp_wall_s > budget
    return feas[0].as_dict() if feas and feas[0] is not None else None


def demote_conflicts(planar: PlanarMap, law: Law, base: _t.Any,
                     A: sp.csr_matrix, b: np.ndarray, rep: _t.Any, *,
                     stage: str = "", verbose: bool = False,
                     memo: "LpMemo | None" = None) -> None:
    """§5a in ``design._solve_stage`` after ``assemble``, before the QP:
    the hard rows alone (the FULL rows, leaders in — before the one-way
    split) through :func:`check_hard_set`; the relaxed rows leave
    ``base.hard`` (priced for this solve), the report lands in
    ``rep.hard_feasibility``."""
    if not base.hard:
        return
    demote, rep.hard_feasibility = check_hard_set(
        planar, law, base.one, np.asarray(base.hard, dtype=np.int64), A, b,
        stage=stage, verbose=verbose, memo=memo)
    if demote.size:
        gone = set(int(k) for k in demote)
        base.hard = [k for k in base.hard if k not in gone]
    f = rep.hard_feasibility
    if verbose or f.relaxed or f.over_budget or f.runway_conflict:
        print(f"    [design] {f.line()}")


def source_face(row: _t.Any) -> int | None:
    """The face id a row's ``Source`` cites (``face:<id>``), or ``None``."""
    for tag in getattr(row.source, "inputs", ()) or ():
        if isinstance(tag, str) and tag.startswith("face:"):
            try:
                return int(tag[5:])
            except ValueError:
                return None
    return None


def apron_hard_rows(planar: PlanarMap, law: Law) -> _t.Callable[[_t.Any], bool]:
    """§5 THE APRON CAP IS HARD EVERYWHERE (owner RULINGS 2026-09-30be /
    30bf): the apron-only heads are in ``hard_rulings``; a row whose head is
    in ``apron_hard_rulings`` (the role-agnostic ``plane_gradient``) is hard
    where its source face has a role in ``apron_hard_roles``.  Returns that
    predicate (``design.assemble``'s filter)."""
    d = design_law(law)
    heads = frozenset(d.apron_hard_rulings)
    roles = frozenset(d.apron_hard_roles)
    faces = frozenset(fid for fid, f in planar.faces.items()
                      if f.role in roles) if heads else frozenset()
    if not faces:
        return lambda row: False
    return lambda row: ruling_head(row) in heads and source_face(row) in faces


def published(sol: _t.Any, rep: _t.Any) -> tuple[_t.Any, _t.Any]:
    """The single solve's answer, its conflicts on its report (§5a)."""
    rep.hard_conflict = shipped_conflicts(rep)
    return sol, rep


def _carries_a_column(red: _t.Any, terms: _t.Sequence[tuple[int, float]]) -> bool:
    """Does this law row have anything the solve can MOVE? (lane
    ``v2settle``, spec §20a.)

    The reduced row, not the raw terms: a foot on a fixed vertex (a ``Pin``,
    a threshold, a DEM fix, a §20b stage substitution) folds into the
    right-hand side, and two feet of one rigid ``Flat`` group share a
    column — so a ±1 pair over that group cancels to nothing.  Either way
    the row's residual is a CONSTANT of the surface: it can be reported,
    never enforced.  Same accumulation as :meth:`_Rows.add`, which is what
    decides whether the row reaches the matrix at all."""
    acc: dict[int, float] = {}
    for vid, coef in terms:
        col = int(red.col[vid])
        if col >= 0:
            acc[col] = acc.get(col, 0.0) + coef
    return any(c != 0.0 for c in acc.values())


def promote_missed(one: list, hard_i: np.ndarray, A: sp.csr_matrix, b: np.ndarray,
                   lead: "sp.csr_matrix | None", x: "np.ndarray | None", law: Law,
                   rep: _t.Any) -> tuple[np.ndarray, np.ndarray]:
    """RULINGS 2026-09-30bj (#149 disposition): the STRICT body chords are
    PRICED; a row of ``apron_promote_on_miss_rulings`` the solve's iterate
    ``x`` leaves violated beyond ``hard_tol_m`` (in its own metres) is
    promoted to HARD — exactly those pairs, never the family.  Returns
    their ``one`` indices and the per-row metre scale the caller applies
    (1 elsewhere); records the count in ``rep.hard_feasibility``."""
    d = design_law(law)
    heads = frozenset(d.apron_promote_on_miss_rulings)
    none = (np.zeros(0, dtype=np.int64), np.ones(A.shape[0]))
    if not heads or x is None:
        return none
    hard = set(int(k) for k in hard_i)
    # #1951: the head test per RULING STRING, read once (the generator ran
    # ``ruling_head`` on every one-sided side — 18 M at KMCI — per stage)
    is_head = HeadTest(heads)
    cand = np.fromiter((k for k, (_t_, _h, row) in enumerate(one)
                        if is_head[row.source.ruling] and k not in hard), dtype=np.int64)
    if not cand.size:
        return none
    raw = np.asarray(A[cand] @ x).ravel() - b[cand]
    if lead is not None:
        raw = raw + np.asarray(lead[cand] @ x).ravel()
    sc = np.fromiter((row_metre_scale(one[int(k)][0]) for k in cand), float, cand.size)
    rowsum = np.asarray(abs(A[cand]).sum(axis=1)).ravel()
    miss = cand[(raw * sc > float(d.hard_tol_m)) & (rowsum > 0.0)]
    f = getattr(rep, "hard_feasibility", None)
    if f is not None:
        f.promoted_on_miss = int(miss.size)
    out = np.ones(A.shape[0])
    if miss.size:
        out[miss] = 2.0 / np.asarray(abs(A[miss]).sum(axis=1)).ravel()
    return miss, out


def runway_after(rep: _t.Any, one: list, z: np.ndarray, law: Law) -> None:
    """RULINGS 2026-09-30bj (1): read the runway-conflict rows AFTER the
    projection — their worst residual in metres; over ``hard_tol_m`` it is
    the §7 STOP (flagged and printed, the runway machinery's own exit
    stands), at or under it a report."""
    f = getattr(rep, "hard_feasibility", None)
    if f is None or not f.runway_idx:
        return
    worst = 0.0
    for k in f.runway_idx:
        terms, hi, _row = one[int(k)]
        v = (sum(c * float(z[int(vid)]) for vid, c in terms) - float(hi)) * row_metre_scale(terms)
        worst = max(worst, v)
    f.runway_after_m = worst
    f.runway_stop = worst > float(design_law(law).hard_tol_m)
    if f.runway_stop:
        print(f"    [design] §7 STOP (RULINGS 2026-09-30bj (1)): {len(f.runway_idx)} "
              f"runway-conflict row(s) still {worst:.3f} m over after the projection")
