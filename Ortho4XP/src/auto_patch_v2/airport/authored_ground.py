"""AUTHORED GROUND: the ground a scenery pack's author SHAPED, shipped with
the pack as data, taken as the airport's ground (owner 2026-12-16, the
MSFS port: "this should define how the terrain should be shaped for the
objects").

A converted MSFS pack carries its author's terraforming beside its
placements, ``<pack>/msfs_terrain.geojson`` (written by msfs2xp, schema
:data:`SCHEMA`).  Where it shapes the ground the pack's objects stand on
it as authored, so the engine never reads or seats them (owner
2026-12-16: "in lieu of XPTerrainBuilder doing any object reading, or
seating").  Three readers take it:

* DEM PREP (``O4_Airport_Elevation_Insets.overlay_authored_ground``)
  substitutes :func:`compose` into the tile raster after the flat-site
  substitution and before the ``.alt`` write, so the mesh and the solve
  sample one surface, outside the patch too;
* THE SOLVE (``constraints/authored_ground``) holds every non-runway vertex
  inside a KEPT core at the authored height, hard;
* THE SAMPLER (:class:`AuthoredDem`) reads every authored CORE exactly,
  between the raster's posts, for every ground reader of the build.

THE HYBRID (owner 2026-12-16 22:16Z, "a geojson becomes an additional
optional step that runs right before we process all the objects and
somehow takes the ones it defines out of the list"; hybrid spec
msfs-authored-ground-hybrid-spec-20261216, option D, owner yes 23:21Z):

* ONE VERDICT PER FEATURE, made once in DEM prep on the raw raster
  (:func:`classify`): class 1 JOIN (our airside can meet its edge within
  ``[cockpit] visual_m + pavement_max_grade x falloff``, or no airside
  pavement meets it), class 2 CUT (its edge stands ``[road_gen]
  pack_top_min_m`` or more BELOW the real ground beside it: the ground under
  a pack structure), class 3 NO-JOIN (everything else) -- WITHDRAWN: not
  baked, not read, its objects ours.  DEM prep stamps the verdict on the
  raster; the build reads it (:func:`with_classes`), never re-measures.
* THE TAKE-OUT (hybrid spec §2.1-2.3, not yet built): a DSF row whose anchor stands in a KEPT
  core (class 1 or 2) is the pack's -- the terrain-feature path (RULINGS
  2026-10-20aq): never partitioned, seated or rewritten.  Every other row
  falls through to our grouping and seating.
* THE CROSSINGS (hybrid spec §2.4, not yet built): a bridge, deck, pad or bore whose
  footprint lies at least half in kept cores is the pack's; elsewhere our
  structure code runs as at any airport.

THE FEATURES (``properties.kind``), heights metres MSL:

* ``flatten`` -- a Polygon held at ``z_m``, blended to the ground below
  over ``falloff_m`` outside its edge;
* ``ribbon`` -- a LineString of ``[lon, lat, z]``, ``width_m`` wide (full
  width), its height interpolated along the line, the same falloff;
* ``heightmap`` -- read only when ``footprint_confirmed``; none is yet
  (the port thread could not fix MSFS's convention), so every one is
  counted and skipped (its ``line`` / ``line_width_m`` / ``line_profile``
  are tolerated, unread).

THE CONTRACT'S TOP LEVEL (spec §7.2): ``source`` ``msfs`` | ``xplane_mesh``
| ``xplane_patch`` (absent: ``msfs``) and ``objects`` ``authored`` |
``graded`` (absent: ``authored`` for ``msfs``, else ``graded``).

THE SHORTCUT REPAIR (spec §0.5 S2, owner OWNER CALL 7): a flatten plate
may carry ``need``, the plan rectangles of the placements the producer
wrote MSL on it.  The union of EVERY plate's need, buffered by ``[authored_
ground] need_margin_m``, is the ground the objects need; a plate with a
need whose core that union covers less than ``need_cover_min`` of is LAZY
and its core shrinks to the union (per-plate clipping stranded rows on
overlapping plates; the union strands none).  A plate with an EMPTY need
takes the same cover test (hybrid spec §4 Q3, OWNER CALL 3): under it, DEM
prep hands it back to real terrain (class 3) unless it stands within
``[cockpit] visual_m`` (median) of the real ground under it.  The test
reads the FILE only, so DEM prep and the build
clip alike; only DEM prep, which holds the real terrain, widens the cut
edge into an embankment (:func:`embanked`).

Features compose in ``layer`` order (MSFS draw order: a higher layer is
drawn over a lower one), file order within a layer.  The falloff weight
is a smoothstep of the distance past the core, 1 at the core's edge and 0
at ``falloff_m``.

The rule reads the FILE only (RULINGS 05e -- no names, no airport table).
"""
from __future__ import annotations

