"""A MAPPED TUNNEL IS DUG WHOLE OR NOT AT ALL (owner RULINGS 2026-12-12v
(b); it takes over 2026-11-16h's one-mouthed SHORT bore and 2026-09-13bm
(ii) "a tunnel with one mouth is never right").

A ``tunnel=yes`` tag alone states a tunnel only where a road can go in at
one end and come out at the other: BOTH ends open a lawful mouth (a ramp
within the grade cap that crosses no pavement edge and no other road).  Else
nothing is dug -- no cut, no ramp, no wall -- and the road stays at grade.

ONE TUNNEL: a chain of tunnel ways that go on underground into one another
(``bore_continuation``) is one tunnel, its ends the ends that do not go on
below.  A branching one is dug where at least two of its ends are open.

AN END THAT IS NOT OURS TO JUDGE counts for the tunnel, never against it:
one standing off the field (``structure_approach.mouths`` builds no mouth
there, spec §29 (1): the road leaves the patch) and one whose road goes on
as a tunnel this pass does not model.

WHAT THE RULE NEVER TAKES: a mouth stated by more than the tag -- a pack
portal, edge bridge or hard deck pins it, or the credible survey reads the
road in its cut -- and a bore no tunnel tag states (a ``bridge=yes``
aeroway's, a pack corridor's).

MEASURED at HECA: -1743 goes on below as -1758, whose two ends are stopped
by crossing roads 24 m out; its own far end was cut 7.5 m deep where the
owner sees a road at grade.

Applied twice by ``structures.build_structures``: before the overlaps are
resolved (a mouth that is not dug pushes no other ramp) and after them (a
mouth refused there leaves its tunnel one-ended).
"""
from __future__ import annotations

import math
import typing as _t

from ..law import Law
from .structure_service import _osm_tunnel

__all__ = ["bore_end", "bore_id", "one_ended_refusals", "UNDER", "ON_DECK", "UNSEEN", "OFF_FIELD",
           "NO_TUNNEL"]

#: why ``structure_approach.mouths`` admitted no mouth at a bore end
#: (``FieldRegion.unopened``: ``(id(bore), 0 | 1) -> (state, the way going on
#: below or None, the words)``)
UNDER = "goes on underground"
ON_DECK = "goes on elevated"
UNSEEN = "no portal witness"
OFF_FIELD = "off the field"
NO_TUNNEL = "no terrain tunnel"

End = tuple[int, int]


def bore_id(bore) -> str:
    """The bore's way ids joined: what its tunnel ids and messages name."""
    return "+".join(str(w.id) for w in bore.ways)


def bore_end(m) -> End:
    """``(id(bore), 0 | 1)``: which mapped end of its bore mouth ``m`` opens
    (the nearer end -- a plate may have moved the mouth along the bore)."""
    p0, p1 = m.bore.points[0], m.bore.points[-1]
    d0 = math.hypot(m.xy[0] - p0[0], m.xy[1] - p0[1])
    d1 = math.hypot(m.xy[0] - p1[0], m.xy[1] - p1[1])
    return id(m.bore), 0 if d0 <= d1 else 1


def _tunnel_of(bores: _t.Sequence, unopened: _t.Mapping[End, tuple]
               ) -> tuple[dict[int, int], set[End]]:
    """``({id(bore): its tunnel}, the ends going on below into a bore this
    pass models)``: the bores joined where one goes on underground as the
    other."""
    by_way = {(w.kind, w.id): id(b) for b in bores for w in b.ways}
    tunnel = {id(b): id(b) for b in bores}

    def root(i: int) -> int:
        while tunnel[i] != i:
            i = tunnel[i]
        return i
    joined: set[End] = set()
    for end, (state, way, _why) in unopened.items():
        other = by_way.get((way.kind, way.id)) if state == UNDER and way is not None else None
        if other is not None and end[0] in tunnel:
            joined.add(end)
            tunnel[root(end[0])] = root(other)
    return {i: root(i) for i in tunnel}, joined


def one_ended_refusals(built: _t.Mapping[str, _t.Any], bores: _t.Sequence, law: Law,
                       opened: _t.Collection[End], unopened: _t.Mapping[End, tuple],
                       stated: _t.Collection[str], why: _t.Mapping[End, str]
                       ) -> dict[str, str]:
    """``{tunnel id: refusal text}`` of the ``built`` structures (id -> its
    build group) that are a mouth of no whole tunnel (module doc).

    ``opened``: the bore ends (:func:`bore_end`) a standing structure opens
    or a pack object took; ``unopened``: the ends that admitted no mouth;
    ``stated``: the ids whose mouth more than the tag states; ``why``: the
    build's own words at each end it refused."""
    admitted = law.tables.structures.tunnel.admitted_values
    tunnel, joined = _tunnel_of(bores, unopened)
    ends: dict[int, list[tuple[_t.Any, End]]] = {}
    for b in bores:
        ends.setdefault(tunnel[id(b)], []).extend(
            (b, (id(b), k)) for k in (0, 1) if (id(b), k) not in joined)

    def counts(end: End) -> bool:
        return end in opened or unopened.get(end, ("",))[0] in (UNDER, OFF_FIELD)

    def words(b, end: End) -> str:
        if end in opened:
            return f"{bore_id(b)} end {end[1]}: open"
        said = why.get(end) or unopened.get(end, ("", None, "no mouth admitted"))[2]
        return f"{bore_id(b)} end {end[1]}: {said}"
    out: dict[str, str] = {}
    for tid, g in built.items():
        if g is None or g.corridor is not None or not g.members or tid in stated \
                or not all(_osm_tunnel(m.bore, admitted) for m in g.members):
            continue
        own = {tunnel[id(m.bore)] for m in g.members if id(m.bore) in tunnel}
        if not own or any(sum(counts(e) for _b, e in ends[t]) >= 2 for t in own):
            continue
        said = "; ".join(words(b, e) for t in sorted(own) for b, e in ends[t])
        out[tid] = (f"{tid}: ONE-ENDED TUNNEL — {said} — not dug: no cut, no ramp, no wall, "
                    f"the road stays at grade (owner RULINGS 2026-12-12v (b))")
    return out
