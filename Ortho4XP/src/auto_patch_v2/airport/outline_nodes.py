"""THE NODES OF THE OUTLINE GROUPS (owner RULINGS 2026-12-13a; spec
``outline-groups-spec-20261213.md`` §2.2, §2.4): every placed object and
``.agp`` piece read AT REST, its solid components classed, the bodies
placed in plan.

THE CLASSES (one per solid component of a file, ``[outline_groups]``):

* FENCE: line-shaped (``line_object.is_line_shaped``), the whole file
  line-shaped or the component longer than ``fence_min_len_m``, taller than
  ``fence_min_h_m`` and under ``[rebake] line_object_max_h``, its base under
  ``fence_base_max_m``.  No outline; links nothing (13a (4)).
* RAILING: the same line standing at or over ``fence_base_max_m`` (on a
  deck).  No outline; it joins the group it stands in (13a, first pass);
  ``railing_links`` true reads it as a BODY, as the prototype drew it.
* HANGING: the same line hanging ``fence_base_max_m`` or more under its
  zero -- no fence (a fence stands on its ground): a sunk station's
  platform.  No outline, links nothing; it rides its FILE's group, else the
  group it stands in (owner 2026-12-15T13:15Z: the station's pad takes its
  platforms).
* SHEET: no thicker than ``[placement] isolated_sheet_max_aspect`` x its
  length (capped at ``sheet_aspect_cap_m``) or than ``sheet_thin_max_m``,
  its top at or under ``sheet_top_max_m``.  No outline (13a (2)).
* BODY: the rest.  Its plan triangles are its outline; a face of less plan
  area than ``vertical_face_area_m2`` is drawn as its plan line.

NOT A NODE (§2.4): a draped triangle (X-Plane lays it on the ground), a
range hidden at rest, a file with no solid triangle; an ``.agp``'s
``OBJ_DRAPED`` pieces.  A file with no solid triangle and lights
(:attr:`_FileShape.lights`) is LIGHT-ONLY: the group pass may make it a
content.  A terrain model (the GROUND class of the footprint view) is no
node either: it is the ground.

Placement: ``geom.place_matrix.place`` (the frame's own metres, the #2356
X-Plane scale), ``.agp`` pieces through ``agp_pieces.placed_pieces``.
Nothing here names a pack, an object or an airport."""
from __future__ import annotations

import dataclasses as _dc
import os
import typing as _t

import numpy as np

__all__ = ["BODY", "SHEET", "FENCE", "RAILING", "HANGING", "nodes"]

#: component classes (module doc)
BODY, SHEET, FENCE, RAILING, HANGING = 0, 1, 2, 3, 4


@_dc.dataclass(frozen=True)
class _Rules:
    """The numbers the classes and the drawing read (module doc)."""

    cell_m: float
    face_m2: float
    top_m: float
    thin_m: float
    cap_m: float
    aspect: float
    fence_len_m: float
    fence_h_m: float
    fence_base_m: float
    line: _t.Any
    railing_links: bool


def _rules(law: _t.Any) -> _Rules:
    """The bound law's :class:`_Rules`."""
    from . import line_object as _lo
    og = law.tables.structures.outline_groups
    return _Rules(float(og.outline_cell_m), float(og.vertical_face_area_m2),
                 float(og.sheet_top_max_m), float(og.sheet_thin_max_m),
                 float(og.sheet_aspect_cap_m),
                 float(law.tables.structures.placement.isolated_sheet_max_aspect),
                 float(og.fence_min_len_m), float(og.fence_min_h_m),
                 float(og.fence_base_max_m), _lo.line_law(law), bool(og.railing_links))


@_dc.dataclass(frozen=True)
class _FileShape:
    """One file at rest: per solid component its class, its y range and (a
    body) its plan triangles ``(m, 6)`` authored ``x0 z0 x1 z1 x2 z2`` and a
    point on it ``(x, z)``; ``same`` whether the components are the
    authored file's (``obj8.ResourceCache.components``) index for index (a
    railing carries its plan triangles too: where it stands);
    ``lights`` a light-only file's light points ``(k, 2)`` authored ``x z``."""

    kind: np.ndarray
    min_y: np.ndarray
    max_y: np.ndarray
    tris: tuple
    pick: np.ndarray
    same: bool
    lights: np.ndarray


_LIGHT3 = (b"LIGHT_NAMED", b"LIGHT_PARAM")
_LIGHT1 = (b"LIGHT_CUSTOM", b"LIGHT_SPILL_CUSTOM", b"VLIGHT")


def _lights(raw: bytes) -> np.ndarray:
    """The plan points ``(x, z)`` of a file's lights."""
    out = []
    for ln in raw.split(b"\n"):
        t = ln.split()
        if not t or not t[0].startswith((b"LIGHT", b"VLIGHT")):
            continue
        at = 2 if t[0] in _LIGHT3 else 1 if t[0] in _LIGHT1 else 0
        if at and len(t) >= at + 3:
            try:
                out.append((float(t[at]), float(t[at + 2])))
            except ValueError:
                continue
    return np.asarray(out, dtype=float).reshape(-1, 2)