import dataclasses as _dc
import hashlib
import json
import math
import os
import typing as _t

import numpy as np

from ..geom.authored_ground import Feature, Metric, Surface, compose, core_polygon, edge_samples

__all__ = ["FILENAME", "SCHEMA", "JOIN", "CUT", "NO_JOIN", "CoreClass", "AuthoredDem",
           "read", "path_in", "pack_has_ground", "objects_authored", "digest", "log_line",
           "embanked", "classify", "with_classes", "sampler", "compose"]

#: the file a pack ships its authored ground in, at its root
FILENAME = "msfs_terrain.geojson"
#: the schema the reader accepts
SCHEMA = "xptb.authored_ground/1"

#: THE CORE CLASSES (hybrid spec §3.1): our airside joins it / it is the
#: ground under a pack structure / withdrawn, our ground and our objects
JOIN, CUT, NO_JOIN = 1, 2, 3
#: the classes whose features are KEPT (baked, held, their objects the pack's)
KEPT_CLASSES = frozenset({JOIN, CUT})
#: where real ground is read beside a feature: this far past its falloff (m)
EDGE_OUT_M = 10.0
#: ... every this far along its edge (m)
EDGE_SPACING_M = 5.0

#: the producers the contract names (spec §7.2)
SOURCES = ("msfs", "xplane_mesh", "xplane_patch")


@_dc.dataclass(frozen=True)
class _Clip:
    """A lazy plate the shortcut repair clipped: its file ``order``, its
    core before (lon/lat rings) and the areas (m²) before and after."""

    order: int
    z_m: float
    original: tuple[tuple[tuple[float, float], ...], ...]
    area_m2: float
    kept_m2: float


@_dc.dataclass(frozen=True)
class CoreClass:
    """DEM prep's verdict on one feature (:func:`classify`): its ``cls``,
    the median ``step_m`` (authored edge minus real ground beside it, over
    the edge points our airside pavement meets; ``None`` without one), the
    join ``capacity_m``, how many airside edge points read, and why."""

    order: int
    cls: int
    step_m: float | None
    capacity_m: float
    edge_n: int
    why: str

    def stamp(self) -> list:
        """The provenance stamp's row (JSON)."""
        return [self.cls, None if self.step_m is None else round(self.step_m, 3),
                round(self.capacity_m, 3), self.edge_n, self.why]

    @classmethod
    def from_stamp(cls, order: int, row: _t.Sequence) -> "CoreClass":
        return cls(int(order), int(row[0]), None if row[1] is None else float(row[1]),
                   float(row[2]), int(row[3]), str(row[4]))


@_dc.dataclass(frozen=True)
class Ground:
    """A pack's authored ground: its shaping features (composition order),
    what it skipped, the file's identity, its producer and the plates the
    shortcut repair clipped."""

    path: str
    sha256: str
    features: tuple[Feature, ...]
    skipped: _t.Mapping[str, int]
    source: str = "msfs"
    objects: str = "authored"
    clipped: tuple["_Clip", ...] = ()
    #: flatten plates with an EMPTY need: ``order -> cover`` of their core
    #: by the buffered need union (only when some plate declares a need)
    empty_need: _t.Mapping[int, float] = _dc.field(default_factory=dict)
    #: DEM prep's verdict per feature order (:func:`with_classes`); empty
    #: before it -- every feature then counts as kept
    classes: _t.Mapping[int, CoreClass] = _dc.field(default_factory=dict)
    #: the features DEM prep withdrew (class 3), for the report
    withdrawn: tuple[Feature, ...] = ()

    def kept_orders(self) -> frozenset[int]:
        """The orders of the features held as authored."""
        return frozenset(f.order for f in self.features)

    def bounds(self, pad_deg: float = 0.0) -> tuple[float, float, float, float] | None:
        if not self.features:
            return None
        b = np.array([f.bounds() for f in self.features])
        return (float(b[:, 0].min()) - pad_deg, float(b[:, 1].min()) - pad_deg,
                float(b[:, 2].max()) + pad_deg, float(b[:, 3].max()) + pad_deg)


