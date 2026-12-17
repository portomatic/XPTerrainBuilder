"""THE ONE HOST PROTOCOL of the Qt map (twin of SceneryMapKit's
``MapHostLayers``, ``docs/SceneryMapKit.md``).

Another app (XPAirportBuilder) imports ``O4_Qt_Map.MapView`` and hands it a
host with :meth:`MapView.set_host`.  The map then draws the base world
(live imagery from ``O4_Imagery_Sources``, the 1-degree graticule, the
airport pins placed by size without overlap, its one key) and calls the
host for the rest:

* ``paint(painter, layer, view)`` -- the host's own layers, in the order
  of :data:`LAYERS`: ``"under_grid"`` (scene coordinates, webmercator
  pixels at ``O4_Qt_Map.SCENE_ZL``: tile squares, outlines), then
  ``"over_grid"`` and ``"over_pins"`` (viewport pixels: labels, marks);
* ``hit_test(view, pos)`` -- the host's item under a viewport point, or
  None; a click on one is emitted as ``MapView.host_hit`` instead of a
  tile selection (a pin under the click emits ``("airport", code)``);
* ``key_items()`` -- the key's items, each a :class:`KeyItem` (or one of
  XPTerrainBuilder's item words, ``O4_Map_Key_Text``);
* ``pin_style(state)`` -- the mark colour of a prominent pin in the host's
  ``state`` (its own word: "custom", "disabled", "msfs" ...), or None to
  leave the pin out; rows come in through ``MapView.set_custom_airports``
  as ``(code, lat, lon, state)``.

With no host (XPTerrainBuilder's own window) the map draws this app's
layers itself, unchanged.  The library side never imports a host's model.
"""
from __future__ import annotations

from typing import Any, NamedTuple, Optional, Protocol, Tuple

__all__ = ["LAYERS", "KeyItem", "MapHostLayers"]

#: The host's layers, in drawing order.
LAYERS = ("under_grid", "over_grid", "over_pins")


class KeyItem(NamedTuple):
    """One item of the map's key: a swatch in ``color`` (a CSS/hex colour
    string), the ``short`` word, the ``full`` sentence on hover."""

    id: str
    color: str
    short: str
    full: str
    #: The swatch's dash pattern (empty: solid) and pen width.
    dash: Tuple[float, ...] = ()
    width: float = 2.0


class MapHostLayers(Protocol):
    """What a host app gives the map (see the module docstring)."""

    def paint(self, painter: Any, layer: str, view: Any) -> None: ...

    def hit_test(self, view: Any, pos: Any) -> Optional[Any]: ...

    def key_items(self) -> list: ...

    def pin_style(self, state: str) -> Optional[Any]: ...