def _geometry(path: str, cache: _t.Any) -> "tuple[_t.Any, list, bool, bytes] | None":
    """``(geometry at rest, its components, same as the authored ones, the
    file's bytes)``: the cache's own reading where the file animates
    nothing, else :func:`obj8.parse_obj8` at rest."""
    from . import obj8 as _obj8
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError:
        return None
    if b"ANIM_" not in raw:
        g = cache.geometry(path)
        return (None if g is None else (g, cache.components(path), True, raw))
    try:
        g = _obj8.parse_obj8(path, at_rest=True)
    except (OSError, ValueError):
        return None
    a = cache.geometry(path)
    same = (a is not None and a.solid.shape == g.solid.shape
            and a.vertices.shape == g.vertices.shape)
    return g, _obj8.solid_components(g), same, raw


def _classes(g: _t.Any, comps: _t.Sequence[_t.Any], r: _Rules) -> np.ndarray:
    """Each component's class (module doc)."""
    from . import line_object as _lo
    shp = [_lo.component_shape(g, c, r.line.ribbon, r.line.line_object_max_h) for c in comps]
    line = [_lo.is_line_shaped(g, c, r.line) for c in comps]
    every = bool(comps) and all(line)
    out = np.full(len(comps), BODY, dtype=np.int8)
    for i, (c, (ln, wd, h)) in enumerate(zip(comps, shp, strict=True)):
        if (line[i] and (every or ln > r.fence_len_m) and r.fence_h_m < h
                < r.line.line_object_max_h):
            if -r.fence_base_m < c.min_y < r.fence_base_m:
                out[i] = FENCE
                continue
            if c.min_y <= -r.fence_base_m:
                out[i] = HANGING
                continue
            if not r.railing_links:
                out[i] = RAILING
                continue
        flat = h <= min(r.aspect * ln, r.cap_m) and wd > 0 and c.max_y <= r.top_m
        if flat or (h <= r.thin_m and c.max_y <= r.top_m):
            out[i] = SHEET
    return out


def _plan(g: _t.Any, c: _t.Any, face_m2: float) -> tuple[np.ndarray, np.ndarray]:
    """``(triangles (m, 6), a point on the outline)``: the component's plan
    triangles, a face of less plan area as its plan line (each once)."""
    t = np.asarray(g.vertices)[np.asarray(c.tris)][:, :, [0, 2]]
    a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    area = 0.5 * np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
    keep = area > face_m2
    tri = np.unique(t[keep].reshape(-1, 6), axis=0) if keep.any() else np.zeros((0, 6))
    if (~keep).any():
        tri = np.vstack((tri, np.unique(np.round(t[~keep].reshape(-1, 6), 2), axis=0)))
    if keep.any():
        k = int(np.argmax(area))
        pick = t[k].mean(axis=0)
    else:
        pick = t[0, 0]
    return tri, np.asarray(pick, dtype=float)


def _file_shape(path: str, cache: _t.Any, r: _Rules, memo: dict) -> "_FileShape | None":
    """``path`` read at rest and classed (module doc), memoised in ``memo``;
    ``None`` for a file that cannot be read."""
    if path in memo:
        return memo[path]
    got = _geometry(path, cache)
    out = None
    if got is not None:
        g, comps, same, raw = got
        kind = _classes(g, comps, r)
        tris, pick = [], np.zeros((len(comps), 2))
        for i, c in enumerate(comps):
            if kind[i] in (BODY, RAILING, HANGING):
                t, pick[i] = _plan(g, c, r.face_m2)
                tris.append(t)
            else:
                tris.append(np.zeros((0, 6)))
        lights = _lights(raw) if not comps and not len(g.draped) else np.zeros((0, 2))
        out = _FileShape(kind, np.array([c.min_y for c in comps], dtype=float),
                        np.array([c.max_y for c in comps], dtype=float), tuple(tris),
                        pick, bool(same), lights)
    memo[path] = out
    return out


@_dc.dataclass(frozen=True)
class _Rows:
    """Every placement drawn: per placement its DSF row (index into
    ``ids``), its file, its frame anchor ``xy`` (``place_matrix`` placed
    point), heading and the authored lift of its zero over its ground
    (``OBJECT_AGL`` / an ``.agp`` piece's height; 0 otherwise)."""

    ids: tuple[str, ...]
    row: np.ndarray
    path: tuple[str, ...]
    xy: tuple
    heading: np.ndarray
    lift: np.ndarray


def _agp_pieces(o: _t.Any, to_ll: _t.Any, place_at: _t.Any, memo: dict) -> list:
    """``(path, xy, heading, height)`` of an ``.agp`` row's placed pieces."""
    from . import agp_pieces as _ap
    p = o.resolved_path
    if p not in memo:
        memo[p] = _ap.read_agp(p) if os.path.isfile(p) else None
    agp = memo[p]
    if agp is None:
        return []
    lat, lon = to_ll(float(o.xy[0]), float(o.xy[1]))
    return [(pc.obj, place_at(pc.lon, pc.lat), float(pc.heading_deg), float(pc.height))
            for pc in _ap.placed_pieces(agp, lon, lat, float(o.heading_deg))]