def path_in(pack_root: str | None) -> str:
    """The authored-ground file of a pack (``""`` without a pack)."""
    return os.path.join(pack_root, FILENAME) if pack_root else ""


def pack_has_ground(pack_root: str | None) -> bool:
    """Does the pack ship authored ground?  Its objects are then kept as
    authored and never read (module docstring)."""
    p = path_in(pack_root)
    return bool(p) and os.path.isfile(p)


def objects_authored(ground: "Ground | None") -> bool:
    """Are the pack's objects on its kept cores the pack's (the take-out,
    hybrid spec §2)?  ``objects: graded`` (an X-Plane producer) keeps
    every object ours."""
    return ground is not None and ground.objects == "authored" and bool(ground.features)


def digest(pack_root: str | None) -> str:
    """The sha256 of the pack's file (16 hex), ``""`` without one: the
    patch freshness stamp's witness that the shaping changed."""
    p = path_in(pack_root)
    if not p or not os.path.isfile(p):
        return ""
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:16]


def read(path: str, law: _t.Any = None) -> Ground | None:
    """The file at ``path`` (``None`` when absent, unreadable or of
    another schema), its lazy plates clipped (module docstring) under
    ``law`` (default: the checked-in tables).  Never raises on a bad
    feature: it is counted under ``skipped`` and left out."""
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
        doc = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        return None
    if str(doc.get("height_datum", "msl")).lower() != "msl":
        return None
    source = str(doc.get("source") or "msfs")
    objects = str(doc.get("objects") or ("authored" if source == "msfs" else "graded"))
    feats: list[Feature] = []
    needs: dict[int, list] = {}
    skipped: dict[str, int] = {}

    def skip(why: str) -> None:
        skipped[why] = skipped.get(why, 0) + 1
    for i, f in enumerate(doc.get("features") or ()):
        try:
            got = _feature(f, i)
            need = _need(f) if isinstance(got, Feature) and got.kind == "flatten" else []
        except (TypeError, ValueError, KeyError, IndexError):
            got, need = "malformed", []
        if isinstance(got, Feature):
            feats.append(got)
            if need or got.kind == "flatten":
                needs[i] = need
        else:
            skip(got)
    if law is None:
        from ..law.tables import load_default
        law = load_default()
    feats, clipped, empty = _clip_lazy(feats, needs, law.tables.structures.authored_ground)
    feats.sort(key=lambda f: (f.layer, f.order))
    return Ground(path, hashlib.sha256(raw).hexdigest()[:16], tuple(feats), skipped,
                  source, objects, tuple(clipped), empty)


def _need(f: _t.Mapping) -> list:
    """The plate's ``need`` rings (lon/lat), ``[]`` when empty or absent."""
    geom = (f.get("properties") or {}).get("need") or {}
    kind, coords = geom.get("type"), geom.get("coordinates") or ()
    polys = [coords] if kind == "Polygon" else list(coords) if kind == "MultiPolygon" else []
    out = []
    for poly in polys:
        rings = [tuple((float(p[0]), float(p[1])) for p in r) for r in poly if len(r) >= 3]
        if rings:
            out.append(rings)
    return out


