"""G4: THE OBJECT STAGE WRITES A RIGID GROUP ON ITS ROWS (spec
``docs/specs/beta12-seating-core-20261207.md`` §5; owner RULINGS
2026-12-07b/e; owner 2026-12-07T20:08Z).

Owner, 20:08Z: "The only time we should be splitting objects is if they are
not connected and need their group for seating.  If they already have their
one anchor, then we just realign the anchor with the building and set the
MSL level."  So, for every placement row of the rebake plan, before the
per-body chain (``placement_plan.build_splits``) ever sees it:

* a row wholly inside ONE seated body (record ``cls`` building or
  isolated) keeps its authored file, point and heading.  Its file origin
  WANTS ``P_u + dz`` = ``z0 + offset`` (architecture review I2: ``z0`` the
  body's published zero, ``offset`` the row's ``Member.offset_m`` over the
  record's ONE frame, ``airport/group_frame``).  A row of a group of
  several rows is always written there: everything inside a group's outline
  moves with the group (owner RULINGS 2026-12-13f (1)).  A LONE row (its
  group's only row) is ON-GROUND FIRST (I7, owner RULINGS 2026-12-08c,
  12-13f (2)): where X-Plane's own placement of the
  authored row (``landing``: the surface at its point, plus its AGL lift)
  stands within the visibility bar of that (0.05 m on a pavement seat, 0.5
  m elsewhere) the row is NOT rewritten; a body standing on the airside
  (``isolated``, I5) is never rewritten (12-08b (2)); else it is written
  ``OBJECT_MSL`` at ``wanted`` (``model.placement.MslSeat``); an
  ``OBJECT_MSL``-authored row is always written;
* a row whose parts belong to several bodies is ONE ROW where their
  heights agree within the visibility bar and ``coarsen_reach_m`` (I3);
  else it is cut, one file per agreeing set (``multi_group``), with pristine
  ``y`` at the authored point -- named by its partition, so every placement
  of the resource cut the same way reuses it -- each set's row
  ``OBJECT_MSL`` at its largest body's height, every cut listed with its
  measured difference;
* a piece of such a row in no group (a fence, a part no group reads) lying
  on a rigid body's plan is IN that body (owner RULINGS 2026-12-13a/d/f:
  nothing inside a group is cut from it, :func:`_inside`);
* any other non-rigid piece in such a row (a soft group's parts, a piece off
  every body's plan) RIDES the rigid body its own ground agrees with within
  ``split_tol_m`` (or whose ground does not read), or holds it in the
  air -- only a piece authored a storey or more over the row's zero or
  one that TOUCHES that body's groups (``group_touch``; owner RULINGS
  2026-12-10e, 12-07a (6), 12-08l: a piece with a visible gap is a
  separate object, a ground sheet links nothing) -- or buried as authored
  (``_rider``); the rest are cut
  (``terrain_differs``), one file per set whose own-ground heights agree
  within ``split_tol_m`` and lie within ``coarsen_reach_m``
  (``own_ground_coarsen.walk``).  A piece with no foot reads the ground
  under its own plan, its authored ``y`` kept (§16 (3),
  ``placement_boxes.ground_under``);
* an authored file spelling a seat-owned directive (``TILTED``) is rewritten
  once per resource without it (``seat_directive``);
* a row with no rigid part made only of soft pieces and parts no group reads
  (no line, no excepted class) is ONE ROW SEAT, kept whole as authored,
  where X-Plane's own placement stands every piece authored on the
  ground within the visibility bar of its own ground (I7); else those
  pieces leave on their own ground, coarsened as above, so the row is one
  MSL seat where they agree (``_soft_bodies``; owner RULINGS 2026-12-10e:
  HECA's ground plates anchored a kilometre off and 6-37 m over their
  ground);
* everything else -- a pack cut's frame row (its ``object floor frame``
  seat: the ground was cut to that frame's zero, and the chain seats its
  bodies there and its decks flush with what they carry, class pit,
  12-04a (6); #2432: LGAV's trench floor plates read the taxiway deck over
  them as their airside door line and floated 10 m), rows holding a
  connector, bridge, pit or shell part, a free line with no rigid part, an
  isolated group alone, or a building group with no published zero --
  stays with the per-body chain, counted by why.

Nothing here names a pack, an object or an airport.
"""
from __future__ import annotations