def _rows_of(airport: _t.Any, ground: _t.Collection[str] = ()) -> _Rows:
    """Every drawn placement of ``airport.dsf_objects`` (module doc): an
    ``.obj`` row itself, an ``.agp`` row (not ``OBJECT_MSL``) its pieces;
    the rows of ``ground`` (terrain models) left out."""
    gset = set(ground)
    to_ll = airport.frame.transformers()[1]
    place_at = airport.frame.placer()
    ids: list[str] = []
    row, path, xy, hdg, lift = [], [], [], [], []
    agps: dict = {}
    for o in getattr(airport, "dsf_objects", ()) or ():
        res = getattr(o, "resolved_path", None)
        if not res or str(o.id) in gset:
            continue
        agl = float(o.y_offset_m or 0.0) if o.kind == "OBJECT_AGL" else 0.0
        low = res.lower()
        if low.endswith(".agp"):
            if o.kind == "OBJECT_MSL":
                continue
            got = _agp_pieces(o, to_ll, place_at, agps)
        elif low.endswith(".obj"):
            got = [(res, o.xy, float(o.heading_deg), 0.0)]
        else:
            continue
        if not got:
            continue
        ri = len(ids)
        ids.append(str(o.id))
        for p, at, h, up in got:
            row.append(ri)
            path.append(p)
            xy.append(at)
            hdg.append(h)
            lift.append(up + agl)
    return _Rows(tuple(ids), np.asarray(row, dtype=np.int64), tuple(path), tuple(xy),
                np.asarray(hdg, dtype=float), np.asarray(lift, dtype=float))


@_dc.dataclass(frozen=True)
class _Nodes:
    """The placed BODIES (module doc), one per (placement, component): its
    placement, component, frame plan box ``e0 n0 e1 n1``, a frame point on
    its outline, and its bottom over its anchor's ground in the pack's own
    frame (authored ``min_y`` + lift); ``tri`` the frame triangles ``(t, 6)``
    of every body, ``owner`` each one's node.  ``shapes`` per placement its
    :class:`_FileShape` (``None``: unreadable)."""

    rows: _Rows
    shapes: tuple
    place: np.ndarray
    comp: np.ndarray
    box: np.ndarray
    pick: np.ndarray
    bottom: np.ndarray
    tri: np.ndarray
    owner: np.ndarray


def nodes(airport: _t.Any, cache: _t.Any, law: _t.Any,
          ground: _t.Collection[str] = (), memo: "dict | None" = None) -> _Nodes:
    """The placed bodies of ``airport`` (module doc).  ``memo`` keeps the
    files' readings across calls."""
    from ..geom.place_matrix import place
    r = _rules(law)
    rows = _rows_of(airport, ground)
    memo = {} if memo is None else memo
    shapes = tuple(_file_shape(p, cache, r, memo) for p in rows.path)
    place_i, comp_i, picks, bottoms, tris, owners = [], [], [], [], [], []
    n = 0
    for k, fs in enumerate(shapes):
        if fs is None:
            continue
        body = np.flatnonzero(fs.kind == BODY)
        if not len(body):
            continue
        cnt = np.fromiter((len(fs.tris[i]) for i in body), dtype=np.int64, count=len(body))
        t = np.concatenate([fs.tris[i] for i in body])
        xy, h = rows.xy[k], float(rows.heading[k])
        e, nn = place(xy, h, t[:, 0::2], t[:, 1::2])
        pe, pn = place(xy, h, fs.pick[body, 0], fs.pick[body, 1])
        placed = np.empty_like(t)
        placed[:, 0::2], placed[:, 1::2] = e, nn
        tris.append(placed)
        owners.append(np.repeat(np.arange(n, n + len(body)), cnt))
        place_i.append(np.full(len(body), k))
        comp_i.append(body)
        picks.append(np.column_stack((pe, pn)))
        bottoms.append(fs.min_y[body] + rows.lift[k])
        n += len(body)
    if not n:
        z = np.zeros(0)
        return _Nodes(rows, shapes, z.astype(np.int64), z.astype(np.int64),
                     np.zeros((0, 4)), np.zeros((0, 2)), z, np.zeros((0, 6)),
                     z.astype(np.int64))
    tri = np.concatenate(tris)
    owner = np.concatenate(owners)
    xs, ys = tri[:, 0::2], tri[:, 1::2]
    lo_e, lo_n = np.full(n, np.inf), np.full(n, np.inf)
    hi_e, hi_n = np.full(n, -np.inf), np.full(n, -np.inf)
    np.minimum.at(lo_e, owner, xs.min(axis=1))
    np.minimum.at(lo_n, owner, ys.min(axis=1))
    np.maximum.at(hi_e, owner, xs.max(axis=1))
    np.maximum.at(hi_n, owner, ys.max(axis=1))
    box = np.column_stack((lo_e, lo_n, hi_e, hi_n))
    return _Nodes(rows, shapes, np.concatenate(place_i), np.concatenate(comp_i), box,
                 np.concatenate(picks), np.concatenate(bottoms), tri, owner)
