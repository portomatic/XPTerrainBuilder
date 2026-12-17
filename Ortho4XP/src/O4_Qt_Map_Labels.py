"""The Qt map's labels (issue #817): tile and airport labels, painted.

The RULES are :mod:`O4_Map_Labels` (shared with the macOS app); this
module only paints them, in VIEWPORT coordinates (a label is
screen-sized by definition):

* :func:`paint_tile_labels` -- every visible tile's coordinate top-left
  and, where ortho is installed, its imagery bottom-left, on pills;
* :class:`AirportLayer` -- airport marks and labels by size, laid out once
  per viewport change (the plan is cached on the view's geometry) and
  painted every frame.

Mac twin: ``Sources/XPTerrainBuilder/MapCanvasLabels.swift``.
"""

import math
import sys
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import O4_Airport_Rank as RANK
import O4_Map_Labels as LABELS
import O4_Qt_Map_Legend as QTLEGEND
import O4_Text_Scale as TS
import O4_Tile_Volume as TVOL
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetricsF, QPainter, QPen, QPixmap

__all__ = ["paint_tile_labels", "AirportLayer", "label_font"]

Tile = Tuple[int, int]
PointOf = Callable[[float, float], QPointF]

PILL_COLOR = QColor(0, 0, 0, 140)
TILE_TEXT_COLOR = QColor(255, 255, 255, 235)
DEFAULT_LABEL_COLOR = QColor(224, 224, 224)
CUSTOM_LABEL_COLOR = QColor(242, 140, 184)
#: How far the "Requires <drive>" pill drops below the tile's top edge
#: when the mixed-imagery badge (at most 20 pt) holds that corner.
CONFLICT_BADGE_CLEARANCE = 24.0


_FONTS: Dict[Tuple[int, bool], QFont] = {}
#: Windows' system fixed font is Courier New, a typewriter face; this is
#: its UI's fixed face (the Mac's labels use its system monospaced face).
WINDOWS_FIXED = "Consolas"
#: Rendered pills by (text, font px, bold, colour, device pixel ratio):
#: a map frame draws hundreds of the same pills, one blit each instead of
#: a metrics query, a rounded rect and a text layout (#2413).
_PILLS: Dict[tuple, Tuple[QPixmap, float, float]] = {}
_PILL_CACHE_MAX = 4000


def label_font(pixel_size: float, bold: bool = False) -> QFont:
    """The system fixed-width font at ``pixel_size`` px -- pixels, not
    points, so the box estimate in :mod:`O4_Map_Labels` holds on every
    display density."""
    key = (max(1, int(round(pixel_size))), bool(bold))
    font = _FONTS.get(key)
    if font is None:
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        if sys.platform == "win32" and WINDOWS_FIXED in QFontDatabase.families():
            font.setFamily(WINDOWS_FIXED)
        font.setPixelSize(key[0])
        font.setBold(key[1])
        _FONTS[key] = font
    return QFont(font)


def _ratio(painter) -> float:
    device = painter.device()
    return float(device.devicePixelRatioF()) if device is not None else 1.0


def pill_pixmap(text: str, font: QFont, color: QColor, ratio: float,
                size: Optional[Tuple[float, float]] = None
                ) -> Tuple[QPixmap, float, float]:
    """``(pixmap, width, height)`` of ``text`` on the translucent pill,
    rendered once per text, font, colour and pixel ratio; ``size`` fixes
    the pill's box (an airport label's), else the text's metrics do."""
    key = (text, font.pixelSize(), font.bold(), color.rgba(), ratio, size)
    hit = _PILLS.get(key)
    if hit is not None:
        return hit
    if size is None:
        metrics = QFontMetricsF(font)
        width = metrics.horizontalAdvance(text) + 8.0
        height = metrics.height() + 4.0
    else:
        width, height = size
    pixmap = QPixmap(max(1, math.ceil(width * ratio)),
                     max(1, math.ceil(height * ratio)))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.transparent)
    pen = QPainter(pixmap)
    pen.setRenderHint(QPainter.Antialiasing)
    pen.setRenderHint(QPainter.TextAntialiasing)
    rect = QRectF(0.0, 0.0, width, height)
    pen.setPen(Qt.NoPen)
    pen.setBrush(PILL_COLOR)
    pen.drawRoundedRect(rect, height / 2.0, height / 2.0)
    pen.setFont(font)
    pen.setPen(color)
    pen.drawText(rect, Qt.AlignCenter, text)
    pen.end()
    if len(_PILLS) >= _PILL_CACHE_MAX:
        _PILLS.clear()
    _PILLS[key] = (pixmap, width, height)
    return _PILLS[key]