import collections
import dataclasses as _dc
import hashlib
import os
import statistics
import typing as _t

from ..model.group_record import records_of
from ..model.placement import Anchor, Body, Kept, MslSeat, PlacementRef, Split
from .dsf import row_of
from .placement_boxes import hull_of
from .touch_graph import VETO_M

__all__ = ["TAG", "MSL_WHY", "GroupWrite", "write_groups", "rest_of", "without_rows",
           "reason_of"]

#: the visibility bar (RULINGS 2026-09-12y; 12-08b (3)): on pavement, else
_BAR_PAVE_M, _BAR_M = 0.05, 0.5
#: the seat sources whose contact is pavement (the door line, a held pad,
#: a body standing on the airside)
_PAVED = frozenset({"airside", "held", "isolated"})
#: every G4 body's ``anchor_reason`` starts ``"G4 <reason>"``
TAG = "G4"
#: ``MslSeat.why`` of a row G4 seats whole
MSL_WHY = "group"
#: the classes whose parts keep the per-body chain (their class code)
_CHAIN_CLASSES = frozenset({"long_connector", "bridge", "pit", "shell"})
#: the classes whose records carry a seat G4 writes by (I5: ``isolated``)
_SEATED = frozenset({"building", "isolated"})


@_dc.dataclass(frozen=True)
class GroupWrite:
    """What G4 wrote: row seats, cut rows (placement-model ``Split``) and
    their files, the rows kept whole as authored, the dump rows it wrote
    and the plan member ids it took (written or kept), the frame records the
    frame-rider read needs, and its counts and per-row heights (``zeros``:
    row index -> heights)."""

    msl: tuple = ()
    splits: tuple = ()
    files: tuple = ()
    kept: tuple = ()
    #: the dump rows G4 WROTE (a row seat or a cut): settled for the row passes
    taken: frozenset = frozenset()
    taken_ids: frozenset = frozenset()
    frames: tuple = ()
    counts: _t.Mapping[str, int] = _dc.field(default_factory=dict)
    zeros: _t.Mapping[int, tuple] = _dc.field(default_factory=dict)
    #: I7: ``(row index, landing, wanted)`` of every row left on the ground
    landed: tuple = ()
    #: I3: ``(row index, (height, ...))`` of every cut row, its bodies'
    #: measured heights
    cuts: tuple = ()


def reason_of(anchor_reason: str) -> "str | None":
    """The §5.3 reason a G4 body's ``anchor_reason`` names (its row's cut),
    or ``None`` for a body G4 did not write."""
    s = str(anchor_reason or "")
    if not s.startswith(TAG + " "):
        return None
    return s.split()[1]


# ── one row ───────────────────────────────────────────────────────────

@_dc.dataclass
class _Body:
    """One body being formed: its height (file origin, m MSL), parts, the
    reason it exists and the group it seats (``-1``: own ground)."""

    z: float
    parts: list
    reason: str
    gid: int


def _feet_zeros(parts: _t.Sequence[_t.Any], surface: _t.Callable) -> list[float]:
    """Per foot of the piece read on the ground, the height its map zero
    stands at with that foot on the ground (``surface - y``)."""
    vals = []
    for p in parts:
        for la, lo, y in getattr(p, "feet", ()) or ():
            g = surface(float(la), float(lo))
            if g is not None:
                vals.append(float(g) - float(y))
    return vals


def _feet_ground(parts: _t.Sequence[_t.Any], surface: _t.Callable) -> "float | None":
    """The height the piece's map zero stands at on its own ground: the
    median of :func:`_feet_zeros`; ``None`` with no foot read."""
    vals = _feet_zeros(parts, surface)
    return statistics.median(vals) if vals else None


def _plan_ground(parts: _t.Sequence[_t.Any], surface: _t.Callable) -> "float | None":
    """The ground under the piece's own plan, its authored ``y`` kept
    (§16 (3)): the median of the surface at its feet, else
    ``placement_boxes.ground_under`` its boxes -- a FOOTLESS piece's own
    ground, and a soft row's (:func:`_soft_bodies`)."""
    vals = [float(g) for p in parts for la, lo, _y in getattr(p, "feet", ()) or ()
            for g in (surface(float(la), float(lo)),) if g is not None]
    if vals:
        return statistics.median(vals)
    from .placement_boxes import ground_under
    return ground_under(surface, [p.box for p in parts] if len(parts) > 1 else (),
                        _box(parts))