def _clip_lazy(feats: list[Feature], needs: _t.Mapping[int, list], cfg: _t.Any
               ) -> tuple[list[Feature], list[_Clip], dict[int, float]]:
    """THE SHORTCUT REPAIR (module docstring): ``feats`` with every lazy
    plate's core shrunk to the buffered union of all needs, the clips, and
    each EMPTY-need plate's cover by that union (``needs`` names every
    plate, ``[]`` for an empty need)."""
    declared = {k: v for k, v in needs.items() if v}
    if not declared:
        return feats, [], {}
    import shapely
    pts = [p for rings in declared.values() for poly in rings for r in poly for p in r]
    m = Metric(float(np.mean([p[0] for p in pts])), float(np.mean([p[1] for p in pts])))

    def poly_m(rings) -> _t.Any:
        rr = [np.column_stack(m.xy([p[0] for p in r], [p[1] for p in r])) for r in rings]
        g = shapely.Polygon(rr[0], rr[1:])
        return g if g.is_valid else shapely.make_valid(g)
    union = shapely.union_all([poly_m(poly) for rings in declared.values() for poly in rings])
    union = union.buffer(float(cfg.need_margin_m))
    out: list[Feature] = []
    clips: list[_Clip] = []
    empty: dict[int, float] = {}
    for f in feats:
        if f.kind != "flatten" or f.order not in needs:
            out.append(f)
            continue
        core = poly_m(f.rings)
        area = float(core.area)
        kept = core.intersection(union)
        if f.order not in declared:
            empty[f.order] = float(kept.area) / area if area > 0.0 else 1.0
            out.append(f)
            continue
        if area <= 0.0 or kept.area / area >= float(cfg.need_cover_min):
            out.append(f)
            continue
        clips.append(_Clip(f.order, f.z_m, f.rings, area, float(kept.area)))
        for part in getattr(kept, "geoms", (kept,)):
            if part.geom_type != "Polygon" or part.is_empty:
                continue
            rings = tuple(tuple(zip(*m.ll(*np.asarray(r.coords).T), strict=True))
                          for r in (part.exterior, *part.interiors))
            out.append(_dc.replace(f, rings=rings))
    return out, clips, empty


def _feature(f: _t.Mapping, order: int) -> "Feature | str":
    props = f.get("properties") or {}
    kind = str(props.get("kind", ""))
    geom = f.get("geometry") or {}
    falloff = max(0.0, float(props.get("falloff_m") or 0.0))
    layer = int(props.get("layer") or 0)
    if kind == "flatten":
        if geom.get("type") != "Polygon":
            return "flatten without a polygon"
        rings = tuple(tuple((float(p[0]), float(p[1])) for p in r)
                      for r in geom["coordinates"] if len(r) >= 3)
        z = float(props["z_m"])
        if not rings or not math.isfinite(z):
            return "flatten without a ring or height"
        return Feature("flatten", rings, z, 0.0, falloff, layer, order)
    if kind == "ribbon":
        if geom.get("type") != "LineString":
            return "ribbon without a line"
        pts = tuple((float(p[0]), float(p[1]), float(p[2])) for p in geom["coordinates"])
        width = float(props.get("width_m") or 0.0)
        if len(pts) < 2 or width <= 0.0 or not all(math.isfinite(p[2]) for p in pts):
            return "ribbon without a line, width or heights"
        return Feature("ribbon", (pts,), math.nan, width, falloff, layer, order)
    if kind == "heightmap":
        return ("heightmap (footprint confirmed, not yet read)"
                if props.get("footprint_confirmed") else "heightmap (footprint unconfirmed)")
    return f"unknown kind {kind!r}"


def log_line(icao: str, ground: Ground | None) -> str:
    """The build log's one line on an airport's authored ground."""
    if ground is None:
        return f"[authored-ground] {icao}: none"
    kinds: dict[str, int] = {}
    for f in ground.features:
        kinds[f.kind] = kinds.get(f.kind, 0) + 1
    got = ", ".join(f"{n} {k}" for k, n in sorted(kinds.items())) or "no features"
    skip = "; skipped " + ", ".join(f"{n} {k}" for k, n in sorted(ground.skipped.items())) \
        if ground.skipped else ""
    return (f"[authored-ground] {icao}: {got} from {os.path.basename(ground.path)} "
            f"(sha {ground.sha256}, source {ground.source}, objects {ground.objects}){skip}"
            + (f"; {len(ground.clipped)} lazy plate(s) clipped to their objects' need, "
               f"{sum(c.area_m2 - c.kept_m2 for c in ground.clipped) / 1e4:.1f} ha "
               f"handed back to real terrain" if ground.clipped else "")
            + (f"; DEM prep kept {len(ground.features)} feature(s) and withdrew "
               f"{len(ground.withdrawn)} (class 3: our ground, our objects)"
               if ground.classes else "")
            + ("; objects anchored in a kept core are the pack's, the rest ours"
               if objects_authored(ground) else "; the pack's objects are read and graded"))


