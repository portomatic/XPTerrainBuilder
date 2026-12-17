import SwiftUI
import AppKit
import SceneryKit

/// The zoomable world map (docs/SceneryMapKit.md): night-chart land and
/// ocean, live imagery from the environment's `ImageryModel`, the
/// graticule (10°, 1° when zoomed in), the airport pins placed by size
/// without overlap, and the host's own layers between them
/// (`MapHostLayers`). Drag pans, scroll and pinch zoom about the cursor,
/// a tap goes to the host after the hit test, a right-click asks the host
/// for its menu.
///
/// The host keeps the camera (`ViewState<MapCamera>`) and the canvas size;
/// `overlay` is drawn over the canvas and under the gestures (a host's
/// interactive layers); `accessory` sits above the key at the bottom-right
/// (a zoom badge, a scan chip). The environment must carry an
/// `ImageryModel` (`.environmentObject`); `\.textScale` sizes the labels.
public struct MapCanvas<Host: MapHostLayers, Overlay: View, Accessory: View>: View {
    let host: Host
    @ObservedObject var camera: ViewState<MapCamera>
    @ObservedObject var canvasSize: ViewState<CGSize>
    let onTap: (MapTap) -> Void
    let onRightClick: ((CGPoint, CGSize) -> MapContextMenu?)?
    let onViewport: (MapViewportEvent, CGSize) -> Void
    let overlay: () -> Overlay
    let accessory: () -> Accessory

    /// Live provider imagery — observed so newly fetched tiles redraw the map.
    @EnvironmentObject var imagery: ImageryModel
    @Environment(\.textScale) var textScale
    /// The live pan's anchor, keyed by its start (#2214, `MapPanAnchor`).
    @StateObject private var dragAnchor = ViewState<MapPanAnchor?>(nil)
    /// The pins' last layout (#817): redone only when the camera, the
    /// viewport or the pins change.
    @StateObject private var airportPlans = MapAirportPlanCache()

    public init(host: Host, camera: ViewState<MapCamera>, canvasSize: ViewState<CGSize>,
                onTap: @escaping (MapTap) -> Void = { _ in },
                onRightClick: ((CGPoint, CGSize) -> MapContextMenu?)? = nil,
                onViewport: @escaping (MapViewportEvent, CGSize) -> Void = { _, _ in },
                @ViewBuilder overlay: @escaping () -> Overlay,
                @ViewBuilder accessory: @escaping () -> Accessory) {
        self.host = host
        self.camera = camera
        self.canvasSize = canvasSize
        self.onTap = onTap
        self.onRightClick = onRightClick
        self.onViewport = onViewport
        self.overlay = overlay
        self.accessory = accessory
    }

    public var body: some View {
        GeometryReader { proxy in
            Canvas(rendersAsynchronously: false) { context, size in
                draw(context: context, size: size)
            }
            .overlay { overlay() }
            .background(MapPalette.ocean)
            .gesture(pan(size: proxy.size))
            .gesture(tap(size: proxy.size))
            .overlay(ScrollZoomCatcher(
                onScroll: { location, delta in
                    camera.value.zoom(by: pow(1.0035, delta), anchoredAt: location, in: proxy.size)
                },
                onMagnify: { location, magnification in
                    camera.value.zoom(by: 1 + magnification, anchoredAt: location, in: proxy.size)
                },
                onRightClick: rightClick(size: proxy.size)
            ))
            .overlay(alignment: .bottomTrailing) {
                // The one key at the bottom-right, the host's chips above
                // it (owner 2026-11-12T22:05Z; Qt: O4_Qt_Map_Key).
                VStack(alignment: .trailing, spacing: 6) {
                    accessory()
                    MapKeyPill(items: host.keyItems, mapWidth: proxy.size.width)
                }
                .padding(8)
            }
            .onAppear {
                // First layout: fit the world so the map fills the viewport
                // from the very first frame — no small-then-resize flash.
                if canvasSize.value == .zero {
                    camera.value = MapCamera.fitted(to: proxy.size)
                }
                canvasSize.value = proxy.size
                onViewport(.appeared, proxy.size)
            }
            .onChange(of: proxy.size) {
                canvasSize.value = proxy.size
                var cam = camera.value
                cam.clamp(in: proxy.size)
                camera.value = cam
                onViewport(.resized, proxy.size)
            }
            // The canvas is the ONLY view observing the camera — a host's
            // viewport recompute hangs off `onViewport`, so a drag frame
            // redraws just the map.
            .onChange(of: camera.value) {
                onViewport(.moved, proxy.size)
            }
        }
        .clipped()
    }

    // MARK: - Drawing