def _box(parts: _t.Sequence[_t.Any]) -> tuple:
    return hull_of(p.box for p in parts)


def _rigid_bodies(by_gid: _t.Mapping[int, list], zg: _t.Mapping[int, float],
                  bar: _t.Callable[[int, int], float], reach_m: float) -> list[_Body]:
    """I3: one body per set of groups whose heights agree within the bar
    (``bar(g, h)``) and lie within ``reach_m`` of the set (largest group
    first; the set stands at its largest group's height)."""
    out: list[_Body] = []
    for g in sorted(by_gid, key=lambda k: (-len(by_gid[k]), k)):
        box = _box(by_gid[g])
        hit = next((b for b in out if abs(b.z - zg[g]) <= bar(b.gid, g)
                    and _gap_m(_box(b.parts), box) <= reach_m), None)
        if hit is None:
            out.append(_Body(zg[g], list(by_gid[g]), "rigid", g))
        else:
            hit.parts.extend(by_gid[g])
    return out


def _gap_m(a: tuple, b: tuple) -> float:
    """:func:`_gap` in metres (a degree of latitude ~111.2 km; longitude
    scaled at the boxes' latitude)."""
    import math
    dla = max(0.0, a[0] - b[2], b[0] - a[2])
    dlo = max(0.0, a[1] - b[3], b[1] - a[3]) * math.cos(math.radians(0.5 * (a[0] + a[2])))
    return 111_195.0 * math.hypot(dla, dlo)


def _gap(a: tuple, b: tuple) -> float:
    """Plan gap (degrees, either axis) between two ``(lat0, lon0, lat1,
    lon1)`` boxes; 0 where they overlap."""
    return max(0.0, a[0] - b[2], b[0] - a[2]) + max(0.0, a[1] - b[3], b[1] - a[3])


def _rider(bodies: _t.Sequence[_Body], ps: list, z: "float | None", tol_m: float,
           storey_m: float, held: _t.Callable[[_Body, list], bool] = lambda b, ps: True
           ) -> "_Body | None":
    """The rigid body a rest piece RIDES, or ``None`` (it leaves on its own
    ground): one whose height agrees with its own ground within ``tol_m``;
    else, a piece its plan-nearest body would hold a storey or more over
    its own ground is IN THE AIR (R2 review §4: a hanging piece of the
    row, never dropped to the ground) and rides that body where ``held``
    says so (:func:`_held`: authored up there, or touching it) -- one
    standing on its row's zero with a visible gap to the body is a
    separate object on its own ground (owner RULINGS 2026-12-10e, 12-08l);
    a piece drawn wholly under the row's zero (its top more than
    ``touch_graph.VETO_M`` under it, the footprint view's buried gap) that
    its plan-nearest body would hold a storey or more UNDER its own ground is BURIED as authored and rides
    that body (#2420: an LOD file's cube 51 m under its building; the
    ground hides it, so no visible gap parts it, RULINGS 2026-12-08l, and
    it is never surfaced as a file of its own, 12-07b); a piece whose
    ground does not read rides the row's largest body.  A row with no
    rigid body (``bodies`` empty) holds nothing up."""
    if not bodies:
        return None
    if z is None:
        return bodies[0]
    near = min(bodies, key=lambda b: abs(b.z - z))
    if abs(near.z - z) <= tol_m:
        return near
    host = _nearest(bodies, ps)
    if storey_m > 0.0 and ((z <= host.z - storey_m and held(host, ps))
                           or (z >= host.z + storey_m and _top(ps) < -VETO_M)):
        return host
    return None


def _held(host: _Body, ps: list, zy: float, ctx: "_Ctx") -> bool:
    """A piece its host holds up (12-10e): authored a storey or more over
    its row's zero (a hanging piece, an upper floor), or touching the
    host's groups (``group_touch``; a ground sheet touches nothing)."""
    up = min(float(p.base_y) for p in ps) - zy
    return (ctx.storey_m > 0.0 and up >= ctx.storey_m) or ctx.touches(host, ps)