def _pill(painter, text: str, x: float, y: float, top: bool,
          font: QFont, right: bool = False) -> None:
    """``text`` on a translucent pill whose top-left (``top``) or
    bottom-left corner is (x, y) — its top-RIGHT corner with ``right``."""
    pixmap, width, height = pill_pixmap(text, font, TILE_TEXT_COLOR,
                                        _ratio(painter))
    painter.drawPixmap(QPointF(x - width if right else x,
                               y if top else y - height), pixmap)


def paint_tile_labels(painter, point_of: PointOf, scale: float,
                      bounds: Tuple[float, float, float, float],
                      tile_key: Callable[[int, int], str],
                      built: Optional[Dict[Tile, object]],
                      ortho_tiles: Optional[Set[Tile]],
                      text_scale: float = TS.DEFAULT,
                      ortho_imagery: Optional[Dict[Tile, tuple]] = None,
                      conflicts: Optional[Set[Tile]] = None,
                      stale: Optional[Dict[Tile, dict]] = None,
                      ) -> None:
    """Coordinate top-left on every visible tile; imagery bottom-left on
    a ``built`` tile (its ``provider``/``zl``/``has_zones``) or on one an
    installed ortho pack covers.  Where the build record names no
    provider, or the tile is another pack's, ``ortho_imagery``'s
    ``(provider, zl)`` read from the pack's files fills in (#1257, the
    Mac's MapCanvasLabels); with neither the label says ``imagery ?``.
    ``None`` for ``built`` or ``ortho_tiles`` hides that layer (the
    scenery filter).  ``text_scale`` is the apps' text size (#827).
    A built tile on another drive (its ``volume``, #1987) says
    "Requires <drive>" top-right, below the mixed-imagery badge when the
    tile is in ``conflicts``.  A built tile whose airport pack changed
    (``stale``, #1958) says "Stale: ICAO" bottom-right."""
    ortho_imagery = ortho_imagery or {}
    if scale < LABELS.TILE_LABEL_MIN_SCALE:
        return
    (lat_lo, lat_hi, lon_lo, lon_hi) = bounds
    font = label_font(TS.scaled(LABELS.TILE_LABEL_FONT, text_scale))
    for lat in range(max(int(math.floor(lat_lo)), -85),
                     min(int(math.floor(lat_hi)), 84) + 1):
        for lon in range(max(int(math.floor(lon_lo)), -180),
                         min(int(math.floor(lon_hi)), 179) + 1):
            top_left = point_of(lat + 1, lon)
            bottom_left = point_of(lat, lon)
            _pill(painter, tile_key(lat, lon), top_left.x() + 4,
                  top_left.y() + 4, True, font)
            info = built.get((lat, lon)) if built is not None else None
            verdict = (stale or {}).get((lat, lon)) if info is not None else None
            if verdict:
                bottom_right = point_of(lat, lon + 1)
                _pill(painter, QTLEGEND.stale_label(verdict),
                      bottom_right.x() - 4, bottom_right.y() - 4, False,
                      font, right=True)
            volume = getattr(info, "volume", "") if info is not None else ""
            if volume:
                top_right = point_of(lat + 1, lon + 1)
                drop = CONFLICT_BADGE_CLEARANCE if (lat, lon) in (
                    conflicts or ()) else 0.0
                _pill(painter, TVOL.requires_label(volume),
                      top_right.x() - 4, top_right.y() + 4 + drop, True,
                      font, right=True)
            pack = ortho_imagery.get((lat, lon))
            if info is not None:
                provider = getattr(info, "provider", "")
                zl = getattr(info, "zl", None)
                if not provider and pack is not None:
                    provider = pack[0]
                    zl = pack[1] if pack[1] is not None else zl
                text = LABELS.imagery_label(
                    provider, zl, bool(getattr(info, "has_zones", False)))
            elif ortho_tiles is not None and (lat, lon) in ortho_tiles:
                text = (LABELS.imagery_label(pack[0], pack[1])
                        if pack is not None else LABELS.imagery_label(None, None))
            else:
                continue
            _pill(painter, text, bottom_left.x() + 4, bottom_left.y() - 4,
                  False, font)


