import XCTest
import SwiftUI
import SceneryKit
import SceneryMapKit

/// SceneryMapKit as another app sees it (docs/SceneryMapKit.md): a host
/// conforms to `MapHostLayers` with its own pins and states, and the map's
/// pin layout, hit test and camera need nothing of XPTerrainBuilder.
@MainActor
final class MapHostLayersTests: XCTestCase {
    /// A host with four pin states, one of them filtered out.
    struct FourStateHost: MapHostLayers {
        var pins: MapPins
        var hidden: Set<String> = []

        func pinStyle(for pin: MapPin) -> MapPinStyle? {
            if hidden.contains(pin.state) { return nil }
            switch pin.state {
            case "custom": return .prominent
            case "disabled": return MapPinStyle(mark: .gray, label: .gray)
            case "msfs": return MapPinStyle(mark: .blue, label: .blue)
            default: return .background
            }
        }

        func draw(_ layer: MapLayer, in context: GraphicsContext, camera: MapCamera, size: CGSize) {}
    }

    private let size = CGSize(width: 800, height: 600)

    private func camera(lat: Double, lon: Double, scale: Double) -> MapCamera {
        MapCamera(centerLon: lon, centerLat: lat, scale: scale)
    }

    func testPlanGroupsMarksByStyleAndLeavesFilteredPinsOut() {
        let host = FourStateHost(pins: MapPins(
            background: [MapPin(code: "BIG1", latitude: 47.0, longitude: 8.0, sizeClass: 0,
                                state: "default"),
                         MapPin(code: "BIG2", latitude: 47.5, longitude: 8.5, sizeClass: 0,
                                state: "msfs")],
            prominent: [MapPin(code: "MINE", latitude: 47.2, longitude: 8.2, state: "custom"),
                        MapPin(code: "OFF", latitude: 47.3, longitude: 8.3, state: "disabled")]),
            hidden: ["disabled"])
        let cam = camera(lat: 47.2, lon: 8.2, scale: 400)
        let plan = MapAirportPlan.make(pins: host.pins, cam: cam, size: size,
                                       viewport: cam.viewport(in: size),
                                       style: { host.pinStyle(for: $0) })
        XCTAssertEqual(Set(plan.centres.map { $0.code }), ["BIG1", "BIG2", "MINE"])
        XCTAssertEqual(plan.marks.count, 3, "one path per style")
        XCTAssertEqual(plan.marks.last?.style, .prominent, "the host's own pins on top")
    }

    func testBackgroundWalkStopsAtTheFirstUnmarkedClass() {
        // At world scale small fields are not marked; the walk never reaches
        // a large one sorted after them (the host sorts largest first).
        let pins = MapPins(background: [
            MapPin(code: "SMAL", latitude: 0, longitude: 0, sizeClass: 4, state: "default"),
            MapPin(code: "HUGE", latitude: 1, longitude: 1, sizeClass: 0, state: "default"),
        ])
        let cam = camera(lat: 0, lon: 0, scale: 3)
        let plan = MapAirportPlan.make(pins: pins, cam: cam, size: size,
                                       viewport: cam.viewport(in: size), style: { _ in .background })
        XCTAssertTrue(plan.centres.isEmpty)
    }

    func testTapHitsTheDrawnPin() {
        let pins = MapPins(prominent: [MapPin(code: "MINE", latitude: 10, longitude: 20,
                                              state: "custom")])
        let cam = camera(lat: 10, lon: 20, scale: 400)
        let plan = MapAirportPlan.make(pins: pins, cam: cam, size: size,
                                       viewport: cam.viewport(in: size), style: { _ in .prominent })
        let centre = cam.point(lon: 20, lat: 10, in: size)
        XCTAssertEqual(plan.airport(at: centre), "MINE")
        XCTAssertNil(plan.airport(at: CGPoint(x: centre.x + 50, y: centre.y)))
    }

    func testDefaultsForHitTestAndKey() {
        let host = FourStateHost(pins: .empty)
        XCTAssertNil(host.hitTest(.zero, camera: MapCamera(), size: size))
        XCTAssertTrue(host.keyItems.isEmpty)
    }

    func testAnchoredZoomKeepsThePointUnderTheCursor() {
        var cam = camera(lat: 40, lon: -3, scale: 200)
        let anchor = CGPoint(x: 600, y: 150)
        let before = cam.coordinate(of: anchor, in: size)
        cam.zoom(by: 2, anchoredAt: anchor, in: size)
        let after = cam.coordinate(of: anchor, in: size)
        XCTAssertEqual(before.lat, after.lat, accuracy: 1e-9)
        XCTAssertEqual(before.lon, after.lon, accuracy: 1e-9)
        XCTAssertEqual(cam.scale, 400, accuracy: 1e-9)
    }

    func testTileRectAndViewport() {
        let cam = camera(lat: 47.5, lon: 8.5, scale: 300)
        let rect = cam.tileRect(lat: 47, lon: 8, in: size)
        XCTAssertEqual(rect.midX, size.width / 2, accuracy: 1e-6)
        XCTAssertEqual(rect.width, 300, accuracy: 1e-6)
        let viewport = cam.viewport(in: size)
        XCTAssertTrue(viewport.contains(tileLat: 47, lon: 8))
        XCTAssertFalse(viewport.contains(tileLat: 0, lon: 0))
    }
}
