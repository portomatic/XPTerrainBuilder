"""THE GROUP RECORD (spec ``beta12-seating-core-20261207`` §2.1, G1; owner
RULINGS 2026-12-07a/d/e).

ONE record per footprint-view group after connector parting
(``airport/group_routing.seat_groups``): its class, its members and how each
row stands in it, its levels (the water-line reader, spec ``one-seat-s2d``
§4 with 12-07a applied), its perimeter and door line (§3.1), a long
connector's two ends (§3.5), and -- filled at G2 -- its seat.  Built ONCE at
the pack stage (``airport/group_record.build``); nothing else derives
groups, classes, contacts or levels.  Saved on the rebake plan as
``RebakePlan.groups`` (one mapping per record, :meth:`GroupRecord.to_dict`),
in memory as ``Airport.group_records``.

Pure data: no numpy, no I/O, no engine type.  JSON round-trips exactly
(:func:`records_of` reads what :meth:`GroupRecord.to_dict` wrote); the map
keys (:attr:`GroupRecord.map_keys`) stay in memory only (the maps live in
the partition cache's ``.under4`` companion)."""
from __future__ import annotations

import dataclasses as _dc
import typing as _t

__all__ = ["CLASSES", "EXCEPTED", "RELATIONS", "WITNESSES", "Member", "Level",
           "Stretch", "DoorLine", "End", "Ends", "Piece", "GroupRecord", "records_of",
           "class_counts", "root_levels"]

#: one class per group (§2.1); the first is the only one a group zero seats
CLASSES = ("building", "long_connector", "free_line", "soft", "pit", "shell", "bridge",
           "isolated")
#: the classes that take no group zero (12-04a (5)/(6), 12-04c/d, 12-03d, 12-04b (3))
EXCEPTED = CLASSES[1:]
#: how a member row stands in its group (§2.1 ``members``)
RELATIONS = ("rigid", "rides", "connects", "bends", "inside")
#: what may witness a level (§3.4; ``none``: the model alone)
WITNESSES = ("none", "terrain", "pavement", "airside", "connector", "author")

LL = tuple[float, float]


def _ll(v: _t.Any) -> LL:
    return (float(v[0]), float(v[1]))


@_dc.dataclass(frozen=True)
class Member:
    """One placement row of the group: ``row`` (``Member.id``), its part ids,
    ``relation`` (:data:`RELATIONS`; ``rides:<gid>`` / ``connects:<a>,<b>``
    carry the other groups), ``strength`` (``exact``: one file or an
    MSL-authored row; ``assumed``: a separately placed on-ground row) and
    ``offset_m``, the height of the row's file origin over the group's
    frame zero (architecture review I1/I2 on the flat frame of owner RULINGS
    2026-12-13d, ``airport/group_frame.flat_lifts``: the row's authored lift
    over the reference's, less the group's ONE datum): the row stands at
    ``z0 + offset_m``."""

    row: str
    pids: tuple[int, ...]
    relation: str
    strength: str
    offset_m: float

    def to_dict(self) -> dict:
        return {"row": self.row, "pids": list(self.pids), "relation": self.relation,
                "strength": self.strength, "offset_m": self.offset_m}

    @classmethod
    def from_dict(cls, d: _t.Mapping) -> "Member":
        return cls(str(d["row"]), tuple(int(p) for p in d["pids"]), str(d["relation"]),
                   str(d["strength"]), float(d["offset_m"]))


