import SwiftUI
import AppKit

/// Where a host's layer sits in the map's drawing order: the map draws
/// land, then live imagery, then `underGrid`, the graticule, `overGrid`,
/// the airport pins, and `overPins` last.
public enum MapLayer: Sendable, CaseIterable {
    /// Over the imagery, under the graticule: tile squares, pack outlines.
    case underGrid
    /// Over the graticule, under the pins: tile labels.
    case overGrid
    /// Over everything the map draws: point marks, the host's own overlay.
    case overPins
}

/// What a tap or hit test found at a point.
public enum MapHit: Equatable, Sendable {
    /// A drawn airport pin (the map's own hit test).
    case airport(String)
    /// One of the host's own items, by the host's id.
    case item(String)
}

/// A tap on open map, delivered to the host after the hit test.
public struct MapTap {
    /// The point in the canvas (SwiftUI, top-left origin).
    public let location: CGPoint
    public let latitude: Double
    public let longitude: Double
    /// The keys held at the tap (AppKit, read at event time).
    public let modifiers: NSEvent.ModifierFlags
    /// The host's `hitTest` answer, else a pin under the point, else nil.
    public let hit: MapHit?
    public let camera: MapCamera
    public let size: CGSize
}

/// The map's camera and canvas size events, for a host that recomputes
/// what is in view.
public enum MapViewportEvent: Sendable {
    /// The canvas first laid out (the camera is fitted to it first).
    case appeared
    /// The canvas changed size (the camera is clamped to it first).
    case resized
    /// The camera moved (pan, zoom, or the host set it).
    case moved
}

/// THE ONE HOST PROTOCOL (docs/SceneryMapKit.md). The map draws the base
/// world (ocean, land, live imagery, graticule) and the airport pins; the
/// host supplies its own layers, its pins and their look, its hit targets
/// and its key's items. The library never sees the host's model: a host
/// conforms with a value built from its own state each time its view
/// renders.
@MainActor
public protocol MapHostLayers {
    /// The airport pins to place (see `MapPins`).
    var pins: MapPins { get }

    /// How `pin` looks, or nil to leave it out (the host's filter).
    func pinStyle(for pin: MapPin) -> MapPinStyle?

    /// Draws the host's `layer` (see `MapLayer` for the order).
    func draw(_ layer: MapLayer, in context: GraphicsContext, camera: MapCamera, size: CGSize)

    /// The host's own item under `point`, if any (checked before the pins).
    func hitTest(_ point: CGPoint, camera: MapCamera, size: CGSize) -> MapHit?

    /// The key's items for what the host draws now (`MapKeyPill`).
    var keyItems: [MapKeyItem] { get }
}

extension MapHostLayers {
    public func hitTest(_ point: CGPoint, camera: MapCamera, size: CGSize) -> MapHit? { nil }
    public var keyItems: [MapKeyItem] { [] }
}