def embanked(ground: Ground, base_z: _t.Callable[[np.ndarray, np.ndarray], np.ndarray],
             grade: float) -> Ground:
    """DEM PREP's ground (spec §0.5): each clipped plate's falloff widened
    so the cut edge falls to the real terrain ``base_z(lon, lat)`` no
    steeper than ``grade`` -- an embankment round what the objects need,
    never a cliff.  The drop is the plate's height over the median real
    ground on what it handed back (posts read on a grid of the old core).
    The CORES are the file's (:func:`read`), so the build's sampler and
    rows, which never see the real terrain under a plate, agree with it."""
    if not ground.clipped or grade <= 0.0:
        return ground
    import shapely
    widen: dict[int, float] = {}
    for c in ground.clipped:
        lon = [p[0] for p in c.original[0]]
        lat = [p[1] for p in c.original[0]]
        m = Metric(float(np.mean(lon)), float(np.mean(lat)))
        rr = [np.column_stack(m.xy([p[0] for p in r], [p[1] for p in r])) for r in c.original]
        old = shapely.Polygon(rr[0], rr[1:])
        old = old if old.is_valid else shapely.make_valid(old)
        x0, y0, x1, y1 = old.bounds
        step = max(2.0, math.sqrt(max(old.area, 1.0)) / 40.0)
        gx, gy = np.meshgrid(np.arange(x0, x1, step), np.arange(y0, y1, step))
        gx, gy = gx.ravel(), gy.ravel()
        inside = shapely.contains_xy(old, gx, gy)
        lo, la = m.ll(gx[inside], gy[inside])
        _z, core = compose([f for f in ground.features if f.order == c.order], lo, la, np.nan)
        lo, la = lo[~core], la[~core]
        real = np.asarray(base_z(lo, la), dtype=float) if lo.size else np.empty(0)
        real = real[np.isfinite(real)]
        if real.size:
            widen[c.order] = abs(c.z_m - float(np.median(real))) / grade
    if not widen:
        return ground
    feats = tuple(_dc.replace(f, falloff_m=max(f.falloff_m, widen[f.order]))
                  if f.order in widen else f for f in ground.features)
    return _dc.replace(ground, features=feats)


def airside_ll(icao: str, xplane_root: str, law: _t.Any) -> _t.Any:
    """The airport's apt.dat taxiway and apron pavement in ``(lon, lat)``
    (shapely), its runways cut out: the ground our airside law holds at a
    feature's edge (:func:`classify`; read as DEM prep's flat site reads
    the airport, ``load.read_apt``)."""
    import shapely
    from .load import read_apt
    _sel, _block, apt, _bres, _frame = read_apt(icao, xplane_root, law)
    polys = []
    for p in apt.pavements:
        g = shapely.Polygon(p.rings[0], list(p.rings[1:]))
        polys.append(g if g.is_valid else shapely.make_valid(g))
    pave = shapely.union_all(polys) if polys else shapely.Polygon()
    cuts = []
    for rw in apt.runways:
        (_d0, la0, lo0, *_r0), (_d1, la1, lo1, *_r1) = rw.ends
        m = Metric((lo0 + lo1) / 2.0, (la0 + la1) / 2.0)
        x, y = m.xy([lo0, lo1], [la0, la1])
        strip = shapely.LineString(np.column_stack([x, y])).buffer(
            float(rw.width_m) / 2.0, cap_style="flat")
        cuts.append(shapely.transform(
            strip, lambda c, m=m: np.column_stack(m.ll(c[:, 0], c[:, 1]))))
    return pave.difference(shapely.union_all(cuts)) if cuts else pave


