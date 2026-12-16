"""A TRIANGULATED SURFACE'S PLANES: its faces grouped where they meet
without a crease (#1883 round 3 A5).

Two faces sharing a plan edge are one plane when their normals differ by
no more than ``crease_deg`` and they meet at one height along that edge (no
step); a crease or a step parts them.  ``planar/object_floor_cells`` cuts a
pack shell's footprint into one cell per plane, so the mesh's harmonic
interior (a planar ring reproduces its plane exactly) IS the shell.

ONE PLANE WITHIN A FIT (``fit_m`` > 0; owner 2026-12-16T19:52Z "simpler
creation", RULINGS 2026-10-08e (B) "the simplest patch that gives the same
terrain"): neighbouring groups whose corners together lie within ``fit_m``
of one least-squares plane are one group — a floor whose feet wander a few
centimetres (a walled trench's floor, read off its walls' feet station by
station) is one plane, never a dozen slivers split at every station.

``geom`` imports nothing of v2.
"""
from __future__ import annotations

import math

import numpy as np

from .union_find import find_root

__all__ = ["plane_fit_m", "plane_groups"]

#: plan coordinates are matched at this precision (a pack repeats a vertex
#: per face; one POSITION is one vertex)
_KEY_DP = 2


def plane_fit_m(faces: np.ndarray) -> float:
    """How far (m, vertically) the corners of ``faces`` ``(n, 3, 3)`` stand
    off their least-squares plane at most (``0`` for one face)."""
    pts = np.asarray(faces, float).reshape(-1, 3)
    if len(pts) <= 3:
        return 0.0
    a = np.c_[pts[:, 0] - pts[:, 0].mean(), pts[:, 1] - pts[:, 1].mean(), np.ones(len(pts))]
    coef, *_ = np.linalg.lstsq(a, pts[:, 2], rcond=None)
    return float(np.abs(a @ coef - pts[:, 2]).max())


def plane_groups(faces: np.ndarray, crease_deg: float, step_m: float,
                 fit_m: float = 0.0) -> list[np.ndarray]:
    """The indices of ``faces`` ``(n, 3, 3)`` per plane (module doc), the
    faces with no plan area left out; largest plan area first.  ``fit_m``
    > 0 also joins neighbouring groups lying within it of one plane."""
    p = np.asarray(faces, float)
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    plan = 0.5 * np.abs(n[:, 2])
    unit = n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    unit[unit[:, 2] < 0.0] *= -1.0
    live = np.flatnonzero(plan > 1e-3)
    parent = {int(i): int(i) for i in live}
    edges: dict[tuple, list[tuple[int, float]]] = {}
    for i in live:
        for a, b in ((0, 1), (1, 2), (2, 0)):
            ka = (round(p[i, a, 0], _KEY_DP), round(p[i, a, 1], _KEY_DP))
            kb = (round(p[i, b, 0], _KEY_DP), round(p[i, b, 1], _KEY_DP))
            key = (ka, kb) if ka <= kb else (kb, ka)
            z = p[i, a, 2] + p[i, b, 2] if ka <= kb else p[i, b, 2] + p[i, a, 2]
            edges.setdefault(key, []).append((int(i), float(z)))
    cos = math.cos(math.radians(crease_deg))
    for share in edges.values():
        for k, (a, za) in enumerate(share):
            for b, zb in share[k + 1:]:
                if abs(float(unit[a] @ unit[b])) >= cos and abs(za - zb) <= 2.0 * step_m:
                    ra, rb = find_root(parent, a), find_root(parent, b)
                    if ra != rb:
                        parent[max(ra, rb)] = min(ra, rb)
    if fit_m > 0.0:
        _join_fitting(p, parent, edges, fit_m, plan)
    groups: dict[int, list[int]] = {}
    for i in live:
        groups.setdefault(find_root(parent, int(i)), []).append(int(i))
    out = [np.asarray(g, dtype=np.int64) for g in groups.values()]
    out.sort(key=lambda g: -float(plan[g].sum()))
    return out


def _join_fitting(p: np.ndarray, parent: dict, edges: dict, fit_m: float,
                  plan: np.ndarray) -> None:
    """Join neighbouring groups of ``parent`` whose faces together lie
    within ``fit_m`` of one plane (module doc): the largest group first
    takes every neighbour that fits, the largest neighbour first."""
    members: dict[int, list[int]] = {}
    for i in parent:
        members.setdefault(find_root(parent, i), []).append(i)
    nbrs: dict[int, set[int]] = {r: set() for r in members}
    for share in edges.values():
        roots = {find_root(parent, a) for a, _z in share}
        for r in roots:
            nbrs[r] |= roots - {r}

    def area(r: int) -> float:
        return float(plan[members[r]].sum())

    for r in sorted(members, key=lambda r: -area(r)):
        if r not in members:
            continue
        tried: set[int] = set()
        while True:
            cand = [q for q in nbrs[r] if q not in tried]
            if not cand:
                break
            q = max(cand, key=area)
            tried.add(q)
            if plane_fit_m(p[members[r] + members[q]]) > fit_m:
                continue
            parent[q] = r
            members[r] += members.pop(q)
            for n in nbrs.pop(q):
                nbrs[n].discard(q)
                if n != r:
                    nbrs[n].add(r)
                    nbrs[r].add(n)
            nbrs[r].discard(r)