@_dc.dataclass(frozen=True)
class Level:
    """One level of the group (spec one-seat-s2d §4, §7; §3.4 here):
    ``kind`` root | lower | upper, ``y`` authored (from the root), its
    pieces' ``area_m2`` and count, footprint ``rings`` (lat/lon), ``lift``,
    the ``standing`` / ``inside`` shares (upper), ``witness``
    (:data:`WITNESSES`), ``accepted`` and ``why``, the pre-solve ``move_m``
    of the ground (§3.4) and its centre ``at``."""

    kind: str
    y: float
    area_m2: float
    pieces: int
    rings: tuple[tuple[LL, ...], ...]
    lift: float
    standing: float
    inside: float
    witness: str
    accepted: bool
    why: str
    move_m: "float | None"
    at: LL

    def to_dict(self) -> dict:
        return {"kind": self.kind, "y": self.y, "area_m2": self.area_m2,
                "pieces": self.pieces, "rings": [[list(p) for p in r] for r in self.rings],
                "lift": self.lift, "standing": self.standing, "inside": self.inside,
                "witness": self.witness, "accepted": self.accepted, "why": self.why,
                "move_m": self.move_m, "at": list(self.at)}

    @classmethod
    def from_dict(cls, d: _t.Mapping) -> "Level":
        return cls(str(d["kind"]), float(d["y"]), float(d["area_m2"]), int(d["pieces"]),
                   tuple(tuple(_ll(p) for p in r) for r in d["rings"]), float(d["lift"]),
                   float(d["standing"]), float(d["inside"]), str(d["witness"]),
                   bool(d["accepted"]), str(d["why"]),
                   None if d.get("move_m") is None else float(d["move_m"]), _ll(d["at"]))


@_dc.dataclass(frozen=True)
class Piece:
    """One piece of the group's ONE pad (``airport/group_pieces``; pads
    review 2026-12-15 §4 stage 2): ``kind`` root | level | sheet, ``y`` the
    ground its pad stands at (a sheet: its upper level's), ``y_floor`` the
    lower level a sheet runs down to (``y`` otherwise), ``area_m2``, its
    plan ``rings`` (lat/lon, exteriors and holes) and centre ``at``."""

    kind: str
    y: float
    y_floor: float
    area_m2: float
    rings: tuple[tuple[LL, ...], ...]
    at: LL


@_dc.dataclass(frozen=True)
class Stretch:
    """One perimeter stretch (§2.1 ``perimeter``): consecutive stations of
    one ``face`` (``airside`` | ``pavement`` | ``ground``) at one authored
    bottom ``y_bottom`` (their median ``min(under, edge)``), ``length_m``,
    its first station ``at``."""

    face: str
    stations: int
    y_bottom: float
    length_m: float
    at: LL

    def to_dict(self) -> dict:
        return {"face": self.face, "stations": self.stations, "y_bottom": self.y_bottom,
                "length_m": self.length_m, "at": list(self.at)}

    @classmethod
    def from_dict(cls, d: _t.Mapping) -> "Stretch":
        return cls(str(d["face"]), int(d["stations"]), float(d["y_bottom"]),
                   float(d["length_m"]), _ll(d["at"]))


@_dc.dataclass(frozen=True)
class DoorLine:
    """§3.1 (review beta12-r2 §2): the modal authored bottom ``y`` of the
    group's airside WALL-BOTTOM cells (binned at the level tolerance), their
    ``length_m`` and count, the p5..p95 ``spread_m`` in the modal bin, the
    modal cells' centre ``at`` and the ``others``: every other bin of at
    least three such cells, ``(y, cells)`` (second airside contacts,
    12-07e (2))."""

    y: float
    length_m: float
    stations: int
    spread_m: float
    at: LL
    others: tuple[tuple[float, int], ...] = ()

    def to_dict(self) -> dict:
        return {"y": self.y, "length_m": self.length_m, "stations": self.stations,
                "spread_m": self.spread_m, "at": list(self.at),
                "others": [list(o) for o in self.others]}

    @classmethod
    def from_dict(cls, d: _t.Mapping) -> "DoorLine":
        return cls(float(d["y"]), float(d["length_m"]), int(d["stations"]),
                   float(d["spread_m"]), _ll(d["at"]),
                   tuple((float(o[0]), int(o[1])) for o in d.get("others") or ()))


@_dc.dataclass(frozen=True)
class End:
    """One end of a long connector: the group it lands on (``gid``, ``-1``
    none), where (``at``) and the connector's authored ``y`` there."""

    gid: int
    at: LL
    y: float

    def to_dict(self) -> dict:
        return {"gid": self.gid, "at": list(self.at), "y": self.y}

    @classmethod
    def from_dict(cls, d: _t.Mapping) -> "End":
        return cls(int(d["gid"]), _ll(d["at"]), float(d["y"]))