def classify(ground: Ground, real_z: _t.Callable[[np.ndarray, np.ndarray], np.ndarray],
             airside: _t.Any, law: _t.Any) -> dict[int, CoreClass]:
    """THE ONE VERDICT PER FEATURE (hybrid spec §3.1), made in DEM prep on
    the raster ``real_z(lon, lat)`` before any feature is applied, against
    ``airside`` (:func:`airside_ll`, ``(lon, lat)``).  ``step`` is the
    author's height just inside the core's edge minus the real ground
    :data:`EDGE_OUT_M` past its falloff, median over the edge points our
    airside pavement holds; existing law numbers only."""
    import shapely
    visual = float(law.tables.emit.cockpit.visual_m)
    grade = float(law.tables.common.pavement_max_grade)
    cut = float(law.tables.structures.road_gen.pack_top_min_m)
    cover_min = float(law.tables.structures.authored_ground.need_cover_min)
    b = ground.bounds()
    if b is None:
        return {}
    m = Metric((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0)
    surf = Surface(ground.features, m.lon0, m.lat0)
    air = shapely.transform(airside, lambda c: np.column_stack(m.xy(c[:, 0], c[:, 1])))
    shapely.prepare(air)
    by_order: dict[int, list[Feature]] = {}
    for f in ground.features:
        by_order.setdefault(f.order, []).append(f)
    out: dict[int, CoreClass] = {}
    for order, parts in sorted(by_order.items()):
        cap = visual + grade * max(f.falloff_m for f in parts)
        empty = _empty_need_off(ground, order, parts, m, real_z, cover_min, visual)
        if empty is not None:
            out[order] = CoreClass(order, NO_JOIN, None, cap, 0, empty)
            continue
        steps: list[np.ndarray] = []
        for f in parts:
            o, i = edge_samples(f, m, EDGE_OUT_M, EDGE_SPACING_M)
            on = shapely.contains_xy(air, o[:, 0], o[:, 1]) if len(o) else np.zeros(0, bool)
            if not on.any():
                continue
            olo, ola = m.ll(o[on, 0], o[on, 1])
            ilo, ila = m.ll(i[on, 0], i[on, 1])
            real = np.asarray(real_z(olo, ola), dtype=float)
            zin, _c = surf.at(ilo, ila, np.asarray(real_z(ilo, ila), dtype=float))
            d = zin - real
            steps.append(d[np.isfinite(d)])
        d = np.concatenate(steps) if steps else np.empty(0)
        if not d.size:
            out[order] = CoreClass(order, JOIN, None, cap, 0, "no airside pavement at its edge")
            continue
        step = float(np.median(d))
        if abs(step) <= cap:
            cls, why = JOIN, "our airside meets its edge within the law"
        elif step <= -cut:
            cls, why = CUT, "ground under a pack structure"
        else:
            cls, why = NO_JOIN, "our airside cannot meet its edge within the law"
        out[order] = CoreClass(order, cls, step, cap, int(d.size), why)
    return out


def _empty_need_off(ground: Ground, order: int, parts: _t.Sequence[Feature], m: Metric,
                    real_z: _t.Callable, cover_min: float, visual: float) -> str | None:
    """Why an EMPTY-need plate is handed back (module docstring), or ``None``."""
    cover = ground.empty_need.get(order)
    if cover is None or cover >= cover_min:
        return None
    import shapely
    core = shapely.union_all([core_polygon(f, m) for f in parts])
    x0, y0, x1, y1 = core.bounds
    step = max(2.0, math.sqrt(max(core.area, 1.0)) / 40.0)
    gx, gy = np.meshgrid(np.arange(x0, x1, step), np.arange(y0, y1, step))
    inside = shapely.contains_xy(core, gx.ravel(), gy.ravel())
    lo, la = m.ll(gx.ravel()[inside], gy.ravel()[inside])
    real = np.asarray(real_z(lo, la), dtype=float) if lo.size else np.empty(0)
    real = real[np.isfinite(real)]
    if not real.size:
        return None
    off = float(np.median(parts[0].z_m - real))
    if abs(off) <= visual:
        return None
    return f"empty need, handed back (cover {cover:.0%}, {off:+.2f} m over real ground)"


def with_classes(ground: Ground, classes: _t.Mapping[int, CoreClass]) -> Ground:
    """``ground`` holding only its KEPT features (class 1 or 2) under DEM
    prep's verdict ``classes``; a feature the verdict does not name is kept
    (no tile DEM prep composed reached it)."""
    if not classes:
        return ground
    keep = tuple(f for f in ground.features
                 if f.order not in classes or classes[f.order].cls in KEPT_CLASSES)
    gone = tuple(f for f in ground.features if f not in keep)
    return _dc.replace(ground, features=keep, classes=dict(classes),
                       withdrawn=(*ground.withdrawn, *gone))


class AuthoredDem:
    """THE SHARP SAMPLER (spec §2): the airport's DEM sampler with every
    authored CORE read exactly between the raster's posts -- the raster
    (DEM prep) already carries the authored ground at its posts, falloffs
    included, so only the cores are re-read.  ``z`` / ``z_many`` /
    ``z_many_ll`` read the authored ground; everything else is the wrapped
    sampler's."""

    def __init__(self, inner: _t.Any, features: _t.Sequence[Feature], crs: _t.Any,
                 origin: tuple[float, float]) -> None:
        self.inner = inner
        self.features = tuple(features)
        self.crs = crs
        self.origin = (float(origin[0]), float(origin[1]))
        self._surface: Surface | None = None
        self._inv = self._fwd = None

    def __getstate__(self) -> dict:
        st = dict(self.__dict__)
        st["_surface"] = st["_inv"] = st["_fwd"] = None
        return st

    def __setstate__(self, st: dict) -> None:
        self.__dict__.update(st)

    def _core(self, lat: np.ndarray, lon: np.ndarray, base: np.ndarray) -> np.ndarray:
        if self._surface is None:
            self._surface = Surface(self.features, self.origin[1], self.origin[0])
        z, core = self._surface.at(lon, lat, base)
        return np.where(core, z, base)

    def z_many_ll(self, lat, lon) -> np.ndarray:
        """The composite at WGS84 points, authored in the cores."""
        lat = np.asarray(lat, dtype=np.float64)
        lon = np.asarray(lon, dtype=np.float64)
        many = getattr(self.inner, "z_many_ll", None)
        if many is not None:
            base = np.asarray(many(lat, lon), dtype=float)
        else:
            if self._fwd is None:
                from pyproj import Transformer
                self._fwd = Transformer.from_crs("EPSG:4326", self.crs, always_xy=True)
            xs, ys = self._fwd.transform(lon, lat)
            from .dem import dem_z_many
            base = dem_z_many(self.inner, np.asarray(xs), np.asarray(ys))
        return self._core(lat, lon, base)

    def z_many(self, xs, ys) -> np.ndarray:
        """The ground at frame points, authored in the cores."""
        from .dem import dem_z_many
        xs, ys = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
        base = dem_z_many(self.inner, xs, ys)
        if self._inv is None:
            from pyproj import Transformer
            self._inv = Transformer.from_crs(self.crs, "EPSG:4326", always_xy=True)
        lon, lat = self._inv.transform(xs, ys)
        return self._core(np.asarray(lat), np.asarray(lon), base)

    def z(self, x: float, y: float) -> float:
        """The ground at one frame point."""
        return float(self.z_many((x,), (y,))[0])

    def __getattr__(self, name: str):
        if name in ("inner", "features", "crs", "origin", "_surface", "_inv", "_fwd") \
                or name.startswith("__"):
            raise AttributeError(name)
        return getattr(self.inner, name)


def sampler(dem: _t.Any, ground: "Ground | None", frame: _t.Any) -> _t.Any:
    """``dem`` with the authored cores read sharp (:class:`AuthoredDem`),
    or ``dem`` itself when there is no authored ground."""
    if ground is None or not ground.features or dem is None:
        return dem
    return AuthoredDem(dem, ground.features, frame.crs, frame.origin)
