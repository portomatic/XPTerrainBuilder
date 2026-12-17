# SceneryMapKit — the world map as a library

XPTerrainBuilder's world map, airport search, imagery picker and activity /
console widgets, shared with other apps (first: XPAirportBuilder) so an
improvement in either app reaches both (owner 2026-12-16). Two halves, one
design: SwiftUI (`SceneryMapKit`) and Qt (`O4_Qt_Map` + `O4_Qt_Map_Host`).

## The rule: no app model in the library

The library draws the base world and the airport pins and never sees a host's
model. A host hands it **values** (`MapPin`, `MapKeyItem`, `MapCamera`) and
**one protocol** (`MapHostLayers` / `O4_Qt_Map_Host.MapHostLayers`). Nothing in
`Sources/SceneryMapKit` imports `Sources/XPTerrainBuilder`; nothing the Qt twins
import pulls in `O4_Qt_GUI` (`tests/test_qt_map_host.py` checks it).
XPTerrainBuilder is itself a host: `BuildMapLayers.swift` is its conformer.

## Swift: products and how to depend

`Package.swift` declares two library products:

| Product | What it is |
| --- | --- |
| `SceneryKit` | Engine client and readers: `AirportSearch`, `GlobalAirportIndex` / `GlobalAirport`, `O4GatewayAirports`, `O4ImagerySource` / `ImageryMenu`, `InstallationScanner` (`scan`, `parseAirports(inPack:)`, `laminarPackNames`), `OrthoEngineClient`, … |
| `SceneryMapKit` | The map and its widgets (depends on SceneryKit only). |

```swift
// Package.swift of the host
.package(url: "https://github.com/shizumaat/XPTerrainBuilder.git", branch: "main"),
.target(name: "Host", dependencies: [
    .product(name: "SceneryKit", package: "XPTerrainBuilder"),
    .product(name: "SceneryMapKit", package: "XPTerrainBuilder"),
]),
```

The land polygons ship in the resource bundle
`XPTerrainBuilder_SceneryMapKit.bundle` (named after this package); a packaged
host copies it into `Contents/Resources` the way `scripts/make_app.sh` copies
every `XPTerrainBuilder_*.bundle`.

### SceneryMapKit's public API

- `MapCanvas(host:camera:canvasSize:onTap:onRightClick:onViewport:overlay:accessory:)`
  — the map view. The host owns the camera (`ViewState<MapCamera>`) and the
  canvas size (`ViewState<CGSize>`). `overlay` is drawn over the canvas and
  under the gestures (interactive layers); `accessory` stacks above the key at
  the bottom-right. The environment must carry an `ImageryModel`
  (`.environmentObject`); `\.textScale` sizes the labels.
- `MapHostLayers` (below), `MapLayer`, `MapHit`, `MapTap`, `MapViewportEvent`.
- `MapPin`, `MapPins`, `MapPinStyle` (`.background`, `.prominent`),
  `MapAirportPlan` (the pin layout, usable on its own), `MapPalette`.
- `MapCamera` (web-mercator; `point`, `coordinate`, `viewport(in:)`,
  `tileRect(lat:lon:in:)`, `zoom(by:anchoredAt:in:)`, `clamp`, `fitted`),
  `MapViewport`, `MapPanAnchor`, `MapPill` (a label on a pill), `MapKeyItem`,
  `MapKeyPill`, `ScrollZoomCatcher` + `MapContextMenu`, `ViewState`.