class AirportLayer:
    """Airport marks and labels by size (mac-app parity).

    :meth:`set_default` bins Global Airports by size class and 10-degree
    cell ONCE, and projects each into scene units with ``project`` once,
    so a frame walks only the classes its zoom marks and the cells it can
    see, placing each by the view's ``affine`` (two multiply-adds, not a
    projection and a view mapping per airport, #2413); :meth:`paint` lays
    the labels out only when the view's geometry changed since the last
    frame, and blits every mark from one pre-rendered ring per colour (a stroked
    ellipse each, or one stroked path, costs Qt's raster engine far more).
    """

    def __init__(self, project: Callable[[float, float], Tuple[float, float]]
                 ) -> None:
        #: ``(lat, lon) -> (x, y)`` in the view's scene units.
        self._project = project
        # class -> {(lat_bin, lon_bin): [(code, lat, lon, x, y), ...]}
        self._bins: Dict[int, Dict[Tuple[int, int], list]] = {}
        self._custom: List[tuple] = []
        self._sizes: Dict[str, Tuple[int, int]] = {}
        self._plan_key = None
        self._plan = None
        self._points = None
        #: Bumped by every new plan: the image follows the plan, even
        #: one re-made for the same view after the airports changed.
        self._plan_serial = 0
        self._drawn_serial = None
        self._image = None
        self._image_key = None

    def set_sizes(self, sizes: Dict[str, Tuple[int, int]]) -> None:
        """``code -> (size_class, runway_m)`` from the airport index."""
        self._sizes = dict(sizes)
        self._plan_key = None

    def size_of(self, code: str) -> Tuple[int, int]:
        return self._sizes.get(code, (RANK.UNKNOWN_SIZE_CLASS, 0))

    def set_default(self, rows: Iterable[tuple]) -> None:
        bins: Dict[int, Dict[Tuple[int, int], list]] = {}
        for row in rows:
            cls = self.size_of(row[0])[0]
            cell = (int(math.floor(row[1] / 10.0)),
                    int(math.floor(row[2] / 10.0)))
            bins.setdefault(cls, {}).setdefault(cell, []).append(
                (row[0], row[1], row[2], *self._project(row[1], row[2])))
        self._bins = bins
        self._plan_key = None

    def set_custom(self, rows: Sequence[tuple]) -> None:
        self._custom = [(code, lat, lon, dim, *self._project(lat, lon))
                        for (code, lat, lon, dim) in rows]
        self._plan_key = None

    def _candidates(self, scale, bounds, affine):
        """Every airport inside ``bounds`` the zoom marks, placed in
        viewport pixels by ``affine`` ``(sx, sy, dx, dy)``."""
        (lat_lo, lat_hi, lon_lo, lon_hi) = bounds
        (sx, sy, dx, dy) = affine
        candidates, dims = [], []
        candidate, size_of = LABELS.LabelCandidate, self.size_of
        for cls in sorted(self._bins):
            if not LABELS.mark_visible(cls, False, scale):
                continue
            cells = self._bins[cls]
            for lat_bin in range(int(math.floor(lat_lo / 10.0)),
                                 int(math.floor(lat_hi / 10.0)) + 1):
                for lon_bin in range(int(math.floor(lon_lo / 10.0)),
                                     int(math.floor(lon_hi / 10.0)) + 1):
                    for (code, lat, lon, x, y) in cells.get((lat_bin, lon_bin), ()):
                        if lat_lo < lat < lat_hi and lon_lo < lon < lon_hi:
                            candidates.append(candidate(
                                code, x * sx + dx, y * sy + dy, cls,
                                size_of(code)[1], False))
                            dims.append(False)
        for (code, lat, lon, dim, x, y) in self._custom:
            if lat_lo < lat < lat_hi and lon_lo < lon < lon_hi:
                (cls, runway) = size_of(code)
                candidates.append(candidate(code, x * sx + dx, y * sy + dy,
                                            cls, runway, True))
                dims.append(dim)
        return candidates, dims

    def plan(self, key, scale, bounds, affine, text_scale=TS.DEFAULT):
        """``(candidates, dims, marks, labels, radius)`` for this view,
        rebuilt only when ``key`` (the view geometry and the text
        scale, #827) changed."""
        if key != self._plan_key or self._plan is None:
            # One-degree margin, as the mac app culls: a mark just
            # off-screen still owns a label that reaches into it.
            (lat_lo, lat_hi, lon_lo, lon_hi) = bounds
            margin = (lat_lo - 1, lat_hi + 1, lon_lo - 1, lon_hi + 1)
            candidates, dims = self._candidates(scale, margin, affine)
            radius = LABELS.mark_radius(scale)
            marks, labels = LABELS.place_airport_labels(
                candidates, scale, radius, text_scale=text_scale)
            self._plan = (candidates, dims, marks, labels, radius)
            self._points = _mark_points(candidates, dims, marks)
            self._plan_serial += 1
            self._plan_key = key
        return self._plan

    def airport_at(self, x: float, y: float, slack: float = 3.0):
        """The code of the mark last planned nearest viewport point
        ``(x, y)``, within its radius plus ``slack`` px, or None."""
        if self._plan is None:
            return None
        (candidates, _dims, marks, _labels, radius) = self._plan
        best = None
        for i in marks:
            c = candidates[i]
            d = math.hypot(c.x - x, c.y - y)
            if d <= radius + slack and (best is None or d <= best[1]):
                best = (c.code, d)
        return best[0] if best else None

    def paint(self, painter, key, scale, bounds, affine,
              default_color: QColor, custom_color: QColor,
              dim_alpha: int, text_scale: float = TS.DEFAULT) -> None:
        """The marks and labels: drawn on a plan's first frame (a pan or
        zoom step), then from an image of them made on its second, so a
        frame that moved nothing (a click's ring, a build's progress)
        blits one image instead of drawing thousands of marks (#2413)."""
        (candidates, _dims, _marks, _labels, _radius) = self.plan(
            (key, text_scale), scale, bounds, affine, text_scale)
        if not candidates:
            return
        device = painter.device()
        ratio = _ratio(painter)
        image_key = (self._plan_serial, ratio, device.width(), device.height(),
                     default_color.rgba(), custom_color.rgba(), dim_alpha)
        if self._drawn_serial != self._plan_serial:
            self._drawn_serial = self._plan_serial
            self._draw(painter, ratio, default_color, custom_color, dim_alpha)
            return
        if image_key != self._image_key:
            image = QPixmap(math.ceil(device.width() * ratio),
                            math.ceil(device.height() * ratio))
            image.setDevicePixelRatio(ratio)
            image.fill(Qt.transparent)
            pen = QPainter(image)
            pen.setRenderHints(painter.renderHints())
            self._draw(pen, ratio, default_color, custom_color, dim_alpha)
            pen.end()
            (self._image, self._image_key) = (image, image_key)
        painter.drawPixmap(QPointF(0.0, 0.0), self._image)

    def _draw(self, painter, ratio, default_color, custom_color, dim_alpha):
        (candidates, _dims, _marks, labels, radius) = self._plan
        width = max(1.4, radius * 0.4)
        # Default marks first, custom (magenta) on top: one blit a mark;
        # a host's styled pins (O4_Qt_Map_Host.pin_style) between them.
        (defaults, dimmed, customs, styled) = self._points
        groups = [(defaults, default_color, None), (dimmed, custom_color, dim_alpha)]
        groups += [(points, QColor.fromRgba(rgba), None) for rgba, points in styled.items()]
        groups.append((customs, custom_color, 242))
        for points, color, alpha in groups:
            if not points:
                continue
            color = QColor(color)
            if alpha is not None:
                color.setAlpha(alpha)
            (sprite, half) = _mark_sprite(radius, width, color, ratio)
            for (x, y) in points:
                painter.drawPixmap(QPointF(x - half, y - half), sprite)
        for (i, box) in labels:
            c = candidates[i]
            pixmap, _w, _h = pill_pixmap(
                c.code, label_font(box.font_size, bold=True),
                CUSTOM_LABEL_COLOR if c.custom else DEFAULT_LABEL_COLOR,
                ratio, (box.width, box.height))
            painter.drawPixmap(QPointF(box.x, box.y), pixmap)