    private func draw(context: GraphicsContext, size: CGSize) {
        let cam = camera.value
        let viewport = cam.viewport(in: size)
        let (minLon, maxLon, minLat, maxLat) = (viewport.minLon, viewport.maxLon,
                                                viewport.minLat, viewport.maxLat)

        // Land: 110m for world views; 50m rings (bbox-culled to the
        // viewport) once zoomed in enough to see the difference.
        var landPath = Path()
        if cam.scale > 7 && !LandData.detailedRings.isEmpty {
            for ring in LandData.detailedRings {
                guard ring.maxLon > minLon, ring.minLon < maxLon,
                      ring.maxLat > minLat, ring.minLat < maxLat,
                      let first = ring.points.first else { continue }
                landPath.move(to: cam.point(lon: first.x, lat: first.y, in: size))
                for pt in ring.points.dropFirst() {
                    landPath.addLine(to: cam.point(lon: pt.x, lat: pt.y, in: size))
                }
                landPath.closeSubpath()
            }
        } else {
            for ring in LandData.polygons {
                guard let first = ring.first else { continue }
                landPath.move(to: cam.point(lon: first.x, lat: first.y, in: size))
                for pt in ring.dropFirst() {
                    landPath.addLine(to: cam.point(lon: pt.x, lat: pt.y, in: size))
                }
                landPath.closeSubpath()
            }
        }
        context.fill(landPath, with: .color(MapPalette.land))
        context.stroke(landPath, with: .color(MapPalette.coast), lineWidth: 1)

        // Live imagery from the selected provider, over the vector land
        // (which stays visible while tiles stream in).
        MapImageryLayer.draw(imagery, context: context, size: size, cam: cam,
                             minLon: minLon, maxLon: maxLon, minLat: minLat, maxLat: maxLat)

        host.draw(.underGrid, in: context, camera: cam, size: size)

        // Graticule: 10° always, 1° when zoomed in.
        drawGrid(context: context, size: size, cam: cam, step: 10, color: MapPalette.gridMajor)
        if cam.scale > 14 {
            drawGrid(context: context, size: size, cam: cam, step: 1, color: MapPalette.grid)
        }

        host.draw(.overGrid, in: context, camera: cam, size: size)

        // Airports by size (#817): large fields marked and labelled from
        // far out, small ones as you zoom in; labels never overlap. The
        // plan is cached per camera, so a redraw that moves nothing (an
        // imagery tile fading in) does not lay the labels out again.
        let pins = host.pins
        let textScale = self.textScale
        let plan = airportPlans.plan(
            for: .init(camera: cam, size: size, background: pins.background.count,
                       prominent: pins.prominent.count, textScale: textScale,
                       revision: pins.revision)
        ) {
            MapAirportPlan.make(pins: pins, cam: cam, size: size, viewport: viewport,
                                textScale: textScale, style: { host.pinStyle(for: $0) })
        }
        plan.draw(in: context)

        host.draw(.overPins, in: context, camera: cam, size: size)
    }

    private func drawGrid(context: GraphicsContext, size: CGSize, cam: MapCamera,
                          step: Int, color: Color) {
        let viewport = cam.viewport(in: size)
        var path = Path()
        var lon = Int(floor(viewport.minLon / Double(step))) * step
        while Double(lon) <= viewport.maxLon {
            let x = cam.point(lon: Double(lon), lat: 0, in: size).x
            path.move(to: CGPoint(x: x, y: 0))
            path.addLine(to: CGPoint(x: x, y: size.height))
            lon += step
        }
        var lat = Int(floor(viewport.minLat / Double(step))) * step
        while Double(lat) <= viewport.maxLat {
            let y = cam.point(lon: 0, lat: Double(lat), in: size).y
            path.move(to: CGPoint(x: 0, y: y))
            path.addLine(to: CGPoint(x: size.width, y: y))
            lat += step
        }
        context.stroke(path, with: .color(color), lineWidth: 0.5)
    }

    // MARK: - Gestures

    private func rightClick(size: CGSize) -> ((CGPoint) -> MapContextMenu?)? {
        guard let onRightClick else { return nil }
        return { location in onRightClick(location, size) }
    }

    /// A drag on open map pans (#1325: a closed hand while it does).
    private func pan(size: CGSize) -> some Gesture {
        DragGesture(minimumDistance: 3)
            .onChanged { value in
                let held = MapPanAnchor.current(dragAnchor.value, start: value.startLocation,
                                                camera: camera.value)
                if held != dragAnchor.value {
                    dragAnchor.value = held
                    NSCursor.closedHand.set()
                }
                let anchor = held.camera
                var cam = anchor
                cam.centerLon = anchor.centerLon - Double(value.translation.width) / anchor.scale
                cam.centerLat = MapCamera.latitude(
                    mercatorY: MapCamera.mercatorY(lat: anchor.centerLat)
                        + Double(value.translation.height) / anchor.scale)
                cam.clamp(in: size)
                camera.value = cam
            }
            .onEnded { _ in
                dragAnchor.value = nil
                NSCursor.openHand.set()
            }
    }

    /// A click: the host's hit test, else the pin under it, then the
    /// host's `onTap`. Modifiers come from AppKit at event time — SwiftUI
    /// tap gestures don't carry them.
    private func tap(size: CGSize) -> some Gesture {
        SpatialTapGesture(count: 1)
            .onEnded { value in
                let cam = camera.value
                let coord = cam.coordinate(of: value.location, in: size)
                let hit = host.hitTest(value.location, camera: cam, size: size)
                    ?? airportPlans.lastPlan.airport(at: value.location).map(MapHit.airport)
                onTap(MapTap(location: value.location, latitude: coord.lat, longitude: coord.lon,
                             modifiers: NSEvent.modifierFlags, hit: hit, camera: cam, size: size))
            }
    }
}

extension MapCanvas where Accessory == EmptyView {
    public init(host: Host, camera: ViewState<MapCamera>, canvasSize: ViewState<CGSize>,
                onTap: @escaping (MapTap) -> Void = { _ in },
                onRightClick: ((CGPoint, CGSize) -> MapContextMenu?)? = nil,
                onViewport: @escaping (MapViewportEvent, CGSize) -> Void = { _, _ in },
                @ViewBuilder overlay: @escaping () -> Overlay) {
        self.init(host: host, camera: camera, canvasSize: canvasSize, onTap: onTap,
                  onRightClick: onRightClick, onViewport: onViewport,
                  overlay: overlay, accessory: { EmptyView() })
    }
}