@_dc.dataclass(frozen=True)
class Ends:
    """A ``long_connector``'s two ends (§2.1 ``ends``, §3.5), its plan
    ``length_m`` and the slope cap's law key."""

    a: End
    b: End
    length_m: float
    cap_key: str

    def to_dict(self) -> dict:
        return {"a": self.a.to_dict(), "b": self.b.to_dict(), "length_m": self.length_m,
                "cap_key": self.cap_key}

    @classmethod
    def from_dict(cls, d: _t.Mapping) -> "Ends":
        return cls(End.from_dict(d["a"]), End.from_dict(d["b"]), float(d["length_m"]),
                   str(d["cap_key"]))


@_dc.dataclass(frozen=True)
class GroupRecord:
    """One group (module doc; spec §2.1).  ``root_how`` names how the root
    was read (``own`` from ``LEVEL_CELLS_MIN`` seat cells, else ``thin``,
    ``none`` with no seat cell); ``z0_est`` the pre-solve zero the witness
    rules read (§3.4; ``None`` unread); ``posts`` / ``floors`` sample
    ``(lat, lon, y)`` post bottoms and floor undersides for the scorecard
    (O5, O7); ``seat`` is G2's (``None`` until then: ``z0``, ``source``,
    ``stations``, ``multi``, ``pads`` ``[[face, ref, y_k]]``, ``feet``, or a
    ``conflict``; ``constraints/group_seat``); ``sloped_base``: every
    member's authored bottom is one plane the pack's own base read admits
    (``geom/pad_base_slope``, RULINGS 2026-11-19o (1)) -- spec §4.1: a NEW
    footprint pad on such a root is not minted (planes are step P).

    Review ``beta12-r2-review-20261207`` §2-§4: ``at`` the group's PLACE
    (every record has one: its root's centre, else its door line's, else its
    contacts', else its parts'); ``door_cells`` at most 64 of its door
    line's cells (lat, lon) for the record card; ``contacts`` at most 64
    ``(lat, lon, y)`` of the cells its ground seat reads (its largest
    contact level's ground-meeting cells; an ``isolated`` group's lowest
    contact feet; with no floor of its own, its lowest geometry, I4)."""

    gid: int
    cls: str
    pids: tuple[int, ...]
    rows: tuple[str, ...]
    members: tuple[Member, ...] = ()
    adapted_pids: tuple[int, ...] = ()
    levels: tuple[Level, ...] = ()
    perimeter: tuple[Stretch, ...] = ()
    door_line: "DoorLine | None" = None
    ends: "Ends | None" = None
    root_how: str = "none"
    z0_est: "float | None" = None
    posts: tuple[tuple[float, float, float], ...] = ()
    floors: tuple[tuple[float, float, float], ...] = ()
    seat: "_t.Mapping[str, _t.Any] | None" = None
    sloped_base: bool = False
    at: "LL | None" = None
    door_cells: tuple[LL, ...] = ()
    contacts: tuple[tuple[float, float, float], ...] = ()
    #: I1 (``airport/group_frame``): ``P_ref``, the height X-Plane stands the
    #: frame's ``y = 0`` at with every row on its own anchor -- every ``y``
    #: of the record is over it, and a seat's displacement is ``z0 - frame_z``
    frame_z: "float | None" = None
    #: I4: the lowest ``y`` of the group's solid geometry in its frame
    base_y: "float | None" = None
    #: a piece's lowest geometry over the highest ground its own anchor
    #: family's seeds in reach show (``airport/group_attach`` rule 3,
    #: ``Attached.aloft_m``; ``None``: no such seed or not a piece)
    aloft_m: "float | None" = None
    #: the keys of the group's underside and water maps (in memory only)
    map_keys: tuple = _dc.field(default=(), compare=False)
    #: the keys of its UNDERSIDE maps alone (``Airport.undersides``; the
    #: seat's cells and the perimeter's population; in memory only)
    under_keys: tuple = _dc.field(default=(), compare=False)
    #: the door line's modal cells ``((e, n), ...)`` in the airport frame,
    #: where the seat reads the solved airside (§3.1; in memory only)
    door_xy: tuple = _dc.field(default=(), compare=False)
    #: THE PIECE TABLE (:class:`Piece`, ``airport/group_pieces``): its one
    #: pad's root, level and sheet pieces, read once (in memory only)
    pieces: tuple = _dc.field(default=(), compare=False)

    @property
    def excepted(self) -> bool:
        """The group takes no group zero (:data:`EXCEPTED`)."""
        return self.cls in EXCEPTED

    @property
    def root_y(self) -> "float | None":
        """The y of its root level where cells witness one (area over 0);
        ``None`` for a nominal root (a group read by its contacts alone,
        whose feet need not stand at its origin: MEASURED KATL g381, its
        one contact 2.51 m up)."""
        return next((float(lv.y) for lv in self.levels
                     if lv.kind == "root" and lv.area_m2 > 0.0), None)

    def to_dict(self) -> dict:
        return {"gid": self.gid, "cls": self.cls, "pids": list(self.pids),
                "rows": list(self.rows), "members": [m.to_dict() for m in self.members],
                "adapted_pids": list(self.adapted_pids),
                "levels": [x.to_dict() for x in self.levels],
                "perimeter": [s.to_dict() for s in self.perimeter],
                "door_line": None if self.door_line is None else self.door_line.to_dict(),
                "ends": None if self.ends is None else self.ends.to_dict(),
                "root_how": self.root_how, "z0_est": self.z0_est,
                "posts": [list(p) for p in self.posts],
                "floors": [list(p) for p in self.floors],
                "seat": None if self.seat is None else dict(self.seat),
                "sloped_base": self.sloped_base,
                "at": None if self.at is None else list(self.at),
                "door_cells": [list(p) for p in self.door_cells],
                "contacts": [list(p) for p in self.contacts],
                "frame_z": self.frame_z, "base_y": self.base_y, "aloft_m": self.aloft_m}

    @classmethod
    def from_dict(cls, d: _t.Mapping) -> "GroupRecord":
        def trip(v):
            return (float(v[0]), float(v[1]), float(v[2]))
        return cls(int(d["gid"]), str(d["cls"]), tuple(int(p) for p in d["pids"]),
                   tuple(str(r) for r in d["rows"]),
                   tuple(Member.from_dict(m) for m in d.get("members") or ()),
                   tuple(int(p) for p in d.get("adapted_pids") or ()),
                   tuple(Level.from_dict(x) for x in d.get("levels") or ()),
                   tuple(Stretch.from_dict(s) for s in d.get("perimeter") or ()),
                   None if d.get("door_line") is None else DoorLine.from_dict(d["door_line"]),
                   None if d.get("ends") is None else Ends.from_dict(d["ends"]),
                   str(d.get("root_how") or "none"),
                   None if d.get("z0_est") is None else float(d["z0_est"]),
                   tuple(trip(p) for p in d.get("posts") or ()),
                   tuple(trip(p) for p in d.get("floors") or ()),
                   None if d.get("seat") is None else dict(d["seat"]),
                   bool(d.get("sloped_base", False)),
                   None if d.get("at") is None else _ll(d["at"]),
                   tuple(_ll(p) for p in d.get("door_cells") or ()),
                   tuple(trip(p) for p in d.get("contacts") or ()),
                   None if d.get("frame_z") is None else float(d["frame_z"]),
                   None if d.get("base_y") is None else float(d["base_y"]),
                   None if d.get("aloft_m") is None else float(d["aloft_m"]))


def root_levels(recs: _t.Iterable[GroupRecord]) -> dict[int, float]:
    """``gid -> y`` of each record's witnessed root level
    (:attr:`GroupRecord.root_y`): the level of its unwitnessed outline
    additions (``constraints/group_pads``, ``planar/low_slices``)."""
    return {int(r.gid): y for r in recs if (y := r.root_y) is not None}


def records_of(plan: _t.Any) -> tuple[GroupRecord, ...]:
    """The group records a rebake plan (``RebakePlan.groups``, or its JSON
    mapping's ``groups``) carries; ``()`` in an older plan."""
    raw = plan.get("groups") if isinstance(plan, _t.Mapping) else getattr(plan, "groups", ())
    return tuple(GroupRecord.from_dict(r) for r in raw or ())


def class_counts(records: _t.Iterable[GroupRecord]) -> dict[str, int]:
    """Groups per class, every class of :data:`CLASSES` named."""
    out = dict.fromkeys(CLASSES, 0)
    for r in records:
        out[r.cls] = out.get(r.cls, 0) + 1
    return out
