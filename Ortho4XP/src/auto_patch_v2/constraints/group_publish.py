"""THE SEATS READ AT PUBLICATION, ON THE SOLVED SURFACE (review
``docs/specs/beta12-r2-review-20261207.md`` §3, §4 rules 4-6; owner
12-05: the solved height is final; RULINGS 2026-11-13y (3)/(4)/(5)).

Between the stages ``constraints/group_seat`` seats the groups its pins
need (rules 1-3: the door line, a held pad, a groundside group with pads
stage 2 places).  Every other seat is READ HERE, after stage 2, on the
solved design surface ``S`` -- the graded surface's own vertices, read
barycentrically in the planar face under the point (``FaceIndex``: the
graded surface's vertex ids are the planar map's), the nearest face's
edge for a point in a sliver within ``[placement] split_tol_m`` of one
(the mesh carries the faces' edges across it), the DEM only where the
patch has no face that near -- and pins nothing.  The between-stages value of such a
seat is only the estimate the witness rules use.

* ``contacts`` (rule 5: a pad-less ``groundside`` / ``ground`` group, a
  door with no reading on a pad-less group; rule 6: no contact cell, its
  lowest footed parts' centres; a FREE seat stage 2 left without a datum):
  ``z0 = median(S - y)`` over the record's ``contacts``.
* ``isolated`` (§3): ``model/foot_seat.seat`` (the isolated seat's) over
  its lowest contact feet, ``Z = max(median(r), max(r) - motion_step_m)``, ``r = S - y``, once its
  surface witnesses hold: every foot on a patch face (I5 ``no_surface``)
  and off every pad (I5 ``pad``), ``r`` spreading no more than
  ``split_tol_m`` (I6 ``spread``).  A refusal seats it by rule 5 and is
  listed (``refused``).

Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import statistics
import typing as _t

__all__ = ["SolvedReader", "resolve", "seat_before_pads"]


class SolvedReader:
    """``S`` at ``(lat, lon)`` (module doc): ``(z, on a patch face, the
    face's role)``; ``z`` the DEM off the patch, ``None`` off both."""

    def __init__(self, planar: _t.Any, law: _t.Any, surf: _t.Any, airport: _t.Any) -> None:
        from .face_index import FaceIndex
        self.fi = FaceIndex(planar, law)
        self.z = {int(v.id): float(v.z) for v in getattr(surf, "vertices", ()) or ()}
        self.to_xy = airport.frame.transformers()[0]
        self.dem = airport.dem
        self.reach = float(law.tables.structures.placement.split_tol_m)

    def at(self, lat: float, lon: float) -> tuple["float | None", bool, "str | None"]:
        x, y = self.to_xy(float(lon), float(lat))
        p = (float(x), float(y))
        t = [(int(v), float(w)) for v, w in self.fi.terms_at(p) or () if int(v) in self.z]
        tot = sum(w for _v, w in t)
        if t and tot > 0.0:
            return sum(w * self.z[v] for v, w in t) / tot, True, self.fi.role_at(p)
        # A contact in the sliver BETWEEN faces (LDSP: 5.5 cm off a
        # service road whose edge stands 3.8 m above the bare DEM there)
        # stands on the mesh the faces' edges carry across it, not on the
        # DEM: it reads the nearest face within the foot tolerance.
        t = [(int(v), float(w)) for v, w in self.fi.near_terms(p, self.reach) or ()
             if int(v) in self.z]
        tot = sum(w for _v, w in t)
        if t and tot > 0.0:
            return sum(w * self.z[v] for v, w in t) / tot, False, None
        try:
            z = self.dem.z(float(x), float(y))
        except Exception:
            z = None
        return (None if z is None or z != z else float(z)), False, None


def _contacts(rec: _t.Any, read: SolvedReader) -> list[tuple]:
    """``(lat, lon, y, S, on face, role)`` of the record's contact samples."""
    out = []
    for la, lo, y in getattr(rec, "contacts", ()) or ():
        z, face, role = read.at(la, lo)
        if z is not None:
            out.append((float(la), float(lo), float(y), z, face, role))
    return out


def seat_before_pads(rec: _t.Any, read: SolvedReader) -> "float | None":
    """Rule 5 (module doc): ``median(S - y)`` over the record's contacts on
    ``read`` -- the standing surface."""
    got = _contacts(rec, read)
    return float(statistics.median(z - y for _a, _b, y, z, _f, _r in got)) if got else None



def _isolated(rec: _t.Any, read: SolvedReader, law: _t.Any, pads: _t.Container[str]
              ) -> tuple["float | None", str]:
    """``(zero, "")`` or ``(None, the refused witness)`` (module doc)."""
    from ..model.foot_seat import seat
    got = _contacts(rec, read)
    if not got or len(got) < len(getattr(rec, "contacts", ()) or ()) \
            or not all(f for *_x, f, _r in got):
        return None, "no_surface"
    if any(r in pads for *_x, r in got):
        return None, "pad"
    rs = [z - y for _a, _b, y, z, _f, _r in got]
    if max(rs) - min(rs) > float(law.tables.structures.placement.split_tol_m):
        return None, "spread"
    return seat([g[:4] for g in got], float(law.tables.emit.cockpit.motion_step_m))[1], ""


def resolve(rows: _t.Sequence[dict], records: _t.Mapping[int, _t.Any], read: SolvedReader,
            law: _t.Any) -> tuple[list[dict], dict]:
    """``rows`` (the seat report's, each ``read`` naming its rule) with
    their ``z0`` read on ``S`` (module doc), and the counts by rule."""
    from ..law import tables as T
    pads = {r for r in law.tables.precedence.roles if T.is_rigid_role(law, r)}
    counts: dict[str, int] = {}
    out = []
    for r in rows:
        r = dict(r)
        how = r.pop("read", None)
        rec = records.get(int(r["gid"]))
        if how is None or rec is None:
            out.append(r)
            continue
        z = None
        if how == "isolated":
            z, why = _isolated(rec, read, law, pads)
            if why:
                r.update(source="ground", refused=why)
                z = seat_before_pads(rec, read)
        else:
            z = seat_before_pads(rec, read)
        counts[how] = counts.get(how, 0) + 1
        if z is not None:
            r["z0"] = round(z, 3)
        else:
            counts[f"{how}_estimate"] = counts.get(f"{how}_estimate", 0) + 1
        out.append(r)
    return out, counts