def _nearest(bodies: _t.Sequence[_Body], ps: list) -> _Body:
    """The rigid body nearest the piece in plan."""
    box = _box(ps)
    return min((b for b in bodies if b.gid >= 0), key=lambda b: _gap(_box(b.parts), box))


def _top(parts: _t.Sequence[_t.Any]) -> float:
    """The highest authored ``y`` of the parts (``base_y + height_m``, over
    their row's zero)."""
    return max(float(p.base_y) + float(getattr(p, "height_m", 0.0) or 0.0) for p in parts)


def _settle_rest(bodies: list[_Body], pieces: _t.Sequence[list], zy: float,
                 ctx: "_Ctx", grounds: "_t.Sequence[float] | None" = None) -> list[_Body]:
    """The rest pieces ride a rigid body (:func:`_rider`) or leave on their
    own ground, coarsened (module doc); ``grounds`` (a soft row's, one per
    piece) replaces the reading of each piece's own ground."""
    from .own_ground_coarsen import walk
    tol_m, reach_m = ctx.tol_m, ctx.reach_m
    cand = []

    def held(host: _Body, ps: list) -> bool:
        return _held(host, ps, zy, ctx)

    for k, ps in enumerate(pieces):
        z = _feet_ground(ps, ctx.surface) if grounds is None else grounds[k]
        if z is None and bodies:
            # a footless piece stands on no foot of its own: held by its
            # body (:func:`_held`), else on the ground under its plan (12-10e)
            host = _nearest(bodies, ps)
            if held(host, ps):
                ctx.counts["g4_pieces_footless_held"] += 1
                host.parts.extend(ps)
                continue
        if z is None:
            z = _plan_ground(ps, ctx.surface)
        z = None if z is None else z - zy
        host = _rider(bodies, ps, z, tol_m, ctx.storey_m, held)
        if host is not None:
            ctx.counts["g4_pieces_carried" if z is not None and abs(host.z - z) > tol_m
                       else "g4_pieces_ride"] += 1
            host.parts.extend(ps)
        else:
            cand.append((ps, z, _box(ps)))
    if not cand:
        return bodies
    cand.sort(key=lambda c: (-len(c[0]), int(c[0][0].pid)))
    out = list(bodies)
    for grp in (walk(cand, tol_m, reach_m) if len(cand) > 1 else [[0]]):
        zs = sorted(cand[k][1] for k in grp)
        out.append(_Body(zs[len(zs) // 2], [p for k in grp for p in cand[k][0]],
                         "terrain_differs", -1))
    return out


def _pieces(parts: _t.Sequence[_t.Any], rec_of: _t.Mapping[int, _t.Any]) -> list[list]:
    """The row's non-rigid parts as pieces: a group's parts together, a
    part no group reads alone."""
    by: dict = collections.defaultdict(list)
    for p in parts:
        r = rec_of.get(int(p.pid))
        by[("g", int(r.gid)) if r is not None else ("p", int(p.pid))].append(p)
    return [by[k] for k in sorted(by)]


# ── naming and cutting ────────────────────────────────────────────────

def _name(resource: str, k: int, partition: _t.Sequence[tuple[int, ...]]) -> str:
    """``<stem>__b<k>_<tag>.obj`` (``obj8_split.is_minted_body``'s spelling),
    the tag hashing the resource's whole partition: every placement of the
    resource cut the same way reuses the same files."""
    stem, _ext = os.path.splitext(resource)
    h = hashlib.blake2s(repr(tuple(tuple(c) for c in partition)).encode(),
                        digest_size=4).hexdigest()
    return f"{stem}__b{k}_{h}.obj"


def _cut(m: _t.Any, comps: _t.Sequence[tuple[int, ...]], names: _t.Sequence[str],
         cache: dict, counts: _t.MutableMapping[str, int]) -> "tuple | None":
    """The files of one partition of member ``m`` (cut once per resource and
    partition, ``cache``); ``None`` where the cut refuses (an ANIM block
    across two bodies, an unparsable file)."""
    from .obj8_split import BodyCut, split_obj8
    from .placement_cut import pristine_path
    key = (m.resource, tuple(tuple(c) for c in comps))
    if key in cache:
        return cache[key]
    res = split_obj8(pristine_path(m), [BodyCut(k, tuple(c)) for k, c in enumerate(comps)],
                     m.resource, allow_single=True)
    if res.kept_whole:
        counts[f"g4_uncut_{res.kept_whole}"] += 1
        cache[key] = None
        return None
    by = {f.body_id: f for f in res.files}
    cache[key] = tuple(_dc.replace(by[k], resource=names[k]) for k in range(len(comps))
                       if k in by)
    return cache[key]


def _directive(m: _t.Any, memo: dict) -> bool:
    """The authored file spells a seat-owned directive (12-03b)."""
    from .obj8_split import seat_owned_in_file
    from .placement_cut import pristine_path
    if m.resource not in memo:
        try:
            memo[m.resource] = bool(seat_owned_in_file(pristine_path(m)))
        except OSError:
            memo[m.resource] = False
    return memo[m.resource]


# ── the walk ──────────────────────────────────────────────────────────

class _Ctx:
    """The read-once state of one :func:`write_groups` call."""

    def __init__(self, plan, records, surface, tol_m, reach_m, storey_m, write,
                 touch_m=0.0):
        self.rec_of = {int(q): r for r in records for q in r.pids}
        # I2: each row's file origin over its body's frame zero
        self.off = {(str(m.row), int(r.gid)): float(m.offset_m)
                    for r in records for m in r.members}
        self.surface, self.tol_m, self.reach_m, self.write = surface, tol_m, reach_m, write
        self.storey_m, self.touch_m = storey_m, touch_m
        self.plan, self.groups = plan, None
        self.by_gid = {int(r.gid): r for r in records}
        # a pack cut's frame row: the chain seats its bodies at the frame's
        # zero (``placement_plan``'s ``_floor_zero``, class pit, 12-04a (6))
        from .terrain_shaped import frame_zeros
        self.frames = frozenset(frame_zeros(getattr(plan, "authored_seats", ()) or ()))
        self.cuts: dict = {}
        self.directives: dict = {}
        self.counts: collections.Counter = collections.Counter()

    @staticmethod
    def z0(r: _t.Any) -> "float | None":
        s = getattr(r, "seat", None) or {}
        return None if s.get("z0") is None else float(s["z0"])

    def paved(self, gid: int) -> bool:
        r = self.by_gid.get(gid)
        return (getattr(r, "seat", None) or {}).get("source") in _PAVED

    def touches(self, host: "_Body", ps: list) -> bool:
        """``group_touch`` is deleted with the outline groups (RULINGS
        2026-12-13a/d (2): a piece touching a group is IN it); a stub until
        lane L2 deletes the piece rules."""
        return False

    def bar(self, g: int, h: int) -> float:
        """I3: the visibility bar between two bodies' heights."""
        return _BAR_PAVE_M if self.paved(g) and self.paved(h) else _BAR_M


def _route(m: _t.Any, ctx: _Ctx) -> str:
    """What becomes of member ``m``: ``rigid`` (G4 writes it), ``authored``
    (one row seat, kept whole) or ``chain_<why>`` (the per-body chain)."""
    cls = [(ctx.rec_of.get(int(p.pid)), p) for p in m.parts]
    if not cls:
        return "chain_no_parts"
    if str(m.id) in ctx.frames:
        return "chain_frame"
    if any(r is not None and r.cls in _CHAIN_CLASSES for r, _p in cls):
        return "chain_excepted"
    rigid = [r for r, _p in cls if r is not None and r.cls in _SEATED]
    if any(ctx.z0(r) is None for r in rigid):
        return "chain_unseated"
    if rigid:
        return "rigid"
    if any(p.line for _r, p in cls):
        return "chain_line"
    return "authored"


def _row_bodies(m: _t.Any, ctx: _Ctx) -> list[_Body]:
    """The bodies of a rigid row (module doc), largest first."""
    zy = float(getattr(m, "zero_y", 0.0) or 0.0)
    by_gid: dict[int, list] = collections.defaultdict(list)
    rest = []
    for p in m.parts:
        r = ctx.rec_of.get(int(p.pid))
        if r is not None and r.cls in _SEATED:
            by_gid[int(r.gid)].append(p)
        else:
            rest.append(p)
    zg = {g: ctx.z0(ctx.rec_of[int(ps[0].pid)]) + ctx.off[(m.id, g)]
          for g, ps in by_gid.items()}
    bodies = _rigid_bodies(by_gid, zg, ctx.bar, ctx.reach_m)
    if rest:
        bodies = _settle_rest(bodies, _inside(bodies, _pieces(rest, ctx.rec_of), ctx), zy, ctx)
    return bodies


def _inside(bodies: _t.Sequence[_Body], pieces: _t.Sequence[list], ctx: _Ctx) -> list[list]:
    """NOTHING INSIDE A GROUP IS CUT FROM IT (owner RULINGS 2026-12-13a/d/f):
    a piece of the row in no group (a fence, a part no group reads) whose plan
    lies on a rigid body's plan (within ``touch_m``) is IN that body and
    moves with it -- the first such body, largest first; the rest (another
    group's parts, a piece off every body's plan) are returned for
    :func:`_settle_rest`."""
    out = []
    for ps in pieces:
        host = None
        if ctx.rec_of.get(int(ps[0].pid)) is None:
            box = _box(ps)
            host = next((b for b in bodies if _gap_m(_box(b.parts), box) <= ctx.touch_m), None)
        if host is None:
            out.append(ps)
        else:
            host.parts.extend(ps)
            ctx.counts["g4_pieces_inside"] += 1
    return out


def _soft_bodies(m: _t.Any, row: _t.Any, ctx: _Ctx) -> "list[_Body] | None":
    """A soft row's bodies (module doc), or ``None`` where it stays ONE ROW
    SEAT as authored: X-Plane's landing stands every piece authored on the
    ground within the visibility bar of its own ground (I7), or a ground or
    the landing does not read (an ``OBJECT_MSL`` row).

    A piece is AUTHORED ON THE GROUND where its bottom (its lowest foot,
    else its lowest ``y``) lies at most the bar over the row's zero; one
    authored higher stands on something else (PHLI's steel 4 m up on the
    terminal) and stays at the landing with the row's zero.  The landing
    stands a piece on its own ground where it lies between the median of
    its feet's zeros (:func:`_feet_zeros`) and their highest (no foot under
    the ground), within the bar: KDEN's sign text, its feet spread 0.28 to
    1.06 m up its face, and PHLI's terminal level authored 4 m under the
    zero on ground 4 m down, stay.  A footless piece's own ground is the
    ground under its plan, its authored ``y`` kept (:func:`_plan_ground`).
    The rest leave on their own ground, the median (HECA's plates a
    kilometre off their anchor)."""
    land = _landing(row, ctx.surface)
    if land is None:
        return None
    zy = float(getattr(m, "zero_y", 0.0) or 0.0)
    at = land + zy
    pieces = _pieces(m.parts, ctx.rec_of)
    zs, moved = [], False
    for ps in pieces:
        feet = [float(f[2]) for p in ps for f in getattr(p, "feet", ()) or ()]
        if (min(feet) if feet else min(float(p.base_y) for p in ps)) - zy > _BAR_M:
            zs.append(at)
            continue
        vals = _feet_zeros(ps, ctx.surface)
        if vals:
            own, lo, hi = statistics.median(vals), statistics.median(vals), max(vals)
        else:
            own = _plan_ground(ps, ctx.surface)
            if own is None:
                return None
            lo = hi = own
        if lo - _BAR_M <= at <= hi + _BAR_M:
            zs.append(at)
        else:
            zs.append(own)
            moved = True
    if not moved:
        return None
    ctx.counts["g4_authored_off_ground"] += 1
    return _settle_rest([], pieces, zy, ctx, zs)


def _reasons(bodies: _t.Sequence[_Body]) -> None:
    """Each body of a cut row names why the row is cut (§5.3): several
    groups (``multi_group``), a directive (``seat_directive``), else the
    pieces that left on their own ground (``terrain_differs``)."""
    rigid = [b for b in bodies if b.reason == "rigid"]
    why = ("multi_group" if len(rigid) > 1 else
           "seat_directive" if len(bodies) == 1 else "terrain_differs")
    for b in rigid:
        b.reason = why


def _body(k: int, b: _Body, comps: tuple, name: str, row: _t.Any) -> Body:
    why = b.reason
    return Body(f"b{k}", "building" if b.gid >= 0 else "other", comps,
                Anchor(float(row.lon), float(row.lat), float(row.heading_deg)),
                f"{TAG} {why} g{b.gid} at {b.z:.4f} (RULINGS 2026-12-07e)", name,
                surface_z=round(b.z, 4), plan_box=_box(b.parts),
                feet=sum(len(getattr(p, "feet", ()) or ()) for p in b.parts),
                msl_z=round(b.z, 4))


def _seat(idx: int, row: _t.Any, z: float) -> MslSeat:
    return MslSeat(idx, str(row.def_path), float(row.lon), float(row.lat),
                   float(row.heading_deg), round(z, 4), MSL_WHY)


def _write_row(m: _t.Any, idx: int, row: _t.Any, ctx: _Ctx, out: dict,
               bodies: "list[_Body] | None" = None) -> None:
    """One rigid row (or a soft row's settled ``bodies``): a row seat, or a
    cut (module doc)."""
    bodies = bodies or _row_bodies(m, ctx)
    ref = PlacementRef(idx, str(row.def_path), float(row.lon), float(row.lat),
                       float(row.heading_deg))
    out["zeros"][idx] = tuple(round(b.z, 4) for b in bodies)
    if len(bodies) == 1 and _on_ground(m, idx, row, bodies[0], ctx, out):
        return
    if len(bodies) == 1 and not _directive(m, ctx.directives):
        comps = tuple(sorted({int(p.comp) for p in m.parts}))
        out["msl"].append(_seat(idx, row, bodies[0].z))
        out["frames"].append(Split(ref, (_body(0, bodies[0], comps, m.resource, row),)))
        ctx.counts["g4_rows_msl"] += 1
        return
    _reasons(bodies)
    comps = [tuple(sorted({int(p.comp) for p in b.parts})) for b in bodies]
    names = [_name(m.resource, k, comps) for k in range(len(bodies))]
    if ctx.write and _cut(m, comps, names, ctx.cuts, ctx.counts) is None:
        out["msl"].append(_seat(idx, row, bodies[0].z))
        ctx.counts["g4_rows_msl_uncut"] += 1
        return
    out["splits"].append(Split(ref, tuple(_body(k, b, comps[k], names[k], row)
                                          for k, b in enumerate(bodies))))
    out["cuts"].append((idx, tuple(round(b.z, 3) for b in bodies)))
    ctx.counts["g4_rows_cut"] += 1


def _landing(row: _t.Any, surface: _t.Callable) -> "float | None":
    """Where X-Plane stands the authored row's file origin (I7): the
    surface at its point plus its AGL lift; ``None`` for an ``OBJECT_MSL``
    row or off the surface."""
    kind = str(getattr(row, "kind", "OBJECT"))
    if kind == "OBJECT_MSL":
        return None
    g = surface(float(row.lat), float(row.lon))
    if g is None or g != g:
        return None
    lift = float(getattr(row, "elevation", 0.0) or 0.0) if kind == "OBJECT_AGL" else 0.0
    return float(g) + lift


def _on_ground(m: _t.Any, idx: int, row: _t.Any, b: _Body, ctx: _Ctx, out: dict) -> bool:
    """I7: the whole row is left as authored when X-Plane already stands it
    within the bar of where its body wants it, or its body stands on the
    airside (module doc); ``True`` when kept."""
    if float(getattr(m, "zero_y", 0.0) or 0.0) != 0.0:
        return False
    rec = ctx.by_gid.get(b.gid)
    if rec is not None and len({str(x.row) for x in rec.members}) > 1:
        # a row inside a group's outline moves with the group: never left
        # where X-Plane would stand it on its own ground (owner RULINGS
        # 2026-12-13f (1)); a lone object sits on the ground (13f (2))
        ctx.counts["g4_rows_in_group"] += 1
        return False
    land = _landing(row, ctx.surface)
    if land is None:
        return False
    air = rec is not None and rec.cls == "isolated"
    bar = _BAR_PAVE_M if ctx.paved(b.gid) else _BAR_M
    if not air and abs(land - b.z) > bar:
        return False
    out["kept"].append(Kept(idx, m.resource, "g4_on_ground"))
    out["landed"].append((idx, round(land, 3), round(b.z, 3)))
    out["frames"].append(Split(
        PlacementRef(idx, str(row.def_path), float(row.lon), float(row.lat),
                     float(row.heading_deg)),
        (_body(0, _dc.replace(b, z=land), tuple(sorted({int(p.comp) for p in m.parts})),
               m.resource, row),)))
    ctx.counts["g4_rows_on_ground"] += 1
    return True


def write_groups(plan: _t.Any, dump: _t.Any, surface: _t.Callable, *, tol_m: float,
                 reach_m: float, storey_m: float = 0.0, write: bool = True,
                 touch_m: float = 0.0) -> GroupWrite:
    """G4 over ``plan`` (a rebake plan narrowed to ``dump``'s tile): the
    rows it writes, cuts or keeps whole, and the plan members it took (the
    caller passes the rest to ``placement_plan.build_splits``).  ``tol_m``
    is ``[placement] split_tol_m``, ``reach_m`` ``coarsen_reach_m`` and
    ``storey_m`` the one storey (``law.tables.storey_m``; 0: no piece is
    read as in the air); ``touch_m`` the touching gap (``[placement]
    touch_gap_m``) a piece in the air must come within of its host."""
    records = records_of(plan)
    if not records:
        return GroupWrite(counts={"g4_records": 0})
    rows = list(getattr(dump, "placements", ()) or ())
    ctx = _Ctx(plan, records, surface, tol_m, reach_m, storey_m, write, touch_m)
    out: dict[str, _t.Any] = {"msl": [], "splits": [], "frames": [], "kept": [], "zeros": {},
                              "landed": [], "cuts": []}
    taken, ids = set(), set()
    for u in plan.units:
        for m in u.members:
            tile, idx = row_of(m.id)
            if tile is not None or idx is None or not 0 <= idx < len(rows):
                ctx.counts["g4_chain_no_row"] += 1
                continue
            how = _route(m, ctx)
            ctx.counts[f"g4_{how}"] += 1
            if how.startswith("chain"):
                continue
            ids.add(m.id)
            soft = _soft_bodies(m, rows[idx], ctx) if how == "authored" else None
            if how == "authored" and soft is None:
                out["kept"].append(Kept(idx, m.resource, "g4_row_seat"))
            else:
                n = len(out["kept"])
                _write_row(m, idx, rows[idx], ctx, out, soft)
                if len(out["kept"]) == n:
                    taken.add(idx)
    files = tuple(f for fs in ctx.cuts.values() if fs for f in fs)
    ctx.counts["g4_records"] = len(records)
    return GroupWrite(tuple(out["msl"]), tuple(out["splits"]), files, tuple(out["kept"]),
                      frozenset(taken), frozenset(ids), tuple(out["frames"]),
                      dict(sorted(ctx.counts.items())), out["zeros"], tuple(out["landed"]),
                      tuple(out["cuts"]))


def rest_of(plan: _t.Any, gw: GroupWrite) -> _t.Any:
    """``plan`` without the members G4 took: what the per-body chain reads
    (spec §5.1: a body G4 takes never reaches ``_seat_chain``)."""
    if not gw.taken_ids:
        return plan
    units = []
    for u in plan.units:
        ms = tuple(m for m in u.members if m.id not in gw.taken_ids)
        if ms:
            units.append(_dc.replace(u, members=ms))
    return _dc.replace(plan, units=tuple(units))


def without_rows(gw: GroupWrite, rows: _t.AbstractSet[int]) -> GroupWrite:
    """``gw`` with the dump ``rows`` another seat settles first left out
    (``gantry_seat``: a sunk approach gantry is seated whole by its beam)."""
    if not rows or not (gw.taken & rows or any(k.index in rows for k in gw.kept)):
        return gw
    keep = lambda i: i not in rows                      # noqa: E731
    splits = tuple(s for s in gw.splits if keep(s.placement.index))
    names = {b.new_resource for s in splits for b in s.bodies}
    return _dc.replace(gw, msl=tuple(m for m in gw.msl if keep(m.index)), splits=splits,
                       files=tuple(f for f in gw.files if f.resource in names),
                       kept=tuple(k for k in gw.kept if keep(k.index)),
                       taken=frozenset(i for i in gw.taken if keep(i)),
                       frames=tuple(f for f in gw.frames if keep(f.placement.index)))