- Imagery: `ImageryModel` (`configure(sources:dataRoot:)`, `setProvider`),
  `ImagerySourcesCache`, `LaunchCacheFile` (caches under the host's bundle name).
- Search: `ToolbarSearchField`, `AirportSearchResults` (over SceneryKit's
  `AirportSearch`).
- Activity / console: `ActivityProgressBar`, `SelectedRowStyle`,
  `BuildConsoleModel`, `ConsoleTextView`, `EnvironmentValues.textScale`.

### The host protocol (Swift)

```swift
@MainActor
public protocol MapHostLayers {
    var pins: MapPins { get }                         // background (sorted largest first) + prominent
    func pinStyle(for pin: MapPin) -> MapPinStyle?    // nil hides the pin (the host's filter)
    func draw(_ layer: MapLayer, in context: GraphicsContext, camera: MapCamera, size: CGSize)
    func hitTest(_ point: CGPoint, camera: MapCamera, size: CGSize) -> MapHit?   // default nil
    var keyItems: [MapKeyItem] { get }                // default []
}
```

Drawing order: land, live imagery, `draw(.underGrid)`, graticule,
`draw(.overGrid)`, the pins, `draw(.overPins)`. A tap runs `hitTest`, then the
pin hit test (`MapHit.airport(code)`), and hands `onTap` a `MapTap` (location,
lat/lon, modifiers, hit). `MapPin.state` is the host's own word — XPTerrainBuilder
uses "custom" and "default"; XPAirportBuilder "custom", "disabled", "msfs",
"default" — and `pinStyle(for:)` maps it to a look. `MapPins.revision` changes
whenever `pinStyle` would answer differently, so the cached layout is redone.
Conform with a value built from the host's state in its view's `body`.

## Python / Qt: import paths

Put `<XPTerrainBuilder>/Ortho4XP/src` on `sys.path` (and `Ortho4XP/Providers`
for the imagery definitions), run with the Ortho4XP folder as the working
directory for the imagery tables (`O4_Imagery_Utils.initialize_*`), then:

| Module | Use |
| --- | --- |
| `O4_Qt_Map.MapView` | The map widget. `set_host(host)`, `set_default_airports([(code, lat, lon)])`, `set_custom_airports([(code, lat, lon, state)])`, `set_airport_sizes`, `set_provider(code)`, `center_on_point`, signal `host_hit`. |
| `O4_Qt_Map_Host` | `MapHostLayers` (Protocol), `KeyItem`, `LAYERS`. |
| `O4_Airport_Search` | `AirportSearchIndex`, `result_label`, `no_match_text`. |
| `O4_Imagery_Sources` | `imagery_sources()`, `check_status`, `api_key` / `set_api_key`. |
| `O4_Qt_Imagery_Menu` | `menu_entries`, `fill_combo` (the picker). |
| `O4_Qt_Activity_List.ActivityList`, `O4_Qt_Build_History.ConsoleDrawer` / `ConsoleLines` | Activity list and console. |
| `Ortho4XP/src/auto_patch/gateway_api.py` | Load **by file path**: stdlib-only at import, no relative imports; `airport`, `recommended_id`, `scenery`, `pack_files`, `GatewayError`, `TIMEOUT_S` are stable (`tests/test_gateway_api_public.py`). |

The Qt host protocol mirrors the Swift one:

```python
class MapHostLayers(Protocol):
    def paint(self, painter, layer: str, view) -> None: ...   # "under_grid" (scene coords), "over_grid", "over_pins" (viewport)
    def hit_test(self, view, pos) -> Optional[Any]: ...      # emitted as MapView.host_hit; a pin emits ("airport", code)
    def key_items(self) -> list: ...                         # KeyItem rows
    def pin_style(self, state: str) -> Optional[QColor]: ... # None hides the pin
```

With a host set, XPTerrainBuilder's own tile layers (World states, built
tiles, other packs, tile labels, Favorite stars) stay off; without one (its own
window) the map is unchanged.

## Imagery keys: one store

API keys for imagery sources live in the engine's existing credential store
(`O4_Authenticated_Sessions`: the platform secret store, or the front end's
secret broker). Read and write them through `O4_Imagery_Sources.api_key(code)`
and `O4_Imagery_Sources.set_api_key(code, key)` (None or blank forgets); a build
and the liveness check read the same key. No second file, no shared defaults
domain.