_SPRITES: Dict[tuple, Tuple[QPixmap, float]] = {}


def _mark_sprite(radius: float, width: float, color: QColor, ratio: float
                 ) -> Tuple[QPixmap, float]:
    """``(pixmap, half)``: one mark's ring, rendered once per size,
    colour and pixel ratio; drawn ``half`` px up-left of the mark."""
    key = (radius, width, color.rgba(), ratio)
    hit = _SPRITES.get(key)
    if hit is None:
        half = radius + width
        side = math.ceil(2 * half * ratio)
        sprite = QPixmap(side, side)
        sprite.setDevicePixelRatio(ratio)
        sprite.fill(Qt.transparent)
        pen = QPainter(sprite)
        pen.setRenderHint(QPainter.Antialiasing)
        stroke = QPen(color)
        stroke.setWidthF(width)
        pen.setPen(stroke)
        pen.setBrush(Qt.NoBrush)
        pen.drawEllipse(QPointF(half, half), radius, radius)
        pen.end()
        hit = _SPRITES[key] = (sprite, half)
    return hit


def _mark_points(candidates, dims, marks):
    """The marks' points as ``(default, dimmed custom, custom, styled)``:
    three lists and ``{rgba: points}`` for the custom rows whose ``dim``
    is a host's ``QColor`` (O4_Qt_Map_Host), drawn default, dimmed,
    styled, custom (custom on top)."""
    points = ([], [], [], {})
    for i in marks:
        c = candidates[i]
        if c.custom and isinstance(dims[i], QColor):
            points[3].setdefault(dims[i].rgba(), []).append((c.x, c.y))
            continue
        points[0 if not c.custom else 1 if dims[i] else 2].append((c.x, c.y))
    return points
